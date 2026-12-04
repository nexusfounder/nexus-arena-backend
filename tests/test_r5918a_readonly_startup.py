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
from app.turso_adapter import (
    NexusDatabaseError,
    NexusDatabaseUnavailableError,
    make_readonly_connection,
)
from app.security import create_jwt_token, hash_password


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
    with mock.patch.dict(os.environ, dummy_env), \
         mock.patch.object(config, "TURSO_DATABASE_URL", "https://dummy-turso.example.invalid"), \
         mock.patch.object(config, "TURSO_AUTH_TOKEN", "dummy-rw-token-only"), \
         mock.patch.object(config, "TURSO_READONLY_AUTH_TOKEN", ""):
        with pytest.raises(NexusDatabaseUnavailableError) as exc_info:
            database.get_readonly_db_connection()
        assert exc_info.value.code == "MISSING_TURSO_RO_TOKEN"

    # When dedicated RO token is present, turso_connect must receive RO token (never RW token)
    dummy_ro_env = dict(dummy_env, TURSO_READONLY_AUTH_TOKEN="dummy-ro-token")
    fake_conn = sqlite3.connect(":memory:")
    with mock.patch.dict(os.environ, dummy_ro_env), \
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
        with mock.patch.dict(os.environ, prod_env):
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
