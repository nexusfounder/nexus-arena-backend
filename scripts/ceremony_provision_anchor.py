"""
NGA UI-3A Stage 2A-P: Standalone Genesis Governance Anchor Provisioning Tool

Executes the atomic provisioning of the canonical_governance_anchor record from an
offline Ed25519-signed genesis deployment manifest.

Security Controls:
1. Pinned Public-Key Fingerprint Verification (Independent Trust Anchor)
2. Strict RFC 8259 JSON parsing with duplicate-key rejection & Unicode NFC normalization
3. Ed25519 digital signature verification using public key only (zero private key presence)
4. Authoritative target database user tuple matching (status=ACTIVE, role=SUPERADMIN)
5. Synthetic / Production HMAC key entropy and format validation (256-bit hex)
6. Write-once anti-rebootstrap invariant: refuses to overwrite an existing anchor
7. Dry-run mode support (--dry-run) with zero database modifications
8. Atomic transaction handling with full rollback on any failure
9. Sanitized reporting: zero secrets, keys, or HMAC values leaked to standard output
"""

import sys
import os
import re
import json
import sqlite3
import argparse
import hashlib
import hmac
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Dict, Any, Tuple

from cryptography.hazmat.primitives.serialization import load_pem_public_key
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.exceptions import InvalidSignature

# Import serialization & governance key validator from existing database module
repo_root = Path(__file__).resolve().parent.parent
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

from app.cloud_sync import RESERVED_USERNAMES
from app.database import (
    validate_governance_key,
    serialize_anchor_payload,
    compute_anchor_hmac,
    NexusGovernanceKeyError,
    CryptographicVerificationError,
    NexusDatabaseError,
    turso_connect,
)


# Exit Codes
EXIT_SUCCESS = 0
EXIT_INVALID_ARGS = 1
EXIT_MANIFEST_PARSE_ERROR = 2
EXIT_SIGNATURE_VERIFICATION_FAILED = 3
EXIT_GOVERNANCE_KEY_ERROR = 4
EXIT_DATABASE_ERROR = 5
EXIT_USER_MISMATCH_ERROR = 6
EXIT_USER_STATUS_ROLE_ERROR = 7
EXIT_ANCHOR_ALREADY_EXISTS = 10
EXIT_TRANSACTION_ROLLBACK = 11
EXIT_ENV_MISMATCH = 22
EXIT_UNTRUSTED_PUBKEY = 31
EXIT_MALFORMED_PUBKEY = 32


class ProvisioningSecurityError(Exception):
    """Raised when genesis provisioning attestation or database invariants fail."""
    def __init__(self, message: str, exit_code: int = EXIT_MANIFEST_PARSE_ERROR):
        super().__init__(message)
        self.exit_code = exit_code


def validate_trusted_fingerprint(fingerprint: Optional[str]) -> str:
    """
    Validates that a trusted Ed25519 public key fingerprint is provided,
    non-empty, exactly 64 lowercase hex characters, and valid hex.
    Fails closed if missing, whitespace-only, wrong length, or malformed.
    """
    if fingerprint is None:
        raise ProvisioningSecurityError(
            "Missing mandatory trusted public-key fingerprint! "
            "Provisioning requires an independently pinned fingerprint via "
            "--expected-pubkey-fingerprint or NEXUS_EXPECTED_GENESIS_PUBKEY_FINGERPRINT.",
            EXIT_UNTRUSTED_PUBKEY
        )

    if not isinstance(fingerprint, str):
        raise ProvisioningSecurityError(
            "Trusted public-key fingerprint must be a string.",
            EXIT_UNTRUSTED_PUBKEY
        )

    fp = fingerprint.strip().lower()
    if not fp:
        raise ProvisioningSecurityError(
            "Trusted public-key fingerprint cannot be empty or whitespace-only.",
            EXIT_UNTRUSTED_PUBKEY
        )

    if len(fp) != 64:
        raise ProvisioningSecurityError(
            f"Trusted public-key fingerprint must be exactly 64 hex characters (got length {len(fp)}).",
            EXIT_UNTRUSTED_PUBKEY
        )

    hex_digits = set("0123456789abcdef")
    if not all(c in hex_digits for c in fp):
        raise ProvisioningSecurityError(
            "Trusted public-key fingerprint contains invalid non-hex characters.",
            EXIT_UNTRUSTED_PUBKEY
        )

    return fp


def compute_pubkey_fingerprint(pubkey_pem: bytes) -> str:
    """Computes canonical SHA-256 hex digest over Ed25519 SubjectPublicKeyInfo DER bytes."""
    try:
        pubkey = load_pem_public_key(pubkey_pem)
    except Exception as e:
        raise ProvisioningSecurityError(f"Malformed public key PEM: {e}", EXIT_MALFORMED_PUBKEY)

    if not isinstance(pubkey, Ed25519PublicKey):
        raise ProvisioningSecurityError("Public key is not a valid Ed25519 key", EXIT_MALFORMED_PUBKEY)

    der_bytes = pubkey.public_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return hashlib.sha256(der_bytes).hexdigest().lower()


UUID_V4_LOWER_REGEX = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)
GENESIS_USERNAME_REGEX = re.compile(r"^[a-zA-Z0-9_.-]{3,30}$")
EMAIL_LOCAL_REGEX = re.compile(r"^[a-z0-9!#$%&'*+/=?^_`{|}~.-]+$")
DOMAIN_LABEL_REGEX = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
UTC_ISO8601_Z_REGEX = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
SEMVER_REGEX = re.compile(r"^(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)$")


def _validate_manifest_unicode_strings(obj: Any, path_label: str) -> None:
    """Recursively rejects prohibited control characters and non-NFC Unicode strings."""
    if isinstance(obj, str):
        if any(unicodedata.category(c).startswith("C") and c not in ("\t", "\n", "\r") for c in obj):
            raise ProvisioningSecurityError(
                f"Manifest field '{path_label}' contains prohibited control characters",
                EXIT_MANIFEST_PARSE_ERROR,
            )
        if unicodedata.normalize("NFC", obj) != obj:
            raise ProvisioningSecurityError(
                f"Manifest field '{path_label}' is not in canonical Unicode NFC form",
                EXIT_MANIFEST_PARSE_ERROR,
            )
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            if not isinstance(k, str):
                raise ProvisioningSecurityError("Manifest keys must be strings", EXIT_MANIFEST_PARSE_ERROR)
            if unicodedata.normalize("NFC", k) != k:
                raise ProvisioningSecurityError(
                    f"Manifest key '{k}' is not in canonical Unicode NFC form",
                    EXIT_MANIFEST_PARSE_ERROR,
                )
            if any(unicodedata.category(c).startswith("C") for c in k):
                raise ProvisioningSecurityError(
                    f"Manifest key '{k}' contains prohibited control characters",
                    EXIT_MANIFEST_PARSE_ERROR,
                )
            _validate_manifest_unicode_strings(v, k)
    elif isinstance(obj, list):
        for item in obj:
            _validate_manifest_unicode_strings(item, path_label)


def _validate_genesis_email(email: Any) -> None:
    """Validates strict lowercase trimmed email syntax without external dependencies."""
    if not isinstance(email, str) or not email:
        raise ProvisioningSecurityError(
            "Manifest 'genesis_email' must be a non-empty string",
            EXIT_MANIFEST_PARSE_ERROR,
        )
    if email != email.strip().lower():
        raise ProvisioningSecurityError(
            "Manifest 'genesis_email' must be strictly lowercase and trimmed without leading/trailing whitespace",
            EXIT_MANIFEST_PARSE_ERROR,
        )
    if any(ch.isspace() for ch in email) or len(email) > 254 or email.count("@") != 1:
        raise ProvisioningSecurityError(
            "Manifest 'genesis_email' is malformed",
            EXIT_MANIFEST_PARSE_ERROR,
        )
    local, domain = email.split("@")
    if (
        not local
        or len(local) > 64
        or local.startswith(".")
        or local.endswith(".")
        or ".." in local
        or not EMAIL_LOCAL_REGEX.fullmatch(local)
    ):
        raise ProvisioningSecurityError(
            "Manifest 'genesis_email' has an invalid local part",
            EXIT_MANIFEST_PARSE_ERROR,
        )
    if not domain or len(domain) > 253 or "." not in domain:
        raise ProvisioningSecurityError(
            "Manifest 'genesis_email' has an invalid domain",
            EXIT_MANIFEST_PARSE_ERROR,
        )
    labels = domain.split(".")
    if len(labels) < 2 or not labels[-1].isalpha() or len(labels[-1]) < 2:
        raise ProvisioningSecurityError(
            "Manifest 'genesis_email' has an invalid top-level domain",
            EXIT_MANIFEST_PARSE_ERROR,
        )
    if not all(DOMAIN_LABEL_REGEX.fullmatch(lbl) for lbl in labels):
        raise ProvisioningSecurityError(
            "Manifest 'genesis_email' contains malformed domain label(s)",
            EXIT_MANIFEST_PARSE_ERROR,
        )


def validate_genesis_manifest_dict(manifest: Dict[str, Any]) -> Dict[str, Any]:
    """Validates parsed manifest structure, Unicode NFC invariants, and strict field formats."""
    if not isinstance(manifest, dict):
        raise ProvisioningSecurityError("Manifest root must be a JSON object", EXIT_MANIFEST_PARSE_ERROR)

    _validate_manifest_unicode_strings(manifest, "<root>")

    required_fields = [
        "genesis_admin_id", "genesis_username", "genesis_email",
        "genesis_role", "genesis_created_at", "manifest_version", "environment"
    ]
    for rf in required_fields:
        if rf not in manifest or manifest[rf] is None:
            raise ProvisioningSecurityError(f"Manifest missing required field: '{rf}'", EXIT_MANIFEST_PARSE_ERROR)

    if not isinstance(manifest["environment"], str):
        raise ProvisioningSecurityError("Manifest 'environment' must be a string", EXIT_MANIFEST_PARSE_ERROR)
    if not isinstance(manifest["genesis_role"], str):
        raise ProvisioningSecurityError("Manifest 'genesis_role' must be a string", EXIT_MANIFEST_PARSE_ERROR)

    admin_id = manifest["genesis_admin_id"]
    if not isinstance(admin_id, str) or not UUID_V4_LOWER_REGEX.fullmatch(admin_id):
        raise ProvisioningSecurityError(
            "Manifest 'genesis_admin_id' must be a canonical lowercase RFC 4122 UUIDv4 string",
            EXIT_MANIFEST_PARSE_ERROR,
        )

    username = manifest["genesis_username"]
    if not isinstance(username, str) or not GENESIS_USERNAME_REGEX.fullmatch(username):
        raise ProvisioningSecurityError(
            "Manifest 'genesis_username' must be 3-30 ASCII characters using only [a-zA-Z0-9_.-] without whitespace",
            EXIT_MANIFEST_PARSE_ERROR,
        )
    if username.lower() in RESERVED_USERNAMES:
        raise ProvisioningSecurityError(
            f"Manifest 'genesis_username' uses prohibited reserved username '{username}'",
            EXIT_MANIFEST_PARSE_ERROR,
        )

    _validate_genesis_email(manifest["genesis_email"])

    created_at = manifest["genesis_created_at"]
    if not isinstance(created_at, str) or not UTC_ISO8601_Z_REGEX.fullmatch(created_at):
        raise ProvisioningSecurityError(
            "Manifest 'genesis_created_at' must match canonical UTC ISO-8601 format 'YYYY-MM-DDTHH:MM:SSZ'",
            EXIT_MANIFEST_PARSE_ERROR,
        )
    try:
        datetime.strptime(created_at, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError as ve:
        raise ProvisioningSecurityError(
            f"Manifest 'genesis_created_at' is not a valid UTC calendar date/time: {ve}",
            EXIT_MANIFEST_PARSE_ERROR,
        ) from ve

    version = manifest["manifest_version"]
    if not isinstance(version, str) or not SEMVER_REGEX.fullmatch(version):
        raise ProvisioningSecurityError(
            "Manifest 'manifest_version' must match strict semantic version format 'MAJOR.MINOR.PATCH'",
            EXIT_MANIFEST_PARSE_ERROR,
        )

    return dict(manifest)


def parse_strict_manifest(manifest_raw: bytes) -> Dict[str, Any]:
    """
    Parses manifest JSON under strict RFC 8259 rules:
    - Rejects UTF-8 BOM bytes.
    - Rejects duplicate keys.
    - Enforces UTF-8 decoding and strict Unicode NFC validation (no silent rewriting).
    - Rejects non-printable control characters in keys and string fields.
    - Validates required genesis fields and strict format invariants.
    """
    if not isinstance(manifest_raw, (bytes, bytearray)) or manifest_raw.startswith(b"\xef\xbb\xbf"):
        raise ProvisioningSecurityError("Manifest must not start with a UTF-8 BOM", EXIT_MANIFEST_PARSE_ERROR)

    try:
        text = bytes(manifest_raw).decode("utf-8")
    except UnicodeDecodeError as ude:
        raise ProvisioningSecurityError(f"Manifest is not valid UTF-8: {ude}", EXIT_MANIFEST_PARSE_ERROR)

    if text.startswith("\ufeff"):
        raise ProvisioningSecurityError("Manifest must not contain a UTF-8 BOM", EXIT_MANIFEST_PARSE_ERROR)

    def _check_duplicates(ordered_pairs):
        d = {}
        for k, v in ordered_pairs:
            if k in d:
                raise ProvisioningSecurityError(f"Duplicate JSON key detected in manifest: '{k}'", EXIT_MANIFEST_PARSE_ERROR)
            d[k] = v
        return d

    try:
        manifest = json.loads(text, object_pairs_hook=_check_duplicates)
    except ProvisioningSecurityError:
        raise
    except Exception as e:
        raise ProvisioningSecurityError(f"Failed to parse manifest JSON: {e}", EXIT_MANIFEST_PARSE_ERROR)

    return validate_genesis_manifest_dict(manifest)


def verify_manifest_signature(
    manifest_bytes: bytes,
    signature_bytes: bytes,
    pubkey_pem: bytes,
    expected_pubkey_fingerprint: Optional[str] = None
) -> Tuple[Ed25519PublicKey, str]:
    """
    Verifies detached Ed25519 digital signature against pinned public key fingerprint.
    Fails closed on missing/invalid fingerprint, fingerprint mismatch, invalid signature, or corrupt key.
    """
    clean_expected = validate_trusted_fingerprint(expected_pubkey_fingerprint)
    computed_fingerprint = compute_pubkey_fingerprint(pubkey_pem)

    if not hmac.compare_digest(computed_fingerprint, clean_expected):
        raise ProvisioningSecurityError(
            f"Public key trust anchor mismatch! Computed: {computed_fingerprint}, Expected: {clean_expected}",
            EXIT_UNTRUSTED_PUBKEY
        )

    pubkey = load_pem_public_key(pubkey_pem)
    if not isinstance(pubkey, Ed25519PublicKey):
        raise ProvisioningSecurityError("Public key is not a valid Ed25519 key", EXIT_MALFORMED_PUBKEY)

    try:
        pubkey.verify(signature_bytes, manifest_bytes)
    except InvalidSignature:
        raise ProvisioningSecurityError("Cryptographic signature verification failed: signature does not match manifest payload", EXIT_SIGNATURE_VERIFICATION_FAILED)
    except Exception as e:
        raise ProvisioningSecurityError(f"Signature verification encountered an unexpected error: {e}", EXIT_SIGNATURE_VERIFICATION_FAILED)

    return pubkey, computed_fingerprint


def provision_anchor_from_manifest(
    conn: Any,
    *,
    manifest_bytes: bytes,
    signature_bytes: bytes,
    pubkey_pem: bytes,
    expected_pubkey_fingerprint: Optional[str] = None,
    governance_key_str: Optional[str] = None,
    target_environment: str = "production",
    dry_run: bool = False
) -> Dict[str, Any]:
    """
    Core atomic verification and anchor insertion logic.
    Can be called programmatically by tests or via CLI main().
    """
    # Step 1: Pinned Public-Key Fingerprint & Signature Verification
    _, pubkey_fingerprint = verify_manifest_signature(
        manifest_bytes, signature_bytes, pubkey_pem, expected_pubkey_fingerprint
    )

    # Step 2: Strict Manifest Parsing
    manifest = parse_strict_manifest(manifest_bytes)

    # Step 3: Environment Match Check
    manifest_env = (manifest.get("environment") or "").strip().lower()
    if manifest_env != target_environment.strip().lower():
        raise ProvisioningSecurityError(
            f"Environment mismatch: manifest is for '{manifest_env}', but target environment is '{target_environment}'",
            EXIT_ENV_MISMATCH
        )

    # Step 4: Governance Key Validation
    effective_key = governance_key_str or os.environ.get("NEXUS_GOVERNANCE_ANCHOR_KEY")
    try:
        key_bytes = validate_governance_key(effective_key)
    except NexusGovernanceKeyError as nke:
        raise ProvisioningSecurityError(f"Governance key validation error: {nke}", EXIT_GOVERNANCE_KEY_ERROR)

    genesis_id = manifest["genesis_admin_id"]
    genesis_uname = manifest["genesis_username"]
    genesis_email = manifest["genesis_email"]
    genesis_role = manifest["genesis_role"]
    genesis_created_at = manifest["genesis_created_at"]
    manifest_version = manifest["manifest_version"]

    if genesis_role != "SUPERADMIN":
        raise ProvisioningSecurityError(f"Genesis role in manifest must be 'SUPERADMIN', got '{genesis_role}'", EXIT_USER_STATUS_ROLE_ERROR)

    cursor = conn.cursor()

    # Step 5: Anti-Rebootstrap Pre-Check
    try:
        cursor.execute("SELECT COUNT(*) FROM canonical_governance_anchor;")
        count_row = cursor.fetchone()
        count_val = count_row[0] if count_row else 0
        if count_val > 0:
            raise ProvisioningSecurityError(
                "Anti-rebootstrap violation: canonical_governance_anchor already provisioned. Re-provisioning is strictly prohibited.",
                EXIT_ANCHOR_ALREADY_EXISTS
            )
    except sqlite3.OperationalError as oe:
        if "no such table" in str(oe).lower():
            raise ProvisioningSecurityError("Database schema error: canonical_governance_anchor table does not exist. Run schema migrations first.", EXIT_DATABASE_ERROR)
        raise ProvisioningSecurityError(f"Database error during anchor check: {oe}", EXIT_DATABASE_ERROR)

    # Step 6: Authoritative User Record Validation
    try:
        cursor.execute("SELECT id, username, email, role, status, created_at FROM users WHERE id = ?", (genesis_id,))
        db_user = cursor.fetchone()
    except sqlite3.Error as oe:
        raise ProvisioningSecurityError(f"Database error during user lookup: {oe}", EXIT_DATABASE_ERROR)
    if not db_user:
        raise ProvisioningSecurityError(f"Genesis admin account '{genesis_id}' does not exist in target database users table", EXIT_USER_MISMATCH_ERROR)

    u_name = db_user["username"] if isinstance(db_user, sqlite3.Row) or (hasattr(db_user, "__getitem__") and not isinstance(db_user, tuple)) else db_user[1]
    u_email = db_user["email"] if isinstance(db_user, sqlite3.Row) or (hasattr(db_user, "__getitem__") and not isinstance(db_user, tuple)) else db_user[2]
    u_role = db_user["role"] if isinstance(db_user, sqlite3.Row) or (hasattr(db_user, "__getitem__") and not isinstance(db_user, tuple)) else db_user[3]
    u_status = db_user["status"] if isinstance(db_user, sqlite3.Row) or (hasattr(db_user, "__getitem__") and not isinstance(db_user, tuple)) else db_user[4]
    u_created = db_user["created_at"] if isinstance(db_user, sqlite3.Row) or (hasattr(db_user, "__getitem__") and not isinstance(db_user, tuple)) else db_user[5]

    if (u_status or "").upper() != "ACTIVE":
        raise ProvisioningSecurityError(f"Genesis admin account is not ACTIVE in database (status: '{u_status}')", EXIT_USER_STATUS_ROLE_ERROR)
    if (u_role or "").upper() != "SUPERADMIN":
        raise ProvisioningSecurityError(f"Genesis admin account does not have SUPERADMIN role in database (role: '{u_role}')", EXIT_USER_STATUS_ROLE_ERROR)

    if (u_name != genesis_uname or
        u_email.lower().strip() != str(genesis_email).lower().strip() or
        u_created != genesis_created_at):
        raise ProvisioningSecurityError(
            f"Database user tuple (username='{u_name}', email='{u_email}', created_at='{u_created}') "
            f"does not match manifest attestation (username='{genesis_uname}', email='{genesis_email}', created_at='{genesis_created_at}')",
            EXIT_USER_MISMATCH_ERROR
        )

    # Step 7: Serialize Payload and Compute HMAC
    now_iso = datetime.now(timezone.utc).isoformat()
    key_version = "v1"
    payload = serialize_anchor_payload(
        anchor_id=1,
        genesis_admin_id=genesis_id,
        genesis_username=genesis_uname,
        genesis_email=genesis_email,
        genesis_role=genesis_role,
        genesis_created_at=genesis_created_at,
        key_version=key_version,
        bootstrapped_at=now_iso
    )
    anchor_hmac = compute_anchor_hmac(payload, key_bytes)

    # Step 8: Dry-Run Early Exit
    if dry_run:
        return {
            "status": "dry_run_success",
            "message": "All cryptographic, manifest, and database user checks PASSED. Zero database writes performed.",
            "genesis_admin_id": genesis_id,
            "pubkey_fingerprint": pubkey_fingerprint,
            "manifest_version": manifest_version,
            "environment": target_environment,
            "writes_executed": False
        }

    # Step 9: Atomic Database Insertion
    was_in_tx = getattr(conn, "in_transaction", False)
    cursor.execute("SAVEPOINT sp_ceremony_provision;")
    try:
        cursor.execute("""
        INSERT INTO canonical_governance_anchor (
            id, genesis_admin_id, genesis_username, genesis_email, genesis_role,
            genesis_created_at, key_version, bootstrapped_at, anchor_hmac
        ) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?);
        """, (
            genesis_id, genesis_uname, genesis_email, genesis_role,
            genesis_created_at, key_version, now_iso, anchor_hmac
        ))

        cursor.execute("""
        INSERT OR REPLACE INTO schema_migrations (migration_id, applied_at)
        VALUES ('ui3a_stage2a_anchor_provisioned_v1', ?);
        """, (now_iso,))

        cursor.execute("RELEASE SAVEPOINT sp_ceremony_provision;")
        if not was_in_tx:
            conn.commit()

        return {
            "status": "provisioned",
            "genesis_admin_id": genesis_id,
            "pubkey_fingerprint": pubkey_fingerprint,
            "manifest_version": manifest_version,
            "environment": target_environment,
            "bootstrapped_at": now_iso,
            "writes_executed": True
        }
    except Exception as e:
        for cleanup_sql in (
            "ROLLBACK TO SAVEPOINT sp_ceremony_provision;",
            "RELEASE SAVEPOINT sp_ceremony_provision;",
        ):
            try:
                cursor.execute(cleanup_sql)
            except Exception:
                # Never let rollback cleanup on a reset/dropped connection mask the original error.
                pass
        if isinstance(e, ProvisioningSecurityError):
            raise
        raise ProvisioningSecurityError(f"Database insertion transaction failed: {e}", EXIT_TRANSACTION_ROLLBACK) from e


def _open_target_connection(args: argparse.Namespace) -> Tuple[Any, str]:
    """
    Opens either a local SQLite connection (--target-mode sqlite) or a remote
    Turso RW connection (--target-mode turso) using a distinct RW token env var.
    Never accepts TURSO_READONLY_AUTH_TOKEN as a provisioning RW credential and
    never logs token/credential values.
    """
    mode = (getattr(args, "target_mode", "sqlite") or "sqlite").strip().lower()
    if mode == "sqlite":
        if not args.db_path:
            raise ProvisioningSecurityError("--db-path is required when --target-mode is 'sqlite'.", EXIT_INVALID_ARGS)
        db_path = Path(args.db_path)
        if not db_path.is_file() and not args.dry_run:
            raise ProvisioningSecurityError(f"Error: Target database not found: '{args.db_path}'", EXIT_DATABASE_ERROR)
        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row
        return conn, f"sqlite:{db_path.name}"

    if mode != "turso":
        raise ProvisioningSecurityError(f"Unsupported --target-mode '{mode}'. Expected 'sqlite' or 'turso'.", EXIT_INVALID_ARGS)

    url_env = (getattr(args, "turso_url_env", "TURSO_DATABASE_URL") or "").strip()
    rw_token_env = (getattr(args, "turso_rw_token_env", "TURSO_PROVISIONING_RW_TOKEN") or "").strip()
    if not url_env or not rw_token_env:
        raise ProvisioningSecurityError("Turso mode requires non-empty --turso-url-env and --turso-rw-token-env.", EXIT_INVALID_ARGS)
    if rw_token_env == "TURSO_READONLY_AUTH_TOKEN":
        raise ProvisioningSecurityError(
            "Forbidden credential selection: TURSO_READONLY_AUTH_TOKEN cannot be used as the provisioning RW token.",
            EXIT_INVALID_ARGS,
        )

    turso_url = os.environ.get(url_env, "").strip()
    rw_token = os.environ.get(rw_token_env, "").strip()
    ro_token = os.environ.get("TURSO_READONLY_AUTH_TOKEN", "").strip()

    if not turso_url or not (turso_url.startswith("libsql://") or turso_url.startswith("https://")):
        raise ProvisioningSecurityError(
            f"Invalid or missing Turso URL in env '{url_env}': expected libsql:// or https:// scheme.",
            EXIT_DATABASE_ERROR,
        )
    if not rw_token:
        raise ProvisioningSecurityError(
            f"Missing temporary RW provisioning token in env '{rw_token_env}'.",
            EXIT_DATABASE_ERROR,
        )
    if ro_token and hmac.compare_digest(rw_token, ro_token):
        raise ProvisioningSecurityError(
            f"Token separation violation: env '{rw_token_env}' matches TURSO_READONLY_AUTH_TOKEN.",
            EXIT_INVALID_ARGS,
        )

    conn = turso_connect(turso_url, auth_token=rw_token, shared_client=False)
    safe_host = turso_url.split("://", 1)[-1].split("/", 1)[0].split("?", 1)[0]
    return conn, f"turso:{safe_host}"


def main():
    parser = argparse.ArgumentParser(description="Nexus Gaming Arena — Genesis Governance Anchor Provisioning Tool")
    parser.add_argument("--manifest", required=True, help="Path to signed genesis_deployment_manifest.json")
    parser.add_argument("--signature", required=True, help="Path to detached signature file (.sig)")
    parser.add_argument("--pubkey", required=True, help="Path to genesis authority public key PEM file")
    parser.add_argument("--expected-pubkey-fingerprint", required=False, help="Expected SHA-256 fingerprint of SubjectPublicKeyInfo DER")
    parser.add_argument("--target-mode", default="sqlite", choices=["sqlite", "turso"], help="Target database transport ('sqlite' default or 'turso')")
    parser.add_argument("--db-path", required=False, help="Path to target SQLite database (required in sqlite mode)")
    parser.add_argument("--turso-url-env", default="TURSO_DATABASE_URL", help="Env var holding remote Turso database URL (turso mode)")
    parser.add_argument("--turso-rw-token-env", default="TURSO_PROVISIONING_RW_TOKEN", help="Env var holding temporary RW token (never TURSO_READONLY_AUTH_TOKEN)")
    parser.add_argument("--env", default="production", help="Target environment ('production', 'staging', 'local_synthetic')")
    parser.add_argument("--dry-run", action="store_true", help="Perform full validation without writing to database")
    parser.add_argument("--key-env", default="NEXUS_GOVERNANCE_ANCHOR_KEY", help="Environment variable name for governance HMAC key")

    args = parser.parse_args()

    # Pre-flight file existence checks
    for p, label in [(args.manifest, "Manifest"), (args.signature, "Signature"), (args.pubkey, "Public Key")]:
        if not Path(p).is_file():
            sys.stderr.write(f"Error: {label} file not found: '{p}'\n")
            sys.exit(EXIT_INVALID_ARGS)

    manifest_bytes = Path(args.manifest).read_bytes()
    signature_bytes = Path(args.signature).read_bytes()
    pubkey_pem = Path(args.pubkey).read_bytes()

    # Mandatory independent trust anchor validation BEFORE database connection or access
    raw_fingerprint = args.expected_pubkey_fingerprint
    if raw_fingerprint is None:
        raw_fingerprint = os.environ.get("NEXUS_EXPECTED_GENESIS_PUBKEY_FINGERPRINT")

    try:
        expected_fingerprint = validate_trusted_fingerprint(raw_fingerprint)
    except ProvisioningSecurityError as pse:
        sys.stderr.write(f"PROVISIONING ERROR [{pse.exit_code}]: {pse}\n")
        sys.exit(pse.exit_code)

    try:
        conn, target_label = _open_target_connection(args)
    except ProvisioningSecurityError as pse:
        sys.stderr.write(f"PROVISIONING ERROR [{pse.exit_code}]: {pse}\n")
        sys.exit(pse.exit_code)
    except Exception as e:
        sys.stderr.write(f"Error connecting to target database: {type(e).__name__}: {e}\n")
        sys.exit(EXIT_DATABASE_ERROR)

    try:
        result = provision_anchor_from_manifest(
            conn=conn,
            manifest_bytes=manifest_bytes,
            signature_bytes=signature_bytes,
            pubkey_pem=pubkey_pem,
            expected_pubkey_fingerprint=expected_fingerprint,
            governance_key_str=os.environ.get(args.key_env),
            target_environment=args.env,
            dry_run=args.dry_run
        )
        # Sanitized success reporting
        sys.stdout.write(json.dumps({
            "status": result["status"],
            "target": target_label,
            "genesis_admin_id": result["genesis_admin_id"],
            "pubkey_fingerprint": result["pubkey_fingerprint"],
            "manifest_version": result["manifest_version"],
            "environment": result["environment"],
            "writes_executed": result["writes_executed"],
            "message": result.get("message", "Genesis governance anchor successfully provisioned.")
        }, indent=2) + "\n")
        sys.exit(EXIT_SUCCESS)
    except ProvisioningSecurityError as pse:
        sys.stderr.write(f"PROVISIONING ERROR [{pse.exit_code}]: {pse}\n")
        sys.exit(pse.exit_code)
    except Exception as ex:
        sys.stderr.write(f"UNHANDLED ERROR: {ex}\n")
        sys.exit(EXIT_DATABASE_ERROR)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
