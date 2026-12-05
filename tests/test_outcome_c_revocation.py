import os
import sqlite3
import tempfile
from typing import Tuple, Dict, Any
from pathlib import Path

import pytest

# Helper to create minimal otp_codes table
def init_otp_table(conn: sqlite3.Connection):
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS otp_codes (
            challenge_id TEXT PRIMARY KEY,
            verified INTEGER NOT NULL
        )
        """
    )
    conn.commit()

# Custom connection subclass to count commits
class CountingConnection(sqlite3.Connection):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.commit_calls = 0
    def commit(self):
        self.commit_calls += 1
        super().commit()

# Fixture to set up isolated test environment
@pytest.fixture(scope="function")
def isolated_env(monkeypatch):
    import shutil, sys
    td = tempfile.TemporaryDirectory()
    db_path = os.path.join(td.name, "test_nexus_arena.db")
    # Set required env vars before any import that reads them
    monkeypatch.setenv("NEXUS_ENV", "test")
    monkeypatch.setenv("NEXUS_ISOLATED_TEST_MODE", "true")
    monkeypatch.setenv("NEXUS_TEST_DB_PATH", db_path)
    monkeypatch.setenv("NEXUS_DB_PATH", db_path)
    monkeypatch.setenv("TEST_DATABASE_ENGINE", "sqlite")
    # Force re-import of app.config so it reads the environment variables just set
    import importlib
    saved_modules = {
        mod: sys.modules[mod]
        for mod in ("app.config", "app.database", "app.main")
        if mod in sys.modules
    }
    for mod in ("app.config", "app.database", "app.main"):
        if mod in sys.modules:
            del sys.modules[mod]
    # Ensure the NexusGamingArena package root (which contains the 'app' package) is on PYTHONPATH
    project_root = Path(__file__).resolve().parents[1]
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))
    # Ensure a fresh import of get_db_connection after config is reloaded
    from app.database import get_db_connection  # noqa: F401
    # Import fresh configuration symbols after clearing cached modules
    import app.config as config_mod
    resolve_nexus_env = config_mod.resolve_nexus_env
    DB_PATH = config_mod.DB_PATH
    # Verify config resolves correctly and points to our temporary DB
    assert resolve_nexus_env() == "test"
    assert Path(DB_PATH) == Path(db_path)
    # Safety: temporary DB must be outside the project's data directory
    data_dir = project_root / "data"
    assert data_dir not in Path(db_path).parents, "Temporary DB should not be inside project data/"
    # Preserve original sys.path to restore after test
    original_syspath = list(sys.path)
    try:
        yield db_path
    finally:
        app_pkg = sys.modules.get("app")
        for mod in ("app.config", "app.database", "app.main"):
            attr = mod.split(".", 1)[1]
            if mod in saved_modules:
                sys.modules[mod] = saved_modules[mod]
                if app_pkg is not None:
                    setattr(app_pkg, attr, saved_modules[mod])
            else:
                if mod in sys.modules:
                    del sys.modules[mod]
                if app_pkg is not None and hasattr(app_pkg, attr):
                    delattr(app_pkg, attr)
        sys.path = original_syspath
        td.cleanup()

# Utility to create a connection using CountingConnection
def get_counting_connection(db_path: str) -> Tuple[CountingConnection, sqlite3.Cursor]:
    conn = CountingConnection(db_path)
    conn.execute("PRAGMA journal_mode=WAL;")
    cur = conn.cursor()
    init_otp_table(conn)
    return conn, cur

# Test scenarios
@pytest.mark.parametrize(
    "verified_initial, expected_revoked, expect_commit_calls, commit_side_effect",
    [
        # CASE1: verified=0, commit succeeds
        (0, True, 1, None),
        # CASE2: already revoked (verified=-1), commit succeeds but should still report revocation_confirmed=True
        (-1, True, 1, None),
        # CASE3: consumed OTP (verified=2), should not be revoked
        (2, False, 1, None),
        # CASE4: missing OTP (row does not exist)
        (None, False, 1, None),
        # CASE5: commit failure injected – commit fails, revocation not confirmed
        (0, False, 0, RuntimeError("COMMIT_PATCH_TEST")),
    ],
)
def test_handle_outcome_c_revocation(isolated_env, verified_initial, expected_revoked, expect_commit_calls, commit_side_effect, monkeypatch):
    db_path = isolated_env
    conn, cur = get_counting_connection(db_path)
    # Reset commit counter to ignore the initial table creation commit
    conn.commit_calls = 0
    challenge_id = "test-challenge"
    try:
        if verified_initial is not None:
            cur.execute(
                "INSERT INTO otp_codes (challenge_id, verified) VALUES (?, ?)",
                (challenge_id, verified_initial),
            )
            conn.commit()
            # Reset commit counter to ignore setup commits
            conn.commit_calls = 0
        # Inject commit failure if requested
        if commit_side_effect is not None:
            original_commit = conn.commit
            def failing_commit():
                raise commit_side_effect
            conn.commit = failing_commit
        # Import helper after env is ready
        from app.main import _handle_outcome_c_revocation
        # Patch get_db_connection to capture the actual DB file used for Connection 3 (fallback) when it is invoked
        import app.main as main_mod
        captured_path = None
        original_get_db = main_mod.get_db_connection
        def spy_get_db_connection():
            nonlocal captured_path
            conn = original_get_db()
            cur = conn.cursor()
            cur.execute("PRAGMA database_list;")
            row = cur.fetchone()
            # row[2] holds the absolute path to the main DB file
            captured_path = Path(row[2]).resolve()
            return conn
        monkeypatch.setattr(main_mod, "get_db_connection", spy_get_db_connection)
        # Run the helper
        outcome, details = _handle_outcome_c_revocation(
            recon_conn=conn,
            recon_cur=cur,
            challenge_id=challenge_id,
            correlation_id="test-corr",
            reason="unit-test",
        )
        # If the fallback (Connection 3) was exercised, ensure it pointed at the current temporary DB
        if commit_side_effect is not None:
            assert captured_path == Path(db_path)

        assert outcome == "OUTCOME_C"
        assert details["revocation_confirmed"] == expected_revoked
        # Verify commit call count (use the counting attribute when not monkey‑patched)
        if commit_side_effect is None:
            assert conn.commit_calls == expect_commit_calls
        else:
            # When commit is patched, our counter is not incremented; we still expect one attempt
            assert conn.commit_calls == 0
    finally:
        # Ensure the connection and cursor are closed before the temporary directory cleanup
        cur.close()
        conn.close()


# NEW TEST: Commit persists then raises – forces fallback but should confirm revocation


# Additional test for read‑back failure (CASE6)
def test_read_back_failure(isolated_env, monkeypatch):
    db_path = isolated_env
    conn, cur = get_counting_connection(db_path)
    # Reset commit counter to ignore the initial table creation commit
    conn.commit_calls = 0
    challenge_id = "test-challenge"
    try:
        cur.execute(
            "INSERT INTO otp_codes (challenge_id, verified) VALUES (?, ?)",
            (challenge_id, 0),
        )
        conn.commit()
        # Inject commit failure to force commit_failed path
        original_commit = conn.commit
        def failing_commit():
            raise RuntimeError("COMMIT_INJECTED_FOR_CASE6")
        conn.commit = failing_commit
        # Monkey‑patch get_db_connection used for independent verification to raise
        import app.main as main_module
        def raise_readback():
            raise RuntimeError("READBACK_FAIL")
        monkeypatch.setattr(main_module, "get_db_connection", raise_readback)
        from app.main import _handle_outcome_c_revocation
        # Run helper – commit will fail, independent verification will be attempted and raise
        outcome, details = _handle_outcome_c_revocation(
            recon_conn=conn,
            recon_cur=cur,
            challenge_id=challenge_id,
            correlation_id="test-corr",
            reason="unit-test",
        )
        assert outcome == "OUTCOME_C"
        # Because commit failed and independent verification raised, revocation_confirmed must be False
        assert details["revocation_confirmed"] is False
    finally:
        conn.close()


def test_r5932n_outcome_c_revocation_preserves_rw_write_path(isolated_env, monkeypatch):
    """Confirms Batch 2 RO migration leaves _handle_outcome_c_revocation RW write path intact."""
    db_path = isolated_env
    conn, cur = get_counting_connection(db_path)
    challenge_id = "r5932n-outcome-c-rw"
    try:
        cur.execute("INSERT INTO otp_codes (challenge_id, verified) VALUES (?, 0)", (challenge_id,))
        conn.commit()
        import app.main as main_module
        monkeypatch.setattr(
            main_module,
            "get_readonly_app_db_connection",
            lambda *a, **kw: (_ for _ in ()).throw(AssertionError("OTP revocation write must not use RO connection")),
        )
        outcome, details = main_module._handle_outcome_c_revocation(
            recon_conn=conn,
            recon_cur=cur,
            challenge_id=challenge_id,
            correlation_id="r5932n-corr",
            reason="rw-preservation-check",
        )
        assert outcome == "OUTCOME_C"
        assert details["revocation_confirmed"] is True
        row = cur.execute("SELECT verified FROM otp_codes WHERE challenge_id = ?", (challenge_id,)).fetchone()
        assert row is not None and row[0] == -1
    finally:
        cur.close()
        conn.close()


# NEW TEST: Commit persists then raises – forces fallback but should confirm revocation

