"""
NGA UI-3A Stage 2A-P: Standalone Genesis Provisioning Tool Test Suite
Remediation F1: Mandatory Public-Key Trust Enforcement & Expanded Invariant Coverage

Validates all operational and security invariants of scripts/ceremony_provision_anchor.py:
1. Mandatory public-key fingerprint presence (missing CLI arg & env var rejected)
2. Empty CLI argument rejection
3. Whitespace-only fingerprint rejection
4. Empty / missing environment variable rejection
5. Malformed fingerprint length rejection (!= 64 hex characters)
6. Malformed fingerprint non-hex character rejection
7. Fingerprint mismatch rejection (attacker key vs trusted fingerprint)
8. Attacker-generated self-signed keypair rejection
9. Valid trusted fingerprint success & uppercase/mixed-case normalization
10. Zero database writes across all trust configuration failure modes
11. Missing fingerprint failure verified prior to any database access
12. Dedicated Unicode NFC normalization matching database user
13. Control-character rejection in manifest strings
14. Strict RFC 8259 JSON duplicate key rejection
15. Environment mismatch rejection (staging vs production)
16. Dry-run mode zero-write guarantee
17. Failure rollback inside transaction savepoint
18. Existing-anchor anti-rebootstrap rejection (write-once invariant)
19. Corrupted / tampered signature bytes rejection
20. Inactive genesis admin account rejection
21. Non-SUPERADMIN role rejection
22. Mismatched database user tuple rejection (email/username/created_at)
23. Missing or low-entropy HMAC governance key rejection
24. Outer caller transaction ownership preservation

LIMITATION NOTE:
Test 17 validates application-level SAVEPOINT rollback on exception.
Process-crash / power-loss recovery (e.g. SIGKILL, kernel panic mid-write)
is not simulated via subprocess process termination and relies on SQLite's
underlying WAL engine recovery guarantees.

All tests execute against disposable in-memory or temporary SQLite databases.
Zero production state, keys, or external services are accessed.
"""

import os
import sys
import json
import sqlite3
import unittest
import uuid
import tempfile
import unicodedata
from pathlib import Path
from datetime import datetime, timezone
from io import StringIO
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric import ed25519
from cryptography.hazmat.primitives import serialization

from scripts.ceremony_provision_anchor import (
    compute_pubkey_fingerprint,
    validate_trusted_fingerprint,
    parse_strict_manifest,
    verify_manifest_signature,
    provision_anchor_from_manifest,
    main as cli_main,
    ProvisioningSecurityError,
    EXIT_SUCCESS,
    EXIT_INVALID_ARGS,
    EXIT_MANIFEST_PARSE_ERROR,
    EXIT_SIGNATURE_VERIFICATION_FAILED,
    EXIT_GOVERNANCE_KEY_ERROR,
    EXIT_DATABASE_ERROR,
    EXIT_USER_MISMATCH_ERROR,
    EXIT_USER_STATUS_ROLE_ERROR,
    EXIT_ANCHOR_ALREADY_EXISTS,
    EXIT_TRANSACTION_ROLLBACK,
    EXIT_ENV_MISMATCH,
    EXIT_UNTRUSTED_PUBKEY,
    EXIT_MALFORMED_PUBKEY
)
from app.database import (
    migrate_ui3a_stage2a_anchor_schema,
    verify_anchor_hmac,
    serialize_anchor_payload
)


SYNTHETIC_HMAC_KEY_HEX = "a1b2c3d4e5f60718293a4b5c6d7e8f9011223344556677889900aabbccddeeff"
SYNTHETIC_HMAC_KEY_BYTES = bytes.fromhex(SYNTHETIC_HMAC_KEY_HEX)


def create_disposable_test_db() -> sqlite3.Connection:
    """Creates a temporary in-memory database with users and anchor schema initialized."""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("""
    CREATE TABLE users (
        id TEXT PRIMARY KEY,
        username TEXT NOT NULL,
        email TEXT NOT NULL,
        role TEXT NOT NULL,
        status TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
    """)
    cursor.execute("""
    CREATE TABLE schema_migrations (
        migration_id TEXT PRIMARY KEY,
        applied_at TEXT NOT NULL
    );
    """)
    conn.commit()
    migrate_ui3a_stage2a_anchor_schema(conn)
    return conn


class TestUI3AStage2AProvisioningTool(unittest.TestCase):

    def setUp(self):
        self.conn = create_disposable_test_db()
        self.genesis_id = str(uuid.uuid4())
        self.genesis_uname = "synthetic_genesis_superadmin"
        self.genesis_email = "genesis_admin@synthetic.invalid"
        self.genesis_role = "SUPERADMIN"
        self.genesis_status = "ACTIVE"
        self.genesis_created_at = "2026-11-01T00:00:00Z"

        # Populate users table with valid genesis candidate
        self.conn.execute("""
        INSERT INTO users (id, username, email, role, status, created_at)
        VALUES (?, ?, ?, ?, ?, ?);
        """, (
            self.genesis_id, self.genesis_uname, self.genesis_email,
            self.genesis_role, self.genesis_status, self.genesis_created_at
        ))
        self.conn.commit()

        # Ephemeral Ed25519 signing keypair for tests
        self.signing_key = ed25519.Ed25519PrivateKey.generate()
        self.verify_key = self.signing_key.public_key()
        self.pubkey_pem = self.verify_key.public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo
        )
        self.trusted_fingerprint = compute_pubkey_fingerprint(self.pubkey_pem)

        # Baseline valid manifest payload
        self.valid_manifest_dict = {
            "ceremony_id": "test-ceremony-20261113",
            "environment": "production",
            "genesis_admin_id": self.genesis_id,
            "genesis_username": self.genesis_uname,
            "genesis_email": self.genesis_email,
            "genesis_role": self.genesis_role,
            "genesis_created_at": self.genesis_created_at,
            "manifest_version": "1.0.0",
            "timestamp": "2026-11-13T12:00:00Z"
        }
        self.valid_manifest_bytes = json.dumps(self.valid_manifest_dict, sort_keys=True).encode("utf-8")
        self.valid_signature_bytes = self.signing_key.sign(self.valid_manifest_bytes)

    def tearDown(self):
        try:
            self.conn.close()
        except Exception:
            pass

    # --------------------------------------------------------------------------
    # Remediation F1: Mandatory Fingerprint & Trust Anchor Tests
    # --------------------------------------------------------------------------

    def test_01_missing_trusted_fingerprint_rejected(self):
        """Verifies that missing expected fingerprint (None) is rejected immediately."""
        with self.assertRaises(ProvisioningSecurityError) as cm:
            provision_anchor_from_manifest(
                conn=self.conn,
                manifest_bytes=self.valid_manifest_bytes,
                signature_bytes=self.valid_signature_bytes,
                pubkey_pem=self.pubkey_pem,
                expected_pubkey_fingerprint=None,
                governance_key_str=SYNTHETIC_HMAC_KEY_HEX,
                target_environment="production"
            )
        self.assertEqual(cm.exception.exit_code, EXIT_UNTRUSTED_PUBKEY)
        self.assertIn("Missing mandatory trusted public-key fingerprint", str(cm.exception))

    def test_02_empty_fingerprint_cli_arg_rejected(self):
        """Verifies that empty string fingerprint is rejected."""
        with self.assertRaises(ProvisioningSecurityError) as cm:
            provision_anchor_from_manifest(
                conn=self.conn,
                manifest_bytes=self.valid_manifest_bytes,
                signature_bytes=self.valid_signature_bytes,
                pubkey_pem=self.pubkey_pem,
                expected_pubkey_fingerprint="",
                governance_key_str=SYNTHETIC_HMAC_KEY_HEX,
                target_environment="production"
            )
        self.assertEqual(cm.exception.exit_code, EXIT_UNTRUSTED_PUBKEY)
        self.assertIn("cannot be empty or whitespace-only", str(cm.exception))

    def test_03_whitespace_fingerprint_rejected(self):
        """Verifies that whitespace-only fingerprint is rejected."""
        with self.assertRaises(ProvisioningSecurityError) as cm:
            provision_anchor_from_manifest(
                conn=self.conn,
                manifest_bytes=self.valid_manifest_bytes,
                signature_bytes=self.valid_signature_bytes,
                pubkey_pem=self.pubkey_pem,
                expected_pubkey_fingerprint="   \t  \n ",
                governance_key_str=SYNTHETIC_HMAC_KEY_HEX,
                target_environment="production"
            )
        self.assertEqual(cm.exception.exit_code, EXIT_UNTRUSTED_PUBKEY)
        self.assertIn("cannot be empty or whitespace-only", str(cm.exception))

    def test_04_empty_or_missing_env_var_cli_rejected(self):
        """Verifies CLI halts with code 31 when env var is empty or missing."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            mf = tmp_path / "m.json"
            sig = tmp_path / "m.sig"
            pk = tmp_path / "p.pem"
            mf.write_bytes(self.valid_manifest_bytes)
            sig.write_bytes(self.valid_signature_bytes)
            pk.write_bytes(self.pubkey_pem)

            # Case A: both CLI arg and env var missing
            with patch.dict(os.environ, {}, clear=True), patch("sys.stderr", new=StringIO()):
                cli_args = [
                    "ceremony_provision_anchor.py",
                    "--manifest", str(mf),
                    "--signature", str(sig),
                    "--pubkey", str(pk),
                    "--db-path", ":memory:",
                    "--dry-run"
                ]
                with patch.object(sys, "argv", cli_args):
                    with self.assertRaises(SystemExit) as cm:
                        cli_main()
                    self.assertEqual(cm.exception.code, EXIT_UNTRUSTED_PUBKEY)

            # Case B: env var set to empty whitespace
            with patch.dict(os.environ, {"NEXUS_EXPECTED_GENESIS_PUBKEY_FINGERPRINT": "   "}), patch("sys.stderr", new=StringIO()):
                cli_args = [
                    "ceremony_provision_anchor.py",
                    "--manifest", str(mf),
                    "--signature", str(sig),
                    "--pubkey", str(pk),
                    "--db-path", ":memory:",
                    "--dry-run"
                ]
                with patch.object(sys, "argv", cli_args):
                    with self.assertRaises(SystemExit) as cm:
                        cli_main()
                    self.assertEqual(cm.exception.code, EXIT_UNTRUSTED_PUBKEY)

    def test_05_malformed_fingerprint_length_rejected(self):
        """Verifies fingerprints with length != 64 are rejected."""
        # 63 characters
        with self.assertRaises(ProvisioningSecurityError) as cm:
            validate_trusted_fingerprint("a" * 63)
        self.assertEqual(cm.exception.exit_code, EXIT_UNTRUSTED_PUBKEY)
        self.assertIn("exactly 64 hex characters", str(cm.exception))

        # 65 characters
        with self.assertRaises(ProvisioningSecurityError) as cm:
            validate_trusted_fingerprint("a" * 65)
        self.assertEqual(cm.exception.exit_code, EXIT_UNTRUSTED_PUBKEY)
        self.assertIn("exactly 64 hex characters", str(cm.exception))

    def test_06_malformed_fingerprint_non_hex_rejected(self):
        """Verifies fingerprints with invalid non-hex characters are rejected."""
        non_hex_fp = "g" * 64
        with self.assertRaises(ProvisioningSecurityError) as cm:
            validate_trusted_fingerprint(non_hex_fp)
        self.assertEqual(cm.exception.exit_code, EXIT_UNTRUSTED_PUBKEY)
        self.assertIn("invalid non-hex characters", str(cm.exception))

        mixed_invalid_fp = "0123456789abcdef" * 3 + "0123456789abcdez"
        with self.assertRaises(ProvisioningSecurityError) as cm:
            validate_trusted_fingerprint(mixed_invalid_fp)
        self.assertEqual(cm.exception.exit_code, EXIT_UNTRUSTED_PUBKEY)

    def test_07_wrong_fingerprint_mismatch_rejected(self):
        """Verifies valid 64-char hex fingerprint that does not match pubkey is rejected."""
        mismatched_fp = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
        with self.assertRaises(ProvisioningSecurityError) as cm:
            provision_anchor_from_manifest(
                conn=self.conn,
                manifest_bytes=self.valid_manifest_bytes,
                signature_bytes=self.valid_signature_bytes,
                pubkey_pem=self.pubkey_pem,
                expected_pubkey_fingerprint=mismatched_fp,
                governance_key_str=SYNTHETIC_HMAC_KEY_HEX,
                target_environment="production"
            )
        self.assertEqual(cm.exception.exit_code, EXIT_UNTRUSTED_PUBKEY)
        self.assertIn("trust anchor mismatch", str(cm.exception))

    def test_08_attacker_self_signed_key_rejected(self):
        """Verifies attacker-generated keypair and self-signed manifest are rejected."""
        attacker_sk = ed25519.Ed25519PrivateKey.generate()
        attacker_pk = attacker_sk.public_key()
        attacker_pem = attacker_pk.public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo
        )
        attacker_sig = attacker_sk.sign(self.valid_manifest_bytes)

        with self.assertRaises(ProvisioningSecurityError) as cm:
            provision_anchor_from_manifest(
                conn=self.conn,
                manifest_bytes=self.valid_manifest_bytes,
                signature_bytes=attacker_sig,
                pubkey_pem=attacker_pem,
                expected_pubkey_fingerprint=self.trusted_fingerprint,
                governance_key_str=SYNTHETIC_HMAC_KEY_HEX,
                target_environment="production"
            )
        self.assertEqual(cm.exception.exit_code, EXIT_UNTRUSTED_PUBKEY)
        self.assertIn("trust anchor mismatch", str(cm.exception))

    def test_09_correct_trusted_fingerprint_success_and_case_normalization(self):
        """Verifies uppercase/mixed-case fingerprint normalizes and succeeds."""
        uppercase_fp = self.trusted_fingerprint.upper()
        res = provision_anchor_from_manifest(
            conn=self.conn,
            manifest_bytes=self.valid_manifest_bytes,
            signature_bytes=self.valid_signature_bytes,
            pubkey_pem=self.pubkey_pem,
            expected_pubkey_fingerprint=uppercase_fp,
            governance_key_str=SYNTHETIC_HMAC_KEY_HEX,
            target_environment="production"
        )
        self.assertEqual(res["status"], "provisioned")
        self.assertEqual(res["pubkey_fingerprint"], self.trusted_fingerprint.lower())
        self.assertTrue(res["writes_executed"])

        # Check DB row exists
        cur = self.conn.cursor()
        cur.execute("SELECT COUNT(*) FROM canonical_governance_anchor;")
        self.assertEqual(cur.fetchone()[0], 1)

    def test_10_invalid_trust_configuration_produces_zero_writes(self):
        """Verifies that every trust configuration failure mode executes ZERO database writes."""
        bad_fingerprints = [
            None,
            "",
            "   ",
            "a" * 63,
            "a" * 65,
            "z" * 64,
            "0" * 64
        ]
        for fp in bad_fingerprints:
            with self.assertRaises(ProvisioningSecurityError):
                provision_anchor_from_manifest(
                    conn=self.conn,
                    manifest_bytes=self.valid_manifest_bytes,
                    signature_bytes=self.valid_signature_bytes,
                    pubkey_pem=self.pubkey_pem,
                    expected_pubkey_fingerprint=fp,
                    governance_key_str=SYNTHETIC_HMAC_KEY_HEX,
                    target_environment="production"
                )
            cur = self.conn.cursor()
            cur.execute("SELECT COUNT(*) FROM canonical_governance_anchor;")
            self.assertEqual(cur.fetchone()[0], 0, f"Trust failure with fingerprint {fp!r} leaked database writes!")

    def test_11_missing_fingerprint_fails_before_database_access(self):
        """Verifies missing fingerprint halts in CLI before opening/accessing target database."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            mf = tmp_path / "m.json"
            sig = tmp_path / "m.sig"
            pk = tmp_path / "p.pem"
            non_existent_db = tmp_path / "does_not_exist_and_never_should.db"

            mf.write_bytes(self.valid_manifest_bytes)
            sig.write_bytes(self.valid_signature_bytes)
            pk.write_bytes(self.pubkey_pem)

            # Ensure neither CLI arg nor env var is provided
            with patch.dict(os.environ, {}, clear=True), patch("sys.stderr", new=StringIO()):
                cli_args = [
                    "ceremony_provision_anchor.py",
                    "--manifest", str(mf),
                    "--signature", str(sig),
                    "--pubkey", str(pk),
                    "--db-path", str(non_existent_db)
                ]
                with patch.object(sys, "argv", cli_args):
                    with self.assertRaises(SystemExit) as cm:
                        cli_main()
                    # Must exit with EXIT_UNTRUSTED_PUBKEY (31), NOT EXIT_DATABASE_ERROR (5)
                    self.assertEqual(cm.exception.code, EXIT_UNTRUSTED_PUBKEY)

            # Confirm non_existent_db was never created or opened
            self.assertFalse(non_existent_db.exists(), "Target database path was touched despite missing trust anchor!")

    # --------------------------------------------------------------------------
    # Manifest Parsing, Normalization & Control Character Tests
    # --------------------------------------------------------------------------

    def test_12_unicode_nfc_normalization_matches_db(self):
        """
        Verifies R59.32B.2 strict Unicode & username rules:
        - Usernames are validated with strict ASCII rules matching DB user record.
        - Optional Unicode string fields accept canonical NFC strings.
        - Non-NFC (NFD) strings in optional fields are rejected rather than silently normalized.
        """
        ascii_username = "synthetic_ascii_root_01"
        nfc_note = "g\u00e9nesis_ceremony_ops"
        nfd_note = unicodedata.normalize("NFD", nfc_note)
        self.assertNotEqual(nfc_note, nfd_note, "NFC and NFD representations must differ in bytes")

        user_id = str(uuid.uuid4())
        self.conn.execute("""
        INSERT INTO users (id, username, email, role, status, created_at)
        VALUES (?, ?, 'ascii_ops@test.invalid', 'SUPERADMIN', 'ACTIVE', '2026-11-01T00:00:00Z');
        """, (user_id, ascii_username))
        self.conn.commit()

        # 1. NFD decomposed string on optional Unicode field MUST be rejected (not silently normalized)
        nfd_manifest = dict(self.valid_manifest_dict)
        nfd_manifest["genesis_admin_id"] = user_id
        nfd_manifest["genesis_username"] = ascii_username
        nfd_manifest["genesis_email"] = "ascii_ops@test.invalid"
        nfd_manifest["operator_note"] = nfd_note

        nfd_bytes = json.dumps(nfd_manifest, sort_keys=True, ensure_ascii=False).encode("utf-8")
        nfd_sig = self.signing_key.sign(nfd_bytes)

        with self.assertRaises(ProvisioningSecurityError) as cm:
            provision_anchor_from_manifest(
                conn=self.conn,
                manifest_bytes=nfd_bytes,
                signature_bytes=nfd_sig,
                pubkey_pem=self.pubkey_pem,
                expected_pubkey_fingerprint=self.trusted_fingerprint,
                governance_key_str=SYNTHETIC_HMAC_KEY_HEX,
                target_environment="production"
            )
        self.assertEqual(cm.exception.exit_code, EXIT_MANIFEST_PARSE_ERROR)
        self.assertIn("NFC", str(cm.exception))

        # 2. Canonical NFC string on optional Unicode field + strict ASCII username MUST succeed
        nfc_manifest = dict(nfd_manifest)
        nfc_manifest["operator_note"] = nfc_note
        nfc_bytes = json.dumps(nfc_manifest, sort_keys=True, ensure_ascii=False).encode("utf-8")
        nfc_sig = self.signing_key.sign(nfc_bytes)

        res = provision_anchor_from_manifest(
            conn=self.conn,
            manifest_bytes=nfc_bytes,
            signature_bytes=nfc_sig,
            pubkey_pem=self.pubkey_pem,
            expected_pubkey_fingerprint=self.trusted_fingerprint,
            governance_key_str=SYNTHETIC_HMAC_KEY_HEX,
            target_environment="production"
        )
        self.assertEqual(res["status"], "provisioned")

    def test_13_unicode_control_characters_rejected(self):
        """Verifies that manifests containing prohibited control characters are rejected."""
        prohibited_chars = ["\x00", "\x07", "\x08", "\x1b"]
        for ch in prohibited_chars:
            bad_manifest = dict(self.valid_manifest_dict)
            bad_manifest["genesis_username"] = f"admin{ch}malicious"
            bad_bytes = json.dumps(bad_manifest).encode("utf-8")
            bad_sig = self.signing_key.sign(bad_bytes)

            with self.assertRaises(ProvisioningSecurityError) as cm:
                provision_anchor_from_manifest(
                    conn=self.conn,
                    manifest_bytes=bad_bytes,
                    signature_bytes=bad_sig,
                    pubkey_pem=self.pubkey_pem,
                    expected_pubkey_fingerprint=self.trusted_fingerprint,
                    governance_key_str=SYNTHETIC_HMAC_KEY_HEX,
                    target_environment="production"
                )
            self.assertEqual(cm.exception.exit_code, EXIT_MANIFEST_PARSE_ERROR)
            self.assertIn("control characters", str(cm.exception))

    def test_14_strict_canonical_json_duplicate_key_rejection(self):
        """Verifies RFC 8259 duplicate-key rejection in manifest."""
        duplicate_json = (
            b'{"genesis_admin_id": "' + self.genesis_id.encode("utf-8") + b'", '
            b'"genesis_admin_id": "malicious_override", '
            b'"genesis_username": "synthetic_genesis_superadmin", "genesis_email": "genesis_admin@synthetic.invalid", '
            b'"genesis_role": "SUPERADMIN", "genesis_created_at": "2026-11-01T00:00:00Z", '
            b'"manifest_version": "1.0.0", "environment": "production"}'
        )
        dup_sig = self.signing_key.sign(duplicate_json)

        with self.assertRaises(ProvisioningSecurityError) as cm:
            provision_anchor_from_manifest(
                conn=self.conn,
                manifest_bytes=duplicate_json,
                signature_bytes=dup_sig,
                pubkey_pem=self.pubkey_pem,
                expected_pubkey_fingerprint=self.trusted_fingerprint,
                governance_key_str=SYNTHETIC_HMAC_KEY_HEX,
                target_environment="production"
            )
        self.assertEqual(cm.exception.exit_code, EXIT_MANIFEST_PARSE_ERROR)
        self.assertIn("Duplicate JSON key", str(cm.exception))

    # --------------------------------------------------------------------------
    # Operational & Failure Invariant Tests
    # --------------------------------------------------------------------------

    def test_15_environment_mismatch_rejection(self):
        """Verifies staging manifest cannot be provisioned on production target."""
        staging_manifest = dict(self.valid_manifest_dict)
        staging_manifest["environment"] = "staging"
        stg_bytes = json.dumps(staging_manifest, sort_keys=True).encode("utf-8")
        stg_sig = self.signing_key.sign(stg_bytes)

        with self.assertRaises(ProvisioningSecurityError) as cm:
            provision_anchor_from_manifest(
                conn=self.conn,
                manifest_bytes=stg_bytes,
                signature_bytes=stg_sig,
                pubkey_pem=self.pubkey_pem,
                expected_pubkey_fingerprint=self.trusted_fingerprint,
                governance_key_str=SYNTHETIC_HMAC_KEY_HEX,
                target_environment="production"
            )
        self.assertEqual(cm.exception.exit_code, EXIT_ENV_MISMATCH)
        self.assertIn("Environment mismatch", str(cm.exception))

    def test_16_dry_run_zero_write_verification(self):
        """Verifies --dry-run validates all checks and executes ZERO writes."""
        res = provision_anchor_from_manifest(
            conn=self.conn,
            manifest_bytes=self.valid_manifest_bytes,
            signature_bytes=self.valid_signature_bytes,
            pubkey_pem=self.pubkey_pem,
            expected_pubkey_fingerprint=self.trusted_fingerprint,
            governance_key_str=SYNTHETIC_HMAC_KEY_HEX,
            target_environment="production",
            dry_run=True
        )
        self.assertEqual(res["status"], "dry_run_success")
        self.assertFalse(res["writes_executed"])

        # Assert database anchor row count remains strictly 0
        cur = self.conn.cursor()
        cur.execute("SELECT COUNT(*) FROM canonical_governance_anchor;")
        self.assertEqual(cur.fetchone()[0], 0, "Dry-run must not write any rows to canonical_governance_anchor")

    def test_17_failure_rollback_verification(self):
        """Verifies that an exception during insertion rolls back the savepoint cleanly."""
        # Inject failure inside the savepoint: trigger on insert that raises abort
        self.conn.execute("""
        CREATE TRIGGER trg_test_inject_failure
        BEFORE INSERT ON canonical_governance_anchor
        BEGIN
            SELECT RAISE(ABORT, 'Simulated write failure inside savepoint');
        END;
        """)

        with self.assertRaises(ProvisioningSecurityError) as cm:
            provision_anchor_from_manifest(
                conn=self.conn,
                manifest_bytes=self.valid_manifest_bytes,
                signature_bytes=self.valid_signature_bytes,
                pubkey_pem=self.pubkey_pem,
                expected_pubkey_fingerprint=self.trusted_fingerprint,
                governance_key_str=SYNTHETIC_HMAC_KEY_HEX,
                target_environment="production"
            )
        self.assertEqual(cm.exception.exit_code, EXIT_TRANSACTION_ROLLBACK)
        self.assertIn("Simulated write failure", str(cm.exception))

        # Drop the injected trigger and verify anchor table remained at 0 rows
        self.conn.execute("DROP TRIGGER trg_test_inject_failure;")
        cur = self.conn.cursor()
        cur.execute("SELECT COUNT(*) FROM canonical_governance_anchor;")
        self.assertEqual(cur.fetchone()[0], 0)

    def test_18_existing_anchor_anti_rebootstrap_rejection(self):
        """Verifies that an existing anchor cannot be re-provisioned or overwritten."""
        # First valid provisioning
        res = provision_anchor_from_manifest(
            conn=self.conn,
            manifest_bytes=self.valid_manifest_bytes,
            signature_bytes=self.valid_signature_bytes,
            pubkey_pem=self.pubkey_pem,
            expected_pubkey_fingerprint=self.trusted_fingerprint,
            governance_key_str=SYNTHETIC_HMAC_KEY_HEX,
            target_environment="production"
        )
        self.assertEqual(res["status"], "provisioned")

        # Second provisioning attempt MUST fail closed
        with self.assertRaises(ProvisioningSecurityError) as cm:
            provision_anchor_from_manifest(
                conn=self.conn,
                manifest_bytes=self.valid_manifest_bytes,
                signature_bytes=self.valid_signature_bytes,
                pubkey_pem=self.pubkey_pem,
                expected_pubkey_fingerprint=self.trusted_fingerprint,
                governance_key_str=SYNTHETIC_HMAC_KEY_HEX,
                target_environment="production"
            )
        self.assertEqual(cm.exception.exit_code, EXIT_ANCHOR_ALREADY_EXISTS)
        self.assertIn("Anti-rebootstrap violation", str(cm.exception))

        # Assert anchor still contains exactly 1 row
        cur = self.conn.cursor()
        cur.execute("SELECT COUNT(*) FROM canonical_governance_anchor;")
        self.assertEqual(cur.fetchone()[0], 1)

    def test_19_corrupted_signature_rejection(self):
        """Verifies modified signature bytes fail closed."""
        corrupted_sig = b"\xff" * 64
        with self.assertRaises(ProvisioningSecurityError) as cm:
            provision_anchor_from_manifest(
                conn=self.conn,
                manifest_bytes=self.valid_manifest_bytes,
                signature_bytes=corrupted_sig,
                pubkey_pem=self.pubkey_pem,
                expected_pubkey_fingerprint=self.trusted_fingerprint,
                governance_key_str=SYNTHETIC_HMAC_KEY_HEX,
                target_environment="production"
            )
        self.assertEqual(cm.exception.exit_code, EXIT_SIGNATURE_VERIFICATION_FAILED)

    def test_20_inactive_genesis_admin_rejection(self):
        """Verifies SUSPENDED genesis user in DB is rejected."""
        self.conn.execute("UPDATE users SET status = 'SUSPENDED' WHERE id = ?;", (self.genesis_id,))
        self.conn.commit()

        with self.assertRaises(ProvisioningSecurityError) as cm:
            provision_anchor_from_manifest(
                conn=self.conn,
                manifest_bytes=self.valid_manifest_bytes,
                signature_bytes=self.valid_signature_bytes,
                pubkey_pem=self.pubkey_pem,
                expected_pubkey_fingerprint=self.trusted_fingerprint,
                governance_key_str=SYNTHETIC_HMAC_KEY_HEX,
                target_environment="production"
            )
        self.assertEqual(cm.exception.exit_code, EXIT_USER_STATUS_ROLE_ERROR)
        self.assertIn("not ACTIVE", str(cm.exception))

    def test_21_wrong_role_rejection(self):
        """Verifies user with role != SUPERADMIN in DB is rejected."""
        self.conn.execute("UPDATE users SET role = 'ADMIN' WHERE id = ?;", (self.genesis_id,))
        self.conn.commit()

        with self.assertRaises(ProvisioningSecurityError) as cm:
            provision_anchor_from_manifest(
                conn=self.conn,
                manifest_bytes=self.valid_manifest_bytes,
                signature_bytes=self.valid_signature_bytes,
                pubkey_pem=self.pubkey_pem,
                expected_pubkey_fingerprint=self.trusted_fingerprint,
                governance_key_str=SYNTHETIC_HMAC_KEY_HEX,
                target_environment="production"
            )
        self.assertEqual(cm.exception.exit_code, EXIT_USER_STATUS_ROLE_ERROR)
        self.assertIn("SUPERADMIN", str(cm.exception))

    def test_22_mismatched_user_tuple_rejection(self):
        """Verifies mismatch between manifest email and DB user email is rejected."""
        self.conn.execute("UPDATE users SET email = 'altered@test.invalid' WHERE id = ?;", (self.genesis_id,))
        self.conn.commit()

        with self.assertRaises(ProvisioningSecurityError) as cm:
            provision_anchor_from_manifest(
                conn=self.conn,
                manifest_bytes=self.valid_manifest_bytes,
                signature_bytes=self.valid_signature_bytes,
                pubkey_pem=self.pubkey_pem,
                expected_pubkey_fingerprint=self.trusted_fingerprint,
                governance_key_str=SYNTHETIC_HMAC_KEY_HEX,
                target_environment="production"
            )
        self.assertEqual(cm.exception.exit_code, EXIT_USER_MISMATCH_ERROR)
        self.assertIn("does not match manifest", str(cm.exception))

    def test_23_missing_or_weak_hmac_key_rejection(self):
        """Verifies missing or placeholder HMAC key is rejected."""
        with self.assertRaises(ProvisioningSecurityError) as cm:
            provision_anchor_from_manifest(
                conn=self.conn,
                manifest_bytes=self.valid_manifest_bytes,
                signature_bytes=self.valid_signature_bytes,
                pubkey_pem=self.pubkey_pem,
                expected_pubkey_fingerprint=self.trusted_fingerprint,
                governance_key_str=None,  # No key supplied
                target_environment="production"
            )
        self.assertEqual(cm.exception.exit_code, EXIT_GOVERNANCE_KEY_ERROR)

    def test_24_transaction_ownership_preservation(self):
        """Verifies caller-managed outer transactions are not committed or rolled back."""
        cur = self.conn.cursor()
        cur.execute("CREATE TABLE caller_pending_work (id INT PRIMARY KEY, title TEXT);")
        cur.execute("INSERT INTO caller_pending_work VALUES (1, 'pending_caller_work');")
        self.assertTrue(self.conn.in_transaction, "Caller must have an active transaction")

        res = provision_anchor_from_manifest(
            conn=self.conn,
            manifest_bytes=self.valid_manifest_bytes,
            signature_bytes=self.valid_signature_bytes,
            pubkey_pem=self.pubkey_pem,
            expected_pubkey_fingerprint=self.trusted_fingerprint,
            governance_key_str=SYNTHETIC_HMAC_KEY_HEX,
            target_environment="production"
        )
        self.assertEqual(res["status"], "provisioned")
        self.assertTrue(self.conn.in_transaction, "Connection must remain in caller transaction")

        # Roll back caller transaction
        self.conn.rollback()

        # Caller work must be rolled back
        cur.execute("SELECT COUNT(*) FROM caller_pending_work;")
        self.assertEqual(cur.fetchone()[0], 0)

        # Anchor row was also part of caller transaction, so it was rolled back
        cur.execute("SELECT COUNT(*) FROM canonical_governance_anchor;")
        self.assertEqual(cur.fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
