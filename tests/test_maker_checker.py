"""
Nexus Gaming Arena - Maker-Checker Governance & Financial Lock Regression Test Suite
Tests:
1. Maker-Checker Lifecycle (Request, Approve, Reject, Cancel, Execute)
2. Governance Reviewer Eligibility (Active assignment, department matching, authority level, revocation)
3. Anti-Self-Approval and Anti-Self-Execution enforcement (API + DB trigger)
4. Fresh 2FA Verification enforcement on approval and execution
5. Expiry and Idempotency enforcement
6. Atomic Execution and Reviewer Metadata Immutability (Tamper rejection)
7. Financial Lock Enforcement (ADMIN_GRANT, ADMIN_DEDUCTION, COMPENSATING_REVERSAL, TOURNAMENT_REFUND)
8. Gameplay Reward Compatibility (DAILY_CHECKIN_REWARD, QUEST_REWARD, REFERRAL_BONUS)
9. Purge Script Canonical Protection and Disposable DB Verification
"""

import os
import sys
import uuid
import json
import sqlite3
import tempfile
import pytest
from unittest.mock import patch
from fastapi.testclient import TestClient
from datetime import datetime, timezone, timedelta

# Ensure workspace root is in sys.path
WORKSPACE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if WORKSPACE_DIR not in sys.path:
    sys.path.insert(0, WORKSPACE_DIR)

from app.coin_ledger import (
    record_coin_transaction,
    CoinLedgerError,
    CoinLedgerValidationError,
    APPROVED_COIN_EVENT_TYPES,
    NON_FINANCIAL_GAMEPLAY_EVENT_TYPES
)
from app.ledger import (
    record_transaction,
    MonetaryOperationsLockedError,
    MONETARY_LEDGER_CATEGORIES
)
from app.config import FINANCIAL_TRANSACTIONS_ACTIVE
from app.database import _run_phase2c_milestone1_schema
from scripts.purge_demo_data import verify_disposable_test_database, CANONICAL_DB_PATH


@pytest.fixture
def disposable_db():
    """Provides a fresh, isolated temporary database in tempfile.gettempdir()."""
    temp_dir = tempfile.gettempdir()
    db_file = os.path.join(temp_dir, f"test_nga_gov_{uuid.uuid4().hex[:8]}.db")
    conn = sqlite3.connect(db_file)
    conn.row_factory = sqlite3.Row
    c = conn.cursor()

    # Core user schema
    c.execute("""
    CREATE TABLE users (
        id TEXT PRIMARY KEY,
        username TEXT UNIQUE NOT NULL,
        role TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'ACTIVE',
        two_factor_enabled INTEGER NOT NULL DEFAULT 1,
        nexus_coins INTEGER NOT NULL DEFAULT 1000
    );
    """)

    c.execute("""
    CREATE TABLE user_two_factor_secrets (
        id TEXT PRIMARY KEY,
        user_id TEXT UNIQUE NOT NULL,
        encrypted_totp_secret TEXT NOT NULL,
        backup_codes TEXT,
        updated_at TEXT NOT NULL
    );
    """)

    c.execute("""
    CREATE TABLE accounts (
        id TEXT PRIMARY KEY,
        user_id TEXT,
        account_type TEXT NOT NULL,
        currency TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
    """)

    c.execute("""
    CREATE TABLE ledger_entries (
        id TEXT PRIMARY KEY,
        transaction_id TEXT NOT NULL,
        debit_account_id TEXT NOT NULL,
        credit_account_id TEXT NOT NULL,
        amount_cents INTEGER NOT NULL,
        category TEXT NOT NULL,
        idempotency_key TEXT UNIQUE NOT NULL,
        description TEXT,
        created_at TEXT NOT NULL
    );
    """)

    c.execute("""
    CREATE TRIGGER IF NOT EXISTS trg_ledger_entries_no_update
    BEFORE UPDATE ON ledger_entries
    BEGIN
        SELECT RAISE(ABORT, 'IMMUTABILITY VIOLATION: Double-entry ledger_entries cannot be modified.');
    END;
    """)

    c.execute("""
    CREATE TRIGGER IF NOT EXISTS trg_ledger_entries_no_delete
    BEFORE DELETE ON ledger_entries
    BEGIN
        SELECT RAISE(ABORT, 'IMMUTABILITY VIOLATION: Double-entry ledger_entries cannot be deleted.');
    END;
    """)

    c.execute("""
    CREATE TABLE IF NOT EXISTS audit_logs (
        id TEXT PRIMARY KEY,
        user_id TEXT,
        action TEXT NOT NULL,
        ip_address TEXT,
        details TEXT,
        created_at TEXT NOT NULL
    );
    """)

    c.execute("""
    CREATE TRIGGER IF NOT EXISTS trg_audit_logs_no_update
    BEFORE UPDATE ON audit_logs
    BEGIN
        SELECT RAISE(ABORT, 'IMMUTABILITY VIOLATION: Settled audit_logs rows cannot be modified.');
    END;
    """)

    c.execute("""
    CREATE TRIGGER IF NOT EXISTS trg_audit_logs_no_delete
    BEFORE DELETE ON audit_logs
    BEGIN
        SELECT RAISE(ABORT, 'IMMUTABILITY VIOLATION: Settled audit_logs rows cannot be deleted.');
    END;
    """)

    c.execute("""
    CREATE TABLE coin_ledger_entries (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        entry_type TEXT NOT NULL,
        amount INTEGER NOT NULL,
        balance_before INTEGER NOT NULL,
        balance_after INTEGER NOT NULL,
        event_type TEXT NOT NULL,
        idempotency_key TEXT UNIQUE NOT NULL,
        description TEXT,
        reference_id TEXT,
        reverses_entry_id TEXT,
        actor_id TEXT,
        reason TEXT,
        created_at TEXT NOT NULL
    );
    """)

    # Initialize Phase 2C schema (sensitive_action_requests, governance_reviewers, and triggers)
    _run_phase2c_milestone1_schema(c)
    conn.commit()

    yield conn, db_file

    conn.close()
    if os.path.exists(db_file):
        try:
            os.remove(db_file)
        except Exception:
            pass


def test_safety_canonical_db_unmodified():
    """Confirms canonical production database is untouched and has correct hash."""
    import hashlib
    assert os.path.exists(CANONICAL_DB_PATH), "Canonical database must exist"
    h = hashlib.sha256()
    with open(CANONICAL_DB_PATH, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    actual_hash = h.hexdigest().upper()
    expected_hash = "6E6FF75D4AFD3B303C76BFCD1B13C91D932FB6CA7BB058F7FAFF2DC8FCBF53A4"
    assert actual_hash == expected_hash, f"Canonical DB hash altered! Expected {expected_hash}, got {actual_hash}"


def test_financial_lock_default_state():
    """Confirms FINANCIAL_TRANSACTIONS_ACTIVE defaults strictly to False."""
    assert not FINANCIAL_TRANSACTIONS_ACTIVE, "Financial transactions must default to False in test/dev environments."


def test_coin_ledger_financial_lock(disposable_db):
    """Verifies coin operations are correctly bifurcated by financial kill switch."""
    conn, _ = disposable_db
    c = conn.cursor()
    c.execute("INSERT INTO users VALUES ('u_player', 'gamer1', 'USER', 'ACTIVE', 0, 1000);")
    conn.commit()

    # 1. Non-financial gameplay rewards must succeed
    for non_fin_event in ("DAILY_CHECKIN_REWARD", "QUEST_REWARD", "REFERRAL_BONUS_REFEREE", "REFERRAL_BONUS_REFERRER", "REWARD_REDEMPTION"):
        tx = record_coin_transaction(
            user_id="u_player",
            entry_type="CREDIT" if "REWARD" in non_fin_event or "BONUS" in non_fin_event else "DEBIT",
            amount=50,
            event_type=non_fin_event,
            idempotency_key=f"idem_{non_fin_event}_{uuid.uuid4().hex[:6]}",
            conn=conn
        )
        assert tx is not None
        assert "balance_after" in tx

    # 2. Financially linked and compensatory operations must fail closed
    financial_events = ["ADMIN_GRANT", "ADMIN_DEDUCTION", "COMPENSATING_REVERSAL", "TOURNAMENT_REFUND", "COIN_PACK_PURCHASE"]
    for fin_event in financial_events:
        with pytest.raises(CoinLedgerError) as exc_info:
            record_coin_transaction(
                user_id="u_player",
                entry_type="CREDIT" if fin_event != "ADMIN_DEDUCTION" else "DEBIT",
                amount=100,
                event_type=fin_event,
                idempotency_key=f"idem_{fin_event}_{uuid.uuid4().hex[:6]}",
                conn=conn
            )
        assert "disabled while financial transactions are locked" in str(exc_info.value)

    # 3. Unknown or unclassified events must fail closed
    with pytest.raises(CoinLedgerError) as exc_info:
        record_coin_transaction(
            user_id="u_player",
            entry_type="CREDIT",
            amount=100,
            event_type="UNCLASSIFIED_CUSTOM_EVENT",
            idempotency_key=f"idem_unclass_{uuid.uuid4().hex[:6]}",
            conn=conn
        )
    assert "disabled while financial transactions are locked" in str(exc_info.value)


def test_fiat_ledger_financial_lock(disposable_db):
    """Verifies double-entry fiat ledger fails closed when lock is active."""
    conn, _ = disposable_db
    c = conn.cursor()
    c.execute("INSERT INTO accounts VALUES ('acc_user', 'u_player', 'USER_WALLET', 'USD', '2026-01-01');")
    c.execute("INSERT INTO accounts VALUES ('acc_escrow', 'SYSTEM', 'ESCROW', 'USD', '2026-01-01');")
    conn.commit()

    for category in MONETARY_LEDGER_CATEGORIES:
        with pytest.raises(MonetaryOperationsLockedError) as exc_info:
            record_transaction(
                debit_account_id="acc_escrow",
                credit_account_id="acc_user",
                amount_cents=500,
                category=category,
                idempotency_key=f"idem_fiat_{category}_{uuid.uuid4().hex[:6]}",
                conn=conn
            )
        assert "disabled pending regulatory and legal review" in str(exc_info.value)


def test_maker_checker_full_lifecycle(disposable_db):
    """Tests normal Maker-Checker submission, approval, and execution in DB."""
    conn, _ = disposable_db
    c = conn.cursor()
    c.execute("INSERT INTO users VALUES ('u_maker', 'maker', 'ADMIN', 'ACTIVE', 1, 1000);")
    c.execute("INSERT INTO users VALUES ('u_checker', 'checker', 'ADMIN', 'ACTIVE', 1, 1000);")
    c.execute("INSERT INTO users VALUES ('u_target', 'target', 'USER', 'ACTIVE', 0, 1000);")

    now = datetime.now(timezone.utc).isoformat()
    exp = (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat()
    req_id = str(uuid.uuid4())

    # Step 1: Submission (PENDING)
    c.execute("""
    INSERT INTO sensitive_action_requests (
        id, action_type, department_key, requested_by_user_id, requested_by_level,
        target_user_id, amount_coins, payload_json, reason, idempotency_key,
        status, created_at, expires_at, updated_at
    ) VALUES (?, 'ACCOUNT_SUSPENSION', 'CUSTOMER_SUPPORT', 'u_maker', 2, 'u_target', NULL, '{}', 'Terms violation suspension', 'idem_susp_1', 'PENDING', ?, ?, ?);
    """, (req_id, now, exp, now))
    conn.commit()

    # Step 2: Approval by distinct checker (APPROVED)
    c.execute("""
    UPDATE sensitive_action_requests
    SET status = 'APPROVED', reviewed_by_user_id = 'u_checker', reviewed_at = ?, updated_at = ?
    WHERE id = ?;
    """, (now, now, req_id))
    conn.commit()

    # Step 3: Execution by distinct executor (EXECUTED)
    c.execute("UPDATE users SET status = 'SUSPENDED' WHERE id = 'u_target';")
    c.execute("""
    UPDATE sensitive_action_requests
    SET status = 'EXECUTED', executed_at = ?, updated_at = ?
    WHERE id = ?;
    """, (now, now, req_id))
    conn.commit()

    # Verify final state
    c.execute("SELECT * FROM sensitive_action_requests WHERE id = ?", (req_id,))
    row = c.fetchone()
    assert row["status"] == "EXECUTED"
    assert row["reviewed_by_user_id"] == "u_checker"
    assert row["executed_at"] is not None

    c.execute("SELECT status FROM users WHERE id = 'u_target';")
    assert c.fetchone()["status"] == "SUSPENDED"


def test_maker_checker_anti_self_approval(disposable_db):
    """Verifies that DB trigger and application reject self-approval."""
    conn, _ = disposable_db
    c = conn.cursor()
    c.execute("INSERT INTO users VALUES ('u_maker', 'maker', 'ADMIN', 'ACTIVE', 1, 1000);")
    c.execute("INSERT INTO users VALUES ('u_target', 'target', 'USER', 'ACTIVE', 0, 1000);")

    now = datetime.now(timezone.utc).isoformat()
    exp = (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat()
    req_id = str(uuid.uuid4())

    c.execute("""
    INSERT INTO sensitive_action_requests (
        id, action_type, department_key, requested_by_user_id, requested_by_level,
        target_user_id, payload_json, reason, idempotency_key, status, created_at, expires_at, updated_at
    ) VALUES (?, 'ACCOUNT_BAN', 'COMMUNITY_MOD', 'u_maker', 1, 'u_target', '{}', 'Severe misconduct ban', 'idem_ban_1', 'PENDING', ?, ?, ?);
    """, (req_id, now, exp, now))
    conn.commit()

    # Self approval attempt (reviewed_by_user_id == requested_by_user_id) MUST be aborted by trigger
    with pytest.raises((sqlite3.IntegrityError, sqlite3.OperationalError)) as exc_info:
        c.execute("""
        UPDATE sensitive_action_requests
        SET status = 'APPROVED', reviewed_by_user_id = 'u_maker', reviewed_at = ?, updated_at = ?
        WHERE id = ?;
        """, (now, now, req_id))
    assert "Self-approval violation" in str(exc_info.value)


def test_direct_execution_blocked(disposable_db):
    """Verifies that PENDING -> EXECUTED direct transition is strictly rejected."""
    conn, _ = disposable_db
    c = conn.cursor()
    c.execute("INSERT INTO users VALUES ('u_maker', 'maker', 'ADMIN', 'ACTIVE', 1, 1000);")
    c.execute("INSERT INTO users VALUES ('u_target', 'target', 'USER', 'ACTIVE', 0, 1000);")

    now = datetime.now(timezone.utc).isoformat()
    exp = (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat()
    req_id = str(uuid.uuid4())

    c.execute("""
    INSERT INTO sensitive_action_requests (
        id, action_type, department_key, requested_by_user_id, requested_by_level,
        target_user_id, payload_json, reason, idempotency_key, status, created_at, expires_at, updated_at
    ) VALUES (?, 'ACCOUNT_BAN', 'COMMUNITY_MOD', 'u_maker', 1, 'u_target', '{}', 'Severe misconduct ban', 'idem_direct_1', 'PENDING', ?, ?, ?);
    """, (req_id, now, exp, now))
    conn.commit()

    with pytest.raises((sqlite3.IntegrityError, sqlite3.OperationalError)) as exc_info:
        c.execute("""
        UPDATE sensitive_action_requests
        SET status = 'EXECUTED', executed_at = ?, updated_at = ?
        WHERE id = ?;
        """, (now, now, req_id))
    assert "PENDING requests cannot be directly EXECUTED" in str(exc_info.value)


def test_reviewer_tamper_on_execution_blocked(disposable_db):
    """Verifies that reviewer identity cannot be altered during execution."""
    conn, _ = disposable_db
    c = conn.cursor()
    c.execute("INSERT INTO users VALUES ('u_maker', 'maker', 'ADMIN', 'ACTIVE', 1, 1000);")
    c.execute("INSERT INTO users VALUES ('u_checker1', 'checker1', 'ADMIN', 'ACTIVE', 1, 1000);")
    c.execute("INSERT INTO users VALUES ('u_checker2', 'checker2', 'ADMIN', 'ACTIVE', 1, 1000);")
    c.execute("INSERT INTO users VALUES ('u_target', 'target', 'USER', 'ACTIVE', 0, 1000);")

    now = datetime.now(timezone.utc).isoformat()
    exp = (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat()
    req_id = str(uuid.uuid4())

    c.execute("""
    INSERT INTO sensitive_action_requests (
        id, action_type, department_key, requested_by_user_id, requested_by_level,
        target_user_id, payload_json, reason, idempotency_key, status, created_at, expires_at, updated_at
    ) VALUES (?, 'ACCOUNT_BAN', 'COMMUNITY_MOD', 'u_maker', 1, 'u_target', '{}', 'Severe misconduct ban', 'idem_tamper_1', 'PENDING', ?, ?, ?);
    """, (req_id, now, exp, now))
    conn.commit()

    # Valid approval by checker1
    c.execute("""
    UPDATE sensitive_action_requests
    SET status = 'APPROVED', reviewed_by_user_id = 'u_checker1', reviewed_at = ?, updated_at = ?
    WHERE id = ?;
    """, (now, now, req_id))
    conn.commit()

    # Execution attempting to replace checker1 with checker2 MUST fail
    with pytest.raises((sqlite3.IntegrityError, sqlite3.OperationalError)) as exc_info:
        c.execute("""
        UPDATE sensitive_action_requests
        SET status = 'EXECUTED', reviewed_by_user_id = 'u_checker2', executed_at = ?, updated_at = ?
        WHERE id = ?;
        """, (now, now, req_id))
    assert "Tamper detected" in str(exc_info.value)


def test_terminal_state_immutability(disposable_db):
    """Verifies terminal records (EXECUTED, REJECTED, CANCELLED, EXPIRED) reject updates and deletes."""
    conn, _ = disposable_db
    c = conn.cursor()
    c.execute("INSERT INTO users VALUES ('u_maker', 'maker', 'ADMIN', 'ACTIVE', 1, 1000);")
    c.execute("INSERT INTO users VALUES ('u_checker', 'checker', 'ADMIN', 'ACTIVE', 1, 1000);")

    now = datetime.now(timezone.utc).isoformat()
    exp = (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat()

    # Test each terminal state
    for term_status in ('REJECTED', 'CANCELLED', 'EXPIRED'):
        req_id = str(uuid.uuid4())
        c.execute("""
        INSERT INTO sensitive_action_requests (
            id, action_type, department_key, requested_by_user_id, requested_by_level,
            target_user_id, payload_json, reason, idempotency_key, status, created_at, expires_at, updated_at
        ) VALUES (?, 'ACCOUNT_UNBAN', 'COMMUNITY_MOD', 'u_maker', 1, 'u_maker', '{}', 'Unban request', ?, 'PENDING', ?, ?, ?);
        """, (req_id, f"idem_{term_status}", now, exp, now))
        conn.commit()

        if term_status == 'REJECTED':
            c.execute("UPDATE sensitive_action_requests SET status = 'REJECTED', reviewed_by_user_id = 'u_checker', reviewed_at = ?, updated_at = ? WHERE id = ?;", (now, now, req_id))
        elif term_status == 'CANCELLED':
            c.execute("UPDATE sensitive_action_requests SET status = 'CANCELLED', updated_at = ? WHERE id = ?;", (now, req_id))
        elif term_status == 'EXPIRED':
            c.execute("UPDATE sensitive_action_requests SET status = 'EXPIRED', updated_at = ? WHERE id = ?;", (now, req_id))
        conn.commit()

        # Update MUST fail
        with pytest.raises((sqlite3.IntegrityError, sqlite3.OperationalError)) as exc_info:
            c.execute("UPDATE sensitive_action_requests SET updated_at = ? WHERE id = ?;", (now, req_id))
        assert "Terminal sensitive_action_requests cannot be updated" in str(exc_info.value)

        # Delete MUST fail
        with pytest.raises((sqlite3.IntegrityError, sqlite3.OperationalError)) as exc_info:
            c.execute("DELETE FROM sensitive_action_requests WHERE id = ?;", (req_id,))
        assert "sensitive_action_requests rows cannot be deleted" in str(exc_info.value)


def test_purge_protection_fails_closed():
    """Verifies that purge script fails closed on canonical and non-temp databases."""
    conn_canonical = sqlite3.connect(CANONICAL_DB_PATH)
    try:
        with pytest.raises(RuntimeError) as exc_info:
            verify_disposable_test_database(conn_canonical)
        assert "Attempted to run demo purge on CANONICAL production database" in str(exc_info.value)
    finally:
        conn_canonical.close()

    conn_mem = sqlite3.connect(":memory:")
    try:
        with pytest.raises(RuntimeError) as exc_info:
            verify_disposable_test_database(conn_mem)
        assert "Could not determine database path" in str(exc_info.value)
    finally:
        conn_mem.close()


from fastapi.testclient import TestClient
from app.main import app, get_current_user, require_admin_or_coadmin


def test_api_maker_checker_endpoints(disposable_db):
    """Tests the full FastAPI Maker-Checker endpoint suite using FastAPI TestClient."""
    conn, db_file = disposable_db
    c = conn.cursor()

    # Create test accounts
    c.execute("INSERT INTO users VALUES ('api_maker', 'apimaker', 'ADMIN', 'ACTIVE', 1, 1000);")
    c.execute("INSERT INTO users VALUES ('api_checker', 'apichecker', 'ADMIN', 'ACTIVE', 1, 1000);")
    c.execute("INSERT INTO users VALUES ('api_unassigned', 'apiunassigned', 'ADMIN', 'ACTIVE', 1, 1000);")
    c.execute("INSERT INTO users VALUES ('api_target', 'apitarget', 'USER', 'ACTIVE', 0, 1000);")

    # Set up 2FA secrets for maker and checker
    from app.security import encrypt_envelope
    enc_sec = encrypt_envelope('JBSWY3DPEHPK3PXP')
    now_iso = datetime.now(timezone.utc).isoformat()
    c.execute("""
    INSERT INTO user_two_factor_secrets (id, user_id, encrypted_totp_secret, backup_codes, updated_at) VALUES
    ('sec_maker', 'api_maker', ?, '[]', ?),
    ('sec_checker', 'api_checker', ?, '[]', ?),
    ('sec_unassigned', 'api_unassigned', ?, '[]', ?);
    """, (enc_sec, now_iso, enc_sec, now_iso, enc_sec, now_iso))

    # Assign api_checker as governance reviewer for CUSTOMER_SUPPORT
    now_iso = datetime.now(timezone.utc).isoformat()
    c.execute("""
    INSERT INTO governance_reviewers (user_id, department_key, authority_level, is_active, assigned_by, assigned_at)
    VALUES ('api_checker', 'CUSTOMER_SUPPORT', 1, 1, 'api_maker', ?);
    """, (now_iso,))
    conn.commit()

    # Monkey-patch get_db_connection to return this disposable db
    from unittest.mock import patch
    import pyotp

    totp = pyotp.TOTP('JBSWY3DPEHPK3PXP')
    valid_code = totp.now()

    def get_test_conn():
        t_conn = sqlite3.connect(db_file)
        t_conn.row_factory = sqlite3.Row
        return t_conn

    with patch("app.main.get_db_connection", side_effect=get_test_conn), \
         patch("app.database.get_db_connection", side_effect=get_test_conn):

        client = TestClient(app)

        # Helper to simulate logged-in user
        maker_user = {"id": "api_maker", "username": "apimaker", "role": "ADMIN", "status": "ACTIVE", "two_factor_enabled": 1}
        checker_user = {"id": "api_checker", "username": "apichecker", "role": "ADMIN", "status": "ACTIVE", "two_factor_enabled": 1}
        unassigned_user = {"id": "api_unassigned", "username": "apiunassigned", "role": "ADMIN", "status": "ACTIVE", "two_factor_enabled": 1}

        # 1. Maker submits a request
        app.dependency_overrides[get_current_user] = lambda: maker_user
        app.dependency_overrides[require_admin_or_coadmin] = lambda: maker_user

        resp = client.post("/api/governance/requests", json={
            "action_type": "ACCOUNT_SUSPENSION",
            "department_key": "CUSTOMER_SUPPORT",
            "target_user_id": "api_target",
            "reason": "Test suspension via API endpoint",
            "idempotency_key": "idem_api_test_1",
            "requested_by_level": 2
        })
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["status"] == "SUCCESS"
        req_id = data["request_id"]

        # 2. Self-approval attempt by maker must return 403
        resp_self = client.post(f"/api/governance/requests/{req_id}/approve", json={
            "two_factor_code": valid_code
        })
        assert resp_self.status_code == 403
        assert "Self-approval violation" in resp_self.json()["detail"]

        # 3. Approval by unassigned admin must return 403
        app.dependency_overrides[get_current_user] = lambda: unassigned_user
        app.dependency_overrides[require_admin_or_coadmin] = lambda: unassigned_user

        resp_unassigned = client.post(f"/api/governance/requests/{req_id}/approve", json={
            "two_factor_code": valid_code
        })
        assert resp_unassigned.status_code == 403
        assert "not an active designated governance reviewer" in resp_unassigned.json()["detail"]

        # 4. Approval by checker with invalid 2FA code must return 403
        app.dependency_overrides[get_current_user] = lambda: checker_user
        app.dependency_overrides[require_admin_or_coadmin] = lambda: checker_user

        resp_bad_2fa = client.post(f"/api/governance/requests/{req_id}/approve", json={
            "two_factor_code": "000000"
        })
        assert resp_bad_2fa.status_code == 403
        assert "Invalid or missing 2FA" in resp_bad_2fa.json()["detail"]

        # 5. Valid approval by designated reviewer
        valid_code = totp.now()
        resp_appr = client.post(f"/api/governance/requests/{req_id}/approve", json={
            "two_factor_code": valid_code
        })
        assert resp_appr.status_code == 200, resp_appr.text
        assert resp_appr.json()["status"] in ("SUCCESS", "APPROVED")

        # 6. Self-execution by maker must return 403
        app.dependency_overrides[get_current_user] = lambda: maker_user
        valid_code = totp.now()
        resp_self_exec = client.post(f"/api/governance/requests/{req_id}/execute", json={
            "two_factor_code": valid_code
        })
        assert resp_self_exec.status_code == 403
        assert "Self-execution violation" in resp_self_exec.json()["detail"]

        # 7. Valid execution by checker
        app.dependency_overrides[get_current_user] = lambda: checker_user
        valid_code = totp.now()
        resp_exec = client.post(f"/api/governance/requests/{req_id}/execute", json={
            "two_factor_code": valid_code
        })
        assert resp_exec.status_code == 200, resp_exec.text
        assert resp_exec.json()["status"] in ("SUCCESS", "EXECUTED")

        # 8. Financial action submission & execution blocked by financial kill switch
        app.dependency_overrides[get_current_user] = lambda: maker_user
        app.dependency_overrides[require_admin_or_coadmin] = lambda: maker_user

        resp_fin = client.post("/api/governance/requests", json={
            "action_type": "COIN_GRANT",
            "department_key": "CUSTOMER_SUPPORT",
            "target_user_id": "api_target",
            "amount_coins": 500,
            "reason": "Test coin grant via API endpoint",
            "idempotency_key": "idem_api_fin_1",
            "requested_by_level": 2
        })
        assert resp_fin.status_code == 200
        fin_req_id = resp_fin.json()["request_id"]

        # Approve financial action
        app.dependency_overrides[get_current_user] = lambda: checker_user
        valid_code = totp.now()
        client.post(f"/api/governance/requests/{fin_req_id}/approve", json={"two_factor_code": valid_code})

        # Execute financial action -> MUST return 503 Financial execution locked
        valid_code = totp.now()
        resp_fin_exec = client.post(f"/api/governance/requests/{fin_req_id}/execute", json={"two_factor_code": valid_code})
        assert resp_fin_exec.status_code == 503, resp_fin_exec.text
        assert "Financial execution locked" in resp_fin_exec.json()["detail"]

        # Clean up overrides
        app.dependency_overrides.clear()



def test_superadmin_without_explicit_reviewer_assignment_rejected(disposable_db):
    """Verifies F-06: SUPERADMIN without an explicit assignment in governance_reviewers is rejected."""
    conn, db_file = disposable_db
    c = conn.cursor()

    c.execute("INSERT INTO users VALUES ('u_superadmin', 'the_superadmin', 'SUPERADMIN', 'ACTIVE', 1, 1000);")
    c.execute("INSERT INTO users VALUES ('u_maker2', 'maker2', 'ADMIN', 'ACTIVE', 1, 1000);")
    c.execute("INSERT INTO users VALUES ('u_target2', 'target2', 'USER', 'ACTIVE', 0, 1000);")

    from app.security import encrypt_envelope
    import pyotp
    enc_sec = encrypt_envelope('JBSWY3DPEHPK3PXP')
    now_iso = datetime.now(timezone.utc).isoformat()
    c.execute("""
    INSERT INTO user_two_factor_secrets (id, user_id, encrypted_totp_secret, backup_codes, updated_at) VALUES
    ('sec_super', 'u_superadmin', ?, '[]', ?),
    ('sec_maker2', 'u_maker2', ?, '[]', ?);
    """, (enc_sec, now_iso, enc_sec, now_iso))
    conn.commit()

    from unittest.mock import patch
    totp = pyotp.TOTP('JBSWY3DPEHPK3PXP')
    valid_code = totp.now()

    def get_test_conn():
        t_conn = sqlite3.connect(db_file)
        t_conn.row_factory = sqlite3.Row
        return t_conn

    with patch("app.main.get_db_connection", side_effect=get_test_conn), \
         patch("app.database.get_db_connection", side_effect=get_test_conn):

        client = TestClient(app)
        maker_user = {"id": "u_maker2", "username": "maker2", "role": "ADMIN", "status": "ACTIVE", "two_factor_enabled": 1}
        superadmin_user = {"id": "u_superadmin", "username": "the_superadmin", "role": "SUPERADMIN", "status": "ACTIVE", "two_factor_enabled": 1}

        # 1. Maker submits request for TOURNAMENT_OPS
        app.dependency_overrides[get_current_user] = lambda: maker_user
        app.dependency_overrides[require_admin_or_coadmin] = lambda: maker_user

        resp = client.post("/api/governance/requests", json={
            "action_type": "ACCOUNT_SUSPENSION",
            "department_key": "TOURNAMENT_OPS",
            "target_user_id": "u_target2",
            "reason": "Tournament cheating suspension",
            "idempotency_key": "idem_super_test_1",
            "requested_by_level": 2
        })
        assert resp.status_code == 200, resp.text
        req_id = resp.json()["request_id"]

        # 2. Superadmin (NOT assigned to TOURNAMENT_OPS) attempts to approve -> MUST return 403
        app.dependency_overrides[get_current_user] = lambda: superadmin_user
        valid_code = totp.now()
        resp_super = client.post(f"/api/governance/requests/{req_id}/approve", json={
            "two_factor_code": valid_code
        })
        assert resp_super.status_code == 403, resp_super.text
        assert "not an active designated governance reviewer" in resp_super.json()["detail"]

        app.dependency_overrides.clear()


def test_reviewer_department_and_authority_level_hierarchy(disposable_db):
    """Verifies F-06 / F-09: Department isolation and L1-L5 authority level hierarchy."""
    conn, db_file = disposable_db
    c = conn.cursor()

    c.execute("INSERT INTO users VALUES ('u_rev_l3', 'rev_l3', 'ADMIN', 'ACTIVE', 1, 1000);")
    c.execute("INSERT INTO users VALUES ('u_rev_l1', 'rev_l1', 'ADMIN', 'ACTIVE', 1, 1000);")
    c.execute("INSERT INTO users VALUES ('u_maker3', 'maker3', 'ADMIN', 'ACTIVE', 1, 1000);")
    c.execute("INSERT INTO users VALUES ('u_target3', 'target3', 'USER', 'ACTIVE', 0, 1000);")

    from app.security import encrypt_envelope
    import pyotp
    enc_sec = encrypt_envelope('JBSWY3DPEHPK3PXP')
    now_iso = datetime.now(timezone.utc).isoformat()
    c.execute("""
    INSERT INTO user_two_factor_secrets (id, user_id, encrypted_totp_secret, backup_codes, updated_at) VALUES
    ('sec_l3', 'u_rev_l3', ?, '[]', ?),
    ('sec_l1', 'u_rev_l1', ?, '[]', ?),
    ('sec_m3', 'u_maker3', ?, '[]', ?);
    """, (enc_sec, now_iso, enc_sec, now_iso, enc_sec, now_iso))

    # u_rev_l3 is assigned to CUSTOMER_SUPPORT with authority level 3
    c.execute("""
    INSERT INTO governance_reviewers (user_id, department_key, authority_level, is_active, assigned_by, assigned_at)
    VALUES ('u_rev_l3', 'CUSTOMER_SUPPORT', 3, 1, 'u_maker3', ?);
    """, (now_iso,))

    # u_rev_l1 is assigned to CUSTOMER_SUPPORT with authority level 1
    c.execute("""
    INSERT INTO governance_reviewers (user_id, department_key, authority_level, is_active, assigned_by, assigned_at)
    VALUES ('u_rev_l1', 'CUSTOMER_SUPPORT', 1, 1, 'u_maker3', ?);
    """, (now_iso,))
    conn.commit()

    from unittest.mock import patch
    totp = pyotp.TOTP('JBSWY3DPEHPK3PXP')

    def get_test_conn():
        t_conn = sqlite3.connect(db_file)
        t_conn.row_factory = sqlite3.Row
        return t_conn

    with patch("app.main.get_db_connection", side_effect=get_test_conn), \
         patch("app.database.get_db_connection", side_effect=get_test_conn):

        client = TestClient(app)
        maker_user = {"id": "u_maker3", "username": "maker3", "role": "ADMIN", "status": "ACTIVE", "two_factor_enabled": 1}
        rev_l3_user = {"id": "u_rev_l3", "username": "rev_l3", "role": "ADMIN", "status": "ACTIVE", "two_factor_enabled": 1}
        rev_l1_user = {"id": "u_rev_l1", "username": "rev_l1", "role": "ADMIN", "status": "ACTIVE", "two_factor_enabled": 1}

        # Submit request requiring Level 1 authority
        app.dependency_overrides[get_current_user] = lambda: maker_user
        app.dependency_overrides[require_admin_or_coadmin] = lambda: maker_user

        resp = client.post("/api/governance/requests", json={
            "action_type": "ACCOUNT_BAN",
            "department_key": "CUSTOMER_SUPPORT",
            "target_user_id": "u_target3",
            "reason": "Severe account ban requiring L1 approval",
            "idempotency_key": "idem_hier_test_1",
            "requested_by_level": 1
        })
        assert resp.status_code == 200, resp.text
        req_id = resp.json()["request_id"]

        # Level 3 reviewer attempts to approve L1 request -> MUST return 403 Insufficient authority
        app.dependency_overrides[get_current_user] = lambda: rev_l3_user
        valid_code = totp.now()
        resp_l3 = client.post(f"/api/governance/requests/{req_id}/approve", json={"two_factor_code": valid_code})
        assert resp_l3.status_code == 403
        assert "insufficient for request level" in resp_l3.json()["detail"]

        # Level 1 reviewer approves L1 request -> MUST return 200
        app.dependency_overrides[get_current_user] = lambda: rev_l1_user
        valid_code = totp.now()
        resp_l1 = client.post(f"/api/governance/requests/{req_id}/approve", json={"two_factor_code": valid_code})
        assert resp_l1.status_code == 200
        assert resp_l1.json()["status"] in ("SUCCESS", "APPROVED")

        app.dependency_overrides.clear()


def test_concurrency_double_execution_prevention(disposable_db):
    """Verifies F-09: Concurrent or duplicate executions of an approved request are rejected."""
    conn, db_file = disposable_db
    c = conn.cursor()

    c.execute("INSERT INTO users VALUES ('u_maker4', 'maker4', 'ADMIN', 'ACTIVE', 1, 1000);")
    c.execute("INSERT INTO users VALUES ('u_checker4', 'checker4', 'ADMIN', 'ACTIVE', 1, 1000);")
    c.execute("INSERT INTO users VALUES ('u_target4', 'target4', 'USER', 'ACTIVE', 0, 1000);")

    from app.security import encrypt_envelope
    import pyotp
    enc_sec = encrypt_envelope('JBSWY3DPEHPK3PXP')
    now_iso = datetime.now(timezone.utc).isoformat()
    c.execute("""
    INSERT INTO user_two_factor_secrets (id, user_id, encrypted_totp_secret, backup_codes, updated_at) VALUES
    ('sec_m4', 'u_maker4', ?, '[]', ?),
    ('sec_c4', 'u_checker4', ?, '[]', ?);
    """, (enc_sec, now_iso, enc_sec, now_iso))

    c.execute("""
    INSERT INTO governance_reviewers (user_id, department_key, authority_level, is_active, assigned_by, assigned_at)
    VALUES ('u_checker4', 'COMMUNITY_MOD', 1, 1, 'u_maker4', ?);
    """, (now_iso,))
    conn.commit()

    from unittest.mock import patch
    totp = pyotp.TOTP('JBSWY3DPEHPK3PXP')

    def get_test_conn():
        t_conn = sqlite3.connect(db_file)
        t_conn.row_factory = sqlite3.Row
        return t_conn

    with patch("app.main.get_db_connection", side_effect=get_test_conn), \
         patch("app.database.get_db_connection", side_effect=get_test_conn):

        client = TestClient(app)
        maker_user = {"id": "u_maker4", "username": "maker4", "role": "ADMIN", "status": "ACTIVE", "two_factor_enabled": 1}
        checker_user = {"id": "u_checker4", "username": "checker4", "role": "ADMIN", "status": "ACTIVE", "two_factor_enabled": 1}

        # Submit & approve
        app.dependency_overrides[get_current_user] = lambda: maker_user
        app.dependency_overrides[require_admin_or_coadmin] = lambda: maker_user
        resp = client.post("/api/governance/requests", json={
            "action_type": "ACCOUNT_SUSPENSION",
            "department_key": "COMMUNITY_MOD",
            "target_user_id": "u_target4",
            "reason": "Duplicate execution concurrency test",
            "idempotency_key": "idem_concur_test_1",
            "requested_by_level": 1
        })
        assert resp.status_code == 200
        req_id = resp.json()["request_id"]

        app.dependency_overrides[get_current_user] = lambda: checker_user
        valid_code = totp.now()
        client.post(f"/api/governance/requests/{req_id}/approve", json={"two_factor_code": valid_code})

        # First execution succeeds
        valid_code = totp.now()
        resp_exec1 = client.post(f"/api/governance/requests/{req_id}/execute", json={"two_factor_code": valid_code})
        assert resp_exec1.status_code == 200
        assert resp_exec1.json()["status"] in ("SUCCESS", "EXECUTED")

        # Second execution attempt MUST be rejected (status is already EXECUTED)
        valid_code = totp.now()
        resp_exec2 = client.post(f"/api/governance/requests/{req_id}/execute", json={"two_factor_code": valid_code})
        assert resp_exec2.status_code == 400
        assert "Must be APPROVED" in resp_exec2.json()["detail"]

        app.dependency_overrides.clear()


def test_audit_logs_immutability(disposable_db):
    """Verifies F-07: audit_logs UPDATE and DELETE are rejected by database triggers."""
    conn, _ = disposable_db
    c = conn.cursor()

    now_iso = datetime.now(timezone.utc).isoformat()
    # 1. Legitimate INSERT must succeed
    c.execute("""
    INSERT INTO audit_logs (id, user_id, action, ip_address, details, created_at)
    VALUES ('audit_101', 'u_admin', 'SECURITY_POLICY_UPDATE', '127.0.0.1', 'Updated policy rules', ?);
    """, (now_iso,))
    conn.commit()

    # 2. UPDATE must be rejected by trg_audit_logs_no_update
    with pytest.raises((sqlite3.IntegrityError, sqlite3.OperationalError)) as exc_info:
        c.execute("UPDATE audit_logs SET details = 'HACKED DETAILS' WHERE id = 'audit_101';")
    assert "IMMUTABILITY VIOLATION: Settled audit_logs rows cannot be modified" in str(exc_info.value)

    # 3. DELETE must be rejected by trg_audit_logs_no_delete
    with pytest.raises((sqlite3.IntegrityError, sqlite3.OperationalError)) as exc_info:
        c.execute("DELETE FROM audit_logs WHERE id = 'audit_101';")
    assert "IMMUTABILITY VIOLATION: Settled audit_logs rows cannot be deleted" in str(exc_info.value)


def test_purge_ledger_immutability_preservation(disposable_db):
    """Verifies F-08: purge script fails closed when settled ledger_entries exist."""
    conn, db_file = disposable_db
    c = conn.cursor()

    now_iso = datetime.now(timezone.utc).isoformat()
    # Insert a settled ledger entry
    c.execute("""
    INSERT INTO ledger_entries (id, transaction_id, debit_account_id, credit_account_id, amount_cents, category, idempotency_key, description, created_at)
    VALUES ('entry_101', 'tx_101', 'acc_1', 'acc_2', 1000, 'DEPOSIT', 'idem_purge_test_1', 'Test entry', ?);
    """, (now_iso,))
    conn.commit()

    from scripts.purge_demo_data import purge_all_demo_data
    # Attempting to purge a disposable database with settled ledger entries MUST fail closed
    with pytest.raises(RuntimeError) as exc_info:
        purge_all_demo_data(conn)
    assert "Cannot purge disposable database with" in str(exc_info.value)
    assert "Double-entry ledger immutability trigger forbids deletion" in str(exc_info.value)


# ===========================================================================
# R38M: PERMANENT GENESIS BOOTSTRAP CLOSURE REGRESSION TESTS
# ===========================================================================

def test_genesis_bootstrap_full_lifecycle_and_permanent_seal(disposable_db):
    """
    R38M Test 1:
    - Empty reviewer table permits legitimate first bootstrap under two-person rule.
    - Anti-self-approval and fresh 2FA strictly enforced.
    - Execution permanently seals genesis via governance_genesis_marker.
    - Subsequent reviewer assignments without L1 reviewer are rejected.
    """
    conn, db_file = disposable_db
    c = conn.cursor()
    from app.main import app, require_admin_or_coadmin, get_current_user
    from app.security import encrypt_envelope
    import pyotp

    # 1. Setup Admin A, Admin B, Candidate C, and Admin D
    now_iso = datetime.now(timezone.utc).isoformat()
    c.execute("INSERT INTO users (id, username, role, status, two_factor_enabled) VALUES ('u_admin_a', 'admin_a', 'ADMIN', 'ACTIVE', 1)")
    c.execute("INSERT INTO users (id, username, role, status, two_factor_enabled) VALUES ('u_admin_b', 'admin_b', 'SUPERADMIN', 'ACTIVE', 1)")
    c.execute("INSERT INTO users (id, username, role, status, two_factor_enabled) VALUES ('u_cand_c', 'cand_c', 'ADMIN', 'ACTIVE', 1)")
    c.execute("INSERT INTO users (id, username, role, status, two_factor_enabled) VALUES ('u_cand_d', 'cand_d', 'ADMIN', 'ACTIVE', 1)")

    secret_a = pyotp.random_base32()
    secret_b = pyotp.random_base32()
    c.execute("INSERT INTO user_two_factor_secrets (id, user_id, encrypted_totp_secret, updated_at) VALUES ('sec_a', 'u_admin_a', ?, ?)", (encrypt_envelope(secret_a), now_iso))
    c.execute("INSERT INTO user_two_factor_secrets (id, user_id, encrypted_totp_secret, updated_at) VALUES ('sec_b', 'u_admin_b', ?, ?)", (encrypt_envelope(secret_b), now_iso))
    conn.commit()

    def get_test_conn():
        t_conn = sqlite3.connect(db_file)
        t_conn.row_factory = sqlite3.Row
        return t_conn

    with patch("app.main.get_db_connection", side_effect=get_test_conn), \
         patch("app.database.get_db_connection", side_effect=get_test_conn):
        client = TestClient(app)

        # 2. Admin A submits genesis request to assign Candidate C as L1 reviewer for CUSTOMER_SUPPORT
        app.dependency_overrides[require_admin_or_coadmin] = lambda: {"id": "u_admin_a", "username": "admin_a", "role": "ADMIN", "status": "ACTIVE"}

        sub_resp = client.post("/api/governance/requests", json={
            "action_type": "ASSIGN_GOVERNANCE_REVIEWER",
            "department_key": "CUSTOMER_SUPPORT",
            "target_user_id": "u_cand_c",
            "reason": "Genesis bootstrap initialization of first L1 reviewer.",
            "idempotency_key": "idem_genesis_r38m_1",
            "payload_json": json.dumps({"target_user_id": "u_cand_c", "department_key": "CUSTOMER_SUPPORT", "authority_level": 1})
        })
        assert sub_resp.status_code == 200, f"Submit failed: {sub_resp.text}"
        req_id = sub_resp.json()["request_id"]

        # 3. Anti-Self-Approval check: Admin A cannot approve their own genesis request
        app.dependency_overrides[get_current_user] = lambda: {"id": "u_admin_a", "username": "admin_a", "role": "ADMIN", "status": "ACTIVE"}
        code_a = pyotp.TOTP(secret_a).now()
        app_self_resp = client.post(f"/api/governance/requests/{req_id}/approve", json={"two_factor_code": code_a})
        assert app_self_resp.status_code == 403
        assert "Self-approval violation" in app_self_resp.json()["detail"]

        # 4. Missing/invalid 2FA check: Admin B cannot approve without valid 2FA
        app.dependency_overrides[get_current_user] = lambda: {"id": "u_admin_b", "username": "admin_b", "role": "SUPERADMIN", "status": "ACTIVE"}
        app_bad_2fa = client.post(f"/api/governance/requests/{req_id}/approve", json={"two_factor_code": "000000"})
        assert app_bad_2fa.status_code == 403
        assert "Invalid or missing 2FA" in app_bad_2fa.json()["detail"]

        # 5. Legitimate Two-Person Approval: Admin B approves with valid 2FA
        code_b = pyotp.TOTP(secret_b).now()
        app_good = client.post(f"/api/governance/requests/{req_id}/approve", json={"two_factor_code": code_b})
        assert app_good.status_code == 200
        assert app_good.json()["status"] == "APPROVED"

        # 6. Execute genesis request
        code_b_exec = pyotp.TOTP(secret_b).now()
        exec_resp = client.post(f"/api/governance/requests/{req_id}/execute", json={"two_factor_code": code_b_exec})
        assert exec_resp.status_code == 200

        # Verify reviewer table and genesis marker
        check_conn = get_test_conn()
        cur = check_conn.cursor()
        cur.execute("SELECT COUNT(*) as cnt FROM governance_reviewers WHERE user_id = 'u_cand_c' AND is_active = 1")
        assert cur.fetchone()["cnt"] == 1

        cur.execute("SELECT COUNT(*) as cnt FROM governance_genesis_marker WHERE id = 1")
        assert cur.fetchone()["cnt"] == 1
        check_conn.close()

        # 7. Genesis is now permanently sealed!
        # Admin A submits second reviewer request for Candidate D
        sub2_resp = client.post("/api/governance/requests", json={
            "action_type": "ASSIGN_GOVERNANCE_REVIEWER",
            "department_key": "TOURNAMENT_OPS",
            "target_user_id": "u_cand_d",
            "reason": "Attempting second assignment without L1 reviewer.",
            "idempotency_key": "idem_genesis_r38m_2",
            "payload_json": json.dumps({"target_user_id": "u_cand_d", "department_key": "TOURNAMENT_OPS", "authority_level": 2})
        })
        assert sub2_resp.status_code == 200
        req2_id = sub2_resp.json()["request_id"]

        # Admin B (SUPERADMIN without L1 assignment) attempts to approve request 2 -> MUST BE REJECTED
        code_b_fresh = pyotp.TOTP(secret_b).now()
        app2_resp = client.post(f"/api/governance/requests/{req2_id}/approve", json={"two_factor_code": code_b_fresh})
        assert app2_resp.status_code == 403
        assert "Genesis bootstrap is permanently sealed" in app2_resp.json()["detail"]

        app.dependency_overrides.clear()


def test_genesis_bootstrap_revocation_does_not_reopen_bootstrap(disposable_db):
    """
    R38M Test 2:
    - Verifies that revoking the last active reviewer does NOT reopen genesis bootstrap.
    """
    conn, db_file = disposable_db
    c = conn.cursor()
    from app.main import app, get_current_user, require_admin_or_coadmin
    from app.security import encrypt_envelope
    import pyotp

    now_iso = datetime.now(timezone.utc).isoformat()
    c.execute("INSERT INTO users (id, username, role, status, two_factor_enabled) VALUES ('u_rev_a', 'rev_a', 'ADMIN', 'ACTIVE', 1)")
    c.execute("INSERT INTO users (id, username, role, status, two_factor_enabled) VALUES ('u_rev_b', 'rev_b', 'SUPERADMIN', 'ACTIVE', 1)")
    c.execute("INSERT INTO users (id, username, role, status, two_factor_enabled) VALUES ('u_rev_c', 'rev_c', 'ADMIN', 'ACTIVE', 1)")

    # Insert historical reviewer that is REVOKED (is_active = 0)
    c.execute("""
    INSERT INTO governance_reviewers (user_id, department_key, authority_level, is_active, assigned_by, assigned_at, revoked_at, revoked_by)
    VALUES ('u_rev_c', 'CUSTOMER_SUPPORT', 1, 0, 'u_rev_a', ?, ?, 'u_rev_b')
    """, (now_iso, now_iso))

    # Insert genesis marker
    c.execute("""
    INSERT INTO governance_genesis_marker (id, initialized_at, first_reviewer_id, initialized_by_request_id, first_assigned_by, first_approved_by)
    VALUES (1, ?, 'u_rev_c', 'req_init_past', 'u_rev_a', 'u_rev_b')
    """, (now_iso,))

    secret_b = pyotp.random_base32()
    c.execute("INSERT INTO user_two_factor_secrets (id, user_id, encrypted_totp_secret, updated_at) VALUES ('sec_rev_b', 'u_rev_b', ?, ?)", (encrypt_envelope(secret_b), now_iso))
    conn.commit()

    def get_test_conn():
        t_conn = sqlite3.connect(db_file)
        t_conn.row_factory = sqlite3.Row
        return t_conn

    with patch("app.main.get_db_connection", side_effect=get_test_conn), \
         patch("app.database.get_db_connection", side_effect=get_test_conn):
        client = TestClient(app)

        app.dependency_overrides[require_admin_or_coadmin] = lambda: {"id": "u_rev_a", "username": "rev_a", "role": "ADMIN", "status": "ACTIVE"}
        sub_resp = client.post("/api/governance/requests", json={
            "action_type": "ASSIGN_GOVERNANCE_REVIEWER",
            "department_key": "CUSTOMER_SUPPORT",
            "target_user_id": "u_rev_c",
            "reason": "Attempting to reopen genesis after revocation.",
            "idempotency_key": "idem_rev_reopen_1",
            "payload_json": json.dumps({"target_user_id": "u_rev_c", "department_key": "CUSTOMER_SUPPORT", "authority_level": 1})
        })
        assert sub_resp.status_code == 200
        req_id = sub_resp.json()["request_id"]

        # Admin B attempts approval -> MUST BE REJECTED with 403
        app.dependency_overrides[get_current_user] = lambda: {"id": "u_rev_b", "username": "rev_b", "role": "SUPERADMIN", "status": "ACTIVE"}
        code_b = pyotp.TOTP(secret_b).now()
        app_resp = client.post(f"/api/governance/requests/{req_id}/approve", json={"two_factor_code": code_b})
        assert app_resp.status_code == 403
        assert "Genesis bootstrap is permanently sealed" in app_resp.json()["detail"]

        app.dependency_overrides.clear()


def test_genesis_bootstrap_inactive_historical_records_prevent_bootstrap(disposable_db):
    """
    R38M Test 3:
    - Even if governance_genesis_marker was somehow empty, existing inactive/revoked rows
      in governance_reviewers permanently close genesis bootstrap.
    """
    conn, db_file = disposable_db
    c = conn.cursor()
    from app.main import app, get_current_user, require_admin_or_coadmin
    from app.security import encrypt_envelope
    import pyotp

    now_iso = datetime.now(timezone.utc).isoformat()
    c.execute("INSERT INTO users (id, username, role, status, two_factor_enabled) VALUES ('u_hist_a', 'hist_a', 'ADMIN', 'ACTIVE', 1)")
    c.execute("INSERT INTO users (id, username, role, status, two_factor_enabled) VALUES ('u_hist_b', 'hist_b', 'SUPERADMIN', 'ACTIVE', 1)")
    c.execute("INSERT INTO users (id, username, role, status, two_factor_enabled) VALUES ('u_hist_c', 'hist_c', 'ADMIN', 'ACTIVE', 1)")

    # Insert historical reviewer that is inactive (is_active = 0) with NO genesis marker present
    c.execute("""
    INSERT INTO governance_reviewers (user_id, department_key, authority_level, is_active, assigned_by, assigned_at, revoked_at, revoked_by)
    VALUES ('u_hist_c', 'CUSTOMER_SUPPORT', 1, 0, 'u_hist_a', ?, ?, 'u_hist_b')
    """, (now_iso, now_iso))

    secret_b = pyotp.random_base32()
    c.execute("INSERT INTO user_two_factor_secrets (id, user_id, encrypted_totp_secret, updated_at) VALUES ('sec_hist_b', 'u_hist_b', ?, ?)", (encrypt_envelope(secret_b), now_iso))
    conn.commit()

    def get_test_conn():
        t_conn = sqlite3.connect(db_file)
        t_conn.row_factory = sqlite3.Row
        return t_conn

    with patch("app.main.get_db_connection", side_effect=get_test_conn), \
         patch("app.database.get_db_connection", side_effect=get_test_conn):
        client = TestClient(app)

        app.dependency_overrides[require_admin_or_coadmin] = lambda: {"id": "u_hist_a", "username": "hist_a", "role": "ADMIN", "status": "ACTIVE"}
        sub_resp = client.post("/api/governance/requests", json={
            "action_type": "ASSIGN_GOVERNANCE_REVIEWER",
            "department_key": "CUSTOMER_SUPPORT",
            "target_user_id": "u_hist_c",
            "reason": "Attempting genesis when historical inactive records exist.",
            "idempotency_key": "idem_hist_inactive_1",
            "payload_json": json.dumps({"target_user_id": "u_hist_c", "department_key": "CUSTOMER_SUPPORT", "authority_level": 1})
        })
        assert sub_resp.status_code == 200
        req_id = sub_resp.json()["request_id"]

        # Admin B attempts approval -> MUST BE REJECTED with 403
        app.dependency_overrides[get_current_user] = lambda: {"id": "u_hist_b", "username": "hist_b", "role": "SUPERADMIN", "status": "ACTIVE"}
        code_b = pyotp.TOTP(secret_b).now()
        app_resp = client.post(f"/api/governance/requests/{req_id}/approve", json={"two_factor_code": code_b})
        assert app_resp.status_code == 403
        assert "Genesis bootstrap is permanently sealed" in app_resp.json()["detail"]

        app.dependency_overrides.clear()


def test_governance_reviewers_and_marker_immutability(disposable_db):
    """
    R38M Test 4:
    - Verifies SQL-level triggers prevent DELETE on governance_reviewers.
    - Verifies UPDATE and DELETE on governance_genesis_marker are rejected.
    """
    conn, _ = disposable_db
    c = conn.cursor()
    now_iso = datetime.now(timezone.utc).isoformat()

    c.execute("INSERT INTO users (id, username, role, status) VALUES ('u_rev_imm', 'rev_imm', 'ADMIN', 'ACTIVE')")
    c.execute("""
    INSERT INTO governance_reviewers (user_id, department_key, authority_level, is_active, assigned_by, assigned_at)
    VALUES ('u_rev_imm', 'CUSTOMER_SUPPORT', 1, 1, 'u_rev_imm', ?)
    """, (now_iso,))

    c.execute("""
    INSERT INTO governance_genesis_marker (id, initialized_at, first_reviewer_id, initialized_by_request_id, first_assigned_by, first_approved_by)
    VALUES (1, ?, 'u_rev_imm', 'req_imm_1', 'u_rev_imm', 'u_rev_imm')
    """, (now_iso,))
    conn.commit()

    # 1. Attempt DELETE from governance_reviewers -> Must abort
    with pytest.raises((sqlite3.IntegrityError, sqlite3.OperationalError)) as exc_rev_del:
        c.execute("DELETE FROM governance_reviewers WHERE user_id = 'u_rev_imm'")
    assert "Settled governance_reviewers records cannot be deleted" in str(exc_rev_del.value)

    # 2. Attempt UPDATE on governance_genesis_marker -> Must abort
    with pytest.raises((sqlite3.IntegrityError, sqlite3.OperationalError)) as exc_mark_up:
        c.execute("UPDATE governance_genesis_marker SET initialized_at = '2099-01-01' WHERE id = 1")
    assert "governance_genesis_marker is write-once immutable" in str(exc_mark_up.value)

    # 3. Attempt DELETE on governance_genesis_marker -> Must abort
    with pytest.raises((sqlite3.IntegrityError, sqlite3.OperationalError)) as exc_mark_del:
        c.execute("DELETE FROM governance_genesis_marker WHERE id = 1")
    assert "governance_genesis_marker cannot be deleted" in str(exc_mark_del.value)


def test_genesis_concurrency_double_assignment_prevention(disposable_db):
    """
    R38M Test 5:
    - Verifies that two concurrent genesis requests cannot both be approved/executed.
    - Once Request 1 is approved, Request 2 fails with HTTP 409 conflict.
    """
    conn, db_file = disposable_db
    c = conn.cursor()
    from app.main import app, get_current_user, require_admin_or_coadmin
    from app.security import encrypt_envelope
    import pyotp

    now_iso = datetime.now(timezone.utc).isoformat()
    c.execute("INSERT INTO users (id, username, role, status, two_factor_enabled) VALUES ('u_conc_a', 'conc_a', 'ADMIN', 'ACTIVE', 1)")
    c.execute("INSERT INTO users (id, username, role, status, two_factor_enabled) VALUES ('u_conc_b', 'conc_b', 'SUPERADMIN', 'ACTIVE', 1)")
    c.execute("INSERT INTO users (id, username, role, status, two_factor_enabled) VALUES ('u_conc_c', 'conc_c', 'ADMIN', 'ACTIVE', 1)")
    c.execute("INSERT INTO users (id, username, role, status, two_factor_enabled) VALUES ('u_conc_d', 'conc_d', 'ADMIN', 'ACTIVE', 1)")

    secret_a = pyotp.random_base32()
    secret_b = pyotp.random_base32()
    c.execute("INSERT INTO user_two_factor_secrets (id, user_id, encrypted_totp_secret, updated_at) VALUES ('sec_conc_a', 'u_conc_a', ?, ?)", (encrypt_envelope(secret_a), now_iso))
    c.execute("INSERT INTO user_two_factor_secrets (id, user_id, encrypted_totp_secret, updated_at) VALUES ('sec_conc_b', 'u_conc_b', ?, ?)", (encrypt_envelope(secret_b), now_iso))
    conn.commit()

    def get_test_conn():
        t_conn = sqlite3.connect(db_file)
        t_conn.row_factory = sqlite3.Row
        return t_conn

    with patch("app.main.get_db_connection", side_effect=get_test_conn), \
         patch("app.database.get_db_connection", side_effect=get_test_conn):
        client = TestClient(app)

        # Admin A submits Genesis Request 1
        app.dependency_overrides[require_admin_or_coadmin] = lambda: {"id": "u_conc_a", "username": "conc_a", "role": "ADMIN", "status": "ACTIVE"}
        sub1 = client.post("/api/governance/requests", json={
            "action_type": "ASSIGN_GOVERNANCE_REVIEWER",
            "department_key": "CUSTOMER_SUPPORT",
            "target_user_id": "u_conc_c",
            "reason": "Concurrent Genesis Request 1",
            "idempotency_key": "idem_conc_1",
            "payload_json": json.dumps({"target_user_id": "u_conc_c", "department_key": "CUSTOMER_SUPPORT", "authority_level": 1})
        })
        assert sub1.status_code == 200
        req1_id = sub1.json()["request_id"]

        # Admin B submits Genesis Request 2
        app.dependency_overrides[require_admin_or_coadmin] = lambda: {"id": "u_conc_b", "username": "conc_b", "role": "SUPERADMIN", "status": "ACTIVE"}
        sub2 = client.post("/api/governance/requests", json={
            "action_type": "ASSIGN_GOVERNANCE_REVIEWER",
            "department_key": "TOURNAMENT_OPS",
            "target_user_id": "u_conc_d",
            "reason": "Concurrent Genesis Request 2",
            "idempotency_key": "idem_conc_2",
            "payload_json": json.dumps({"target_user_id": "u_conc_d", "department_key": "TOURNAMENT_OPS", "authority_level": 1})
        })
        assert sub2.status_code == 200
        req2_id = sub2.json()["request_id"]

        # Admin B approves Genesis Request 1 -> SUCCESS (APPROVED)
        app.dependency_overrides[get_current_user] = lambda: {"id": "u_conc_b", "username": "conc_b", "role": "SUPERADMIN", "status": "ACTIVE"}
        code_b = pyotp.TOTP(secret_b).now()
        app1_resp = client.post(f"/api/governance/requests/{req1_id}/approve", json={"two_factor_code": code_b})
        assert app1_resp.status_code == 200
        assert app1_resp.json()["status"] == "APPROVED"

        # Admin A attempts to approve Genesis Request 2 -> MUST FAIL with 409 Concurrency Conflict
        app.dependency_overrides[get_current_user] = lambda: {"id": "u_conc_a", "username": "conc_a", "role": "ADMIN", "status": "ACTIVE"}
        code_a = pyotp.TOTP(secret_a).now()
        app2_resp = client.post(f"/api/governance/requests/{req2_id}/approve", json={"two_factor_code": code_a})
        assert app2_resp.status_code == 409
        assert "Another genesis reviewer assignment has already been approved" in app2_resp.json()["detail"]

        app.dependency_overrides.clear()


def test_r5932n_governance_get_routes_use_readonly_app_connection(disposable_db):
    from unittest.mock import patch
    from app.turso_adapter import make_readonly_connection

    conn, db_file = disposable_db
    now_dt = datetime.now(timezone.utc)
    now_iso = now_dt.isoformat()
    exp_iso = (now_dt + timedelta(hours=24)).isoformat()
    c = conn.cursor()
    c.execute("INSERT INTO users VALUES ('ro_maker', 'romaker', 'ADMIN', 'ACTIVE', 1, 1000);")
    c.execute("INSERT INTO users VALUES ('ro_target', 'rotarget', 'PLAYER', 'ACTIVE', 0, 1000);")
    c.execute(
        """
        INSERT INTO sensitive_action_requests (
            id, action_type, department_key, requested_by_user_id, requested_by_level,
            target_user_id, payload_json, reason, idempotency_key, status,
            created_at, expires_at, updated_at
        ) VALUES (
            'mc_ro_req_1', 'ACCOUNT_SUSPENSION', 'CUSTOMER_SUPPORT', 'ro_maker', 2,
            'ro_target', '{}', 'Read-only governance listing check', 'idem_mc_ro_1', 'PENDING',
            ?, ?, ?
        )
        """,
        (now_iso, exp_iso, now_iso),
    )
    conn.commit()

    def get_ro_test_conn():
        raw = sqlite3.connect(f"file:{db_file}?mode=ro", uri=True)
        raw.row_factory = sqlite3.Row
        raw.execute("PRAGMA query_only = ON;")
        return make_readonly_connection(raw, strict_probe=False)

    maker_user = {"id": "ro_maker", "username": "romaker", "role": "ADMIN", "status": "ACTIVE"}
    with patch("app.main.get_db_connection", side_effect=AssertionError("RW connection must not run on governance GET routes")), \
         patch("app.main.get_readonly_app_db_connection", side_effect=get_ro_test_conn):
        client = TestClient(app)
        app.dependency_overrides[require_admin_or_coadmin] = lambda: maker_user
        try:
            r_list = client.get("/api/governance/requests")
            assert r_list.status_code == 200
            assert r_list.json()["count"] == 1

            r_one = client.get("/api/governance/requests/mc_ro_req_1")
            assert r_one.status_code == 200
            assert r_one.json()["request"]["id"] == "mc_ro_req_1"

            r_rev = client.get("/api/governance/reviewers")
            assert r_rev.status_code == 200
            assert r_rev.json()["status"] == "SUCCESS"
        finally:
            app.dependency_overrides.clear()

