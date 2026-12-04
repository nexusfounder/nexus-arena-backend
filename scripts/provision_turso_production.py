#!/usr/bin/env python3
"""
NGA R59.31 / R59.32A — Standalone Turso One-Time Production Provisioning Tool

Performs strictly manual, fail-closed one-time provisioning of a fresh Turso
production database ('nexus-arena-production'):
  1. Strict target identity, secret, token-separation, financial-lock & cloud-sync preflight.
  2. Read-only pre-inspection of target state before any write (supports --dry-run).
  3. Core DDL + starter schema initialization (skip_admin_bootstrap=True, suppress_credential_backup=True).
  4. Governance anchor schema migration (migrate_ui3a_stage2a_anchor_schema).
  5. Manifest-bound ACTIVE SUPERADMIN + wallet creation.
  6. Cryptographic Ed25519-verified genesis anchor ceremony (id = 1).
  7. Unconditional RW handle closure followed by read-only verification via TURSO_READONLY_AUTH_TOKEN.

SECURITY & ARCHITECTURAL INVARIANTS:
- Standalone CLI ONLY: never imported by app.main, app.database, app.config, or render.yaml.
- Never modifies data/nexus_arena.db or inspects/writes data/.admin_credentials.
- Never enables FINANCIAL_TRANSACTIONS_ACTIVE.
- Never logs or exposes tokens, passwords, secret keys, or anchor HMAC strings.
"""

import argparse
import hmac
import json
import os
import sqlite3
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, Optional
from urllib.parse import urlparse

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import app.config as config
from app.database import (
    NexusDatabaseError,
    compute_anchor_hmac,
    get_readonly_db_connection,
    init_db,
    migrate_ui3a_stage2a_anchor_schema,
    serialize_anchor_payload,
    turso_connect,
    validate_governance_key,
    verify_anchor_hmac,
    verify_production_db_readiness,
)
from app.security import hash_password, validate_admin_password
from scripts.ceremony_provision_anchor import (
    ProvisioningSecurityError,
    parse_strict_manifest,
    provision_anchor_from_manifest,
    validate_genesis_manifest_dict,
    validate_trusted_fingerprint,
    verify_manifest_signature,
)

EXPECTED_PRODUCTION_DB_NAME = "nexus-arena-production"


class ProvisioningPreflightError(Exception):
    """Raised when fail-closed preflight, target identity, or conflict checks fail."""

    def __init__(self, message: str, code: str = "PREFLIGHT_FAILED"):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class ValidatedProvisioningContext:
    target_db: str
    turso_url: str
    turso_host: str
    rw_token_env: str
    rw_token: str
    ro_token: str
    gov_key_str: str
    expected_pubkey_fingerprint: str
    admin_password: str
    manifest_bytes: bytes
    signature_bytes: bytes
    pubkey_pem: bytes
    manifest: Dict[str, Any]


def _extract_turso_host(turso_url: str) -> str:
    clean = (turso_url or "").strip()
    if clean.startswith("libsql://"):
        normalized = "https://" + clean[len("libsql://"):]
    elif clean.startswith("https://"):
        normalized = clean
    else:
        raise ProvisioningPreflightError(
            "TURSO_DATABASE_URL must use 'libsql://' or 'https://' scheme.",
            code="INVALID_TURSO_URL_SCHEME",
        )
    parsed = urlparse(normalized)
    host = (parsed.hostname or "").strip().lower()
    if not host:
        raise ProvisioningPreflightError("TURSO_DATABASE_URL is missing a valid hostname.", code="INVALID_TURSO_URL_HOST")
    return host


def validate_target_identity(target_db: str, confirm_target_db: str, turso_url: str) -> str:
    """Enforces exact 'nexus-arena-production' confirmation and Turso host matching."""
    t_db = (target_db or "").strip().lower()
    c_db = (confirm_target_db or "").strip().lower()
    if t_db != EXPECTED_PRODUCTION_DB_NAME or c_db != EXPECTED_PRODUCTION_DB_NAME:
        raise ProvisioningPreflightError(
            f"Target database confirmation mismatch: both --target-db and --confirm-target-db "
            f"must equal '{EXPECTED_PRODUCTION_DB_NAME}'.",
            code="TARGET_DB_MISMATCH",
        )
    host = _extract_turso_host(turso_url)
    first_label = host.split(".", 1)[0]
    if not (first_label == EXPECTED_PRODUCTION_DB_NAME or first_label.startswith(EXPECTED_PRODUCTION_DB_NAME + "-")):
        raise ProvisioningPreflightError(
            f"TURSO_DATABASE_URL hostname '{host}' does not identify '{EXPECTED_PRODUCTION_DB_NAME}'.",
            code="TURSO_HOST_TARGET_MISMATCH",
        )
    return host


def validate_provisioning_preflight(
    *,
    target_db: str,
    confirm_target_db: str,
    manifest_path: Path,
    signature_path: Path,
    pubkey_path: Path,
    expected_pubkey_fingerprint: Optional[str],
    turso_url_env: str = "TURSO_DATABASE_URL",
    rw_token_env: str = "TURSO_PROVISIONING_RW_TOKEN",
    gov_key_env: str = "NEXUS_GOVERNANCE_ANCHOR_KEY",
    admin_pw_env: str = "ADMIN_PASSWORD",
) -> ValidatedProvisioningContext:
    """Validates all fail-closed configuration, token, crypto, and lock invariants prior to DB connection."""
    # 1. Permanent financial lock invariant
    if config.FINANCIAL_TRANSACTIONS_ACTIVE is not False or config.is_financial_transactions_active():
        raise ProvisioningPreflightError(
            "Financial transactions must remain permanently disabled during provisioning.",
            code="FINANCIAL_LOCK_VIOLATION",
        )
    if os.environ.get("NEXUS_ENABLE_FINANCIAL_TRANSACTIONS", "").strip().lower() == "true":
        raise ProvisioningPreflightError(
            "NEXUS_ENABLE_FINANCIAL_TRANSACTIONS=true is strictly forbidden.",
            code="FINANCIAL_LOCK_ENV_VIOLATION",
        )

    # 2. Cloud sync must remain disabled during provisioning
    if (
        os.environ.get("NEXUS_DISABLE_CLOUD_SYNC", "true").strip().lower() == "false"
        or not config.is_cloud_sync_disabled_in_config("both")
    ):
        raise ProvisioningPreflightError(
            "Cloud sync and cloud restore must be disabled (NEXUS_DISABLE_CLOUD_SYNC=true) before provisioning.",
            code="CLOUD_SYNC_ENABLED_FORBIDDEN",
        )

    # 2b. Strict production environment isolation (explicit NEXUS_ENV=production; reject test/debug overrides)
    raw_nexus_env = (os.environ.get("NEXUS_ENV") or "").strip().lower()
    if raw_nexus_env != "production":
        raise ProvisioningPreflightError(
            f"Production provisioning requires explicit NEXUS_ENV='production' (got '{raw_nexus_env or 'unset'}').",
            code="ENV_ISOLATION_VIOLATION",
        )
    for flag_name in ("NEXUS_DEBUG", "NEXUS_ISOLATED_TEST_MODE", "NEXUS_TEST_MODE"):
        if (os.environ.get(flag_name) or "").strip().lower() in ("true", "1", "yes"):
            raise ProvisioningPreflightError(
                f"Forbidden test/debug override '{flag_name}' cannot be active during production provisioning.",
                code="ENV_ISOLATION_VIOLATION",
            )
    if (os.environ.get("NEXUS_TEST_DB_PATH") or "").strip():
        raise ProvisioningPreflightError(
            "Forbidden 'NEXUS_TEST_DB_PATH' cannot be set during production provisioning.",
            code="ENV_ISOLATION_VIOLATION",
        )
    if (os.environ.get("TEST_DATABASE_ENGINE") or "").strip().lower() == "sqlite":
        raise ProvisioningPreflightError(
            "Forbidden 'TEST_DATABASE_ENGINE=sqlite' cannot be set during production provisioning.",
            code="ENV_ISOLATION_VIOLATION",
        )
    try:
        resolved_env = config.resolve_nexus_env()
    except Exception as env_err:
        raise ProvisioningPreflightError(
            f"Environment isolation validation failed: {env_err}",
            code="ENV_ISOLATION_VIOLATION",
        ) from env_err
    if resolved_env != "production":
        raise ProvisioningPreflightError(
            f"Resolved environment must be 'production' (got '{resolved_env}').",
            code="ENV_ISOLATION_VIOLATION",
        )

    # 3. Validate production cryptographic secret strength
    is_valid, sec_msg = config.validate_production_secrets(strict=True)
    if not is_valid:
        raise ProvisioningPreflightError(f"Secret validation failed: {sec_msg}", code="WEAK_OR_MISSING_SECRET")

    # 4. Validate token separation & Turso target identity
    clean_rw_env = (rw_token_env or "").strip()
    if not clean_rw_env or clean_rw_env == "TURSO_READONLY_AUTH_TOKEN":
        raise ProvisioningPreflightError(
            "TURSO_READONLY_AUTH_TOKEN cannot be used as the provisioning RW token.",
            code="FORBIDDEN_RO_AS_RW_ENV",
        )

    turso_url = os.environ.get(turso_url_env, "").strip()
    turso_host = validate_target_identity(target_db, confirm_target_db, turso_url)

    rw_token = os.environ.get(clean_rw_env, "").strip()
    ro_token = os.environ.get("TURSO_READONLY_AUTH_TOKEN", "").strip()
    if not rw_token:
        raise ProvisioningPreflightError(
            f"Missing temporary RW provisioning token in env '{clean_rw_env}'.",
            code="MISSING_RW_TOKEN",
        )
    if not ro_token:
        raise ProvisioningPreflightError(
            "Missing TURSO_READONLY_AUTH_TOKEN required for post-provision read-only verification.",
            code="MISSING_RO_TOKEN",
        )
    if hmac.compare_digest(rw_token, ro_token):
        raise ProvisioningPreflightError(
            "Token separation violation: RW provisioning token and TURSO_READONLY_AUTH_TOKEN must be distinct.",
            code="TOKEN_SEPARATION_VIOLATION",
        )

    # 5. Governance HMAC key & initial SUPERADMIN password entropy checks
    gov_key_str = os.environ.get(gov_key_env, "")
    try:
        validate_governance_key(gov_key_str)
    except Exception as exc:
        raise ProvisioningPreflightError(f"Invalid governance anchor key: {exc}", code="INVALID_GOVERNANCE_KEY") from exc

    admin_pw = os.environ.get(admin_pw_env, "")
    valid_pw, pw_msg = validate_admin_password(admin_pw)
    if not valid_pw:
        raise ProvisioningPreflightError(f"Invalid genesis ADMIN_PASSWORD: {pw_msg}", code="WEAK_ADMIN_PASSWORD")

    # 6. Cryptographic Ed25519 genesis manifest attestation verification
    for fp, label in ((manifest_path, "Manifest"), (signature_path, "Signature"), (pubkey_path, "Public key")):
        if not fp.is_file():
            raise ProvisioningPreflightError(f"{label} file not found: {fp}", code="MISSING_CEREMONY_FILE")

    manifest_bytes = manifest_path.read_bytes()
    signature_bytes = signature_path.read_bytes()
    pubkey_pem = pubkey_path.read_bytes()

    try:
        clean_fp = validate_trusted_fingerprint(expected_pubkey_fingerprint)
        verify_manifest_signature(manifest_bytes, signature_bytes, pubkey_pem, clean_fp)
        manifest = parse_strict_manifest(manifest_bytes)
    except ProvisioningSecurityError as pse:
        raise ProvisioningPreflightError(str(pse), code=f"CEREMONY_PREFLIGHT_{pse.exit_code}") from pse

    if (manifest.get("environment") or "").strip().lower() != "production":
        raise ProvisioningPreflightError(
            f"Manifest environment must be 'production' (found '{manifest.get('environment')}').",
            code="MANIFEST_ENV_MISMATCH",
        )
    if manifest.get("genesis_role") != "SUPERADMIN":
        raise ProvisioningPreflightError(
            "Manifest genesis_role must be 'SUPERADMIN'.",
            code="MANIFEST_ROLE_INVALID",
        )

    return ValidatedProvisioningContext(
        target_db=EXPECTED_PRODUCTION_DB_NAME,
        turso_url=turso_url,
        turso_host=turso_host,
        rw_token_env=clean_rw_env,
        rw_token=rw_token,
        ro_token=ro_token,
        gov_key_str=gov_key_str,
        expected_pubkey_fingerprint=clean_fp,
        admin_password=admin_pw,
        manifest_bytes=manifest_bytes,
        signature_bytes=signature_bytes,
        pubkey_pem=pubkey_pem,
        manifest=manifest,
    )


def inspect_remote_target_state(conn: Any, genesis_admin_id: str) -> Dict[str, Any]:
    """
    Read-only inspection of target database prior to any schema/data writes.
    Detects schema_migrations collisions, existing canonical_governance_anchor rows,
    and conflicting administrator accounts.
    """
    cursor = conn.cursor()
    cursor.execute("SELECT name FROM sqlite_master WHERE type = 'table';")
    tables = {r[0] for r in cursor.fetchall()}

    cursor.execute("SELECT name FROM sqlite_master WHERE type = 'index';")
    indexes = {r[0] for r in cursor.fetchall()}

    # Fail closed on schema_migrations column collision ('version' vs 'migration_id')
    if "idx_coadmin_dept_expiry" in indexes:
        raise ProvisioningPreflightError(
            "Schema collision detected: 'idx_coadmin_dept_expiry' cannot coexist with canonical_governance_anchor.",
            code="SCHEMA_EXPIRY_COLLISION",
        )

    schema_mig_cols = set()
    applied_migrations = []
    if "schema_migrations" in tables:
        cursor.execute("PRAGMA table_info(schema_migrations);")
        schema_mig_cols = {r[1] for r in cursor.fetchall()}
        if "version" in schema_mig_cols or "migration_id" not in schema_mig_cols:
            raise ProvisioningPreflightError(
                f"Schema collision detected: schema_migrations has incompatible columns {sorted(schema_mig_cols)}.",
                code="SCHEMA_MIGRATIONS_COLLISION",
            )
        cursor.execute("SELECT migration_id FROM schema_migrations;")
        applied_migrations = [r[0] for r in cursor.fetchall()]

    anchor_count = 0
    if "canonical_governance_anchor" in tables:
        cursor.execute("SELECT COUNT(*) FROM canonical_governance_anchor;")
        row = cursor.fetchone()
        anchor_count = int(row[0]) if row else 0
        if anchor_count > 0:
            raise ProvisioningPreflightError(
                "Anti-rebootstrap violation: canonical_governance_anchor is already provisioned.",
                code="ANCHOR_ALREADY_EXISTS",
            )

    existing_admins = []
    if "users" in tables:
        cursor.execute("SELECT id, username, role, status FROM users WHERE UPPER(role) IN ('ADMIN', 'SUPERADMIN', 'RETIRED_ADMIN');")
        existing_admins = [
            {"id": r[0], "username": r[1], "role": r[2], "status": r[3]}
            for r in cursor.fetchall()
        ]
        conflicting = [a for a in existing_admins if str(a["id"]) != str(genesis_admin_id)]
        if conflicting:
            raise ProvisioningPreflightError(
                "Conflicting administrator account(s) already exist in target users table.",
                code="EXISTING_ADMIN_CONFLICT",
            )

    return {
        "table_count": len(tables),
        "tables": sorted(tables),
        "schema_migration_columns": sorted(schema_mig_cols),
        "applied_migrations": applied_migrations,
        "anchor_count": anchor_count,
        "existing_admin_count": len(existing_admins),
    }


def seed_manifest_bound_superadmin(
    conn: Any,
    manifest: Dict[str, Any],
    admin_password: str,
) -> Dict[str, Any]:
    """
    Atomically ensures the manifest-bound ACTIVE SUPERADMIN row and USER_WALLET
    exist in users/accounts with exact tuple alignment for ceremony provisioning.
    Never creates data/.admin_credentials or triggers cloud sync.
    """
    try:
        manifest = validate_genesis_manifest_dict(manifest)
    except ProvisioningSecurityError as pse:
        raise ProvisioningPreflightError(str(pse), code=f"CEREMONY_PREFLIGHT_{pse.exit_code}") from pse

    if (manifest.get("environment") or "").strip().lower() != "production":
        raise ProvisioningPreflightError(
            f"Manifest environment must be 'production' (found '{manifest.get('environment')}').",
            code="MANIFEST_ENV_MISMATCH",
        )
    if manifest.get("genesis_role") != "SUPERADMIN":
        raise ProvisioningPreflightError(
            "Manifest genesis_role must be 'SUPERADMIN'.",
            code="MANIFEST_ROLE_INVALID",
        )

    genesis_id = manifest["genesis_admin_id"]
    genesis_uname = manifest["genesis_username"]
    genesis_email = manifest["genesis_email"]
    genesis_created_at = manifest["genesis_created_at"]

    was_in_tx = getattr(conn, "in_transaction", False)
    cursor = conn.cursor()
    cursor.execute("SAVEPOINT sp_seed_genesis_superadmin;")
    try:
        cursor.execute(
            "SELECT id, username, email, role, status, created_at FROM users WHERE id = ?;",
            (genesis_id,),
        )
        existing = cursor.fetchone()
        if existing:
            ex_uname, ex_email, ex_role, ex_status, ex_created = (
                existing[1], existing[2], existing[3], existing[4], existing[5]
            )
            if (
                ex_uname != genesis_uname
                or str(ex_email) != genesis_email
                or (ex_role or "") != "SUPERADMIN"
                or (ex_status or "").upper() != "ACTIVE"
                or ex_created != genesis_created_at
            ):
                raise ProvisioningPreflightError(
                    "Existing genesis user record does not match signed genesis manifest tuple.",
                    code="GENESIS_USER_TUPLE_MISMATCH",
                )
            cursor.execute("RELEASE SAVEPOINT sp_seed_genesis_superadmin;")
            if not was_in_tx:
                conn.commit()
            return {"status": "verified_existing", "genesis_admin_id": genesis_id}

        pw_hash = hash_password(admin_password)
        avatar_url = f"https://api.dicebear.com/7.x/bottts/svg?seed={genesis_uname}"
        cursor.execute(
            """
            INSERT INTO users (
                id, username, email, password_hash, role, avatar_url,
                phone_verified, two_factor_enabled, two_factor_method,
                elo_rating, tournaments_won, matches_played, matches_won,
                token_version, status, updated_at, created_at
            ) VALUES (?, ?, ?, ?, 'SUPERADMIN', ?, 1, 0, 'OTP', 2600, 0, 0, 0, 1, 'ACTIVE', ?, ?);
            """,
            (
                genesis_id,
                genesis_uname,
                genesis_email,
                pw_hash,
                avatar_url,
                genesis_created_at,
                genesis_created_at,
            ),
        )

        cursor.execute("SELECT id FROM accounts WHERE user_id = ?;", (genesis_id,))
        if not cursor.fetchone():
            cursor.execute(
                """
                INSERT INTO accounts (id, user_id, account_type, currency, created_at)
                VALUES (?, ?, 'USER_WALLET', 'INR', ?);
                """,
                (str(uuid.uuid4()), genesis_id, genesis_created_at),
            )

        cursor.execute("RELEASE SAVEPOINT sp_seed_genesis_superadmin;")
        conn.commit()
        return {"status": "created", "genesis_admin_id": genesis_id}
    except Exception:
        try:
            cursor.execute("ROLLBACK TO SAVEPOINT sp_seed_genesis_superadmin;")
            cursor.execute("RELEASE SAVEPOINT sp_seed_genesis_superadmin;")
        except Exception:
            pass
        raise


def verify_readonly_post_provision(
    *,
    db_path: Optional[Path] = None,
    gov_key_str: str,
    genesis_admin_id: str,
) -> Dict[str, Any]:
    """
    Verifies post-provision production readiness and canonical anchor HMAC
    strictly through get_readonly_db_connection() / TURSO_READONLY_AUTH_TOKEN.
    Requires resolved 'production' environment and prohibits local SQLite path redirection.
    """
    if config.is_financial_transactions_active() or config.FINANCIAL_TRANSACTIONS_ACTIVE is not False:
        raise ProvisioningPreflightError("Financial lock invariant violated post-provision.", code="FINANCIAL_LOCK_VIOLATION")

    try:
        resolved_env = config.resolve_nexus_env()
    except Exception as env_err:
        raise ProvisioningPreflightError(
            f"Production post-provision verification halted: {env_err}",
            code="ENV_ISOLATION_VIOLATION",
        ) from env_err
    if resolved_env != "production":
        raise ProvisioningPreflightError(
            f"Production post-provision verification requires resolved 'production' environment (got '{resolved_env}').",
            code="ENV_ISOLATION_VIOLATION",
        )
    if db_path is not None:
        raise ProvisioningPreflightError(
            "Local SQLite path redirection (db_path) is prohibited during production post-provision verification.",
            code="ENV_ISOLATION_VIOLATION",
        )

    ready = verify_production_db_readiness(db_path=None)
    if not ready:
        raise ProvisioningPreflightError("verify_production_db_readiness() returned False.", code="READINESS_FAILED")

    ro_conn = get_readonly_db_connection(db_path=None)
    try:
        key_bytes = validate_governance_key(gov_key_str)
        row = ro_conn.execute(
            """
            SELECT id, genesis_admin_id, genesis_username, genesis_email,
                   genesis_role, genesis_created_at, key_version, bootstrapped_at, anchor_hmac
            FROM canonical_governance_anchor
            WHERE id = 1;
            """
        ).fetchone()
        if not row:
            raise ProvisioningPreflightError("canonical_governance_anchor row id=1 missing on RO check.", code="ANCHOR_MISSING")
        if str(row[1]) != str(genesis_admin_id):
            raise ProvisioningPreflightError("Anchor genesis_admin_id mismatch on RO check.", code="ANCHOR_MISMATCH")

        payload = serialize_anchor_payload(
            anchor_id=row[0],
            genesis_admin_id=row[1],
            genesis_username=row[2],
            genesis_email=row[3],
            genesis_role=row[4],
            genesis_created_at=row[5],
            key_version=row[6],
            bootstrapped_at=row[7],
        )
        if not verify_anchor_hmac(payload, key_bytes, row[8]):
            raise ProvisioningPreflightError("canonical_governance_anchor HMAC verification failed.", code="ANCHOR_HMAC_INVALID")

        return {
            "readiness_ok": True,
            "anchor_hmac_verified": True,
            "genesis_admin_id": str(row[1]),
            "financial_transactions_active": False,
        }
    finally:
        ro_conn.close()


def run_turso_provisioning(
    ctx: ValidatedProvisioningContext,
    *,
    dry_run: bool = False,
    rw_conn_factory: Optional[Callable[[str, str], Any]] = None,
    ro_db_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """
    Executes the deterministic provisioning workflow with guaranteed RW connection closure
    prior to RO post-provision verification.
    """
    factory = rw_conn_factory or (lambda url, tok: turso_connect(url, auth_token=tok, shared_client=False))
    rw_conn = factory(ctx.turso_url, ctx.rw_token)
    target_state: Dict[str, Any] = {}
    try:
        target_state = inspect_remote_target_state(rw_conn, str(ctx.manifest["genesis_admin_id"]))
        if dry_run:
            return {
                "status": "dry_run_success",
                "target_db": ctx.target_db,
                "turso_host": ctx.turso_host,
                "writes_executed": False,
                "target_state": target_state,
                "financial_transactions_active": False,
            }

        # Step 1: Core tables, triggers, OTP hardening & Phase 2C tables (skip ADMIN seed/backup/cloud sync)
        init_db(conn=rw_conn, suppress_credential_backup=True, skip_admin_bootstrap=True)

        # Step 2: Canonical governance anchor schema & immutability triggers
        anchor_schema_res = migrate_ui3a_stage2a_anchor_schema(rw_conn)
        rw_conn.commit()

        # Step 3: Insert exact manifest-bound ACTIVE SUPERADMIN + wallet
        admin_res = seed_manifest_bound_superadmin(rw_conn, ctx.manifest, ctx.admin_password)
        rw_conn.commit()

        # Step 4: Cryptographic Ed25519 + HMAC genesis anchor ceremony (id = 1)
        ceremony_res = provision_anchor_from_manifest(
            conn=rw_conn,
            manifest_bytes=ctx.manifest_bytes,
            signature_bytes=ctx.signature_bytes,
            pubkey_pem=ctx.pubkey_pem,
            expected_pubkey_fingerprint=ctx.expected_pubkey_fingerprint,
            governance_key_str=ctx.gov_key_str,
            target_environment="production",
            dry_run=False,
        )
    finally:
        try:
            rw_conn.close()
        except Exception:
            pass

    # Step 5: Verify strictly via read-only connection after RW connection is closed
    ro_check = verify_readonly_post_provision(
        db_path=ro_db_path,
        gov_key_str=ctx.gov_key_str,
        genesis_admin_id=str(ctx.manifest["genesis_admin_id"]),
    )
    return {
        "status": "provisioned",
        "target_db": ctx.target_db,
        "turso_host": ctx.turso_host,
        "writes_executed": True,
        "anchor_schema": anchor_schema_res.get("status"),
        "superadmin_seed": admin_res.get("status"),
        "ceremony_status": ceremony_res.get("status"),
        "readonly_verification": ro_check,
        "financial_transactions_active": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Nexus Gaming Arena — One-Time Production Turso Provisioning Orchestrator"
    )
    parser.add_argument("--target-db", required=True, help=f"Expected target DB name ('{EXPECTED_PRODUCTION_DB_NAME}')")
    parser.add_argument("--confirm-target-db", required=True, help=f"Explicit repeat confirmation ('{EXPECTED_PRODUCTION_DB_NAME}')")
    parser.add_argument("--manifest", required=True, help="Path to signed genesis_deployment_manifest.json")
    parser.add_argument("--signature", required=True, help="Path to detached Ed25519 signature (.sig)")
    parser.add_argument("--pubkey", required=True, help="Path to genesis authority Ed25519 public key PEM")
    parser.add_argument("--expected-pubkey-fingerprint", required=False, help="Pinned 64-hex SHA-256 fingerprint of Ed25519 SPKI DER")
    parser.add_argument("--turso-url-env", default="TURSO_DATABASE_URL", help="Env var holding Turso DB URL")
    parser.add_argument("--turso-rw-token-env", default="TURSO_PROVISIONING_RW_TOKEN", help="Env var holding temporary RW token")
    parser.add_argument("--dry-run", action="store_true", help="Run preflight and remote state inspection with zero DB writes")

    args = parser.parse_args()
    raw_fp = args.expected_pubkey_fingerprint or os.environ.get("NEXUS_EXPECTED_GENESIS_PUBKEY_FINGERPRINT")

    try:
        ctx = validate_provisioning_preflight(
            target_db=args.target_db,
            confirm_target_db=args.confirm_target_db,
            manifest_path=Path(args.manifest),
            signature_path=Path(args.signature),
            pubkey_path=Path(args.pubkey),
            expected_pubkey_fingerprint=raw_fp,
            turso_url_env=args.turso_url_env,
            rw_token_env=args.turso_rw_token_env,
        )
        result = run_turso_provisioning(ctx, dry_run=args.dry_run)
        sys.stdout.write(json.dumps(result, indent=2) + "\n")
        sys.exit(0)
    except (ProvisioningPreflightError, ProvisioningSecurityError, NexusDatabaseError, ValueError, RuntimeError) as err:
        sys.stderr.write(f"PROVISIONING ABORTED: {err}\n")
        sys.exit(1)


if __name__ == "__main__":
    main()
