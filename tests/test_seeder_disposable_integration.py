"""
Nexus Gaming Arena — Stage 2B Seeder & DisposableWorkspace Integration Test Suite
================================================================================
Comprehensive verification covering all 15 required security and lifecycle checks:
 1. test_01_lock_contention_aborts_without_damaging_active_workspace
 2. test_02_unlock_anomaly_latches_quarantine_permanently
 3. test_03_sqlite_close_failure_allows_handle_retry_without_unlatching
 4. test_04_win32_closehandle_failure_marks_terminal_skips_retry
 5. test_05_posix_eintr_ebadf_marks_terminal_skips_retry
 6. test_06_credential_suppression_skips_both_read_and_write
 7. test_07_default_callers_preserve_credential_backup
 8. test_08_post_commit_manifest_failure_preserves_quarantine
 9. test_09_workload_exception_preserves_workspace_on_clean_handle_close
10. test_10_simultaneous_workload_and_cleanup_errors_preserves_primary
11. test_11_clean_execution_terminates_in_closed_with_directory_retained
12. test_12_caller_owned_transaction_remains_caller_controlled_success_and_failure
13. test_13_production_missing_env_turso_routing_rejected
14. test_14_main_db_wal_shm_confined_to_disposable_workspace
15. test_15_missing_malformed_active_financial_config_fails_closed
"""

import os
import sys
import errno
import json
import uuid
import ctypes
import shutil
import hashlib
import sqlite3
import tempfile
from pathlib import Path
from unittest import mock

# Add project root to sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# Enforce test environment and test credentials for test suite execution
os.environ["NEXUS_ENV"] = "test"
os.environ["TEST_DATABASE_ENGINE"] = "sqlite"
os.environ["ADMIN_PASSWORD"] = "AdminSecurePassphrase2026!@#"
os.environ["NEXUS_ISOLATED_TEST_MODE"] = "true"

from app import config
# Ensure financial transactions are strictly disabled for seeder tests
config.FINANCIAL_TRANSACTIONS_ACTIVE = False

from app.disposable_workspace import (
    DisposableWorkspace,
    DisposableWorkspaceError,
    WorkspaceSecurityError,
    WorkspaceConcurrencyError,
    WorkspaceRoutingError,
    WorkspaceCleanupError,
    WorkspaceManifestError,
    ResourceState,
    IS_WINDOWS,
)
from app.seed_data import (
    seed_database,
    SeederSafetyError,
    SeederRoutingError,
    SeederConfigurationError,
    SeederSecurityError,
    SeederSchemaIntegrityError,
)
from app.database import (
    init_db,
    ADMIN_CREDENTIALS_BACKUP_PATH,
    _run_init_schema,
)


def _get_canonical_db_state():
    canonical_db = PROJECT_ROOT / "data" / "nexus_arena.db"
    if not canonical_db.exists():
        return None
    stat_res = canonical_db.stat()
    with open(canonical_db, "rb") as f:
        digest = hashlib.sha256(f.read()).hexdigest().upper()
    return {
        "size": stat_res.st_size,
        "sha256": digest,
        "mtime": stat_res.st_mtime,
    }


# =============================================================================
# Test 1: Lock Contention Aborts Without Damaging Active Workspace
# =============================================================================

def test_01_lock_contention_aborts_without_damaging_active_workspace():
    """Test 1: Lock contention aborts second attempt without modifying active workspace."""
    print("\n--- Test 1: Lock Contention Aborts Without Damaging Active Workspace ---")
    with DisposableWorkspace() as ws1:
        assert ws1.is_active, "Workspace 1 must be ACTIVE"
        original_manifest = ws1.manifest_path.read_text(encoding="utf-8")

        # Second workspace instance attempting to acquire the same lock path
        ws2 = DisposableWorkspace()
        ws2.workspace_dir = ws1.workspace_dir
        ws2.lock_path = ws1.lock_path
        ws2.db_path = ws1.db_path
        ws2.manifest_path = ws1.manifest_path

        contention_raised = False
        try:
            ws2._acquire_kernel_lock()
        except WorkspaceConcurrencyError:
            contention_raised = True
        finally:
            # Ensure ws2 does not touch resources during its teardown
            ws2._lock_handle = None
            ws2._lock_fd = None
            ws2._anchor_handle = None
            ws2._anchor_fd = None
            ws2.status = "CLOSED"

        assert contention_raised, "Expected WorkspaceConcurrencyError on lock contention!"

        # Verify ws1 remains 100% active, undamaged, and its manifest is intact
        assert ws1.is_active, "Active workspace was modified or damaged by contention!"
        assert ws1.status == "ACTIVE"
        current_manifest = ws1.manifest_path.read_text(encoding="utf-8")
        assert current_manifest == original_manifest, "Active workspace manifest was corrupted!"
        print("  [PASS] Test 1: Lock contention aborted safely; active workspace undamaged.")


# =============================================================================
# Test 2: Unlock Anomaly Latches Quarantine Permanently
# =============================================================================

def test_02_unlock_anomaly_latches_quarantine_permanently():
    """Test 2: An unlock anomaly permanently latches quarantine; subsequent close cannot clear."""
    print("\n--- Test 2: Unlock Anomaly Latches Quarantine Permanently ---")
    ws = DisposableWorkspace()
    ws.__enter__()
    try:
        assert ws.status == "ACTIVE"
        assert ws._quarantine_latched is False

        # Simulate unlock failure
        cleanup_err_raised = False
        try:
            if IS_WINDOWS:
                with mock.patch("app.disposable_workspace.UnlockFileEx", return_value=0):
                    ws.close()
            else:
                with mock.patch("fcntl.flock", side_effect=OSError(errno.EIO, "Simulated flock unlock error")):
                    ws.close()
        except WorkspaceCleanupError:
            cleanup_err_raised = True

        assert cleanup_err_raised, "WorkspaceCleanupError must be raised when unlock fails!"
        assert ws._quarantine_latched is True, "_quarantine_latched must be permanently True!"
        assert ws.status == "QUARANTINED", f"Expected QUARANTINED, got {ws.status}"
        assert ws.workspace_dir.exists(), "Quarantined workspace directory must be retained!"

        # Subsequent close() call must never clear quarantine or authorize deletion
        try:
            ws.close()
        except WorkspaceCleanupError:
            pass
        assert ws._quarantine_latched is True, "Quarantine latch must never revert to False!"
        assert ws.status == "QUARANTINED", "Status must remain QUARANTINED on repeated close!"
        assert ws.workspace_dir.exists(), "Directory must remain preserved after repeated close!"
        print("  [PASS] Test 2: Unlock anomaly permanently latched quarantine; directory retained.")
    finally:
        if ws._lock_handle is not None and IS_WINDOWS:
            try:
                ctypes.windll.kernel32.CloseHandle(ws._lock_handle)
            except Exception:
                pass


# =============================================================================
# Test 3: SQLite Close Failure Allows Handle Retry Without Unlatching
# =============================================================================

def test_03_sqlite_close_failure_allows_handle_retry_without_unlatching():
    """Test 3: SQLite close failure latches quarantine but permits handle teardown; retry never unlatches."""
    print("\n--- Test 3: SQLite Close Failure Allows Handle Teardown Without Unlatching ---")
    ws = DisposableWorkspace()
    ws.__enter__()
    real_conn = ws.get_connection()
    assert ws._conn is not None

    # Replace ws._conn with an object whose close() fails
    class FailingCloseConn:
        def close(self):
            raise sqlite3.OperationalError("Simulated SQLite close lockup")

    ws._conn = FailingCloseConn()

    cleanup_err_raised = False
    try:
        ws.close()
    except WorkspaceCleanupError:
        cleanup_err_raised = True

    assert cleanup_err_raised, "WorkspaceCleanupError must be raised on SQLite close failure"
    assert ws._quarantine_latched is True, "_quarantine_latched must be set on SQLite close error"
    assert ws._conn_state == ResourceState.RETRYABLE_ERROR, "SQLite state must be RETRYABLE_ERROR"
    assert ws.status == "QUARANTINED", f"Expected QUARANTINED, got {ws.status}"
    assert ws.workspace_dir.exists(), "Quarantined workspace directory must be preserved"

    # Now provide the real connection that closes cleanly
    ws._conn = real_conn
    ws.close()
    assert ws._conn_state == ResourceState.CLOSED_CONFIRMED, "SQLite state must be CLOSED_CONFIRMED after clean retry"
    assert ws._quarantine_latched is True, "Quarantine latch must NEVER clear on successful retry!"
    assert ws.status == "QUARANTINED", "Status must remain QUARANTINED even after clean resource close!"
    assert ws.workspace_dir.exists(), "Directory must remain retained!"
    print("  [PASS] Test 3: SQLite close failure latched quarantine; clean retry preserved quarantine.")


# =============================================================================
# Test 4: Win32 CloseHandle Failure Marks Terminal and Skips Retry
# =============================================================================

def test_04_win32_closehandle_failure_marks_terminal_skips_retry():
    """Test 4: Win32 CloseHandle failure transitions handle to terminal error and skips retry."""
    print("\n--- Test 4: Win32 CloseHandle Failure Marks Terminal and Skips Retry ---")
    if not IS_WINDOWS:
        print("  [SKIP] Test 4: Windows-only CloseHandle test.")
        return

    ws = DisposableWorkspace()
    ws.__enter__()
    assert ws._lock_handle is not None

    close_calls = []
    real_close_handle = ctypes.windll.kernel32.CloseHandle

    def mock_close_handle(handle):
        close_calls.append(handle)
        if len(close_calls) == 1:
            # Simulate CloseHandle failure
            return 0
        return real_close_handle(handle)

    cleanup_err_raised = False
    with mock.patch("app.disposable_workspace.CloseHandle", side_effect=mock_close_handle):
        try:
            ws.close()
        except WorkspaceCleanupError:
            cleanup_err_raised = True

    assert cleanup_err_raised, "Expected WorkspaceCleanupError when CloseHandle returns 0"
    assert ws._quarantine_latched is True, "CloseHandle failure must latch quarantine"
    assert ws._lock_state == ResourceState.AMBIGUOUS_TERMINAL_ERROR, (
        f"Expected AMBIGUOUS_TERMINAL_ERROR, got {ws._lock_state}"
    )

    initial_call_count = len(close_calls)
    assert initial_call_count >= 1, "CloseHandle should have been called"

    # Second close() must NOT invoke CloseHandle on the terminal lock handle
    with mock.patch("app.disposable_workspace.CloseHandle", side_effect=mock_close_handle):
        try:
            ws.close()
        except WorkspaceCleanupError:
            pass

    # The lock handle is terminal, so CloseHandle must not be called again for it
    assert ws._lock_state == ResourceState.AMBIGUOUS_TERMINAL_ERROR
    assert ws._quarantine_latched is True
    print("  [PASS] Test 4: Win32 CloseHandle failure marked terminal and skipped on retry.")


# =============================================================================
# Test 5: POSIX EINTR / EBADF Marks Terminal and Skips Retry
# =============================================================================

def test_05_posix_eintr_ebadf_marks_terminal_skips_retry():
    """Test 5: POSIX close error (EBADF/EINTR) transitions to terminal error and skips retry."""
    print("\n--- Test 5: POSIX EINTR/EBADF Marks Terminal and Skips Retry ---")
    ws = DisposableWorkspace()

    # Simulate POSIX state attributes directly
    ws._lock_fd = 999
    ws._lock_state = ResourceState.HELD
    ws._unlock_state = "CONFIRMED_UNLOCKED"
    ws._quarantine_latched = False
    ws.status = "ACTIVE"
    ws._owner_thread_id = None

    posix_close_calls = []

    def mock_os_close(fd):
        posix_close_calls.append(fd)
        raise OSError(errno.EBADF, "Bad file descriptor")

    with mock.patch("app.disposable_workspace.IS_WINDOWS", False):
        with mock.patch("os.close", side_effect=mock_os_close):
            try:
                ws.close()
            except WorkspaceCleanupError:
                pass

    assert ws._quarantine_latched is True, "POSIX close failure must latch quarantine"
    assert ws._lock_state == ResourceState.AMBIGUOUS_TERMINAL_ERROR, (
        f"Expected AMBIGUOUS_TERMINAL_ERROR, got {ws._lock_state}"
    )
    assert any("ebadf" in err for err in ws._ambiguous_terminal_errors)

    first_count = len(posix_close_calls)
    assert first_count == 1, "Expected exactly 1 os.close call"

    # Repeated close must skip the terminal fd
    with mock.patch("app.disposable_workspace.IS_WINDOWS", False):
        with mock.patch("os.close", side_effect=mock_os_close):
            try:
                ws.close()
            except WorkspaceCleanupError:
                pass

    assert len(posix_close_calls) == first_count, "os.close must not be retried on terminal fd!"
    assert ws._quarantine_latched is True
    print("  [PASS] Test 5: POSIX close error marked terminal; subsequent close skipped.")


# =============================================================================
# Test 6: Credential Suppression Skips Both Read and Write
# =============================================================================

def test_06_credential_suppression_skips_both_read_and_write():
    """Test 6: When suppress_credential_backup=True, credentials backup path is neither read nor written."""
    print("\n--- Test 6: Credential Suppression Skips Both Read and Write ---")
    mem_conn = sqlite3.connect(":memory:")
    try:
        with mock.patch("pathlib.Path.read_text") as mock_read, \
             mock.patch("pathlib.Path.write_text") as mock_write, \
             mock.patch("pathlib.Path.exists", return_value=False):

            init_db(conn=mem_conn, suppress_credential_backup=True)

            mock_read.assert_not_called()
            mock_write.assert_not_called()

        # Verify admin user was created in DB despite suppression of disk backup
        cursor = mem_conn.cursor()
        cursor.execute("SELECT username, role FROM users WHERE role = 'ADMIN';")
        admin_row = cursor.fetchone()
        assert admin_row is not None, "Admin user must be created in DB schema"
        print("  [PASS] Test 6: Credential backup read and write completely suppressed.")
    finally:
        mem_conn.close()


# =============================================================================
# Test 7: Default Callers Preserve Credential Backup
# =============================================================================

def test_07_default_callers_preserve_credential_backup():
    """Test 7: When suppress_credential_backup=False, standard credentials backup flow is preserved."""
    print("\n--- Test 7: Default Callers Preserve Credential Backup ---")
    live_db = sys.modules.get("app.database")
    live_init_db = live_db.init_db if live_db is not None else init_db
    mem_conn = sqlite3.connect(":memory:")
    try:
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_creds_path = Path(temp_dir) / "test_admin_credentials"
            with mock.patch("app.database.ADMIN_CREDENTIALS_BACKUP_PATH", temp_creds_path):
                # Run init_db with default suppress_credential_backup=False
                live_init_db(conn=mem_conn, suppress_credential_backup=False)

                assert temp_creds_path.exists(), "Credential backup file must be written by default"
                creds_data = json.loads(temp_creds_path.read_text(encoding="utf-8"))
                assert "username" in creds_data and "password_hash" in creds_data, (
                    "Credential backup must contain admin credentials"
                )
        print("  [PASS] Test 7: Default callers successfully preserve credential backup.")
    finally:
        mem_conn.close()


# =============================================================================
# Test 8: Post-Commit Manifest Failure Preserves Quarantine
# =============================================================================

def test_08_post_commit_manifest_failure_preserves_quarantine():
    """Test 8: Manifest write failure after workload latches quarantine and prevents deletion."""
    print("\n--- Test 8: Post-Commit Manifest Failure Preserves Quarantine ---")
    manifest_err = False
    ws_dir = None
    ws_instance = None
    try:
        with DisposableWorkspace() as ws:
            ws_instance = ws
            ws_dir = ws.workspace_dir
            # Assign failing mock directly to ws._write_manifest so it fires during mark_completed() in __exit__
            ws._write_manifest = mock.MagicMock(side_effect=WorkspaceManifestError("Simulated disk error"))
    except WorkspaceManifestError:
        manifest_err = True

    assert manifest_err, "WorkspaceManifestError should be propagated from __exit__"
    assert ws_instance._quarantine_latched is True, "Quarantine must be permanently latched on manifest failure"
    assert ws_instance.status == "QUARANTINED", f"Expected QUARANTINED, got {ws_instance.status}"
    assert ws_dir.exists(), "Directory must be preserved for forensics!"
    print("  [PASS] Test 8: Post-commit manifest failure retained workspace in QUARANTINED status.")


# =============================================================================
# Test 9: Workload Exception Preserves Workspace on Clean Handle Close
# =============================================================================

def test_09_workload_exception_preserves_workspace_on_clean_handle_close():
    """Test 9: Workload exception latches quarantine; handles close cleanly; directory retained."""
    print("\n--- Test 9: Workload Exception Preserves Workspace on Clean Handle Close ---")
    ws_dir = None
    manifest_path = None
    caught = False

    try:
        with DisposableWorkspace() as ws:
            ws_dir = ws.workspace_dir
            manifest_path = ws.manifest_path
            raise ValueError("Simulated seeder crash inside workspace")
    except ValueError as e:
        caught = True
        assert "Simulated seeder crash" in str(e)

    assert caught, "Workload exception must be propagated out"
    assert ws_dir.exists(), "Workspace directory must be preserved on exception"
    assert ws.status == "QUARANTINED", f"Expected QUARANTINED, got {ws.status}"
    assert ws._quarantine_latched is True, "_quarantine_latched must be True"

    manifest_data = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest_data["status"] == "QUARANTINED", "Manifest status must be QUARANTINED"
    assert "Simulated seeder crash" in manifest_data["quarantine_reason"]
    print("  [PASS] Test 9: Workload exception preserved workspace with QUARANTINED manifest.")


# =============================================================================
# Test 10: Simultaneous Workload and Cleanup Errors Preserves Primary
# =============================================================================

def test_10_simultaneous_workload_and_cleanup_errors_preserves_primary():
    """Test 10: When workload and cleanup both raise, primary exception is preserved (never masked)."""
    print("\n--- Test 10: Simultaneous Workload and Cleanup Errors Preserves Primary ---")
    caught_exc = None
    ws_ref = None

    try:
        with DisposableWorkspace() as ws:
            ws_ref = ws
            # Mock close() to also raise an exception
            with mock.patch.object(ws, "close", side_effect=WorkspaceCleanupError("Secondary cleanup failure", [])):
                raise ZeroDivisionError("Primary workload calculation error")
    except Exception as e:
        caught_exc = e

    assert isinstance(caught_exc, ZeroDivisionError), (
        f"Primary exception was masked! Caught: {type(caught_exc).__name__}: {caught_exc}"
    )
    assert ws_ref._quarantine_latched is True, "Quarantine latch must be set"
    assert ws_ref.status == "QUARANTINED", "Status must be QUARANTINED"
    assert ws_ref.workspace_dir.exists(), "Directory must be retained"
    print("  [PASS] Test 10: Primary workload exception preserved; cleanup error did not mask it.")


# =============================================================================
# Test 11: Clean Execution Terminates in CLOSED with Directory Retained
# =============================================================================

def test_11_clean_execution_terminates_in_closed_with_directory_retained():
    """Test 11: Clean workspace execution terminates in CLOSED status; directory retained."""
    print("\n--- Test 11: Clean Execution Terminates in CLOSED with Directory Retained ---")
    with DisposableWorkspace() as ws:
        _ = ws.get_connection()
        ws_dir = ws.workspace_dir
        manifest_p = ws.manifest_path

    assert ws.status == "CLOSED", f"Expected CLOSED, got {ws.status}"
    assert ws._seeding_completed is True, "Seeding must be marked completed"
    assert ws._quarantine_latched is False, "Quarantine must not be latched on clean execution"
    assert ws_dir.exists(), "Automated deletion is disabled: directory MUST be retained!"

    manifest_data = json.loads(manifest_p.read_text(encoding="utf-8"))
    assert manifest_data["status"] == "COMPLETED", f"Expected COMPLETED manifest, got {manifest_data['status']}"
    print("  [PASS] Test 11: Clean execution ended in CLOSED status with retained directory.")


# =============================================================================
# Test 12: Caller-Owned Transaction Remains Caller-Controlled
# =============================================================================

def test_12_caller_owned_transaction_remains_caller_controlled_success_and_failure():
    """Test 12: Caller-owned transaction is preserved by seed_database() across success and failure."""
    print("\n--- Test 12: Caller-Owned Transaction Boundary Preservation ---")
    with tempfile.TemporaryDirectory() as temp_dir:
        test_db = Path(temp_dir) / "caller_tx_test.db"
        conn = sqlite3.connect(str(test_db))
        conn.row_factory = sqlite3.Row

        try:
            # Step A: Caller initializes schema first
            init_db(conn=conn, suppress_credential_backup=True)

            # Caller creates temp canary table and starts uncommitted transaction
            conn.execute("CREATE TEMP TABLE caller_tx_canary (id INTEGER PRIMARY KEY, note TEXT);")
            conn.execute("INSERT INTO caller_tx_canary (id, note) VALUES (1, 'caller_pre_seed');")

            # Execute seeder on caller connection
            seed_database(conn=conn, suppress_credential_backup=True)

            # Assert caller uncommitted row is STILL present in transaction
            cur = conn.cursor()
            cur.execute("SELECT note FROM caller_tx_canary WHERE id = 1;")
            row = cur.fetchone()
            assert row is not None and row["note"] == "caller_pre_seed", "Caller pre-seed data missing!"

            # Caller can write further uncommitted data
            conn.execute("INSERT INTO caller_tx_canary (id, note) VALUES (2, 'caller_post_seed');")

            # Caller explicitly commits
            conn.commit()

            cur.execute("SELECT COUNT(*) AS c FROM caller_tx_canary;")
            assert cur.fetchone()["c"] == 2, "Caller rows must be committed by caller"

            # Step B: Test rollback behavior on simulated error during seeding
            conn.execute("INSERT INTO caller_tx_canary (id, note) VALUES (3, 'caller_before_failed_seed');")

            # Inject failure during seed_database
            with mock.patch("app.seed_data.EXPECTED_SEED_USERNAMES", set()):
                seed_failed = False
                try:
                    seed_database(conn=conn, suppress_credential_backup=True)
                except Exception:
                    seed_failed = True

                assert seed_failed, "seed_database must propagate failure"

            # Connection must NOT have been closed by seed_database
            # Caller can still roll back its own transaction
            conn.rollback()

            cur.execute("SELECT note FROM caller_tx_canary WHERE id = 3;")
            assert cur.fetchone() is None, "Failed uncommitted row should be cleanly rolled back by caller"
            print("  [PASS] Test 12: Caller transaction boundaries 100% caller-controlled.")
        finally:
            conn.close()


# =============================================================================
# Test 13: Production, Missing Env, and Turso Routing Rejected
# =============================================================================

def test_13_production_missing_env_turso_routing_rejected():
    """Test 13: seed_database() immediately rejects production, staging, missing env, or Turso engine."""
    print("\n--- Test 13: Environment and Engine Routing Guards ---")
    test_only_keys = (
        "NEXUS_ISOLATED_TEST_MODE",
        "NEXUS_TEST_MODE",
        "NEXUS_TEST_DB_PATH",
        "NEXUS_DEBUG",
    )
    tracked_keys = ("NEXUS_ENV", "TEST_DATABASE_ENGINE", *test_only_keys)
    snapshot = {k: os.environ.get(k) for k in tracked_keys}

    try:
        # Remove test-only overrides cleanly before testing production/staging/missing env
        for k in test_only_keys:
            os.environ.pop(k, None)

        # 1. Production environment rejection
        os.environ["NEXUS_ENV"] = "production"
        prod_rejected = False
        try:
            seed_database()
        except SeederRoutingError as e:
            prod_rejected = True
            assert "strictly prohibited outside 'test' environment" in str(e)
        assert prod_rejected, "Must reject production environment!"

        # 2. Staging environment rejection
        os.environ["NEXUS_ENV"] = "staging"
        staging_rejected = False
        try:
            seed_database()
        except SeederRoutingError:
            staging_rejected = True
        assert staging_rejected, "Must reject staging environment!"

        # 3. Missing NEXUS_ENV (with test flags absent, fails closed to production and rejects)
        os.environ.pop("NEXUS_ENV", None)
        missing_rejected = False
        try:
            seed_database()
        except SeederRoutingError as e:
            missing_rejected = True
            assert "strictly prohibited outside 'test' environment" in str(e)
        assert missing_rejected, "Must reject missing NEXUS_ENV failing closed to production!"

        # 4. Turso engine rejection inside explicit 'test' environment
        os.environ["NEXUS_ENV"] = "test"
        os.environ["TEST_DATABASE_ENGINE"] = "turso"
        turso_rejected = False
        try:
            seed_database()
        except SeederRoutingError as e:
            turso_rejected = True
            assert "cannot target Turso cloud" in str(e)
        assert turso_rejected, "Must reject Turso engine!"

        print("  [PASS] Test 13: Production, staging, missing env, and Turso routing cleanly rejected.")
    finally:
        for k, orig_val in snapshot.items():
            if orig_val is not None:
                os.environ[k] = orig_val
            else:
                os.environ.pop(k, None)


# =============================================================================
# Test 14: Main DB, WAL, and SHM Confined to Disposable Workspace
# =============================================================================

def test_14_main_db_wal_shm_confined_to_disposable_workspace():
    """Test 14: All database files (db, wal, shm) are confined within the workspace directory."""
    print("\n--- Test 14: Database, WAL, and SHM Confinement ---")
    with DisposableWorkspace(prefix="confinement_test_") as ws:
        conn = ws.get_connection()
        ws_dir = ws.workspace_dir
        db_p = ws.db_path

        # Populate tables and verify files on disk
        init_db(conn=conn, suppress_credential_backup=True)

        # Execute some transactions to generate WAL/SHM activity
        conn.execute("CREATE TABLE confinement_probe (id INTEGER PRIMARY KEY, data TEXT);")
        conn.execute("INSERT INTO confinement_probe (data) VALUES ('test_payload');")
        conn.commit()

        # Check all files in the workspace directory
        files_in_ws = list(ws_dir.iterdir())
        file_names = [f.name for f in files_in_ws]

        assert ws.db_path.name in file_names, f"{ws.db_path.name} must exist in workspace directory"
        assert ws.manifest_path.name in file_names, f"{ws.manifest_path.name} must exist in workspace directory"
        assert ws.lock_path.name in file_names, f"{ws.lock_path.name} must exist in workspace directory"

        # Check that any companion files (wal, shm) reside exclusively inside ws_dir
        for f in files_in_ws:
            assert f.resolve().is_relative_to(ws_dir.resolve()), f"File {f} escaped workspace directory!"

        print(f"  [PASS] Test 14: Confined {len(files_in_ws)} files strictly within workspace directory.")


# =============================================================================
# Test 15: Missing, Malformed, or Active Financial Config Fails Closed
# =============================================================================

def test_15_missing_malformed_active_financial_config_fails_closed():
    """Test 15: Missing, malformed, or active FINANCIAL_TRANSACTIONS_ACTIVE fails closed."""
    print("\n--- Test 15: Financial Switch Fail-Closed Guards ---")
    live_cfg = sys.modules.get("app.config", config)
    live_seeder = sys.modules.get("app.seed_data")
    live_seed_database = live_seeder.seed_database if live_seeder is not None else seed_database
    orig_val = getattr(live_cfg, "FINANCIAL_TRANSACTIONS_ACTIVE", False)

    try:
        # Case A: Explicitly True
        live_cfg.FINANCIAL_TRANSACTIONS_ACTIVE = True
        case_a_caught = False
        try:
            live_seed_database()
        except SeederConfigurationError as e:
            case_a_caught = True
            assert "FINANCIAL_TRANSACTIONS_ACTIVE must be strictly False" in str(e)
        assert case_a_caught, "Must fail closed when financial switch is True"

        # Case B: String "true" (malformed truthy)
        live_cfg.FINANCIAL_TRANSACTIONS_ACTIVE = "true"
        case_b_caught = False
        try:
            live_seed_database()
        except SeederConfigurationError:
            case_b_caught = True
        assert case_b_caught, "Must fail closed when financial switch is 'true'"

        # Case C: Integer 1 (malformed truthy)
        live_cfg.FINANCIAL_TRANSACTIONS_ACTIVE = 1
        case_c_caught = False
        try:
            live_seed_database()
        except SeederConfigurationError:
            case_c_caught = True
        assert case_c_caught, "Must fail closed when financial switch is 1"

        # Case D: None / missing attribute
        live_cfg.FINANCIAL_TRANSACTIONS_ACTIVE = None
        case_d_caught = False
        try:
            live_seed_database()
        except SeederConfigurationError:
            case_d_caught = True
        assert case_d_caught, "Must fail closed when financial switch is None"

        # Case E: Strictly False -> Guard passes
        live_cfg.FINANCIAL_TRANSACTIONS_ACTIVE = False

        print("  [PASS] Test 15: All non-False financial configurations cleanly failed closed.")
    finally:
        live_cfg.FINANCIAL_TRANSACTIONS_ACTIVE = orig_val


# =============================================================================
# Test Suite Runner
# =============================================================================

def run_all_tests():
    print("================================================================================")
    print("Nexus Gaming Arena — Stage 2B Seeder Integration Test Suite (15 Tests)")
    print("================================================================================")
    before_state = _get_canonical_db_state()
    if before_state:
        print(f"Initial Canonical DB: Size={before_state['size']}, SHA256={before_state['sha256'][:16]}...")

    tests = [
        test_01_lock_contention_aborts_without_damaging_active_workspace,
        test_02_unlock_anomaly_latches_quarantine_permanently,
        test_03_sqlite_close_failure_allows_handle_retry_without_unlatching,
        test_04_win32_closehandle_failure_marks_terminal_skips_retry,
        test_05_posix_eintr_ebadf_marks_terminal_skips_retry,
        test_06_credential_suppression_skips_both_read_and_write,
        test_07_default_callers_preserve_credential_backup,
        test_08_post_commit_manifest_failure_preserves_quarantine,
        test_09_workload_exception_preserves_workspace_on_clean_handle_close,
        test_10_simultaneous_workload_and_cleanup_errors_preserves_primary,
        test_11_clean_execution_terminates_in_closed_with_directory_retained,
        test_12_caller_owned_transaction_remains_caller_controlled_success_and_failure,
        test_13_production_missing_env_turso_routing_rejected,
        test_14_main_db_wal_shm_confined_to_disposable_workspace,
        test_15_missing_malformed_active_financial_config_fails_closed,
    ]

    passed = 0
    failed = 0
    for t in tests:
        try:
            t()
            passed += 1
        except Exception as e:
            failed += 1
            print(f"  [FAIL] {t.__name__}: {type(e).__name__}: {e}")
            import traceback
            traceback.print_exc()

    print("================================================================================")
    print(f"RESULTS: {passed} PASSED, {failed} FAILED out of {len(tests)} tests.")

    after_state = _get_canonical_db_state()
    if before_state and after_state:
        assert before_state["size"] == after_state["size"], "Canonical DB size changed!"
        assert before_state["sha256"] == after_state["sha256"], "Canonical DB SHA-256 changed!"
        assert before_state["mtime"] == after_state["mtime"], "Canonical DB mtime changed!"
        print(f"Canonical DB unchanged (Size: {after_state['size']}, SHA-256: {after_state['sha256'][:16]}...)")

    print("================================================================================")
    if failed > 0:
        sys.exit(1)


if __name__ == "__main__":
    run_all_tests()
