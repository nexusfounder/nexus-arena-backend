import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

# Enforce isolated test environment BEFORE importing app modules
os.environ.setdefault("NEXUS_ISOLATED_TEST_MODE", "true")
os.environ.setdefault("NEXUS_DISABLE_CLOUD_SYNC", "true")
os.environ.setdefault("NEXUS_DISABLE_CLOUD_RESTORE", "true")
os.environ.setdefault("NEXUS_DISABLE_CLOUD_SYNC_OUTBOUND", "true")
os.environ.setdefault("NEXUS_SECRET_KEY", "r5931_isolated_test_secret_key_min_32_bytes_ok")

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import app.config as config
import app.database as database
import app.main as main_mod
from app.turso_adapter import NexusConnection
import scripts.ceremony_provision_anchor as ceremony_mod
import scripts.provision_turso_production as prov_mod


def _make_signed_ceremony_bundle(tmp_path: Path, env_name: str = "production", role: str = "SUPERADMIN"):
    priv = Ed25519PrivateKey.generate()
    pub = priv.public_key()
    pub_pem = pub.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    pub_der = pub.public_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    fp = hashlib.sha256(pub_der).hexdigest().lower()

    manifest = {
        "manifest_version": "1.0.0",
        "environment": env_name,
        "genesis_admin_id": str(uuid.uuid4()),
        "genesis_username": "nexus_genesis_root",
        "genesis_email": "genesis@nexusgamingarena.online",
        "genesis_role": role,
        "genesis_created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    manifest_bytes = json.dumps(manifest, indent=2).encode("utf-8")
    sig_bytes = priv.sign(manifest_bytes)

    manifest_path = tmp_path / "genesis_manifest.json"
    sig_path = tmp_path / "genesis_manifest.sig"
    pub_path = tmp_path / "genesis_pub.pem"
    manifest_path.write_bytes(manifest_bytes)
    sig_path.write_bytes(sig_bytes)
    pub_path.write_bytes(pub_pem)
    return {
        "manifest": manifest,
        "manifest_bytes": manifest_bytes,
        "sig_bytes": sig_bytes,
        "pub_pem": pub_pem,
        "fingerprint": fp,
        "manifest_path": manifest_path,
        "sig_path": sig_path,
        "pub_path": pub_path,
    }


def _valid_gov_key() -> str:
    return hashlib.sha256(b"r5931_isolated_test_governance_entropy_seed_v1").hexdigest()


_FORBIDDEN_PROD_ENV_KEYS = (
    "NEXUS_ISOLATED_TEST_MODE",
    "NEXUS_DEBUG",
    "NEXUS_TEST_MODE",
    "NEXUS_TEST_DB_PATH",
    "TEST_DATABASE_ENGINE",
    "RENDER",
    "RENDER_SERVICE_ID",
    "AWS_EXECUTION_ENV",
    "FLY_APP_NAME",
)


def _valid_env(tmp_path: Path, **overrides):
    base = {
        "NEXUS_ENV": "production",
        "NEXUS_DISABLE_CLOUD_SYNC": "true",
        "NEXUS_DISABLE_CLOUD_RESTORE": "true",
        "NEXUS_DISABLE_CLOUD_SYNC_OUTBOUND": "true",
        "NEXUS_ENABLE_FINANCIAL_TRANSACTIONS": "false",
        "NEXUS_SECRET_KEY": "r5931_strong_prod_secret_key_min_32_characters_long_987",
        "TURSO_DATABASE_URL": "libsql://nexus-arena-production-org.turso.io",
        "TURSO_PROVISIONING_RW_TOKEN": "tok_temp_rw_provision_only_secret_9911",
        "TURSO_READONLY_AUTH_TOKEN": "tok_perm_readonly_runtime_only_8822",
        "NEXUS_GOVERNANCE_ANCHOR_KEY": _valid_gov_key(),
        "ADMIN_PASSWORD": "UltraStrongGenesisPassphrase!2026#",
    }
    base.update(overrides)
    return base


def _prod_env_patch(tmp_path: Path, **overrides):
    clean = {k: v for k, v in os.environ.items() if k not in _FORBIDDEN_PROD_ENV_KEYS}
    clean.update(_valid_env(tmp_path, **overrides))
    return mock.patch.dict(os.environ, clean, clear=True)


def test_skip_admin_bootstrap_preserves_schema_without_credential_backup(tmp_path):
    db_file = (tmp_path / "skip_bootstrap.db").resolve()
    cred_file = (tmp_path / "should_not_exist_creds.json").resolve()
    with mock.patch.dict(os.environ, {"NEXUS_ISOLATED_TEST_MODE": "true", "NEXUS_TEST_DB_PATH": str(db_file)}), \
         mock.patch.object(config, "DB_PATH", db_file), \
         mock.patch.object(database, "DB_PATH", db_file), \
         mock.patch.object(database, "ADMIN_CREDENTIALS_BACKUP_PATH", cred_file):
        database.init_db(db_path=db_file, suppress_credential_backup=True, skip_admin_bootstrap=True)

        assert not cred_file.exists(), "skip_admin_bootstrap must never create credential backup file"
        conn = sqlite3.connect(str(db_file))
        try:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table';").fetchall()}
            for tbl in (
                "users", "tournaments", "tournament_participants", "accounts",
                "ledger_entries", "coin_ledger_entries", "payment_orders",
                "coadmin_department_assignments", "sensitive_action_requests",
            ):
                assert tbl in tables, f"Missing expected table {tbl}"
            admin_cnt = conn.execute("SELECT COUNT(*) FROM users;").fetchone()[0]
            assert admin_cnt == 0, "skip_admin_bootstrap=True must not create dummy ADMIN account"
            games_cnt = conn.execute("SELECT COUNT(*) FROM games;").fetchone()[0]
            assert games_cnt > 0, "Starter games catalog must still be populated"
        finally:
            conn.close()


def test_migrate_batch1bb_otp_schema_works_over_nexus_row(tmp_path):
    db_file = (tmp_path / "otp_nexus_row.db").resolve()
    raw = sqlite3.connect(str(db_file))
    raw.execute("""
        CREATE TABLE otp_codes (
            id TEXT PRIMARY KEY,
            identifier TEXT NOT NULL,
            code TEXT NOT NULL,
            otp_type TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            attempts INTEGER DEFAULT 0,
            verified INTEGER DEFAULT 0,
            created_at TEXT NOT NULL
        );
    """)
    raw.execute(
        "INSERT INTO otp_codes VALUES ('otp_1', 'a@b.c', '123456', 'LOGIN', '2099-01-01T00:00:00Z', 0, 0, '2026-01-01T00:00:00Z');"
    )
    raw.commit()
    raw.close()

    # Connect via NexusConnection (NexusRow yields (col, val) on __iter__)
    nconn = NexusConnection(str(db_file), shared_client=False)
    try:
        res = database.migrate_batch1bb_otp_schema(nconn)
        nconn.commit()
        assert res["status"] == "applied"
        row = nconn.execute("SELECT id, challenge_id, verified FROM otp_codes WHERE id = 'otp_1';").fetchone()
        assert row["id"] == "otp_1"
        assert row["challenge_id"] and len(row["challenge_id"]) > 8
        assert row["verified"] == -1
    finally:
        nconn.close()


def test_ceremony_cli_turso_mode_blocks_readonly_token_and_never_calls_network(tmp_path):
    bundle = _make_signed_ceremony_bundle(tmp_path)
    # 1. Passing TURSO_READONLY_AUTH_TOKEN as --turso-rw-token-env must fail closed before network
    args_bad_env = SimpleNamespace(
        target_mode="turso",
        db_path=None,
        turso_url_env="TURSO_DATABASE_URL",
        turso_rw_token_env="TURSO_READONLY_AUTH_TOKEN",
        dry_run=False,
    )
    with mock.patch.dict(os.environ, _valid_env(tmp_path), clear=False):
        with pytest.raises(ceremony_mod.ProvisioningSecurityError, match="TURSO_READONLY_AUTH_TOKEN"):
            ceremony_mod._open_target_connection(args_bad_env)

    # 2. Passing identical value as RO token must fail closed with Token separation violation
    args_same_val = SimpleNamespace(
        target_mode="turso",
        db_path=None,
        turso_url_env="TURSO_DATABASE_URL",
        turso_rw_token_env="TURSO_PROVISIONING_RW_TOKEN",
        dry_run=False,
    )
    same_tok_env = _valid_env(tmp_path, TURSO_PROVISIONING_RW_TOKEN="identical_tok_value", TURSO_READONLY_AUTH_TOKEN="identical_tok_value")
    with mock.patch.dict(os.environ, same_tok_env, clear=False):
        with pytest.raises(ceremony_mod.ProvisioningSecurityError, match="Token separation violation"):
            ceremony_mod._open_target_connection(args_same_val)

    # 3. Valid turso mode calls turso_connect cleanly via local mock (zero network requests)
    mock_conn = mock.MagicMock()
    with mock.patch.dict(os.environ, _valid_env(tmp_path), clear=False), \
         mock.patch.object(ceremony_mod, "turso_connect", return_value=mock_conn) as tc_spy:
        conn, label = ceremony_mod._open_target_connection(args_same_val)
        assert conn is mock_conn
        assert label == "turso:nexus-arena-production-org.turso.io"
        tc_spy.assert_called_once()


def test_preflight_rejects_mismatch_signatures_weak_keys_token_overlap_and_locks(tmp_path):
    bundle = _make_signed_ceremony_bundle(tmp_path)

    # 1. Target DB mismatch
    with _prod_env_patch(tmp_path):
        with pytest.raises(prov_mod.ProvisioningPreflightError) as ei:
            prov_mod.validate_provisioning_preflight(
                target_db="wrong-db",
                confirm_target_db="wrong-db",
                manifest_path=bundle["manifest_path"],
                signature_path=bundle["sig_path"],
                pubkey_path=bundle["pub_path"],
                expected_pubkey_fingerprint=bundle["fingerprint"],
            )
        assert ei.value.code == "TARGET_DB_MISMATCH"

    # 2. TURSO_DATABASE_URL host mismatch
    with _prod_env_patch(tmp_path, TURSO_DATABASE_URL="libsql://other-db-org.turso.io"):
        with pytest.raises(prov_mod.ProvisioningPreflightError) as ei:
            prov_mod.validate_provisioning_preflight(
                target_db="nexus-arena-production",
                confirm_target_db="nexus-arena-production",
                manifest_path=bundle["manifest_path"],
                signature_path=bundle["sig_path"],
                pubkey_path=bundle["pub_path"],
                expected_pubkey_fingerprint=bundle["fingerprint"],
            )
        assert ei.value.code == "TURSO_HOST_TARGET_MISMATCH"

    # 3. RW token == RO token rejected
    with _prod_env_patch(tmp_path, TURSO_PROVISIONING_RW_TOKEN="same_secret", TURSO_READONLY_AUTH_TOKEN="same_secret"):
        with pytest.raises(prov_mod.ProvisioningPreflightError) as ei:
            prov_mod.validate_provisioning_preflight(
                target_db="nexus-arena-production",
                confirm_target_db="nexus-arena-production",
                manifest_path=bundle["manifest_path"],
                signature_path=bundle["sig_path"],
                pubkey_path=bundle["pub_path"],
                expected_pubkey_fingerprint=bundle["fingerprint"],
            )
        assert ei.value.code == "TOKEN_SEPARATION_VIOLATION"

    # 4. Weak governance key rejected
    with _prod_env_patch(tmp_path, NEXUS_GOVERNANCE_ANCHOR_KEY="short_bad_key"):
        with pytest.raises(prov_mod.ProvisioningPreflightError) as ei:
            prov_mod.validate_provisioning_preflight(
                target_db="nexus-arena-production",
                confirm_target_db="nexus-arena-production",
                manifest_path=bundle["manifest_path"],
                signature_path=bundle["sig_path"],
                pubkey_path=bundle["pub_path"],
                expected_pubkey_fingerprint=bundle["fingerprint"],
            )
        assert ei.value.code == "INVALID_GOVERNANCE_KEY"

    # 5. Weak ADMIN_PASSWORD rejected
    with _prod_env_patch(tmp_path, ADMIN_PASSWORD="admin"):
        with pytest.raises(prov_mod.ProvisioningPreflightError) as ei:
            prov_mod.validate_provisioning_preflight(
                target_db="nexus-arena-production",
                confirm_target_db="nexus-arena-production",
                manifest_path=bundle["manifest_path"],
                signature_path=bundle["sig_path"],
                pubkey_path=bundle["pub_path"],
                expected_pubkey_fingerprint=bundle["fingerprint"],
            )
        assert ei.value.code == "WEAK_ADMIN_PASSWORD"

    # 6. Cloud sync enabled rejected
    with _prod_env_patch(tmp_path, NEXUS_DISABLE_CLOUD_SYNC="false"):
        with pytest.raises(prov_mod.ProvisioningPreflightError) as ei:
            prov_mod.validate_provisioning_preflight(
                target_db="nexus-arena-production",
                confirm_target_db="nexus-arena-production",
                manifest_path=bundle["manifest_path"],
                signature_path=bundle["sig_path"],
                pubkey_path=bundle["pub_path"],
                expected_pubkey_fingerprint=bundle["fingerprint"],
            )
        assert ei.value.code == "CLOUD_SYNC_ENABLED_FORBIDDEN"

    # 7. Attempt to enable financial transactions rejected
    with _prod_env_patch(tmp_path, NEXUS_ENABLE_FINANCIAL_TRANSACTIONS="true"):
        with pytest.raises(prov_mod.ProvisioningPreflightError) as ei:
            prov_mod.validate_provisioning_preflight(
                target_db="nexus-arena-production",
                confirm_target_db="nexus-arena-production",
                manifest_path=bundle["manifest_path"],
                signature_path=bundle["sig_path"],
                pubkey_path=bundle["pub_path"],
                expected_pubkey_fingerprint=bundle["fingerprint"],
            )
        assert ei.value.code == "FINANCIAL_LOCK_ENV_VIOLATION"

    # 8. Invalid Ed25519 signature rejected
    bad_sig_path = tmp_path / "bad.sig"
    bad_sig_path.write_bytes(b"\x00" * 64)
    with _prod_env_patch(tmp_path):
        with pytest.raises(prov_mod.ProvisioningPreflightError) as ei:
            prov_mod.validate_provisioning_preflight(
                target_db="nexus-arena-production",
                confirm_target_db="nexus-arena-production",
                manifest_path=bundle["manifest_path"],
                signature_path=bad_sig_path,
                pubkey_path=bundle["pub_path"],
                expected_pubkey_fingerprint=bundle["fingerprint"],
            )
        assert ei.value.code.startswith("CEREMONY_PREFLIGHT_")

    # 9. Wrong public key fingerprint rejected
    wrong_fp = "f" * 64
    with _prod_env_patch(tmp_path):
        with pytest.raises(prov_mod.ProvisioningPreflightError) as ei:
            prov_mod.validate_provisioning_preflight(
                target_db="nexus-arena-production",
                confirm_target_db="nexus-arena-production",
                manifest_path=bundle["manifest_path"],
                signature_path=bundle["sig_path"],
                pubkey_path=bundle["pub_path"],
                expected_pubkey_fingerprint=wrong_fp,
            )
        assert ei.value.code == "CEREMONY_PREFLIGHT_31"

    assert config.FINANCIAL_TRANSACTIONS_ACTIVE is False
    assert config.is_financial_transactions_active() is False


def test_dry_run_performs_zero_writes_and_inspect_blocks_collision_and_existing_anchor(tmp_path):
    bundle = _make_signed_ceremony_bundle(tmp_path)
    dry_db = (tmp_path / "dry_run_empty.db").resolve()

    with _prod_env_patch(tmp_path):
        ctx = prov_mod.validate_provisioning_preflight(
            target_db="nexus-arena-production",
            confirm_target_db="nexus-arena-production",
            manifest_path=bundle["manifest_path"],
            signature_path=bundle["sig_path"],
            pubkey_path=bundle["pub_path"],
            expected_pubkey_fingerprint=bundle["fingerprint"],
        )
        res = prov_mod.run_turso_provisioning(
            ctx,
            dry_run=True,
            rw_conn_factory=lambda u, t: NexusConnection(str(dry_db), shared_client=False),
        )
        assert res["status"] == "dry_run_success"
        assert res["writes_executed"] is False
        assert res["target_state"]["table_count"] == 0
        assert res["financial_transactions_active"] is False

    # Confirm zero tables created during dry-run
    chk = sqlite3.connect(str(dry_db))
    assert chk.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table';").fetchone()[0] == 0
    chk.close()

    # Schema collision (legacy schema_migrations with 'version' column) rejected fail-closed
    col_db = (tmp_path / "collision.db").resolve()
    c = sqlite3.connect(str(col_db))
    c.execute("CREATE TABLE schema_migrations (version TEXT PRIMARY KEY, applied_at TEXT NOT NULL);")
    c.commit()
    c.close()
    nconn_col = NexusConnection(str(col_db), shared_client=False)
    try:
        with pytest.raises(prov_mod.ProvisioningPreflightError) as ei:
            prov_mod.inspect_remote_target_state(nconn_col, bundle["manifest"]["genesis_admin_id"])
        assert ei.value.code == "SCHEMA_MIGRATIONS_COLLISION"
    finally:
        nconn_col.close()


def test_end_to_end_isolated_turso_provision_closes_rw_passes_readonly_and_blocks_rebootstrap(tmp_path):
    bundle = _make_signed_ceremony_bundle(tmp_path)
    db_file = (tmp_path / "nexus_prod_sim.db").resolve()
    cred_file = (tmp_path / "no_admin_creds_written.json").resolve()
    rw_closed_events = []

    class TrackingRWConn:
        def __init__(self, inner):
            self._inner = inner
            self.closed = False

        def __getattr__(self, name):
            return getattr(self._inner, name)

        def close(self):
            self.closed = True
            rw_closed_events.append(True)
            self._inner.close()

    ro_check_saw_closed_rw = []
    orig_verify_ro = prov_mod.verify_readonly_post_provision

    def spy_verify_ro(**kwargs):
        ro_check_saw_closed_rw.append(list(rw_closed_events))
        return orig_verify_ro(**kwargs)

    with _prod_env_patch(tmp_path), \
         mock.patch.object(config, "DB_PATH", db_file), \
         mock.patch.object(database, "DB_PATH", db_file), \
         mock.patch.object(database, "ADMIN_CREDENTIALS_BACKUP_PATH", cred_file), \
         mock.patch.object(database, "turso_connect", side_effect=lambda _u, auth_token=None, **_kw: NexusConnection(str(db_file), shared_client=False)), \
         mock.patch.object(prov_mod, "verify_readonly_post_provision", side_effect=spy_verify_ro):
        ctx = prov_mod.validate_provisioning_preflight(
            target_db="nexus-arena-production",
            confirm_target_db="nexus-arena-production",
            manifest_path=bundle["manifest_path"],
            signature_path=bundle["sig_path"],
            pubkey_path=bundle["pub_path"],
            expected_pubkey_fingerprint=bundle["fingerprint"],
        )
        res = prov_mod.run_turso_provisioning(
            ctx,
            dry_run=False,
            rw_conn_factory=lambda u, t: TrackingRWConn(NexusConnection(str(db_file), shared_client=False)),
        )

        assert res["status"] == "provisioned"
        assert res["writes_executed"] is True
        assert res["financial_transactions_active"] is False
        assert res["readonly_verification"]["readiness_ok"] is True
        assert res["readonly_verification"]["anchor_hmac_verified"] is True
        assert ro_check_saw_closed_rw == [[True]], "RW handle must be closed BEFORE read-only verification runs"
        assert not cred_file.exists(), "data/.admin_credentials must not be written"

        # Runtime require_canonical_master_admin validates provisioned anchor + SUPERADMIN via RO connection
        ro_conn = database.get_readonly_db_connection()
        try:
            verified_user = main_mod.require_canonical_master_admin(
                user={
                    "id": bundle["manifest"]["genesis_admin_id"],
                    "username": bundle["manifest"]["genesis_username"],
                    "role": "SUPERADMIN",
                    "status": "ACTIVE",
                },
                db_conn=ro_conn,
            )
            assert verified_user["id"] == bundle["manifest"]["genesis_admin_id"]
            # Confirm read-only connection refuses mutation even after provisioning
            with pytest.raises(Exception):
                ro_conn.execute("DELETE FROM canonical_governance_anchor;")
        finally:
            ro_conn.close()

        # Re-running provisioning against already-provisioned DB must fail closed (anti-rebootstrap)
        with pytest.raises(prov_mod.ProvisioningPreflightError) as ei:
            prov_mod.run_turso_provisioning(
                ctx,
                dry_run=False,
                rw_conn_factory=lambda u, t: NexusConnection(str(db_file), shared_client=False),
            )
        assert ei.value.code == "ANCHOR_ALREADY_EXISTS"

    assert config.FINANCIAL_TRANSACTIONS_ACTIVE is False
    assert config.is_financial_transactions_active() is False


def test_provision_module_is_standalone_not_imported_at_runtime():
    for rel in ("app/main.py", "app/database.py", "app/config.py", "render.yaml"):
        txt = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert "provision_turso_production" not in txt


def _assert_no_secrets_in_text(text: str, env_map: dict):
    secret_keys = (
        "TURSO_PROVISIONING_RW_TOKEN",
        "TURSO_READONLY_AUTH_TOKEN",
        "NEXUS_SECRET_KEY",
        "NEXUS_GOVERNANCE_ANCHOR_KEY",
        "ADMIN_PASSWORD",
    )
    for k in secret_keys:
        val = env_map.get(k, "")
        if val:
            assert val not in text, f"Secret from {k} leaked in output"


def test_production_ro_verification_uses_ro_token_and_never_rw_token(tmp_path):
    bundle = _make_signed_ceremony_bundle(tmp_path)
    target_db = tmp_path / "prod_ro_verify.db"
    env = _valid_env(
        tmp_path,
        NEXUS_EXPECTED_GENESIS_PUBKEY_FINGERPRINT=bundle["fingerprint"],
    )

    ro_calls = []

    def _fake_ro_turso_connect(url, auth_token=None, **kwargs):
        ro_calls.append({"url": url, "auth_token": auth_token, "kwargs": kwargs})
        return NexusConnection(str(target_db), shared_client=False)

    with _prod_env_patch(tmp_path, NEXUS_EXPECTED_GENESIS_PUBKEY_FINGERPRINT=bundle["fingerprint"]), mock.patch.object(
        database, "turso_connect", side_effect=_fake_ro_turso_connect
    ):
        ctx = prov_mod.validate_provisioning_preflight(
            target_db="nexus-arena-production",
            confirm_target_db="nexus-arena-production",
            manifest_path=bundle["manifest_path"],
            signature_path=bundle["sig_path"],
            pubkey_path=bundle["pub_path"],
            expected_pubkey_fingerprint=bundle["fingerprint"],
        )
        res = prov_mod.run_turso_provisioning(
            ctx,
            dry_run=False,
            rw_conn_factory=lambda _u, _t: NexusConnection(str(target_db), shared_client=False),
        )
        assert res["status"] == "provisioned"

    ro_calls.clear()
    with _prod_env_patch(tmp_path, RENDER="true"), mock.patch.object(
        database, "turso_connect", side_effect=_fake_ro_turso_connect
    ):
        ro_res = prov_mod.verify_readonly_post_provision(
            db_path=None,
            gov_key_str=env["NEXUS_GOVERNANCE_ANCHOR_KEY"],
            genesis_admin_id=bundle["manifest"]["genesis_admin_id"],
        )

    assert ro_res["readiness_ok"] is True
    assert ro_res["anchor_hmac_verified"] is True
    assert ro_res["financial_transactions_active"] is False
    assert len(ro_calls) >= 2
    for call_rec in ro_calls:
        assert call_rec["url"] == env["TURSO_DATABASE_URL"]
        assert call_rec["auth_token"] == env["TURSO_READONLY_AUTH_TOKEN"]
        assert call_rec["auth_token"] != env["TURSO_PROVISIONING_RW_TOKEN"]


def test_cli_dry_run_and_errors_exit_codes_without_secret_leaks(tmp_path, capsys):
    bundle = _make_signed_ceremony_bundle(tmp_path)
    dry_db = tmp_path / "cli_dry.db"
    env = _valid_env(tmp_path)

    cli_args = [
        "provision_turso_production.py",
        "--target-db",
        "nexus-arena-production",
        "--confirm-target-db",
        "nexus-arena-production",
        "--manifest",
        str(bundle["manifest_path"]),
        "--signature",
        str(bundle["sig_path"]),
        "--pubkey",
        str(bundle["pub_path"]),
        "--expected-pubkey-fingerprint",
        bundle["fingerprint"],
        "--dry-run",
    ]

    with _prod_env_patch(tmp_path), mock.patch.object(
        sys, "argv", cli_args
    ), mock.patch.object(
        prov_mod,
        "turso_connect",
        side_effect=lambda _u, auth_token=None, **_kw: NexusConnection(str(dry_db), shared_client=False),
    ):
        with pytest.raises(SystemExit) as exc:
            prov_mod.main()
        assert exc.value.code == 0

    captured = capsys.readouterr()
    parsed = json.loads(captured.out)
    assert parsed["status"] == "dry_run_success"
    assert parsed["writes_executed"] is False
    _assert_no_secrets_in_text(captured.out + "\n" + captured.err, env)

    # Error exit code via main() (missing/weak RW token == RO token) without secret leaks
    with _prod_env_patch(tmp_path, TURSO_PROVISIONING_RW_TOKEN=env["TURSO_READONLY_AUTH_TOKEN"]), mock.patch.object(
        sys, "argv", cli_args
    ):
        with pytest.raises(SystemExit) as err_exc:
            prov_mod.main()
        assert err_exc.value.code == 1

    err_captured = capsys.readouterr()
    assert "PROVISIONING ABORTED:" in err_captured.err
    _assert_no_secrets_in_text(err_captured.out + "\n" + err_captured.err, env)

    # Real subprocess CLI error paths (target mismatch & weak NEXUS_SECRET_KEY)
    sub_env = {k: v for k, v in os.environ.items() if k not in _FORBIDDEN_PROD_ENV_KEYS}
    sub_env.update(env)
    sub_env["PYTHONDONTWRITEBYTECODE"] = "1"
    sub_env["NEXUS_SECRET_KEY"] = "too_short_weak_secret"
    proc = subprocess.run(
        [
            sys.executable,
            "-B",
            str(REPO_ROOT / "scripts" / "provision_turso_production.py"),
            *cli_args[1:],
        ],
        env=sub_env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 1
    assert "PROVISIONING ABORTED:" in proc.stderr
    _assert_no_secrets_in_text(proc.stdout + "\n" + proc.stderr, sub_env)


def test_superadmin_partial_resume_succeeds_and_tuple_mismatch_fails(tmp_path):
    bundle = _make_signed_ceremony_bundle(tmp_path)
    resume_db = tmp_path / "partial_resume.db"
    env = _valid_env(tmp_path)

    # Simulate partial Step 1-3 completion before Step 4 ceremony
    conn = NexusConnection(str(resume_db), shared_client=False)
    try:
        database.init_db(conn=conn, suppress_credential_backup=True, skip_admin_bootstrap=True)
        database.migrate_ui3a_stage2a_anchor_schema(conn)
        first_seed = prov_mod.seed_manifest_bound_superadmin(
            conn, bundle["manifest"], env["ADMIN_PASSWORD"]
        )
        assert first_seed["status"] == "created"
    finally:
        conn.close()

    with _prod_env_patch(tmp_path), mock.patch.object(
        database,
        "turso_connect",
        side_effect=lambda _u, auth_token=None, **_kw: NexusConnection(str(resume_db), shared_client=False),
    ):
        ctx = prov_mod.validate_provisioning_preflight(
            target_db="nexus-arena-production",
            confirm_target_db="nexus-arena-production",
            manifest_path=bundle["manifest_path"],
            signature_path=bundle["sig_path"],
            pubkey_path=bundle["pub_path"],
            expected_pubkey_fingerprint=bundle["fingerprint"],
        )
        res = prov_mod.run_turso_provisioning(
            ctx,
            dry_run=False,
            rw_conn_factory=lambda _u, _t: NexusConnection(str(resume_db), shared_client=False),
        )
    assert res["status"] == "provisioned"
    assert res["superadmin_seed"] == "verified_existing"
    assert res["ceremony_status"] == "provisioned"

    # Now verify GENESIS_USER_TUPLE_MISMATCH fails closed when row metadata diverges
    mismatch_db = tmp_path / "tuple_mismatch.db"
    m_conn = NexusConnection(str(mismatch_db), shared_client=False)
    try:
        database.init_db(conn=m_conn, suppress_credential_backup=True, skip_admin_bootstrap=True)
        database.migrate_ui3a_stage2a_anchor_schema(m_conn)
        m_conn.execute(
            """
            INSERT INTO users (
                id, username, email, password_hash, role, status, created_at
            ) VALUES (?, 'tampered_username', ?, 'hash', 'SUPERADMIN', 'ACTIVE', ?);
            """,
            (
                bundle["manifest"]["genesis_admin_id"],
                bundle["manifest"]["genesis_email"],
                bundle["manifest"]["genesis_created_at"],
            ),
        )
        m_conn.commit()
        with pytest.raises(prov_mod.ProvisioningPreflightError) as err:
            prov_mod.seed_manifest_bound_superadmin(
                m_conn, bundle["manifest"], env["ADMIN_PASSWORD"]
            )
        assert err.value.code == "GENESIS_USER_TUPLE_MISMATCH"
    finally:
        m_conn.close()


def test_weak_nexus_secret_key_and_removed_skip_parameter(tmp_path):
    import inspect

    assert "allow_test_env_secret_skip" not in inspect.signature(
        prov_mod.validate_provisioning_preflight
    ).parameters

    bundle = _make_signed_ceremony_bundle(tmp_path)
    for weak_secret in ("", "short", "nexus_arena_dev_debug_secret_key_for_local_testing_only_2026"):
        with _prod_env_patch(tmp_path, NEXUS_SECRET_KEY=weak_secret):
            with pytest.raises((prov_mod.ProvisioningPreflightError, ValueError)) as err:
                prov_mod.validate_provisioning_preflight(
                    target_db="nexus-arena-production",
                    confirm_target_db="nexus-arena-production",
                    manifest_path=bundle["manifest_path"],
                    signature_path=bundle["sig_path"],
                    pubkey_path=bundle["pub_path"],
                    expected_pubkey_fingerprint=bundle["fingerprint"],
                )
            assert "NEXUS_SECRET_KEY" in str(err.value)


def test_schema_expiry_collision_and_existing_admin_conflict(tmp_path):
    # 1. SCHEMA_EXPIRY_COLLISION (idx_coadmin_dept_expiry)
    expiry_db = tmp_path / "expiry_collision.db"
    raw = sqlite3.connect(str(expiry_db))
    raw.execute("CREATE TABLE coadmin_tmp (id TEXT, dept TEXT);")
    raw.execute("CREATE INDEX idx_coadmin_dept_expiry ON coadmin_tmp (dept);")
    raw.commit()
    raw.close()

    c1 = NexusConnection(str(expiry_db), shared_client=False)
    try:
        with pytest.raises(prov_mod.ProvisioningPreflightError) as err:
            prov_mod.inspect_remote_target_state(c1, str(uuid.uuid4()))
        assert err.value.code == "SCHEMA_EXPIRY_COLLISION"
    finally:
        c1.close()

    # 2. EXISTING_ADMIN_CONFLICT
    conflict_db = tmp_path / "admin_conflict.db"
    c2 = NexusConnection(str(conflict_db), shared_client=False)
    try:
        database.init_db(conn=c2, suppress_credential_backup=True, skip_admin_bootstrap=True)
        c2.execute(
            """
            INSERT INTO users (
                id, username, email, password_hash, role, status, created_at
            ) VALUES (?, 'rogue_admin', 'rogue@example.com', 'hash', 'ADMIN', 'ACTIVE', '2026-01-01T00:00:00Z');
            """,
            (str(uuid.uuid4()),),
        )
        c2.commit()
        with pytest.raises(prov_mod.ProvisioningPreflightError) as err:
            prov_mod.inspect_remote_target_state(c2, str(uuid.uuid4()))
        assert err.value.code == "EXISTING_ADMIN_CONFLICT"
    finally:
        c2.close()


def test_invalid_governance_key_and_anchor_hmac_mismatch(tmp_path):
    bundle = _make_signed_ceremony_bundle(tmp_path)

    # 1. Invalid governance key fails preflight
    with _prod_env_patch(tmp_path, NEXUS_GOVERNANCE_ANCHOR_KEY="too_short_gov_key"):
        with pytest.raises(prov_mod.ProvisioningPreflightError) as err:
            prov_mod.validate_provisioning_preflight(
                target_db="nexus-arena-production",
                confirm_target_db="nexus-arena-production",
                manifest_path=bundle["manifest_path"],
                signature_path=bundle["sig_path"],
                pubkey_path=bundle["pub_path"],
                expected_pubkey_fingerprint=bundle["fingerprint"],
            )
        assert err.value.code == "INVALID_GOVERNANCE_KEY"

    # 2. Valid provision followed by wrong governance key -> ANCHOR_HMAC_INVALID
    target_db = tmp_path / "anchor_hmac_check.db"
    with _prod_env_patch(tmp_path), mock.patch.object(
        database,
        "turso_connect",
        side_effect=lambda _u, auth_token=None, **_kw: NexusConnection(str(target_db), shared_client=False),
    ):
        ctx = prov_mod.validate_provisioning_preflight(
            target_db="nexus-arena-production",
            confirm_target_db="nexus-arena-production",
            manifest_path=bundle["manifest_path"],
            signature_path=bundle["sig_path"],
            pubkey_path=bundle["pub_path"],
            expected_pubkey_fingerprint=bundle["fingerprint"],
        )
        res = prov_mod.run_turso_provisioning(
            ctx,
            dry_run=False,
            rw_conn_factory=lambda _u, _t: NexusConnection(str(target_db), shared_client=False),
        )
        assert res["status"] == "provisioned"

    wrong_gov_key = hashlib.sha256(b"wrong_governance_key_material_v2").hexdigest()
    with _prod_env_patch(tmp_path), mock.patch.object(
        database,
        "turso_connect",
        side_effect=lambda _u, auth_token=None, **_kw: NexusConnection(str(target_db), shared_client=False),
    ):
        with pytest.raises(prov_mod.ProvisioningPreflightError) as hmac_err:
            prov_mod.verify_readonly_post_provision(
                db_path=None,
                gov_key_str=wrong_gov_key,
                genesis_admin_id=bundle["manifest"]["genesis_admin_id"],
            )
        assert hmac_err.value.code == "ANCHOR_HMAC_INVALID"


def test_ceremony_rollback_cleanup_failure_does_not_mask_original_error(tmp_path):
    bundle = _make_signed_ceremony_bundle(tmp_path)
    db_file = tmp_path / "rollback_mask.db"
    conn = NexusConnection(str(db_file), shared_client=False)
    try:
        database.init_db(conn=conn, suppress_credential_backup=True, skip_admin_bootstrap=True)
        database.migrate_ui3a_stage2a_anchor_schema(conn)
        prov_mod.seed_manifest_bound_superadmin(
            conn, bundle["manifest"], _valid_env(tmp_path)["ADMIN_PASSWORD"]
        )

        real_cursor = conn.cursor()

        class _FailingSavepointCursor:
            def __init__(self, inner):
                self._inner = inner

            def execute(self, sql, params=()):
                upper = sql.strip().upper()
                if upper.startswith("INSERT INTO CANONICAL_GOVERNANCE_ANCHOR"):
                    raise RuntimeError("simulated_primary_insert_failure")
                if "ROLLBACK TO SAVEPOINT" in upper or "RELEASE SAVEPOINT sp_ceremony_provision" in sql:
                    if "ROLLBACK TO SAVEPOINT" in upper:
                        raise RuntimeError("no such savepoint: sp_ceremony_provision")
                return self._inner.execute(sql, params)

            def fetchone(self):
                return self._inner.fetchone()

            def fetchall(self):
                return self._inner.fetchall()

        class _ConnWrapper:
            in_transaction = False

            def cursor(self):
                return _FailingSavepointCursor(real_cursor)

            def execute(self, sql, params=()):
                return real_cursor.execute(sql, params)

            def commit(self):
                conn.commit()

        with pytest.raises(ceremony_mod.ProvisioningSecurityError) as exc:
            ceremony_mod.provision_anchor_from_manifest(
                conn=_ConnWrapper(),
                manifest_bytes=bundle["manifest_bytes"],
                signature_bytes=bundle["sig_bytes"],
                pubkey_pem=bundle["pub_pem"],
                expected_pubkey_fingerprint=bundle["fingerprint"],
                governance_key_str=_valid_gov_key(),
                target_environment="production",
                dry_run=False,
            )
        assert exc.value.exit_code == ceremony_mod.EXIT_TRANSACTION_ROLLBACK
        assert "simulated_primary_insert_failure" in str(exc.value)
        assert "no such savepoint" not in str(exc.value)
    finally:
        conn.close()


def _base_valid_manifest_dict():
    return {
        "manifest_version": "1.0.0",
        "environment": "production",
        "genesis_admin_id": str(uuid.uuid4()),
        "genesis_username": "Ops_Root.01-Prod",
        "genesis_email": "genesis.ops+prod@sub.nexusgamingarena.online",
        "genesis_role": "SUPERADMIN",
        "genesis_created_at": "2026-12-04T19:30:00Z",
    }


def _sign_raw_manifest(tmp_path: Path, raw_bytes: bytes):
    priv = Ed25519PrivateKey.generate()
    pub = priv.public_key()
    pub_pem = pub.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    pub_der = pub.public_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    fp = hashlib.sha256(pub_der).hexdigest().lower()
    sig_bytes = priv.sign(raw_bytes)
    m_path = tmp_path / "strict_manifest.json"
    s_path = tmp_path / "strict_manifest.sig"
    p_path = tmp_path / "strict_pub.pem"
    m_path.write_bytes(raw_bytes)
    s_path.write_bytes(sig_bytes)
    p_path.write_bytes(pub_pem)
    return {
        "manifest_bytes": raw_bytes,
        "sig_bytes": sig_bytes,
        "pub_pem": pub_pem,
        "fingerprint": fp,
        "manifest_path": m_path,
        "sig_path": s_path,
        "pub_path": p_path,
    }


def test_strict_genesis_admin_id_uuidv4_positive_and_negative(tmp_path):
    valid = _base_valid_manifest_dict()
    valid_bytes = json.dumps(valid, indent=2).encode("utf-8")
    parsed = ceremony_mod.parse_strict_manifest(valid_bytes)
    assert parsed["genesis_admin_id"] == valid["genesis_admin_id"]

    # Also accepted by provisioning preflight
    signed = _sign_raw_manifest(tmp_path, valid_bytes)
    with _prod_env_patch(tmp_path):
        ctx = prov_mod.validate_provisioning_preflight(
            target_db="nexus-arena-production",
            confirm_target_db="nexus-arena-production",
            manifest_path=signed["manifest_path"],
            signature_path=signed["sig_path"],
            pubkey_path=signed["pub_path"],
            expected_pubkey_fingerprint=signed["fingerprint"],
        )
        assert ctx.manifest["genesis_admin_id"] == valid["genesis_admin_id"]

    bad_ids = [
        valid["genesis_admin_id"].upper(),                 # uppercase hex
        str(uuid.uuid1()),                                 # UUIDv1
        str(uuid.uuid5(uuid.NAMESPACE_DNS, "nexus")),      # UUIDv5
        "12345678-1234-4234-7234-1234567890ab",            # invalid variant nibble '7'
        "12345678-1234-4234-c234-1234567890ab",            # invalid variant nibble 'c'
        "not-a-uuid",                                      # malformed
        f"{valid['genesis_admin_id']}\n",                  # trailing newline
        12345,                                             # non-string
        None,                                              # None
    ]
    for bad_id in bad_ids:
        m = _base_valid_manifest_dict()
        m["genesis_admin_id"] = bad_id
        raw = json.dumps(m).encode("utf-8")
        with pytest.raises(ceremony_mod.ProvisioningSecurityError) as err:
            ceremony_mod.parse_strict_manifest(raw)
        assert err.value.exit_code == ceremony_mod.EXIT_MANIFEST_PARSE_ERROR


def test_strict_genesis_username_reserved_charset_length_and_case_preservation(tmp_path):
    from app.cloud_sync import RESERVED_USERNAMES

    valid = _base_valid_manifest_dict()
    valid["genesis_username"] = "Ops_Root.01-Prod"
    parsed = ceremony_mod.parse_strict_manifest(json.dumps(valid).encode("utf-8"))
    # Case must be preserved verbatim
    assert parsed["genesis_username"] == "Ops_Root.01-Prod"

    bad_usernames = [
        "ab",                         # too short (<3)
        "a" * 31,                     # too long (>30)
        " ops_root",                  # leading whitespace
        "ops_root ",                  # trailing whitespace
        "ops root",                   # internal whitespace
        "ops$root",                   # disallowed symbol
        "synthetic_génesis",          # non-ASCII character
        "admin",                      # reserved exact
        "AdMiN",                      # reserved case variant
        "SuperAdmin",                 # reserved case variant
        "NEXUSARENA",                 # reserved case variant
        "WoLfY",                      # reserved case variant
        1234,                         # non-string
    ]
    # Also ensure every entry in RESERVED_USERNAMES (in mixed case) is rejected
    for res_name in sorted(RESERVED_USERNAMES):
        bad_usernames.append(res_name.capitalize())

    for bad_uname in bad_usernames:
        m = _base_valid_manifest_dict()
        m["genesis_username"] = bad_uname
        with pytest.raises(ceremony_mod.ProvisioningSecurityError) as err:
            ceremony_mod.parse_strict_manifest(json.dumps(m).encode("utf-8"))
        assert err.value.exit_code == ceremony_mod.EXIT_MANIFEST_PARSE_ERROR


def test_strict_genesis_email_normalization_and_syntax():
    valid_emails = [
        "genesis@nexusgamingarena.online",
        "genesis.ops+prod@sub.nexusgamingarena.online",
        "a_b-c%1@example.co",
    ]
    for em in valid_emails:
        m = _base_valid_manifest_dict()
        m["genesis_email"] = em
        parsed = ceremony_mod.parse_strict_manifest(json.dumps(m).encode("utf-8"))
        assert parsed["genesis_email"] == em

    bad_emails = [
        "",
        "Genesis@nexusgamingarena.online",     # uppercase
        "GENESIS@NEXUSGAMINGARENA.ONLINE",     # uppercase
        " genesis@nexusgamingarena.online",    # leading whitespace
        "genesis@nexusgamingarena.online ",    # trailing whitespace
        "gen esis@nexusgamingarena.online",    # internal whitespace
        "@nexusgamingarena.online",            # missing local part
        "genesis@",                            # missing domain
        "genesis@localhost",                   # missing TLD / domain label
        "genesis@.example.com",                # empty domain label
        "genesis@example..com",                # double dot in domain
        "genesis@-example.com",                # leading hyphen label
        "genesis@example.123",                 # non-alpha TLD
        ".genesis@example.com",                # leading dot local
        "gen..esis@example.com",               # consecutive dots local
        "genesis.nexusgamingarena.online",     # missing @
        "a@b@example.com",                     # multiple @
        123,                                   # non-string
    ]
    for bad_em in bad_emails:
        m = _base_valid_manifest_dict()
        m["genesis_email"] = bad_em
        with pytest.raises(ceremony_mod.ProvisioningSecurityError) as err:
            ceremony_mod.parse_strict_manifest(json.dumps(m).encode("utf-8"))
        assert err.value.exit_code == ceremony_mod.EXIT_MANIFEST_PARSE_ERROR


def test_strict_genesis_created_at_utc_iso8601_and_calendar_validation():
    for good_ts in ("2026-12-04T19:30:00Z", "2024-02-29T23:59:59Z"):
        m = _base_valid_manifest_dict()
        m["genesis_created_at"] = good_ts
        parsed = ceremony_mod.parse_strict_manifest(json.dumps(m).encode("utf-8"))
        assert parsed["genesis_created_at"] == good_ts

    bad_timestamps = [
        "2026-12-04T19:30:00",          # timezone-naive
        "2026-12-04T19:30:00+00:00",    # non-Z offset syntax
        "2026-12-04T19:30:00+05:30",    # non-UTC offset
        "2026-12-04T19:30:00.123456Z",  # fractional seconds
        " 2026-12-04T19:30:00Z",        # leading whitespace
        "2026-12-04T19:30:00Z ",        # trailing whitespace
        "2026-12-04 19:30:00Z",         # space separator instead of T
        "2026-12-04t19:30:00z",         # lowercase t / z
        "2026-02-29T00:00:00Z",         # invalid non-leap calendar date
        "2026-02-30T00:00:00Z",         # invalid calendar date
        "2026-13-01T00:00:00Z",         # invalid month
        "2026-01-01T25:00:00Z",         # invalid hour
        "04-12-2026T19:30:00Z",         # alternate date order
        1733340600,                     # non-string
    ]
    for bad_ts in bad_timestamps:
        m = _base_valid_manifest_dict()
        m["genesis_created_at"] = bad_ts
        with pytest.raises(ceremony_mod.ProvisioningSecurityError) as err:
            ceremony_mod.parse_strict_manifest(json.dumps(m).encode("utf-8"))
        assert err.value.exit_code == ceremony_mod.EXIT_MANIFEST_PARSE_ERROR


def test_strict_manifest_version_semver_positive_and_negative():
    for good_ver in ("1.0.0", "2.10.3", "0.1.0"):
        m = _base_valid_manifest_dict()
        m["manifest_version"] = good_ver
        parsed = ceremony_mod.parse_strict_manifest(json.dumps(m).encode("utf-8"))
        assert parsed["manifest_version"] == good_ver

    bad_versions = [
        "",
        "v1",
        "v1.0.0",
        "1.0",
        "1.0.0.0",
        "01.0.0",
        "1.02.0",
        "1.0.0-alpha",
        " 1.0.0",
        "1.0.0\n",
        100,
        1.0,
        True,
    ]
    for bad_ver in bad_versions:
        m = _base_valid_manifest_dict()
        m["manifest_version"] = bad_ver
        with pytest.raises(ceremony_mod.ProvisioningSecurityError) as err:
            ceremony_mod.parse_strict_manifest(json.dumps(m).encode("utf-8"))
        assert err.value.exit_code == ceremony_mod.EXIT_MANIFEST_PARSE_ERROR


def test_strict_json_bom_duplicates_controls_invalid_nfc_and_raw_signature(tmp_path):
    valid = _base_valid_manifest_dict()
    pretty_raw = (json.dumps(valid, indent=2, sort_keys=False) + "\n").encode("utf-8")

    # 1. Raw-byte Ed25519 signature succeeds on original raw pretty bytes without reserializing
    signed = _sign_raw_manifest(tmp_path, pretty_raw)
    with _prod_env_patch(tmp_path):
        ctx = prov_mod.validate_provisioning_preflight(
            target_db="nexus-arena-production",
            confirm_target_db="nexus-arena-production",
            manifest_path=signed["manifest_path"],
            signature_path=signed["sig_path"],
            pubkey_path=signed["pub_path"],
            expected_pubkey_fingerprint=signed["fingerprint"],
        )
        assert ctx.manifest_bytes == pretty_raw

    # Even a single whitespace/CRLF/reserialization mutation invalidates Ed25519 verification
    for mutated_bytes in (
        pretty_raw.replace(b"\n", b"\r\n"),
        pretty_raw + b" ",
        json.dumps(valid, sort_keys=True).encode("utf-8"),
    ):
        assert mutated_bytes != pretty_raw
        with pytest.raises(ceremony_mod.ProvisioningSecurityError) as sig_err:
            ceremony_mod.verify_manifest_signature(
                mutated_bytes,
                signed["sig_bytes"],
                signed["pub_pem"],
                signed["fingerprint"],
            )
        assert sig_err.value.exit_code == ceremony_mod.EXIT_SIGNATURE_VERIFICATION_FAILED

    # 2. UTF-8 BOM rejected
    bom_bytes = b"\xef\xbb\xbf" + pretty_raw
    with pytest.raises(ceremony_mod.ProvisioningSecurityError) as bom_err:
        ceremony_mod.parse_strict_manifest(bom_bytes)
    assert bom_err.value.exit_code == ceremony_mod.EXIT_MANIFEST_PARSE_ERROR

    # 3. Duplicate JSON keys rejected
    dup_bytes = (
        b'{"manifest_version":"1.0.0","manifest_version":"2.0.0","environment":"production",'
        b'"genesis_admin_id":"' + valid["genesis_admin_id"].encode("utf-8") + b'",'
        b'"genesis_username":"Ops_Root.01-Prod","genesis_email":"genesis@nexusgamingarena.online",'
        b'"genesis_role":"SUPERADMIN","genesis_created_at":"2026-12-04T19:30:00Z"}'
    )
    with pytest.raises(ceremony_mod.ProvisioningSecurityError) as dup_err:
        ceremony_mod.parse_strict_manifest(dup_bytes)
    assert dup_err.value.exit_code == ceremony_mod.EXIT_MANIFEST_PARSE_ERROR
    assert "Duplicate JSON key" in str(dup_err.value)

    # 4. Control characters rejected (including inside optional fields)
    ctrl_manifest = dict(valid)
    ctrl_manifest["note"] = "bad\x00note"
    with pytest.raises(ceremony_mod.ProvisioningSecurityError) as ctrl_err:
        ceremony_mod.parse_strict_manifest(json.dumps(ctrl_manifest).encode("utf-8"))
    assert ctrl_err.value.exit_code == ceremony_mod.EXIT_MANIFEST_PARSE_ERROR

    # 5. Invalid non-NFC Unicode rejected without silent rewriting (key & value)
    import unicodedata

    nfd_val = unicodedata.normalize("NFD", "g\u00e9nesis_note")
    nfd_manifest = dict(valid)
    nfd_manifest["note"] = nfd_val
    with pytest.raises(ceremony_mod.ProvisioningSecurityError) as nfc_err:
        ceremony_mod.parse_strict_manifest(json.dumps(nfd_manifest, ensure_ascii=False).encode("utf-8"))
    assert nfc_err.value.exit_code == ceremony_mod.EXIT_MANIFEST_PARSE_ERROR
    assert "NFC" in str(nfc_err.value)

    nfd_key_manifest = dict(valid)
    nfd_key_manifest[nfd_val] = "ok"
    with pytest.raises(ceremony_mod.ProvisioningSecurityError) as nfc_k_err:
        ceremony_mod.parse_strict_manifest(json.dumps(nfd_key_manifest, ensure_ascii=False).encode("utf-8"))
    assert nfc_k_err.value.exit_code == ceremony_mod.EXIT_MANIFEST_PARSE_ERROR

    # 6. Equivalent validation enforced at direct seed_manifest_bound_superadmin boundary
    db_file = tmp_path / "direct_seed_reject.db"
    conn = NexusConnection(str(db_file), shared_client=False)
    try:
        database.init_db(conn=conn, suppress_credential_backup=True, skip_admin_bootstrap=True)
        bad_dict = _base_valid_manifest_dict()
        bad_dict["manifest_version"] = "v1"
        with pytest.raises(prov_mod.ProvisioningPreflightError):
            prov_mod.seed_manifest_bound_superadmin(
                conn, bad_dict, _valid_env(tmp_path)["ADMIN_PASSWORD"]
            )
    finally:
        conn.close()

    # 7. Financial lock remains permanently disabled
    assert config.FINANCIAL_TRANSACTIONS_ACTIVE is False
    assert config.is_financial_transactions_active() is False


def test_provisioning_preflight_requires_explicit_production_env_and_rejects_nonprod_and_overrides(tmp_path):
    bundle = _make_signed_ceremony_bundle(tmp_path)

    def _run_preflight():
        return prov_mod.validate_provisioning_preflight(
            target_db="nexus-arena-production",
            confirm_target_db="nexus-arena-production",
            manifest_path=bundle["manifest_path"],
            signature_path=bundle["sig_path"],
            pubkey_path=bundle["pub_path"],
            expected_pubkey_fingerprint=bundle["fingerprint"],
        )

    # 1. Explicit clean NEXUS_ENV=production succeeds
    with _prod_env_patch(tmp_path):
        ctx = _run_preflight()
        assert ctx.target_db == "nexus-arena-production"

    # 2. Missing NEXUS_ENV (both plain workstation and even with RENDER=true) fails closed before any Turso call
    for extra in ({}, {"RENDER": "true"}):
        base_missing = {
            k: v
            for k, v in os.environ.items()
            if k not in (*_FORBIDDEN_PROD_ENV_KEYS, "NEXUS_ENV")
        }
        base_missing.update(_valid_env(tmp_path, **extra))
        base_missing.pop("NEXUS_ENV", None)
        with mock.patch.dict(os.environ, base_missing, clear=True), mock.patch.object(
            prov_mod, "turso_connect", side_effect=AssertionError("turso_connect must not be called")
        ), mock.patch.object(
            database, "turso_connect", side_effect=AssertionError("database.turso_connect must not be called")
        ):
            with pytest.raises(prov_mod.ProvisioningPreflightError) as err:
                _run_preflight()
            assert err.value.code == "ENV_ISOLATION_VIOLATION"

    # 3. Non-production NEXUS_ENV values rejected with zero remote calls
    for bad_env_name in ("development", "test", "staging", "local_dev"):
        with _prod_env_patch(tmp_path, NEXUS_ENV=bad_env_name), mock.patch.object(
            prov_mod, "turso_connect", side_effect=AssertionError("turso_connect must not be called")
        ):
            with pytest.raises(prov_mod.ProvisioningPreflightError) as err:
                _run_preflight()
            assert err.value.code == "ENV_ISOLATION_VIOLATION"

    # 4. Production plus any debug/test override fails closed cleanly via main() with zero Turso calls
    forbidden_cases = [
        {"NEXUS_DEBUG": "true"},
        {"NEXUS_ISOLATED_TEST_MODE": "true"},
        {"NEXUS_TEST_MODE": "1"},
        {"NEXUS_TEST_DB_PATH": str(tmp_path / "stray_sqlite.db")},
        {"TEST_DATABASE_ENGINE": "sqlite"},
    ]
    cli_args = [
        "provision_turso_production.py",
        "--target-db",
        "nexus-arena-production",
        "--confirm-target-db",
        "nexus-arena-production",
        "--manifest",
        str(bundle["manifest_path"]),
        "--signature",
        str(bundle["sig_path"]),
        "--pubkey",
        str(bundle["pub_path"]),
        "--expected-pubkey-fingerprint",
        bundle["fingerprint"],
        "--dry-run",
    ]
    for ov in forbidden_cases:
        with _prod_env_patch(tmp_path, **ov), mock.patch.object(
            prov_mod, "turso_connect", side_effect=AssertionError("turso_connect must not be called on rejected preflight")
        ), mock.patch.object(
            sys, "argv", cli_args
        ):
            with pytest.raises(prov_mod.ProvisioningPreflightError) as err:
                _run_preflight()
            assert err.value.code == "ENV_ISOLATION_VIOLATION"
            with pytest.raises(SystemExit) as sysex:
                prov_mod.main()
            assert sysex.value.code == 1


def test_readonly_post_provision_blocks_sqlite_redirection_and_non_production_env(tmp_path):
    sqlite_candidate = tmp_path / "must_never_verify_sqlite.db"
    sqlite3.connect(str(sqlite_candidate)).close()
    gid = str(uuid.uuid4())

    # 1. Explicit SQLite db_path redirection must fail closed even in clean production env
    with _prod_env_patch(tmp_path), mock.patch.object(
        database, "turso_connect", side_effect=AssertionError("turso_connect must not be called")
    ), mock.patch("sqlite3.connect", side_effect=AssertionError("sqlite3.connect must not be called")):
        with pytest.raises(prov_mod.ProvisioningPreflightError) as err:
            prov_mod.verify_readonly_post_provision(
                db_path=sqlite_candidate,
                gov_key_str=_valid_gov_key(),
                genesis_admin_id=gid,
            )
        assert err.value.code == "ENV_ISOLATION_VIOLATION"

    # 2. Non-production resolved environments cannot execute RO post-provision verification
    for env_override in (
        {"NEXUS_ENV": "development"},
        {"NEXUS_ENV": "test"},
        {"NEXUS_ENV": "staging"},
    ):
        with _prod_env_patch(tmp_path, **env_override), mock.patch.object(
            database, "turso_connect", side_effect=AssertionError("turso_connect must not be called")
        ), mock.patch("sqlite3.connect", side_effect=AssertionError("sqlite3.connect must not be called")):
            with pytest.raises(prov_mod.ProvisioningPreflightError) as err:
                prov_mod.verify_readonly_post_provision(
                    db_path=None,
                    gov_key_str=_valid_gov_key(),
                    genesis_admin_id=gid,
                )
            assert err.value.code == "ENV_ISOLATION_VIOLATION"
