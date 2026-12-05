import asyncio
import os
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

import pytest
from fastapi.testclient import TestClient

# Isolated test defaults before app imports
os.environ.setdefault("NEXUS_ISOLATED_TEST_MODE", "true")
os.environ.setdefault("NEXUS_DISABLE_CLOUD_SYNC", "true")
os.environ.setdefault("NEXUS_DISABLE_CLOUD_RESTORE", "true")
os.environ.setdefault("NEXUS_SECRET_KEY", "r5918a_isolated_test_secret_key_min_32_bytes_ok")

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import app.config as config
import app.database as database
import app.main as main_mod
import app.security as security_mod
import app.sms_gateway as sms_mod
from app.turso_adapter import (
    NexusDatabaseError,
    NexusDatabaseUnavailableError,
    make_readonly_connection,
)
from app.security import create_jwt_token, hash_password


_FORBIDDEN_PROD_ENV_KEYS = (
    "NEXUS_ISOLATED_TEST_MODE",
    "NEXUS_DEBUG",
    "NEXUS_TEST_MODE",
    "NEXUS_TEST_DB_PATH",
    "TEST_DATABASE_ENGINE",
)


def _clean_env_patch(**overrides):
    clean = {k: v for k, v in os.environ.items() if k not in (*_FORBIDDEN_PROD_ENV_KEYS, "RENDER", "RENDER_SERVICE_ID", "AWS_EXECUTION_ENV", "FLY_APP_NAME", "NEXUS_ENV")}
    clean.update(overrides)
    return mock.patch.dict(os.environ, clean, clear=True)


def _make_isolated_initialized_db(tmp_path: Path, filename: str = "r5918a_test.db") -> Path:
    db_path = (tmp_path / filename).resolve()
    orig_env = os.environ.get("NEXUS_TEST_DB_PATH")
    orig_iso = os.environ.get("NEXUS_ISOLATED_TEST_MODE")
    orig_cfg = config.DB_PATH
    orig_db = database.DB_PATH
    try:
        os.environ["NEXUS_ISOLATED_TEST_MODE"] = "true"
        os.environ["NEXUS_TEST_DB_PATH"] = str(db_path)
        config.DB_PATH = db_path
        database.DB_PATH = db_path
        database.init_db(db_path=db_path, suppress_credential_backup=True)

        conn = sqlite3.connect(str(db_path))
        database.migrate_ui3a_stage2a_anchor_schema(conn)
        now_iso = datetime.now(timezone.utc).isoformat()
        conn.execute(
            """
            INSERT OR IGNORE INTO users (id, username, email, password_hash, role, status, nexus_coins, token_version, created_at, updated_at)
            VALUES ('r5918a_sa', 'r5918a_sa', 'r5918a_sa@test.local', ?, 'SUPERADMIN', 'ACTIVE', 500, 1, ?, ?)
            """,
            (hash_password("StrongR5918aPass!2026#"), now_iso, now_iso),
        )
        conn.execute(
            """
            INSERT OR REPLACE INTO canonical_governance_anchor (
                id, genesis_admin_id, genesis_username, genesis_email, genesis_role,
                genesis_created_at, key_version, bootstrapped_at, anchor_hmac
            ) VALUES (1, 'r5918a_sa', 'r5918a_sa', 'r5918a_sa@test.local', 'SUPERADMIN', ?, 'v1', ?, '00')
            """,
            (now_iso, now_iso),
        )
        conn.commit()
        conn.close()
    finally:
        config.DB_PATH = orig_cfg
        database.DB_PATH = orig_db
        if orig_env is None:
            os.environ.pop("NEXUS_TEST_DB_PATH", None)
        else:
            os.environ["NEXUS_TEST_DB_PATH"] = orig_env
        if orig_iso is None:
            os.environ.pop("NEXUS_ISOLATED_TEST_MODE", None)
        else:
            os.environ["NEXUS_ISOLATED_TEST_MODE"] = orig_iso
    return db_path


def test_readonly_proxy_encapsulation_blocks_reflection_and_mutation(tmp_path):
    db_path = _make_isolated_initialized_db(tmp_path)
    with mock.patch.dict(os.environ, {"NEXUS_ISOLATED_TEST_MODE": "true", "NEXUS_TEST_DB_PATH": str(db_path)}), \
         mock.patch.object(config, "DB_PATH", db_path), \
         mock.patch.object(database, "DB_PATH", db_path):
        ro = database.get_readonly_db_connection(db_path=db_path)
        try:
            assert ro.execute("SELECT 1;").fetchone()[0] == 1
            assert ro.in_transaction is False

            # Ordinary and object.__getattribute__ reflection must not expose raw internals
            for attr in ("_conn", "_target_conn", "_local_conn", "_session", "_execute_stmt", "unwrap", "__dict__"):
                with pytest.raises(AttributeError):
                    getattr(ro, attr)
                with pytest.raises(AttributeError):
                    object.__getattribute__(ro, attr)

            with pytest.raises(TypeError):
                vars(ro)

            with pytest.raises(AttributeError):
                ro.injected = True  # type: ignore[attr-defined]

            cur = ro.cursor()
            for attr in ("_conn", "_cursor", "connection", "__dict__"):
                with pytest.raises(AttributeError):
                    getattr(cur, attr)
                with pytest.raises(AttributeError):
                    object.__getattribute__(cur, attr)

            with pytest.raises(NexusDatabaseError):
                ro.commit()
            with pytest.raises(NexusDatabaseError):
                ro.executemany("SELECT ?", [(1,)])
            with pytest.raises(NexusDatabaseError):
                cur.executemany("SELECT ?", [(1,)])
            with pytest.raises(NexusDatabaseError):
                ro.executescript("SELECT 1;")
            with pytest.raises(NexusDatabaseError):
                cur.executescript("SELECT 1;")

            # Context entry must never issue BEGIN IMMEDIATE or allow writes
            with ro as entered:
                assert entered is ro
                assert entered.execute("SELECT 1;").fetchone()[0] == 1
        finally:
            ro.close()


def test_readonly_sql_allowlist_and_sqlite_engine_lock(tmp_path):
    db_path = _make_isolated_initialized_db(tmp_path)
    with mock.patch.dict(os.environ, {"NEXUS_ISOLATED_TEST_MODE": "true", "NEXUS_TEST_DB_PATH": str(db_path)}), \
         mock.patch.object(config, "DB_PATH", db_path), \
         mock.patch.object(database, "DB_PATH", db_path):
        ro = database.get_readonly_db_connection(db_path=db_path)
        try:
            bad_queries = [
                "",
                "   ",
                "SELECT 1; DELETE FROM users;",
                "SELECT 1;;",
                "/* SELECT 1 */ DELETE FROM users",
                "-- SELECT 1\nINSERT INTO games (id, name, slug) VALUES ('x', 'X', 'x')",
                "SELECT 1 /* unterminated comment",
                "SELECT 'unclosed",
                "WITH cte AS (SELECT 1) SELECT * FROM cte",
                "WITH cte AS (SELECT 1) DELETE FROM users",
                "PRAGMA journal_mode = WAL;",
                "PRAGMA writable_schema = ON;",
                "ATTACH DATABASE ':memory:' AS aux;",
                "SELECT load_extension('/tmp/nonexistent.so');",
                "SELECT fts3_tokenizer('simple');",
                "SELECT randomblob(8);",
                "UPDATE users SET role = 'ADMIN';",
            ]
            for sql in bad_queries:
                with pytest.raises(NexusDatabaseError):
                    ro.execute(sql)
        finally:
            ro.close()

    # Engine-level SQLite mode=ro + query_only=ON rejection even without Python SQL gate
    raw_ro = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    raw_ro.execute("PRAGMA query_only = ON;")
    try:
        with pytest.raises(sqlite3.OperationalError):
            raw_ro.execute("CREATE TABLE should_fail (id INT);")
        with pytest.raises(sqlite3.OperationalError):
            raw_ro.execute("DELETE FROM users;")
    finally:
        raw_ro.close()


def test_production_requires_turso_ro_token_without_rw_or_sqlite_fallback():
    dummy_env = {
        "RENDER": "true",
        "NEXUS_ENV": "production",
        "TURSO_DATABASE_URL": "https://dummy-turso.example.invalid",
        "TURSO_AUTH_TOKEN": "dummy-rw-token-only",
        "TURSO_READONLY_AUTH_TOKEN": "",
    }
    with _clean_env_patch(**dummy_env), \
         mock.patch.object(config, "TURSO_DATABASE_URL", "https://dummy-turso.example.invalid"), \
         mock.patch.object(config, "TURSO_AUTH_TOKEN", "dummy-rw-token-only"), \
         mock.patch.object(config, "TURSO_READONLY_AUTH_TOKEN", ""):
        with pytest.raises(NexusDatabaseUnavailableError) as exc_info:
            database.get_readonly_db_connection()
        assert exc_info.value.code == "MISSING_TURSO_RO_TOKEN"

    # When dedicated RO token is present, turso_connect must receive RO token (never RW token)
    dummy_ro_env = dict(dummy_env, TURSO_READONLY_AUTH_TOKEN="dummy-ro-token")
    fake_conn = sqlite3.connect(":memory:")
    with _clean_env_patch(**dummy_ro_env), \
         mock.patch.object(database, "turso_connect", return_value=fake_conn) as mock_tc:
        proxy = database.get_readonly_db_connection()
        mock_tc.assert_called_once_with("https://dummy-turso.example.invalid", auth_token="dummy-ro-token")
        proxy.close()


def test_verify_production_db_readiness_valid_and_missing_schema(tmp_path):
    good_db = _make_isolated_initialized_db(tmp_path, "good.db")
    with mock.patch.dict(os.environ, {"NEXUS_ISOLATED_TEST_MODE": "true", "NEXUS_TEST_DB_PATH": str(good_db), "NEXUS_SECRET_KEY": "r5918a_isolated_test_secret_key_min_32_bytes_ok"}), \
         mock.patch.object(config, "DB_PATH", good_db), \
         mock.patch.object(database, "DB_PATH", good_db):
        assert database.verify_production_db_readiness(db_path=good_db) is True

    # Empty DB without schema must halt startup cleanly with zero auto-provisioning
    empty_db = (tmp_path / "empty.db").resolve()
    sqlite3.connect(str(empty_db)).close()
    with mock.patch.dict(os.environ, {"NEXUS_ISOLATED_TEST_MODE": "true", "NEXUS_TEST_DB_PATH": str(empty_db), "NEXUS_SECRET_KEY": "r5918a_isolated_test_secret_key_min_32_bytes_ok"}), \
         mock.patch.object(config, "DB_PATH", empty_db), \
         mock.patch.object(database, "DB_PATH", empty_db):
        with pytest.raises(RuntimeError):
            database.verify_production_db_readiness(db_path=empty_db)
        check_conn = sqlite3.connect(str(empty_db))
        assert check_conn.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table'").fetchone()[0] == 0
        check_conn.close()


@pytest.mark.parametrize("with_secret", [True, False])
def test_production_imports_create_zero_directories_or_files(tmp_path, with_secret):
    app_link_base = tmp_path / "app_sandbox"
    app_link_base.mkdir()
    # Static and templates belong to the read-only deployment bundle; data/ must NOT exist or be created.
    (app_link_base / "static").mkdir()
    (app_link_base / "templates").mkdir()

    env = os.environ.copy()
    env.pop("NEXUS_ISOLATED_TEST_MODE", None)
    env.pop("NEXUS_TEST_DB_PATH", None)
    env.pop("NEXUS_DEBUG", None)
    env["RENDER"] = "true"
    env["NEXUS_ENV"] = "production"
    env["PYTHONPATH"] = str(REPO_ROOT)
    if with_secret:
        env["NEXUS_SECRET_KEY"] = "r5918a_prod_subprocess_secret_min_32_chars_ok"
    else:
        env.pop("NEXUS_SECRET_KEY", None)

    probe_code = f"""
import os, pathlib, sqlite3, app.config as cfg
tmp_base = pathlib.Path({repr(str(app_link_base))})
cfg.BASE_DIR = tmp_base
cfg.DB_PATH = tmp_base / "data" / "nexus_arena.db"
cfg.ADMIN_CREDENTIALS_BACKUP_PATH = tmp_base / "data" / ".admin_credentials"

created = []
orig_mkdir = pathlib.Path.mkdir
orig_makedirs = os.makedirs
orig_write_text = pathlib.Path.write_text
orig_sqlite = sqlite3.connect
def spy_mkdir(self, *args, **kwargs):
    created.append(("mkdir", str(self)))
    return orig_mkdir(self, *args, **kwargs)
def spy_makedirs(name, *args, **kwargs):
    created.append(("makedirs", str(name)))
    return orig_makedirs(name, *args, **kwargs)
def spy_write(self, *args, **kwargs):
    created.append(("write_text", str(self)))
    return orig_write_text(self, *args, **kwargs)
def spy_sqlite(*args, **kwargs):
    created.append(("sqlite_connect", str(args)))
    return orig_sqlite(*args, **kwargs)

pathlib.Path.mkdir = spy_mkdir
os.makedirs = spy_makedirs
pathlib.Path.write_text = spy_write
sqlite3.connect = spy_sqlite

import app.database
import app.main
assert not created, f"Unexpected FS/DB side effects during production import: {{created}}"
assert not (tmp_base / "data").exists()
"""
    res = subprocess.run([sys.executable, "-B", "-c", probe_code], env=env, capture_output=True, text=True)
    assert res.returncode == 0, f"Subprocess failed:\nSTDOUT:{res.stdout}\nSTDERR:{res.stderr}"


def test_production_config_import_never_writes_nexus_secret_file(tmp_path):
    fake_root = tmp_path / "cfg_probe"
    fake_root.mkdir()
    pkg = fake_root / "app"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "config.py").write_text((REPO_ROOT / "app" / "config.py").read_text(encoding="utf-8"), encoding="utf-8")

    env = os.environ.copy()
    env.pop("NEXUS_SECRET_KEY", None)
    env.pop("NEXUS_ISOLATED_TEST_MODE", None)
    env.pop("NEXUS_TEST_DB_PATH", None)
    env.pop("NEXUS_DEBUG", None)
    env["RENDER"] = "true"
    env["NEXUS_ENV"] = "production"
    env["PYTHONPATH"] = str(fake_root)

    res = subprocess.run(
        [sys.executable, "-B", "-c", "import app.config as c; assert c.SECRET_KEY == ''; assert not (c.BASE_DIR / 'data').exists()"],
        env=env,
        capture_output=True,
        text=True,
    )
    assert res.returncode == 0, f"Config missing-secret import failed:\n{res.stderr}"


def test_timeout_worker_disabled_in_production_and_preserved_in_isolated_test(tmp_path):
    db_path = _make_isolated_initialized_db(tmp_path, "worker.db")

    # 1. Production with missing AND even opt-in env must stay False and spawn zero tasks
    for worker_env in ({}, {"NEXUS_ENABLE_TIMEOUT_WORKER": "true"}):
        prod_env = {
            "RENDER": "true",
            "NEXUS_ENV": "production",
            "NEXUS_SECRET_KEY": "r5918a_prod_secret_key_min_32_characters_ok",
            **worker_env,
        }
        with _clean_env_patch(**prod_env):
            assert config.is_timeout_worker_enabled() is False
            main_mod._timeout_worker_task = None
            main_mod._timeout_worker_running = False
            mock_ro_conn = database.make_readonly_connection(sqlite3.connect(f"file:{db_path}?mode=ro", uri=True))
            with mock.patch("app.database.get_readonly_db_connection", return_value=mock_ro_conn):
                asyncio.run(main_mod.on_startup())
            assert main_mod._timeout_worker_task is None
            assert main_mod._timeout_worker_running is False

    # 2. Isolated test mode preserves worker gate & actually spawns/stops worker inside running loop
    with mock.patch.dict(os.environ, {"NEXUS_ISOLATED_TEST_MODE": "true", "NEXUS_TEST_DB_PATH": str(db_path)}):
        assert config.is_timeout_worker_enabled() is True

        async def _spawn_and_stop():
            main_mod._timeout_worker_task = None
            main_mod._timeout_worker_running = False
            main_mod.start_timeout_worker()
            assert main_mod._timeout_worker_task is not None
            assert main_mod._timeout_worker_running is True
            main_mod.stop_timeout_worker()
            await asyncio.sleep(0)
            assert main_mod._timeout_worker_running is False
            assert main_mod._timeout_worker_task is None

        asyncio.run(_spawn_and_stop())


def test_render_yaml_uses_readonly_preflight_not_init_db():
    render_yaml_text = (REPO_ROOT / "render.yaml").read_text(encoding="utf-8")
    assert "from app.database import verify_production_db_readiness; verify_production_db_readiness()" in render_yaml_text
    assert "from app.database import init_db" not in render_yaml_text
    assert "&& uvicorn app.main:app" in render_yaml_text


def test_health_throttled_readonly_and_financial_unconditionally_false(tmp_path):
    db_path = _make_isolated_initialized_db(tmp_path, "health.db")
    with mock.patch.dict(
        os.environ,
        {
            "NEXUS_ISOLATED_TEST_MODE": "true",
            "NEXUS_TEST_DB_PATH": str(db_path),
            "NEXUS_ENABLE_FINANCIAL_TRANSACTIONS": "true",
            "FINANCIAL_TRANSACTIONS_ACTIVE": "true",
        },
    ), mock.patch.object(config, "DB_PATH", db_path), mock.patch.object(database, "DB_PATH", db_path):
        # Financial helper remains False regardless of env or module attribute tampering
        assert config.FINANCIAL_TRANSACTIONS_ACTIVE is False
        assert config.is_financial_transactions_active() is False
        orig_attr = config.FINANCIAL_TRANSACTIONS_ACTIVE
        try:
            config.FINANCIAL_TRANSACTIONS_ACTIVE = True  # type: ignore[misc]
            assert config.is_financial_transactions_active() is False
        finally:
            config.FINANCIAL_TRANSACTIONS_ACTIVE = orig_attr

        main_mod._reset_health_cache(None)
        client = TestClient(main_mod.app)
        with mock.patch("app.database.get_readonly_db_connection", wraps=database.get_readonly_db_connection) as spy_ro, \
             mock.patch("app.database.get_db_connection", side_effect=AssertionError("RW connection must not run during /api/health")):
            r1 = client.get("/api/health")
            r2 = client.get("/api/health")
            assert r1.status_code == 200 and r2.status_code == 200
            assert r1.json()["financial_transactions_active"] is False
            assert r2.json()["financial_transactions_active"] is False
            assert r1.json()["database_connected"] is True
            assert spy_ro.call_count == 1  # Second request served from short-TTL liveness cache


def test_resolve_nexus_env_blocks_contradictions_and_uses_dynamic_debug(tmp_path):
    # 1. Cloud markers + contradictory test/debug overrides or dev/test env must raise ValueError
    cloud_contradictions = [
        {"RENDER": "true", "NEXUS_ENV": "development"},
        {"RENDER": "true", "NEXUS_ENV": "test"},
        {"RENDER": "true", "NEXUS_DEBUG": "true"},
        {"RENDER": "true", "NEXUS_ISOLATED_TEST_MODE": "true"},
        {"RENDER": "true", "NEXUS_TEST_MODE": "1"},
        {"RENDER": "true", "NEXUS_TEST_DB_PATH": str(tmp_path / "c.db")},
        {"RENDER_SERVICE_ID": "srv-123", "NEXUS_ISOLATED_TEST_MODE": "true"},
    ]
    for ov in cloud_contradictions:
        with _clean_env_patch(**ov):
            with pytest.raises(ValueError, match="CONTRADICTION"):
                config.resolve_nexus_env()

    # 2. Explicit production/staging + test/debug overrides must raise ValueError
    for target_env in ("production", "staging"):
        for override in (
            {"NEXUS_DEBUG": "true"},
            {"NEXUS_ISOLATED_TEST_MODE": "true"},
            {"NEXUS_TEST_MODE": "1"},
            {"NEXUS_TEST_DB_PATH": str(tmp_path / "x.db")},
        ):
            with _clean_env_patch(NEXUS_ENV=target_env, **override):
                with pytest.raises(ValueError, match="CONTRADICTION"):
                    config.resolve_nexus_env()

    # 3. Module import fails closed rather than silently swallowing isolation errors into 'production'
    bad_sub_env = os.environ.copy()
    for k in _FORBIDDEN_PROD_ENV_KEYS:
        bad_sub_env.pop(k, None)
    bad_sub_env["RENDER"] = "true"
    bad_sub_env["NEXUS_ISOLATED_TEST_MODE"] = "true"
    bad_sub_env["PYTHONPATH"] = str(REPO_ROOT)
    proc = subprocess.run(
        [sys.executable, "-B", "-c", "import app.config"],
        env=bad_sub_env,
        capture_output=True,
        text=True,
    )
    assert proc.returncode != 0
    assert "CONTRADICTION" in proc.stderr

    # 4. Dynamic NEXUS_DEBUG evaluation ignores stale import-time config.DEBUG
    with mock.patch.object(config, "DEBUG", True):
        with _clean_env_patch():
            assert config.resolve_nexus_env() == "production"
        with _clean_env_patch(NEXUS_DEBUG="true"):
            assert config.resolve_nexus_env() == "development"


def test_staging_never_falls_through_to_sqlite_and_explicit_render_env():
    render_yaml_text = (REPO_ROOT / "render.yaml").read_text(encoding="utf-8")
    assert "key: NEXUS_ENV" in render_yaml_text
    assert "value: production" in render_yaml_text

    # Staging without Turso vars fails closed and never calls sqlite3.connect
    with _clean_env_patch(NEXUS_ENV="staging"), \
         mock.patch.object(config, "TURSO_DATABASE_URL", ""), \
         mock.patch.object(config, "TURSO_AUTH_TOKEN", ""), \
         mock.patch.object(config, "TURSO_READONLY_AUTH_TOKEN", ""), \
         mock.patch("sqlite3.connect", side_effect=AssertionError("sqlite3.connect must not be called in staging")):
        with pytest.raises(NexusDatabaseUnavailableError) as rw_err:
            database.get_db_connection()
        assert rw_err.value.code == "MISSING_TURSO_URL"

        with pytest.raises(NexusDatabaseUnavailableError) as ro_err:
            database.get_readonly_db_connection()
        assert ro_err.value.code == "MISSING_TURSO_URL"

    # Staging with Turso vars uses remote turso_connect (both RW and RO)
    fake_rw = sqlite3.connect(":memory:")
    fake_ro = sqlite3.connect(":memory:")
    with _clean_env_patch(
        NEXUS_ENV="staging",
        TURSO_DATABASE_URL="https://staging-db.example.invalid",
        TURSO_AUTH_TOKEN="staging-rw-tok",
        TURSO_READONLY_AUTH_TOKEN="staging-ro-tok",
    ):
        with mock.patch.object(database, "turso_connect", return_value=fake_rw) as mock_rw:
            c_rw = database.get_db_connection()
            assert c_rw is fake_rw
            mock_rw.assert_called_once_with("https://staging-db.example.invalid", auth_token="staging-rw-tok")
        with mock.patch.object(database, "turso_connect", return_value=fake_ro) as mock_ro:
            c_ro = database.get_readonly_db_connection()
            mock_ro.assert_called_once_with("https://staging-db.example.invalid", auth_token="staging-ro-tok")
            c_ro.close()


def test_test_only_sandbox_and_fallbacks_blocked_in_production_and_allowed_in_test():
    # 1. In clean production (even if sandbox flag or testclient user-agent were set),
    # fallback keys, sandbox email/SMS, and test JWKS injection must all fail closed.
    prod_flags = {
        "NEXUS_ENV": "production",
        "ENABLE_SANDBOX_SMS_SIMULATION": "true",
        "HTTP_USER_AGENT": "testclient",
    }
    with _clean_env_patch(**prod_flags), \
         mock.patch.object(sms_mod, "FAST2SMS_API_KEY", ""), \
         mock.patch.object(sms_mod, "MSG91_AUTH_KEY", ""), \
         mock.patch.object(sms_mod, "TWILIO_ACCOUNT_SID", ""):
        assert config.is_isolated_test_mode() is False
        with pytest.raises(ValueError):
            security_mod.get_otp_secret_key()
        with pytest.raises(ValueError):
            security_mod.get_rate_limit_secret_key()
        with pytest.raises(RuntimeError):
            security_mod.set_google_test_public_keys({"kid1": "key"})

        sms_res = asyncio.run(sms_mod.send_sms_otp("+919876543210", "123456"))
        assert sms_res["success"] is False
        assert sms_res["status"] == "GATEWAY_UNCONFIGURED"

        mail_res = asyncio.run(main_mod.dispatch_otp_code("user@example.com", "123456", otp_type="EMAIL"))
        assert mail_res["success"] is False
        assert mail_res["status"] == "GATEWAY_UNCONFIGURED"

    # Even if test keys were previously injected in test mode, non-test resolution must ignore them
    with _clean_env_patch(NEXUS_ISOLATED_TEST_MODE="true"):
        security_mod.set_google_test_public_keys({"kid_test": "fake_test_rsa_obj"})
        try:
            assert config.is_isolated_test_mode() is True
            assert security_mod.get_google_public_key("kid_test") == "fake_test_rsa_obj"
            assert security_mod.get_otp_secret_key() == security_mod.DEFAULT_DEV_OTP_KEY
            assert security_mod.get_rate_limit_secret_key() == security_mod.DEFAULT_DEV_RATE_LIMIT_KEY

            with mock.patch.object(sms_mod, "FAST2SMS_API_KEY", ""), \
                 mock.patch.object(sms_mod, "MSG91_AUTH_KEY", ""), \
                 mock.patch.object(sms_mod, "TWILIO_ACCOUNT_SID", ""):
                sms_ok = asyncio.run(sms_mod.send_sms_otp("+919876543210", "123456"))
                assert sms_ok["success"] is True and sms_ok["provider"] == "SANDBOX_SIMULATION"

            mail_ok = asyncio.run(main_mod.dispatch_otp_code("user@example.com", "123456", otp_type="EMAIL"))
            assert mail_ok["success"] is True and mail_ok["provider"] == "SANDBOX_SIMULATION"

            with _clean_env_patch(NEXUS_ENV="production"):
                # With HTTPS network disabled in test sandbox, get_google_public_key must not return _GOOGLE_TEST_PUBLIC_KEYS
                with mock.patch("urllib.request.urlopen", side_effect=OSError("blocked")):
                    with pytest.raises(ValueError):
                        security_mod.get_google_public_key("kid_test")
        finally:
            security_mod.clear_google_test_public_keys()


def test_clean_production_startup_uses_remote_ro_connection(tmp_path):
    db_path = _make_isolated_initialized_db(tmp_path, "prod_startup.db")
    calls = []
    preopened = [
        database.NexusConnection(str(db_path), shared_client=False),
        database.NexusConnection(str(db_path), shared_client=False),
    ]

    def _fake_ro_connect(url, auth_token=None, **kwargs):
        calls.append((url, auth_token))
        return preopened.pop(0)

    with _clean_env_patch(
        RENDER="true",
        NEXUS_ENV="production",
        NEXUS_SECRET_KEY="r5932b8_prod_startup_secret_min_32_characters_ok",
        TURSO_DATABASE_URL="libsql://nexus-arena-production-org.turso.io",
        TURSO_READONLY_AUTH_TOKEN="tok_prod_ro_only_999",
    ), mock.patch.object(
        database, "turso_connect", side_effect=_fake_ro_connect
    ), mock.patch("sqlite3.connect", side_effect=AssertionError("Direct sqlite3.connect must not run in production")):
        assert database.verify_production_db_readiness() is True
        main_mod._timeout_worker_task = None
        main_mod._timeout_worker_running = False
        asyncio.run(main_mod.on_startup())
        assert main_mod._timeout_worker_task is None
        assert len(calls) == 2
        for url, tok in calls:
            assert url == "libsql://nexus-arena-production-org.turso.io"
            assert tok == "tok_prod_ro_only_999"


def test_r5932n_turso_url_validation_and_zero_sqlite_fallback(tmp_path):
    import app.turso_adapter as ta

    bad_urls = [
        "",
        None,
        "   ",
        " libsql://host.turso.io",
        "libsql://host.turso.io ",
        "libsql://bad host.turso.io",
        "./local.db",
        "data/nexus_arena.db",
        "file:data/nexus_arena.db",
        "file:///tmp/a.db",
        ":memory:",
        "http://nexus-arena.turso.io",
        "sqlite:///tmp/test.db",
        "libsql://",
        "https://",
        "https:///path",
        "libsql://user:pass@nexus-arena.turso.io",
        "https://token@nexus-arena.turso.io",
        "libsql://nexus-arena.turso.io?authToken=abc",
        "https://nexus-arena.turso.io#frag",
        "https://nexus-arena.turso.io:badport",
        r"libsql://bad\host.turso.io",
    ]
    for bad_u in bad_urls:
        with pytest.raises(NexusDatabaseUnavailableError) as err:
            ta.validate_remote_turso_url(bad_u)
        assert err.value.code == "INVALID_TURSO_URL"

    for good_u in (
        "libsql://nexus-arena-production-org.turso.io",
        "https://nexus-arena-production-org.turso.io",
        "https://db.turso.io:443",
    ):
        assert ta.validate_remote_turso_url(good_u) == good_u

    with mock.patch("sqlite3.connect", side_effect=AssertionError("sqlite3.connect must never run on invalid turso_connect")):
        for bad_u in bad_urls:
            with pytest.raises(NexusDatabaseUnavailableError) as err:
                ta.turso_connect(bad_u, auth_token="tok")
            assert err.value.code == "INVALID_TURSO_URL"

    for env_name in ("production", "staging"):
        for bad_u in ("./data/nexus_arena.db", "file:local.db", "http://bad.turso.io", "https://user:pw@bad.turso.io"):
            with _clean_env_patch(
                NEXUS_ENV=env_name,
                TURSO_DATABASE_URL=bad_u,
                TURSO_AUTH_TOKEN="rw_tok",
                TURSO_READONLY_AUTH_TOKEN="ro_tok",
            ), mock.patch.object(ta, "turso_connect", side_effect=AssertionError("must reject URL before turso_connect")), \
                 mock.patch("sqlite3.connect", side_effect=AssertionError("no SQLite fallback")):
                for gateway in (
                    database.get_db_connection,
                    database.get_readonly_db_connection,
                    database.get_readonly_app_db_connection,
                ):
                    with pytest.raises(NexusDatabaseUnavailableError) as err:
                        gateway()
                    assert err.value.code == "INVALID_TURSO_URL"

    with mock.patch.object(ta, "get_shared_session", side_effect=RuntimeError("remote init error")), \
         mock.patch("sqlite3.connect", side_effect=AssertionError("no SQLite fallback on remote failure")):
        with pytest.raises(RuntimeError, match="remote init error"):
            ta.turso_connect("libsql://nexus-arena-production-org.turso.io", auth_token="tok")

    # Direct NexusConnection(local_path) remains preserved for isolated test mocks
    mock_db = (tmp_path / "direct_mock.db").resolve()
    nc = ta.NexusConnection(str(mock_db), shared_client=False)
    try:
        nc.execute("CREATE TABLE probe_t (id INT, label TEXT)")
        nc.execute("INSERT INTO probe_t VALUES (1, 'Ok')")
        nc.commit()
        assert nc.execute("SELECT label FROM probe_t WHERE id = 1").fetchone()[0] == "Ok"
    finally:
        nc.close()


def test_r5932n_readonly_app_proxy_sql_hardening_and_token_isolation(tmp_path):
    import app.turso_adapter as ta

    db_path = (tmp_path / "ro_sql_hardening.db").resolve()
    raw = sqlite3.connect(str(db_path))
    try:
        raw.execute("CREATE TABLE items (id INT PRIMARY KEY, label TEXT)")
        raw.execute("INSERT INTO items VALUES (1, 'Alpha')")
        raw.commit()
    finally:
        raw.close()

    with _clean_env_patch(NEXUS_ENV="test", NEXUS_ISOLATED_TEST_MODE="true", NEXUS_TEST_DB_PATH=str(db_path)):
        ro_strict = database.get_readonly_db_connection()
        try:
            assert ro_strict.execute("SELECT COUNT(*) FROM items").fetchone()[0] == 1
            assert len(ro_strict.execute('PRAGMA table_info("items")').fetchall()) == 2
            with pytest.raises(NexusDatabaseError):
                ro_strict.execute("SELECT LOWER(label) FROM items")
            with pytest.raises(NexusDatabaseError):
                ro_strict.execute("SELECT id FROM items WHERE id IN (1, 2)")
        finally:
            ro_strict.close()

        ro_app = database.get_readonly_app_db_connection()
        try:
            row = ro_app.execute(
                'SELECT LOWER("label"), COALESCE(SUM("id"), 0), CAST(COUNT(*) AS INTEGER) FROM "items" WHERE "id" IN (1, 2)'
            ).fetchone()
            assert row[0] == "alpha" and row[1] == 1 and row[2] == 1
            assert ro_app.execute('SELECT CASE WHEN EXISTS (SELECT 1 FROM "items") THEN 1 ELSE 0 END').fetchone()[0] == 1
            assert ro_app.execute('SELECT "a""b" FROM (SELECT \'x\' AS "a""b")').fetchone()[0] == "x"

            for bad_sql in (
                "WITH cte AS (SELECT 1) SELECT * FROM cte",
                "INSERT INTO items VALUES (2, 'bad')",
                "UPDATE items SET label = 'bad'",
                "DELETE FROM items",
                "DROP TABLE items",
                "CREATE TABLE evil (id INT)",
                "PRAGMA query_only = OFF",
                "PRAGMA table_info(items)",
                "EXPLAIN SELECT * FROM items",
                "SELECT * FROM items; DELETE FROM items",
                "SELECT * FROM items; SELECT 1",
                "SELECT load_extension('evil.so')",
                "SELECT randomblob(10)",
                "SELECT zeroblob(10)",
                'SELECT "load_extension"(\'evil\')',
                "SELECT [load_extension]('evil')",
                "SELECT `load_extension`('evil')",
                'SELECT "unterminated FROM items',
                "ATTACH DATABASE '/tmp/x.db' AS x",
                "SELECT * FROM (VALUES (1))",
            ):
                with pytest.raises(NexusDatabaseError) as err:
                    ro_app.execute(bad_sql)
                assert err.value.code == "READ_ONLY_VIOLATION"

            for bad_method in (
                lambda: ro_app.commit(),
                lambda: ro_app.executemany("SELECT 1", [()]),
                lambda: ro_app.executescript("SELECT 1;"),
                lambda: ro_app.cursor().executemany("SELECT 1", [()]),
                lambda: ro_app.cursor().executescript("SELECT 1;"),
            ):
                with pytest.raises(NexusDatabaseError) as err:
                    bad_method()
                assert err.value.code == "READ_ONLY_VIOLATION"
        finally:
            ro_app.close()

    # Production RO connections strictly use TURSO_READONLY_AUTH_TOKEN and never TURSO_AUTH_TOKEN
    seen_tokens = []
    with _clean_env_patch(
        NEXUS_ENV="production",
        TURSO_DATABASE_URL="libsql://nexus-arena-production-org.turso.io",
        TURSO_AUTH_TOKEN="RW_TOKEN_MUST_NOT_BE_USED",
        TURSO_READONLY_AUTH_TOKEN="RO_TOKEN_ONLY",
    ), mock.patch.object(
        database, "turso_connect", side_effect=lambda u, auth_token=None, **kw: (seen_tokens.append(auth_token) or mock.MagicMock())
    ):
        database.get_readonly_db_connection()
        database.get_readonly_app_db_connection()
        assert seen_tokens == ["RO_TOKEN_ONLY", "RO_TOKEN_ONLY"]

    with _clean_env_patch(
        NEXUS_ENV="production",
        TURSO_DATABASE_URL="libsql://nexus-arena-production-org.turso.io",
        TURSO_AUTH_TOKEN="RW_TOKEN_MUST_NOT_BE_USED",
    ):
        for gateway in (database.get_readonly_db_connection, database.get_readonly_app_db_connection):
            with pytest.raises(NexusDatabaseUnavailableError) as err:
                gateway()
            assert err.value.code == "MISSING_TURSO_RO_TOKEN"


def test_r5932n_get_routes_and_auth_deps_run_readonly_with_zero_writes(tmp_path):
    db_path = _make_isolated_initialized_db(tmp_path, "r5932n_ro_routes.db")
    anchor_key = "a1b2c3d4e5f60718293a4b5c6d7e8f9011223344556677889900aabbccddeeff"
    now_iso = datetime.now(timezone.utc).isoformat()

    conn = sqlite3.connect(str(db_path))
    try:
        # Update anchor HMAC with valid key so require_canonical_master_admin passes
        sa_row = conn.execute("SELECT id, username, email, role, created_at FROM users WHERE id = 'r5918a_sa'").fetchone()
        payload = database.serialize_anchor_payload(1, sa_row[0], sa_row[1], sa_row[2], sa_row[3], sa_row[4], "v1", now_iso)
        hmac_hex = database.compute_anchor_hmac(payload, database.validate_governance_key(anchor_key))
        conn.execute("DROP TRIGGER IF EXISTS trg_canonical_anchor_no_update;")
        conn.execute("UPDATE canonical_governance_anchor SET bootstrapped_at = ?, anchor_hmac = ? WHERE id = 1;", (now_iso, hmac_hex))
        conn.execute("""
            CREATE TRIGGER IF NOT EXISTS trg_canonical_anchor_no_update
            BEFORE UPDATE ON canonical_governance_anchor
            BEGIN
                SELECT RAISE(ABORT, 'IMMUTABILITY VIOLATION: canonical_governance_anchor is write-once immutable');
            END;
        """)
        conn.execute(
            """
            INSERT INTO users (id, username, email, password_hash, role, status, nexus_coins, token_version, created_at, updated_at)
            VALUES ('r5932n_player', 'r5932n_player', 'r5932n_player@test.local', ?, 'PLAYER', 'ACTIVE', 100, 1, ?, ?)
            """,
            (hash_password("StrongPlayerPass!2026#"), now_iso, now_iso),
        )
        conn.execute(
            """
            INSERT INTO tournaments (id, title, game_id, game_title, organizer_id, entry_fee_cents, prize_pool_cents, max_participants, status, format, rules, start_time, views_count, created_at)
            VALUES ('r5932n_cup', 'R5932N RO Cup', 'valorant', 'Valorant', 'r5918a_sa', 0, 0, 8, 'ACTIVE', 'SINGLE_ELIMINATION', 'Rules', ?, 7, ?)
            """,
            (now_iso, now_iso),
        )
        conn.execute(
            """
            INSERT INTO tournament_participants (id, tournament_id, user_id, checked_in, status, registered_at)
            VALUES ('r5932n_tp1', 'r5932n_cup', 'r5932n_player', 1, 'ACTIVE', ?)
            """,
            (now_iso,),
        )
        conn.execute(
            "UPDATE tournaments SET room_id = 'ROOM99', room_password = 'PASS99' WHERE id = 'r5932n_cup'"
        )
        conn.execute("DELETE FROM accounts WHERE user_id IN ('r5918a_sa', 'r5932n_player')")
        conn.commit()
        pre_accounts = conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0]
    finally:
        conn.close()

    sa_headers = {"Authorization": f"Bearer {create_jwt_token({'sub': 'r5918a_sa', 'username': 'r5918a_sa', 'role': 'SUPERADMIN', 'token_version': 1})}"}
    player_headers = {"Authorization": f"Bearer {create_jwt_token({'sub': 'r5932n_player', 'username': 'r5932n_player', 'role': 'PLAYER', 'token_version': 1})}"}

    client = TestClient(main_mod.app)
    with _clean_env_patch(
        NEXUS_ENV="test",
        NEXUS_ISOLATED_TEST_MODE="true",
        NEXUS_TEST_DB_PATH=str(db_path),
        NEXUS_GOVERNANCE_ANCHOR_KEY=anchor_key,
    ), mock.patch.object(config, "DB_PATH", db_path), \
         mock.patch.object(database, "DB_PATH", db_path), \
         mock.patch("app.database.get_db_connection", side_effect=AssertionError("RW get_db_connection forbidden for GET/auth RO")), \
         mock.patch("app.main.get_db_connection", side_effect=AssertionError("RW get_db_connection forbidden in main GET/auth RO")):
        get_checks = [
            ("/", {}),
            ("/api/health", {}),
            ("/api/games", {}),
            ("/api/ticker", {}),
            ("/api/sections", {}),
            ("/api/leaderboard", {}),
            ("/api/videos", {}),
            ("/api/tournaments", {}),
            ("/api/tournaments/r5932n_cup", {}),
            ("/api/trends/player", {}),
            ("/api/auth/me", player_headers),
            ("/api/wallet/transactions", player_headers),
            ("/api/quests", player_headers),
            ("/api/tickets", player_headers),
            ("/api/tournaments/r5932n_cup/joined-players", player_headers),
            ("/api/tournaments/r5932n_cup/credentials", player_headers),
            ("/api/admin/trends", sa_headers),
            ("/api/admin/matches/disputed", sa_headers),
            ("/api/admin/monitoring/pulse", sa_headers),
            ("/api/admin/tickets", sa_headers),
            ("/api/admin/delegations", sa_headers),
            ("/api/admin/roles", sa_headers),
            ("/api/admin/users", sa_headers),
            ("/api/admin/users/growth", sa_headers),
            ("/api/admin/security/bindings", sa_headers),
            ("/api/admin/reconcile", sa_headers),
            ("/api/governance/requests", sa_headers),
            ("/api/governance/reviewers", sa_headers),
            ("/api/admin/feedback/list", sa_headers),
            ("/api/admin/ticker", sa_headers),
        ]
        for path, hdrs in get_checks:
            res = client.get(path, headers=hdrs)
            assert res.status_code == 200, f"GET {path} failed ({res.status_code}): {res.text}"
            if path == "/api/tournaments/r5932n_cup":
                assert res.json()["views_count"] == 7
            if path == "/api/auth/me":
                assert res.json()["wallet"]["balance"] == 0.0
            if path == "/api/wallet/transactions":
                assert res.json() == []

    check_conn = sqlite3.connect(str(db_path))
    try:
        assert check_conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0] == pre_accounts
        assert check_conn.execute("SELECT views_count FROM tournaments WHERE id = 'r5932n_cup'").fetchone()[0] == 7
    finally:
        check_conn.close()
