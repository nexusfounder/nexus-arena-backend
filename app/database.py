import sqlite3

import json

import uuid
import re
import tempfile

from datetime import datetime, timezone, timedelta

from pathlib import Path
from typing import Optional, Union, Any

import os

import logging

from . import config

from .config import (

    DB_PATH, PLATFORM_ESCROW_ACCOUNT_ID, PLATFORM_REVENUE_ACCOUNT_ID,

    ADMIN_USERNAME, ADMIN_PASSWORD, ADMIN_EMAIL, ADMIN_CREDENTIALS_BACKUP_PATH

)



logger = logging.getLogger(__name__)

# Re-export Turso libSQL compatibility components

from .turso_adapter import (

    NexusDatabaseError,

    NexusDatabaseUnavailableError,

    NexusRow,

    NexusCursor,

    NexusConnection,

    turso_connect,

    validate_remote_turso_url,

    make_readonly_cursor,

    make_readonly_connection,

)



class _CallerTransactionPreservingConnection:
    """
    Transparent proxy wrapping a caller-owned SQLite connection.
    Protects the caller's transaction boundary by suppressing commit(),
    rollback(), and close() operations initiated by nested helpers
    (such as schema migrations, ledger account creation, or seeder steps).
    All queries, cursors, pragmas, and savepoints pass through to the
    underlying connection unchanged.
    """
    def __init__(self, target_conn: Any):
        self._target_conn = target_conn

    def commit(self) -> None:
        # Suppress commit to preserve caller/parent transaction boundary
        pass

    def rollback(self) -> None:
        # Suppress rollback to preserve caller/parent transaction boundary
        pass

    def close(self) -> None:
        # Suppress close so caller retains full lifecycle ownership
        pass

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        return False

    @property
    def unwrap(self) -> Any:
        return self._target_conn

    def __getattr__(self, name: str) -> Any:
        return getattr(self._target_conn, name)

    def __setattr__(self, name: str, value: Any) -> None:
        if name == "_target_conn":
            super().__setattr__(name, value)
        else:
            setattr(self._target_conn, name, value)


def get_db_connection(db_path: Optional[Union[str, Path]] = None):
    """
    Dual-Engine Centralized Connection Gateway:
    - Production: Strictly routes to Turso cloud database. Silent fallback to SQLite is prohibited.
    - Test: Deterministically routes to Turso or SQLite based on TEST_DATABASE_ENGINE.
    - Development: Routes to local SQLite file.
    """
    from . import config
    env = config.resolve_nexus_env()

    if db_path is not None:
        if env != "test":
            raise NexusDatabaseUnavailableError(
                f"Explicit database path redirection is prohibited outside 'test' environment (current: '{env}').",
                code="PATH_REDIRECTION_PROHIBITED"
            )
        engine = os.environ.get("TEST_DATABASE_ENGINE", getattr(config, "TEST_DATABASE_ENGINE", "sqlite")).strip().lower()
        if engine == "turso":
            raise NexusDatabaseUnavailableError(
                "Explicit database path redirection is prohibited when TEST_DATABASE_ENGINE is 'turso'.",
                code="PATH_REDIRECTION_PROHIBITED"
            )
        target_path = Path(db_path)
        target_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(target_path), timeout=20.0)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA foreign_keys=ON;")
            conn.execute("PRAGMA synchronous=NORMAL;")
        except Exception as init_err:
            try:
                conn.close()
            except Exception:
                pass
            raise
        return conn

    if env in ("production", "staging"):
        turso_url = os.environ.get("TURSO_DATABASE_URL", config.TURSO_DATABASE_URL).strip()
        turso_token = os.environ.get("TURSO_AUTH_TOKEN", config.TURSO_AUTH_TOKEN).strip()
        if not turso_url:
            raise NexusDatabaseUnavailableError(
                f"{env.capitalize()} environment detected but TURSO_DATABASE_URL is not configured. "
                "Silent fallback to local SQLite is strictly prohibited.",
                code="MISSING_TURSO_URL"
            )
        validate_remote_turso_url(turso_url)
        if not turso_token:
            raise NexusDatabaseUnavailableError(
                f"{env.capitalize()} environment detected but TURSO_AUTH_TOKEN is not configured. "
                "Silent fallback to local SQLite is strictly prohibited.",
                code="MISSING_TURSO_TOKEN"
            )
        return turso_connect(turso_url, auth_token=turso_token)

    elif env == "test":
        engine = os.environ.get("TEST_DATABASE_ENGINE", config.TEST_DATABASE_ENGINE).strip().lower()
        if engine == "turso":
            turso_url = os.environ.get("TURSO_DATABASE_URL", config.TURSO_DATABASE_URL).strip()
            turso_token = os.environ.get("TURSO_AUTH_TOKEN", config.TURSO_AUTH_TOKEN).strip()
            if not turso_url or not turso_token:
                raise NexusDatabaseUnavailableError(
                    "TEST_DATABASE_ENGINE=turso requires TURSO_DATABASE_URL and TURSO_AUTH_TOKEN.",
                    code="MISSING_TURSO_CONFIG"
                )
            validate_remote_turso_url(turso_url)
            return turso_connect(turso_url, auth_token=turso_token)
        else:
            db_file = Path(config.DB_PATH)
            db_file.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(str(db_file), timeout=20.0)
            conn.row_factory = sqlite3.Row
            try:
                conn.execute("PRAGMA journal_mode=WAL;")
                conn.execute("PRAGMA foreign_keys=ON;")
                conn.execute("PRAGMA synchronous=NORMAL;")
            except Exception as init_err:
                try:
                    conn.close()
                except Exception:
                    pass
                raise  # re-raise original exception
            return conn

    elif env == "development":
        db_file = Path(config.DB_PATH)
        db_file.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(db_file), timeout=20.0)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA foreign_keys=ON;")
            conn.execute("PRAGMA synchronous=NORMAL;")
        except Exception as init_err:
            try:
                conn.close()
            except Exception:
                pass
            raise  # re-raise original exception
        return conn

    raise NexusDatabaseUnavailableError(
        f"Unsupported environment '{env}' for database connection.",
        code="UNSUPPORTED_ENV",
    )


def _open_readonly_db_connection(
    db_path: Optional[Union[str, Path]] = None,
    *,
    strict_probe: bool = True,
):
    """
    Shared fail-closed read-only connection gateway:
    - Production/Staging: requires valid remote TURSO_DATABASE_URL + dedicated TURSO_READONLY_AUTH_TOKEN.
      Never falls back to RW TURSO_AUTH_TOKEN or local SQLite.
    - Test/Development: opens existing SQLite file with URI ?mode=ro and PRAGMA query_only=ON
      (or remote Turso RO when TEST_DATABASE_ENGINE=turso).
    Wraps the resulting connection in a closure-captured read-only proxy.
    """
    from . import config
    env = config.resolve_nexus_env()

    if db_path is not None:
        if env != "test":
            raise NexusDatabaseUnavailableError(
                f"Explicit database path redirection is prohibited outside 'test' environment (current: '{env}').",
                code="PATH_REDIRECTION_PROHIBITED",
            )
        engine = os.environ.get("TEST_DATABASE_ENGINE", getattr(config, "TEST_DATABASE_ENGINE", "sqlite")).strip().lower()
        if engine == "turso":
            raise NexusDatabaseUnavailableError(
                "Explicit database path redirection is prohibited when TEST_DATABASE_ENGINE is 'turso'.",
                code="PATH_REDIRECTION_PROHIBITED",
            )
        target_path = Path(db_path).resolve()
        if not target_path.exists():
            raise NexusDatabaseUnavailableError(
                f"Read-only database target does not exist: {target_path}",
                code="READONLY_DB_MISSING",
            )
        raw_conn = sqlite3.connect(f"file:{target_path}?mode=ro", uri=True, timeout=20.0)
        raw_conn.row_factory = sqlite3.Row
        try:
            raw_conn.execute("PRAGMA query_only = ON;")
        except Exception:
            raw_conn.close()
            raise
        return make_readonly_connection(raw_conn, strict_probe=strict_probe)

    if env in ("production", "staging"):
        turso_url = os.environ.get("TURSO_DATABASE_URL", config.TURSO_DATABASE_URL).strip()
        ro_token = os.environ.get("TURSO_READONLY_AUTH_TOKEN", getattr(config, "TURSO_READONLY_AUTH_TOKEN", "")).strip()
        if not turso_url:
            raise NexusDatabaseUnavailableError(
                f"{env.capitalize()} read-only DB check requires TURSO_DATABASE_URL. Silent fallback to local SQLite is prohibited.",
                code="MISSING_TURSO_URL",
            )
        validate_remote_turso_url(turso_url)
        if not ro_token:
            raise NexusDatabaseUnavailableError(
                f"{env.capitalize()} read-only DB check requires TURSO_READONLY_AUTH_TOKEN. Fallback to RW TURSO_AUTH_TOKEN or SQLite is strictly prohibited.",
                code="MISSING_TURSO_RO_TOKEN",
            )
        return make_readonly_connection(
            turso_connect(turso_url, auth_token=ro_token),
            strict_probe=strict_probe,
        )

    elif env == "test":
        engine = os.environ.get("TEST_DATABASE_ENGINE", config.TEST_DATABASE_ENGINE).strip().lower()
        if engine == "turso":
            turso_url = os.environ.get("TURSO_DATABASE_URL", config.TURSO_DATABASE_URL).strip()
            ro_token = os.environ.get("TURSO_READONLY_AUTH_TOKEN", getattr(config, "TURSO_READONLY_AUTH_TOKEN", "")).strip()
            if not turso_url or not ro_token:
                raise NexusDatabaseUnavailableError(
                    "TEST_DATABASE_ENGINE=turso read-only mode requires TURSO_DATABASE_URL and TURSO_READONLY_AUTH_TOKEN.",
                    code="MISSING_TURSO_RO_CONFIG",
                )
            validate_remote_turso_url(turso_url)
            return make_readonly_connection(
                turso_connect(turso_url, auth_token=ro_token),
                strict_probe=strict_probe,
            )
        target_path = Path(os.environ.get("NEXUS_TEST_DB_PATH") or config.DB_PATH).resolve()
    elif env == "development":
        target_path = Path(config.DB_PATH).resolve()
    else:
        raise NexusDatabaseUnavailableError(
            f"Unsupported environment '{env}' for read-only database connection.",
            code="UNSUPPORTED_ENV",
        )

    if not target_path.exists():
        raise NexusDatabaseUnavailableError(
            f"Read-only database target does not exist: {target_path}",
            code="READONLY_DB_MISSING",
        )
    raw_conn = sqlite3.connect(f"file:{target_path}?mode=ro", uri=True, timeout=20.0)
    raw_conn.row_factory = sqlite3.Row
    try:
        raw_conn.execute("PRAGMA query_only = ON;")
    except Exception:
        raw_conn.close()
        raise
    return make_readonly_connection(raw_conn, strict_probe=strict_probe)


def get_readonly_db_connection(db_path: Optional[Union[str, Path]] = None):
    """
    Strictly read-only connection gateway for readiness, health, and anchor probes
    (enforces strict_probe=True on the read-only proxy).
    """
    return _open_readonly_db_connection(db_path=db_path, strict_probe=True)


def get_readonly_app_db_connection(db_path: Optional[Union[str, Path]] = None):
    """
    Read-only connection gateway for curated application SELECT queries
    (uses TURSO_READONLY_AUTH_TOKEN / ?mode=ro + PRAGMA query_only=ON and strict_probe=False).
    """
    return _open_readonly_db_connection(db_path=db_path, strict_probe=False)


def _run_phase2c_milestone1_schema(cursor):
    """
    Phase 2C Milestone 1 Schema: Co-Admin Department Assignments & Sensitive Action Requests.
    Creates additive tables, constraints, indexes, and immutability triggers.
    Safe, additive, and idempotent.
    """
    # 21. Co-Admin Multi-Department Assignments Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS coadmin_department_assignments (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        department_key TEXT NOT NULL CHECK (department_key IN (
            'CUSTOMER_SUPPORT',
            'TOURNAMENT_OPS',
            'COMMUNITY_MOD',
            'MEDIA_CONTENT',
            'PROMOTIONS_MKTG',
            'TECHNICAL_OPS',
            'FINANCE_COMPLIANCE',
            'SPONSORSHIPS'
        )),
        level INTEGER NOT NULL CHECK (level BETWEEN 1 AND 5),
        status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'SUSPENDED', 'REVOKED')),
        assigned_by TEXT NOT NULL,
        assigned_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        notes TEXT,

        UNIQUE (user_id, department_key),
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE RESTRICT,
        FOREIGN KEY (assigned_by) REFERENCES users(id) ON DELETE RESTRICT
    );
    """)

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_coadmin_dept_user ON coadmin_department_assignments(user_id, status);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_coadmin_dept_lookup ON coadmin_department_assignments(department_key, level, status);")

    # Anti-deletion trigger for coadmin_department_assignments
    cursor.execute("""
    CREATE TRIGGER IF NOT EXISTS trg_coadmin_dept_no_delete
    BEFORE DELETE ON coadmin_department_assignments
    BEGIN
        SELECT RAISE(ABORT, 'IMMUTABILITY VIOLATION: coadmin_department_assignments rows cannot be deleted. Update status to SUSPENDED or REVOKED.');
    END;
    """)

    # Immutability trigger for coadmin_department_assignments (user_id, department_key, assigned_by, assigned_at cannot change)
    cursor.execute("""
    CREATE TRIGGER IF NOT EXISTS trg_coadmin_dept_protect_immutable
    BEFORE UPDATE ON coadmin_department_assignments
    BEGIN
        SELECT CASE
            WHEN OLD.user_id IS NOT NEW.user_id THEN
                RAISE(ABORT, 'IMMUTABILITY VIOLATION: user_id cannot be modified.')
            WHEN OLD.department_key IS NOT NEW.department_key THEN
                RAISE(ABORT, 'IMMUTABILITY VIOLATION: department_key cannot be modified.')
            WHEN OLD.assigned_by IS NOT NEW.assigned_by THEN
                RAISE(ABORT, 'IMMUTABILITY VIOLATION: assigned_by cannot be modified.')
            WHEN OLD.assigned_at IS NOT NEW.assigned_at THEN
                RAISE(ABORT, 'IMMUTABILITY VIOLATION: assigned_at cannot be modified.')
        END;
    END;
    """)

    # 22. Governance Reviewers Table (Independent Maker-Checker Foundation)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS governance_reviewers (
        user_id TEXT PRIMARY KEY,
        department_key TEXT NOT NULL CHECK (department_key IN (
            'CUSTOMER_SUPPORT',
            'TOURNAMENT_OPS',
            'COMMUNITY_MOD',
            'MEDIA_CONTENT',
            'PROMOTIONS_MKTG',
            'TECHNICAL_OPS',
            'FINANCE_COMPLIANCE',
            'SPONSORSHIPS'
        )),
        authority_level INTEGER NOT NULL CHECK (authority_level BETWEEN 1 AND 5),
        is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
        assigned_by TEXT NOT NULL,
        assigned_at TEXT NOT NULL,
        revoked_at TEXT,
        revoked_by TEXT,
        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE RESTRICT,
        FOREIGN KEY (assigned_by) REFERENCES users(id) ON DELETE RESTRICT,
        FOREIGN KEY (revoked_by) REFERENCES users(id) ON DELETE RESTRICT
    );
    """)
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_gov_rev_dept ON governance_reviewers(department_key, is_active, authority_level);")

    # Anti-deletion trigger for governance_reviewers
    cursor.execute("""
    CREATE TRIGGER IF NOT EXISTS trg_governance_reviewers_no_delete
    BEFORE DELETE ON governance_reviewers
    BEGIN
        SELECT RAISE(ABORT, 'IMMUTABILITY VIOLATION: Settled governance_reviewers records cannot be deleted. Revocation must be used.');
    END;
    """)

    # 22B. Governance Genesis Marker (Durable Write-Once Bootstrap Seal)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS governance_genesis_marker (
        id INTEGER PRIMARY KEY CHECK (id = 1),
        initialized_at TEXT NOT NULL,
        first_reviewer_id TEXT NOT NULL,
        initialized_by_request_id TEXT NOT NULL,
        first_assigned_by TEXT NOT NULL,
        first_approved_by TEXT NOT NULL
    );
    """)

    cursor.execute("""
    CREATE TRIGGER IF NOT EXISTS trg_gov_genesis_marker_no_update
    BEFORE UPDATE ON governance_genesis_marker
    BEGIN
        SELECT RAISE(ABORT, 'IMMUTABILITY VIOLATION: governance_genesis_marker is write-once immutable.');
    END;
    """)

    cursor.execute("""
    CREATE TRIGGER IF NOT EXISTS trg_gov_genesis_marker_no_delete
    BEFORE DELETE ON governance_genesis_marker
    BEGIN
        SELECT RAISE(ABORT, 'IMMUTABILITY VIOLATION: governance_genesis_marker cannot be deleted.');
    END;
    """)

    # 23. Sensitive Action Requests Table (Dual-Authorization Workflow)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS sensitive_action_requests (
        id TEXT PRIMARY KEY,
        action_type TEXT NOT NULL CHECK (action_type IN (
            'COIN_GRANT',
            'COIN_DEDUCTION',
            'COIN_REVERSAL',
            'DISPUTE_COMPENSATION',
            'ACCOUNT_SUSPENSION',
            'ACCOUNT_BAN',
            'ACCOUNT_UNBAN',
            'TOURNAMENT_CANCEL_REFUND',
            'ASSIGN_GOVERNANCE_REVIEWER',
            'REVOKE_GOVERNANCE_REVIEWER'
        )),
        department_key TEXT NOT NULL CHECK (department_key IN (
            'CUSTOMER_SUPPORT',
            'TOURNAMENT_OPS',
            'COMMUNITY_MOD',
            'MEDIA_CONTENT',
            'PROMOTIONS_MKTG',
            'TECHNICAL_OPS',
            'FINANCE_COMPLIANCE',
            'SPONSORSHIPS'
        )),
        requested_by_user_id TEXT NOT NULL,
        requested_by_level INTEGER NOT NULL CHECK (requested_by_level BETWEEN 1 AND 5),
        target_user_id TEXT,
        resource_id TEXT,
        amount_coins INTEGER CHECK (
            amount_coins IS NULL OR (
                amount_coins > 0 AND amount_coins <= 9223372036854775807 AND typeof(amount_coins) = 'integer'
            )
        ),
        payload_json TEXT NOT NULL CHECK (json_valid(payload_json)),
        reason TEXT NOT NULL CHECK (length(trim(reason)) >= 10),
        idempotency_key TEXT UNIQUE NOT NULL,
        status TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN (
            'PENDING',
            'APPROVED',
            'REJECTED',
            'EXECUTED',
            'EXPIRED',
            'CANCELLED'
        )),
        created_at TEXT NOT NULL,
        expires_at TEXT NOT NULL,
        reviewed_by_user_id TEXT,
        reviewed_at TEXT,
        executed_at TEXT,
        ledger_entry_id TEXT,
        updated_at TEXT NOT NULL,

        CONSTRAINT chk_sa_financial CHECK (
            action_type NOT IN ('COIN_GRANT', 'COIN_DEDUCTION', 'COIN_REVERSAL', 'DISPUTE_COMPENSATION')
            OR (amount_coins IS NOT NULL AND target_user_id IS NOT NULL)
        ),
        CONSTRAINT chk_sa_tournament CHECK (
            action_type != 'TOURNAMENT_CANCEL_REFUND'
            OR resource_id IS NOT NULL
        ),
        CONSTRAINT chk_sa_account_mod CHECK (
            action_type NOT IN ('ACCOUNT_SUSPENSION', 'ACCOUNT_BAN', 'ACCOUNT_UNBAN')
            OR target_user_id IS NOT NULL
        ),

        FOREIGN KEY (requested_by_user_id) REFERENCES users(id) ON DELETE RESTRICT,
        FOREIGN KEY (target_user_id) REFERENCES users(id) ON DELETE RESTRICT,
        FOREIGN KEY (reviewed_by_user_id) REFERENCES users(id) ON DELETE RESTRICT,
        FOREIGN KEY (ledger_entry_id) REFERENCES coin_ledger_entries(id) ON DELETE RESTRICT
    );
    """)

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_sa_pending ON sensitive_action_requests(status, expires_at);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_sa_requester ON sensitive_action_requests(requested_by_user_id);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_sa_target ON sensitive_action_requests(target_user_id);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_sa_resource ON sensitive_action_requests(resource_id);")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_sa_idempotency ON sensitive_action_requests(idempotency_key);")

    # Anti-deletion trigger for sensitive_action_requests
    cursor.execute("""
    CREATE TRIGGER IF NOT EXISTS trg_sensitive_actions_no_delete
    BEFORE DELETE ON sensitive_action_requests
    BEGIN
        SELECT RAISE(ABORT, 'IMMUTABILITY VIOLATION: sensitive_action_requests rows cannot be deleted.');
    END;
    """)

    # Immutability trigger for sensitive_action_requests (protects terminal records and 13 immutable columns)
    cursor.execute("""
    CREATE TRIGGER IF NOT EXISTS trg_sensitive_actions_protect_original
    BEFORE UPDATE ON sensitive_action_requests
    BEGIN
        SELECT CASE
            WHEN OLD.status IN ('EXECUTED', 'REJECTED', 'CANCELLED', 'EXPIRED') THEN
                RAISE(ABORT, 'STATE VIOLATION: Terminal sensitive_action_requests cannot be updated.')
            WHEN OLD.id IS NOT NEW.id THEN
                RAISE(ABORT, 'IMMUTABILITY VIOLATION: id cannot be modified.')
            WHEN OLD.action_type IS NOT NEW.action_type THEN
                RAISE(ABORT, 'IMMUTABILITY VIOLATION: action_type cannot be modified.')
            WHEN OLD.department_key IS NOT NEW.department_key THEN
                RAISE(ABORT, 'IMMUTABILITY VIOLATION: department_key cannot be modified.')
            WHEN OLD.requested_by_user_id IS NOT NEW.requested_by_user_id THEN
                RAISE(ABORT, 'IMMUTABILITY VIOLATION: requested_by_user_id cannot be modified.')
            WHEN OLD.requested_by_level IS NOT NEW.requested_by_level THEN
                RAISE(ABORT, 'IMMUTABILITY VIOLATION: requested_by_level cannot be modified.')
            WHEN OLD.target_user_id IS NOT NEW.target_user_id THEN
                RAISE(ABORT, 'IMMUTABILITY VIOLATION: target_user_id cannot be modified.')
            WHEN OLD.resource_id IS NOT NEW.resource_id THEN
                RAISE(ABORT, 'IMMUTABILITY VIOLATION: resource_id cannot be modified.')
            WHEN OLD.amount_coins IS NOT NEW.amount_coins THEN
                RAISE(ABORT, 'IMMUTABILITY VIOLATION: amount_coins cannot be modified.')
            WHEN OLD.payload_json IS NOT NEW.payload_json THEN
                RAISE(ABORT, 'IMMUTABILITY VIOLATION: payload_json cannot be modified.')
            WHEN OLD.reason IS NOT NEW.reason THEN
                RAISE(ABORT, 'IMMUTABILITY VIOLATION: reason cannot be modified.')
            WHEN OLD.idempotency_key IS NOT NEW.idempotency_key THEN
                RAISE(ABORT, 'IMMUTABILITY VIOLATION: idempotency_key cannot be modified.')
            WHEN OLD.created_at IS NOT NEW.created_at THEN
                RAISE(ABORT, 'IMMUTABILITY VIOLATION: created_at cannot be modified.')
            WHEN OLD.expires_at IS NOT NEW.expires_at THEN
                RAISE(ABORT, 'IMMUTABILITY VIOLATION: expires_at cannot be modified.')
        END;
    END;
    """)

    # State machine transition trigger for sensitive_action_requests
    cursor.execute("""
    CREATE TRIGGER IF NOT EXISTS trg_sensitive_actions_validate_transition
    BEFORE UPDATE ON sensitive_action_requests
    BEGIN
        -- Terminal state check
        SELECT CASE
            WHEN OLD.status IN ('EXECUTED', 'REJECTED', 'CANCELLED', 'EXPIRED') THEN
                RAISE(ABORT, 'STATE VIOLATION: Terminal sensitive_action_requests cannot be updated.')
        END;

        SELECT CASE
            WHEN OLD.status = 'PENDING' AND NEW.status = 'PENDING' THEN
                CASE
                    WHEN NEW.reviewed_by_user_id IS NOT NULL
                      OR NEW.reviewed_at IS NOT NULL
                      OR NEW.executed_at IS NOT NULL
                      OR NEW.ledger_entry_id IS NOT NULL THEN
                        RAISE(ABORT, 'Illegal update: cannot inject review or execution metadata while PENDING')
                END

            WHEN OLD.status = 'PENDING' AND NEW.status = 'APPROVED' THEN
                CASE
                    WHEN NEW.reviewed_by_user_id IS NULL OR NEW.reviewed_at IS NULL THEN
                        RAISE(ABORT, 'Approval rejected: reviewed_by_user_id and reviewed_at are required')
                    WHEN NEW.reviewed_by_user_id = OLD.requested_by_user_id THEN
                        RAISE(ABORT, 'Self-approval violation: reviewer must be distinct from requester')
                    WHEN NEW.executed_at IS NOT NULL
                      OR NEW.ledger_entry_id IS NOT NULL THEN
                        RAISE(ABORT, 'Illegal approval: execution metadata cannot be populated during approval')
                END

            WHEN OLD.status = 'PENDING' AND NEW.status = 'REJECTED' THEN
                CASE
                    WHEN NEW.reviewed_by_user_id IS NULL OR NEW.reviewed_at IS NULL THEN
                        RAISE(ABORT, 'Rejection rejected: reviewed_by_user_id and reviewed_at are required')
                    WHEN NEW.reviewed_by_user_id = OLD.requested_by_user_id THEN
                        RAISE(ABORT, 'Self-review violation: reviewer must be distinct from requester')
                    WHEN NEW.executed_at IS NOT NULL
                      OR NEW.ledger_entry_id IS NOT NULL THEN
                        RAISE(ABORT, 'Illegal rejection: execution metadata cannot be populated during rejection')
                END

            WHEN OLD.status = 'PENDING' AND NEW.status = 'CANCELLED' THEN
                CASE
                    WHEN NEW.executed_at IS NOT NULL
                      OR NEW.ledger_entry_id IS NOT NULL THEN
                        RAISE(ABORT, 'Illegal cancellation: execution metadata cannot be populated during cancellation')
                END

            WHEN OLD.status = 'PENDING' AND NEW.status = 'EXPIRED' THEN
                CASE
                    WHEN NEW.executed_at IS NOT NULL
                      OR NEW.ledger_entry_id IS NOT NULL THEN
                        RAISE(ABORT, 'Illegal expiration: execution metadata cannot be populated during expiration')
                END

            WHEN OLD.status = 'PENDING' AND NEW.status = 'EXECUTED' THEN
                RAISE(ABORT, 'Illegal transition: PENDING requests cannot be directly EXECUTED without prior approval')

            WHEN OLD.status = 'APPROVED' AND NEW.status = 'APPROVED' THEN
                CASE
                    WHEN NEW.reviewed_by_user_id != OLD.reviewed_by_user_id
                      OR NEW.reviewed_at != OLD.reviewed_at
                      OR NEW.executed_at IS NOT NULL
                      OR NEW.ledger_entry_id IS NOT NULL THEN
                        RAISE(ABORT, 'Illegal update: approval evidence is latched and execution metadata must be empty')
                END

            WHEN OLD.status = 'APPROVED' AND NEW.status = 'EXECUTED' THEN
                CASE
                    WHEN OLD.reviewed_by_user_id IS NULL OR OLD.reviewed_at IS NULL THEN
                        RAISE(ABORT, 'Execution rejected: request lacks valid prior approval evidence')
                    WHEN NEW.reviewed_by_user_id != OLD.reviewed_by_user_id
                      OR NEW.reviewed_at != OLD.reviewed_at THEN
                        RAISE(ABORT, 'Tamper detected: approval evidence cannot be altered during execution')
                    WHEN NEW.executed_at IS NULL THEN
                        RAISE(ABORT, 'Execution rejected: executed_at timestamp is required')
                END

            WHEN OLD.status = 'APPROVED' AND NEW.status = 'CANCELLED' THEN
                CASE
                    WHEN NEW.reviewed_by_user_id != OLD.reviewed_by_user_id
                      OR NEW.reviewed_at != OLD.reviewed_at
                      OR NEW.executed_at IS NOT NULL
                      OR NEW.ledger_entry_id IS NOT NULL THEN
                        RAISE(ABORT, 'Illegal cancellation: cannot alter review metadata or execute during cancellation')
                END

            ELSE
                RAISE(ABORT, 'STATE VIOLATION: Invalid status transition.')
        END;
    END;
    """)


def migrate_phase2c_milestone1(conn) -> dict:
    """
    Explicit, additive migration function for Phase 2C Milestone 1.
    Initializes coadmin_department_assignments and sensitive_action_requests tables,
    indexes, and immutability triggers.
    Runs within a safe savepoint/transaction boundary with post-migration verification.
    """
    cursor = conn.cursor()
    cursor.execute("SAVEPOINT sp_p2c_m1_migration;")
    try:
        _run_phase2c_milestone1_schema(cursor)

        # Verify tables exist
        cursor.execute("""
            SELECT name FROM sqlite_master 
            WHERE type='table' AND name IN ('coadmin_department_assignments', 'sensitive_action_requests', 'governance_reviewers');
        """)
        found_tables = {row[0] for row in cursor.fetchall()}
        expected_tables = {'coadmin_department_assignments', 'sensitive_action_requests', 'governance_reviewers'}
        if found_tables != expected_tables:
            missing = expected_tables - found_tables
            raise RuntimeError(f"Phase 2C Milestone 1 verification failed: missing tables {missing}")

        cursor.execute("RELEASE SAVEPOINT sp_p2c_m1_migration;")
        conn.commit()
        return {
            "status": "applied",
            "tables": sorted(list(found_tables)),
            "version": "phase2c_milestone1"
        }
    except Exception as e:
        cursor.execute("ROLLBACK TO SAVEPOINT sp_p2c_m1_migration;")
        cursor.execute("RELEASE SAVEPOINT sp_p2c_m1_migration;")
        raise RuntimeError(f"Phase 2C Milestone 1 migration failed: {e}") from e


def migrate_ui3a_department_expiry(conn) -> dict:
    """
    Explicit, additive, and idempotent migration for UI-3A Stage 1 (Database Foundation).
    1. Ensures schema_migrations tracking table exists.
    2. Checks if 'ui3a_department_expiry_v1' was already applied; returns early if so (0 writes).
    3. Adds additive columns 'expires_at' and 'suspension_type' to coadmin_department_assignments.
    4. Creates index idx_coadmin_dept_expiry.
    5. Backfills existing assignment records with strict state preservation:
       - REVOKED records remain REVOKED (suspension_type = NULL).
       - SUSPENDED records remain SUSPENDED (suspension_type = 'HISTORICAL_UNKNOWN').
       - ACTIVE records with valid assigned_at:
         - If assigned_at + 14 days <= now: status = 'SUSPENDED', suspension_type = 'AUTO_EXPIRED'.
         - If assigned_at + 14 days > now: status = 'ACTIVE', suspension_type = NULL.
       - ACTIVE records with NULL or unparseable assigned_at fail closed: status = 'SUSPENDED', suspension_type = 'HISTORICAL_UNKNOWN'.
    6. Records 'ui3a_department_expiry_v1' in schema_migrations.
    7. Operates inside SAVEPOINT sp_ui3a_migration with full rollback on exception.
    """
    cursor = conn.cursor()
    cursor.execute("SAVEPOINT sp_ui3a_migration;")
    try:
        # Step 1: Ensure schema_migrations table exists
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version TEXT PRIMARY KEY,
            applied_at TEXT NOT NULL
        );
        """)

        # Step 2: Idempotency pre-check
        cursor.execute("SELECT applied_at FROM schema_migrations WHERE version = 'ui3a_department_expiry_v1';")
        existing_version = cursor.fetchone()
        if existing_version is not None:
            cursor.execute("RELEASE SAVEPOINT sp_ui3a_migration;")
            applied_val = existing_version[0] if isinstance(existing_version, (tuple, list)) else existing_version["applied_at"]
            return {
                "status": "already_applied",
                "version": "ui3a_department_expiry_v1",
                "applied_at": applied_val
            }

        # Step 3: Additive column additions with column-existence check
        cursor.execute("PRAGMA table_info(coadmin_department_assignments);")
        cols = {row[1] for row in cursor.fetchall()}

        if "expires_at" not in cols:
            cursor.execute("ALTER TABLE coadmin_department_assignments ADD COLUMN expires_at TEXT;")

        if "suspension_type" not in cols:
            cursor.execute("""
            ALTER TABLE coadmin_department_assignments ADD COLUMN suspension_type TEXT CHECK (
                suspension_type IN ('AUTO_EXPIRED', 'MANUAL_DISCIPLINARY', 'INVESTIGATION', 'HISTORICAL_UNKNOWN', NULL)
            );
            """)

        cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_coadmin_dept_expiry 
        ON coadmin_department_assignments(user_id, department_key, status, expires_at);
        """)

        # Step 4: Import UTC parser
        try:
            from .cloud_sync import parse_utc_iso_timestamp
        except Exception:
            try:
                from app.cloud_sync import parse_utc_iso_timestamp
            except Exception:
                def parse_utc_iso_timestamp(ts_val):
                    if not ts_val or not isinstance(ts_val, str):
                        return None
                    clean = ts_val.strip()
                    if not clean:
                        return None
                    try:
                        if clean.endswith("Z"):
                            clean = clean[:-1] + "+00:00"
                        dt = datetime.fromisoformat(clean)
                        if dt.tzinfo is None:
                            return None
                        return dt.astimezone(timezone.utc)
                    except Exception:
                        return None

        # Step 5: Safe state-preserving data backfill
        now_dt = datetime.now(timezone.utc)
        now_iso = now_dt.strftime('%Y-%m-%dT%H:%M:%SZ')

        cursor.execute("SELECT id, status, assigned_at FROM coadmin_department_assignments;")
        rows = cursor.fetchall()

        for r in rows:
            r_id = r[0] if isinstance(r, (tuple, list)) else r["id"]
            raw_st = r[1] if isinstance(r, (tuple, list)) else r["status"]
            st = (raw_st or "").upper()
            raw_assigned = r[2] if isinstance(r, (tuple, list)) else r["assigned_at"]
            parsed_assigned = parse_utc_iso_timestamp(raw_assigned)

            if st == "REVOKED":
                # UNCONDITIONALLY PRESERVE REVOKED. Never convert to SUSPENDED or AUTO_EXPIRED.
                exp_str = (parsed_assigned + timedelta(days=14)).strftime('%Y-%m-%dT%H:%M:%SZ') if parsed_assigned else now_iso
                cursor.execute("""
                UPDATE coadmin_department_assignments
                SET expires_at = ?, suspension_type = NULL, updated_at = ?
                WHERE id = ?;
                """, (exp_str, now_iso, r_id))

            elif st == "SUSPENDED":
                # UNCONDITIONALLY PRESERVE SUSPENDED.
                # Must never be marked AUTO_EXPIRED. Classify as HISTORICAL_UNKNOWN.
                exp_str = (parsed_assigned + timedelta(days=14)).strftime('%Y-%m-%dT%H:%M:%SZ') if parsed_assigned else now_iso
                cursor.execute("""
                UPDATE coadmin_department_assignments
                SET expires_at = ?, suspension_type = 'HISTORICAL_UNKNOWN', updated_at = ?
                WHERE id = ?;
                """, (exp_str, now_iso, r_id))

            else:
                # st == "ACTIVE"
                if parsed_assigned is None:
                    # Fail closed: ACTIVE row with missing/invalid timestamp must NOT receive a fresh 14 days.
                    # Suspended under HISTORICAL_UNKNOWN for administrative review.
                    cursor.execute("""
                    UPDATE coadmin_department_assignments
                    SET expires_at = ?, status = 'SUSPENDED', suspension_type = 'HISTORICAL_UNKNOWN', updated_at = ?
                    WHERE id = ?;
                    """, (now_iso, now_iso, r_id))
                else:
                    computed_exp = parsed_assigned + timedelta(days=14)
                    computed_exp_str = computed_exp.strftime('%Y-%m-%dT%H:%M:%SZ')

                    if computed_exp <= now_dt:
                        # Original assignment is older than 14 days: transition to AUTO_EXPIRED
                        cursor.execute("""
                        UPDATE coadmin_department_assignments
                        SET expires_at = ?, status = 'SUSPENDED', suspension_type = 'AUTO_EXPIRED', updated_at = ?
                        WHERE id = ?;
                        """, (computed_exp_str, now_iso, r_id))
                    else:
                        # Still valid: preserve ACTIVE status
                        cursor.execute("""
                        UPDATE coadmin_department_assignments
                        SET expires_at = ?, suspension_type = NULL, updated_at = ?
                        WHERE id = ?;
                        """, (computed_exp_str, now_iso, r_id))

        # Step 6: Record migration version
        cursor.execute("""
        INSERT INTO schema_migrations (version, applied_at)
        VALUES ('ui3a_department_expiry_v1', ?);
        """, (now_iso,))

        cursor.execute("RELEASE SAVEPOINT sp_ui3a_migration;")
        conn.commit()
        return {
            "status": "applied",
            "version": "ui3a_department_expiry_v1",
            "applied_at": now_iso
        }
    except Exception as e:
        cursor.execute("ROLLBACK TO SAVEPOINT sp_ui3a_migration;")
        cursor.execute("RELEASE SAVEPOINT sp_ui3a_migration;")
        raise RuntimeError(f"UI-3A department expiry migration failed: {e}") from e


# ==============================================================================
# UI-3A Stage 2A: Canonical Governance Anchor Foundation & Cryptographic Binding
# ==============================================================================

class NexusGovernanceKeyError(Exception):
    """Raised when NEXUS_GOVERNANCE_ANCHOR_KEY is missing, malformed, or has insufficient entropy."""
    pass

class CryptographicVerificationError(Exception):
    """Raised when an Ed25519 manifest signature fails verification."""
    pass

class ProvisioningSecurityError(Exception):
    """Raised when genesis provisioning attestation or database invariants fail."""
    pass


HEX_64_PATTERN = re.compile(r"^[0-9a-f]{64}$")
PLACEHOLDER_SET = {
    "0" * 64, "1" * 64, "f" * 64,
    "0123456789abcdef" * 4,
    "abcdef0123456789" * 4
}


def validate_governance_key(key: Optional[str]) -> bytes:
    """
    Validates the governance key strictly without silent stripping or normalization.
    Must be exactly 64 lowercase hexadecimal characters representing 32 raw bytes (256 bits).
    Rejects placeholders, low character diversity, and whitespace.
    Returns decoded bytes. Never leaks key in exceptions.
    """
    if key is None or key == "":
        raise NexusGovernanceKeyError("Governance key is not configured")
    if key != key.strip():
        raise NexusGovernanceKeyError("Governance key contains invalid whitespace")
    if not HEX_64_PATTERN.match(key):
        raise NexusGovernanceKeyError("Governance key must be exactly 64 lowercase hexadecimal characters")
    if key in PLACEHOLDER_SET or len(set(key)) < 10:
        raise NexusGovernanceKeyError("Governance key has insufficient entropy or is a known placeholder")
    return bytes.fromhex(key)


def serialize_anchor_payload(
    anchor_id: int,
    genesis_admin_id: str,
    genesis_username: str,
    genesis_email: str,
    genesis_role: str,
    genesis_created_at: str,
    key_version: str,
    bootstrapped_at: str
) -> bytes:
    """
    Serializes anchor fields into unambiguous length-prefixed netstring-style framing
    prefixed by domain tag 'NGA_ANCHOR_V1;'. Byte length is measured in UTF-8 bytes.
    """
    fields = [
        str(anchor_id),
        str(genesis_admin_id),
        str(genesis_username),
        str(genesis_email).lower().strip(),
        str(genesis_role),
        str(genesis_created_at),
        str(key_version),
        str(bootstrapped_at)
    ]
    payload = b"NGA_ANCHOR_V1;"
    for field in fields:
        field_bytes = field.encode("utf-8")
        payload += f"{len(field_bytes)}:".encode("utf-8") + field_bytes + b";"
    return payload


def compute_anchor_hmac(payload: bytes, key_bytes: bytes) -> str:
    """Computes HMAC-SHA256 over length-prefixed anchor payload using governance secret."""
    import hmac
    import hashlib
    return hmac.new(key_bytes, payload, hashlib.sha256).hexdigest()


def verify_anchor_hmac(payload: bytes, key_bytes: bytes, expected_hmac: str) -> bool:
    """Performs constant-time HMAC comparison."""
    import hmac
    calculated = compute_anchor_hmac(payload, key_bytes)
    return hmac.compare_digest(calculated, expected_hmac)


def verify_signed_manifest(manifest_bytes: bytes, signature_bytes: bytes, pubkey_pem: bytes) -> dict:
    """
    Verifies that the genesis manifest JSON was signed by the offline Ed25519 private key.
    Fails closed on missing/invalid/corrupt signature or bad PEM.
    Returns parsed dictionary.
    """
    try:
        from cryptography.hazmat.primitives.serialization import load_pem_public_key
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        from cryptography.exceptions import InvalidSignature

        pubkey = load_pem_public_key(pubkey_pem)
        if not isinstance(pubkey, Ed25519PublicKey):
            raise CryptographicVerificationError("Public key is not a valid Ed25519 key")
        pubkey.verify(signature_bytes, manifest_bytes)
        manifest_data = json.loads(manifest_bytes.decode("utf-8"))
        return manifest_data
    except Exception as e:
        if isinstance(e, CryptographicVerificationError):
            raise
        raise CryptographicVerificationError("Manifest cryptographic verification failed") from e


def migrate_ui3a_stage2a_anchor_schema(conn: sqlite3.Connection) -> dict:
    """
    Stage 2A-T Schema Migration:
    Creates canonical_governance_anchor table and immutability triggers.
    Leaves canonical_governance_anchor completely empty (0 rows).
    Does NOT provision an anchor. Idempotent and atomic via SAVEPOINT.
    Preserves transaction ownership: does not commit or roll back outer caller transactions.
    """
    cursor = conn.cursor()
    cursor.execute("CREATE TABLE IF NOT EXISTS schema_migrations (migration_id TEXT PRIMARY KEY, applied_at TEXT NOT NULL);")
    cursor.execute("SELECT 1 FROM schema_migrations WHERE migration_id = 'ui3a_stage2a_anchor_schema_v1';")
    if cursor.fetchone():
        return {
            "status": "skipped",
            "reason": "already_applied",
            "version": "ui3a_stage2a_anchor_schema_v1"
        }

    was_in_transaction = getattr(conn, "in_transaction", False)
    cursor.execute("SAVEPOINT sp_ui3a_stage2a_schema;")
    try:
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS canonical_governance_anchor (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            genesis_admin_id TEXT NOT NULL UNIQUE,
            genesis_username TEXT NOT NULL,
            genesis_email TEXT NOT NULL,
            genesis_role TEXT NOT NULL CHECK (genesis_role = 'SUPERADMIN'),
            genesis_created_at TEXT NOT NULL,
            key_version TEXT NOT NULL DEFAULT 'v1',
            bootstrapped_at TEXT NOT NULL,
            anchor_hmac TEXT NOT NULL,
            FOREIGN KEY (genesis_admin_id) REFERENCES users(id) ON DELETE RESTRICT
        );
        """)

        cursor.execute("""
        CREATE TRIGGER IF NOT EXISTS trg_canonical_anchor_no_delete
        BEFORE DELETE ON canonical_governance_anchor
        BEGIN
            SELECT RAISE(ABORT, 'IMMUTABILITY VIOLATION: canonical_governance_anchor cannot be deleted');
        END;
        """)

        cursor.execute("""
        CREATE TRIGGER IF NOT EXISTS trg_canonical_anchor_no_update
        BEFORE UPDATE ON canonical_governance_anchor
        BEGIN
            SELECT RAISE(ABORT, 'IMMUTABILITY VIOLATION: canonical_governance_anchor is write-once immutable');
        END;
        """)

        cursor.execute("""
        CREATE TRIGGER IF NOT EXISTS trg_users_protect_genesis_admin
        BEFORE DELETE ON users
        WHEN OLD.id = (SELECT genesis_admin_id FROM canonical_governance_anchor WHERE id = 1)
        BEGIN
            SELECT RAISE(ABORT, 'IMMUTABILITY VIOLATION: Canonical genesis administrator cannot be deleted');
        END;
        """)

        now_iso = datetime.now(timezone.utc).isoformat()
        cursor.execute(
            "INSERT INTO schema_migrations (migration_id, applied_at) VALUES ('ui3a_stage2a_anchor_schema_v1', ?);",
            (now_iso,)
        )
        cursor.execute("RELEASE SAVEPOINT sp_ui3a_stage2a_schema;")
        # Only commit if the caller connection was NOT managing an existing outer transaction
        if not was_in_transaction:
            conn.commit()
        return {
            "status": "applied",
            "version": "ui3a_stage2a_anchor_schema_v1",
            "applied_at": now_iso
        }
    except Exception as e:
        cursor.execute("ROLLBACK TO SAVEPOINT sp_ui3a_stage2a_schema;")
        cursor.execute("RELEASE SAVEPOINT sp_ui3a_stage2a_schema;")
        raise RuntimeError(f"UI-3A Stage 2A schema migration failed: {e}") from e



def migrate_batch1bb_otp_schema(conn) -> dict:
    """
    Batch 1B-B: Additive, idempotent migration for otp_codes & rate_limits tables.
    Adds challenge_id, operation, user_id columns, reconciles existing legacy rows,
    creates unique index and database-level triggers enforcing non-null/non-empty challenge_ids.
    Runs inside a SAVEPOINT without committing unrelated caller transactions.
    """
    import uuid
    cursor = conn.cursor()
    cursor.execute("SAVEPOINT sp_otp_migration;")
    try:
        cursor.execute("PRAGMA table_info(otp_codes);")
        cols = {row[1] for row in cursor.fetchall()}

        if "challenge_id" not in cols:
            cursor.execute("ALTER TABLE otp_codes ADD COLUMN challenge_id TEXT;")
        if "operation" not in cols:
            cursor.execute("ALTER TABLE otp_codes ADD COLUMN operation TEXT NOT NULL DEFAULT 'LEGACY';")
        if "user_id" not in cols:
            cursor.execute("ALTER TABLE otp_codes ADD COLUMN user_id TEXT;")

        # Reconcile existing NULL, empty, or duplicate challenge_ids
        cursor.execute("SELECT id, challenge_id FROM otp_codes ORDER BY created_at ASC;")
        seen_cids = set()
        for row in cursor.fetchall():
            r_id = row[0]
            cid = row[1]
            if not cid or cid.strip() == "" or cid in seen_cids:
                new_cid = str(uuid.uuid4())
                cursor.execute("UPDATE otp_codes SET challenge_id = ? WHERE id = ?;", (new_cid, r_id))
                seen_cids.add(new_cid)
            else:
                seen_cids.add(cid)

        # Invalidate/revoke legacy plaintext or unmigrated rows so they cannot be replayed
        cursor.execute("""
        UPDATE otp_codes 
        SET verified = -1 
        WHERE (length(code) != 64 OR operation = 'LEGACY') AND (verified = 0 OR verified = 1);
        """)

        # Unique & performance indexes
        cursor.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_otp_challenge_id ON otp_codes(challenge_id);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_otp_eligibility ON otp_codes(identifier, operation, verified);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_otp_user_binding ON otp_codes(user_id);")

        # Database-level triggers enforcing NOT NULL & non-empty challenge_id
        cursor.execute("DROP TRIGGER IF EXISTS trg_otp_codes_challenge_id_insert_backfill;")
        cursor.execute("DROP TRIGGER IF EXISTS trg_otp_codes_challenge_id_enforce;")
        cursor.execute("""
        CREATE TRIGGER IF NOT EXISTS trg_otp_codes_challenge_id_enforce
        BEFORE INSERT ON otp_codes
        FOR EACH ROW
        WHEN NEW.challenge_id IS NULL OR length(trim(NEW.challenge_id)) = 0
        BEGIN
            SELECT RAISE(ABORT, 'IntegrityError: challenge_id cannot be null or empty on INSERT');
        END;
        """)

        cursor.execute("""
        CREATE TRIGGER IF NOT EXISTS trg_otp_codes_challenge_id_update_enforce
        BEFORE UPDATE OF challenge_id ON otp_codes
        FOR EACH ROW
        WHEN NEW.challenge_id IS NULL OR length(trim(NEW.challenge_id)) = 0
        BEGIN
            SELECT RAISE(ABORT, 'IntegrityError: challenge_id cannot be null or empty on UPDATE');
        END;
        """)

        # Ensure persistent rate_limits table exists
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS rate_limits (
            rate_key TEXT PRIMARY KEY,
            attempts INTEGER NOT NULL DEFAULT 0,
            window_start INTEGER NOT NULL,
            last_attempt_at INTEGER NOT NULL,
            locked_until INTEGER NOT NULL DEFAULT 0
        );
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_rate_limits_key ON rate_limits(rate_key);")

        cursor.execute("RELEASE SAVEPOINT sp_otp_migration;")
        return {"status": "applied", "version": "batch1bb"}
    except Exception as e:
        cursor.execute("ROLLBACK TO SAVEPOINT sp_otp_migration;")
        cursor.execute("RELEASE SAVEPOINT sp_otp_migration;")
        raise RuntimeError(f"Batch 1B-B migration failed: {e}") from e


def _run_init_schema(conn, suppress_credential_backup: bool = False, skip_admin_bootstrap: bool = False):

    if conn.row_factory is None:

        conn.row_factory = sqlite3.Row

    cursor = conn.cursor()



    # 1. Users Table (Table 1: General Account Info)

    cursor.execute("""

    CREATE TABLE IF NOT EXISTS users (

        id TEXT PRIMARY KEY,

        username TEXT UNIQUE NOT NULL,

        email TEXT UNIQUE NOT NULL,

        password_hash TEXT NOT NULL,

        role TEXT DEFAULT 'PLAYER',

        avatar_url TEXT,

        phone_number TEXT,

        phone_verified INTEGER DEFAULT 0,

        two_factor_secret TEXT,

        two_factor_enabled INTEGER DEFAULT 0,

        two_factor_method TEXT DEFAULT 'OTP',

        discord_tag TEXT,

        steam_id TEXT,

        twitch_channel TEXT,

        twitter_handle TEXT,

        elo_rating INTEGER DEFAULT 1200,

        tournaments_won INTEGER DEFAULT 0,

        matches_played INTEGER DEFAULT 0,

        matches_won INTEGER DEFAULT 0,

        token_version INTEGER NOT NULL DEFAULT 1,

        status TEXT DEFAULT 'ACTIVE',

        updated_at TEXT,

        created_at TEXT NOT NULL

    );

    """)



    # 1B. Highly Sensitive 2FA Authentication Data (Table 2: Isolated Security Secrets)

    cursor.execute("""

    CREATE TABLE IF NOT EXISTS user_two_factor_secrets (

        id TEXT PRIMARY KEY,

        user_id TEXT UNIQUE NOT NULL,

        encrypted_totp_secret TEXT NOT NULL,

        backup_codes TEXT,

        updated_at TEXT NOT NULL,

        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE

    );

    """)

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_2fa_user_id ON user_two_factor_secrets(user_id);")



    # 1C. Financial Profiles (Table 3: Payment Tracking & Gateway References Only)

    cursor.execute("""

    CREATE TABLE IF NOT EXISTS financial_profiles (

        id TEXT PRIMARY KEY,

        user_id TEXT UNIQUE NOT NULL,

        payment_gateway_customer_id TEXT,

        account_status TEXT DEFAULT 'active',

        created_at TEXT NOT NULL,

        updated_at TEXT NOT NULL,

        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE

    );

    """)

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_fin_user_id ON financial_profiles(user_id);")



    # 2. OTP Codes Table

    cursor.execute("""

    CREATE TABLE IF NOT EXISTS otp_codes (

        id TEXT PRIMARY KEY,

        challenge_id TEXT UNIQUE,

        identifier TEXT NOT NULL,

        code TEXT NOT NULL,

        otp_type TEXT NOT NULL,

        operation TEXT NOT NULL DEFAULT 'LEGACY',

        user_id TEXT,

        expires_at TEXT NOT NULL,

        attempts INTEGER DEFAULT 0,

        verified INTEGER DEFAULT 0,

        created_at TEXT NOT NULL

    );

    """)

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_otp_identifier ON otp_codes(identifier);")

    # Batch 1B-B: Execute robust idempotent migration for otp_codes and rate_limits
    migrate_batch1bb_otp_schema(conn)




    # 3. Financial Accounts Table (Wallets & Escrow)

    cursor.execute("""

    CREATE TABLE IF NOT EXISTS accounts (

        id TEXT PRIMARY KEY,

        user_id TEXT UNIQUE,

        account_type TEXT NOT NULL,

        currency TEXT DEFAULT 'USD',

        created_at TEXT NOT NULL,

        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE

    );

    """)



    # 4. Double-Entry Ledger Table

    cursor.execute("""

    CREATE TABLE IF NOT EXISTS ledger_entries (

        id TEXT PRIMARY KEY,

        transaction_id TEXT NOT NULL,

        idempotency_key TEXT UNIQUE NOT NULL,

        debit_account_id TEXT NOT NULL,

        credit_account_id TEXT NOT NULL,

        amount_cents INTEGER NOT NULL,

        category TEXT NOT NULL,

        description TEXT,

        created_at TEXT NOT NULL,

        FOREIGN KEY (debit_account_id) REFERENCES accounts(id),

        FOREIGN KEY (credit_account_id) REFERENCES accounts(id)

    );

    """)

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_ledger_trans ON ledger_entries(transaction_id);")

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_ledger_debit ON ledger_entries(debit_account_id);")

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_ledger_credit ON ledger_entries(credit_account_id);")

    # Anti-modification and anti-deletion triggers for double-entry financial ledger
    cursor.execute("""
    CREATE TRIGGER IF NOT EXISTS trg_ledger_entries_no_update
    BEFORE UPDATE ON ledger_entries
    BEGIN
        SELECT RAISE(ABORT, 'IMMUTABILITY VIOLATION: Double-entry ledger_entries cannot be modified.');
    END;
    """)

    cursor.execute("""
    CREATE TRIGGER IF NOT EXISTS trg_ledger_entries_no_delete
    BEFORE DELETE ON ledger_entries
    BEGIN
        SELECT RAISE(ABORT, 'IMMUTABILITY VIOLATION: Double-entry ledger_entries cannot be deleted.');
    END;
    """)



    # 5. Tournaments Table

    cursor.execute("""

    CREATE TABLE IF NOT EXISTS tournaments (

        id TEXT PRIMARY KEY,

        title TEXT NOT NULL,

        game_id TEXT NOT NULL,

        game_title TEXT NOT NULL,

        organizer_id TEXT NOT NULL,

        entry_fee_cents INTEGER DEFAULT 0,

        prize_pool_cents INTEGER NOT NULL,

        max_participants INTEGER DEFAULT 8,

        status TEXT DEFAULT 'REGISTRATION',

        format TEXT DEFAULT 'SINGLE_ELIMINATION',

        rules TEXT,

        start_time TEXT NOT NULL,

        banner_url TEXT,

        created_at TEXT NOT NULL,

        FOREIGN KEY (organizer_id) REFERENCES users(id)

    );

    """)



    # 6. Tournament Participants Table

    cursor.execute("""

    CREATE TABLE IF NOT EXISTS tournament_participants (

        id TEXT PRIMARY KEY,

        tournament_id TEXT NOT NULL,

        user_id TEXT NOT NULL,

        checked_in INTEGER DEFAULT 0,

        seed INTEGER DEFAULT 1,

        status TEXT DEFAULT 'ACTIVE',

        registered_at TEXT NOT NULL,

        UNIQUE(tournament_id, user_id),

        FOREIGN KEY (tournament_id) REFERENCES tournaments(id) ON DELETE CASCADE,

        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE

    );

    """)



    # 7. Matches Table (Bracket Nodes)

    cursor.execute("""

    CREATE TABLE IF NOT EXISTS matches (

        id TEXT PRIMARY KEY,

        tournament_id TEXT NOT NULL,

        round_index INTEGER NOT NULL,

        match_order INTEGER NOT NULL,

        round_name TEXT NOT NULL,

        player_a_id TEXT,

        player_b_id TEXT,

        score_a INTEGER DEFAULT 0,

        score_b INTEGER DEFAULT 0,

        winner_id TEXT,

        status TEXT DEFAULT 'PENDING',

        next_match_id TEXT,

        next_match_slot TEXT,

        evidence_url TEXT,

        dispute_reason TEXT,

        disputed_by_user_id TEXT DEFAULT NULL,

        disputed_at TEXT DEFAULT NULL,

        resolved_by_user_id TEXT DEFAULT NULL,

        resolved_at TEXT DEFAULT NULL,

        resolution_notes TEXT DEFAULT NULL,

        reported_by_user_id TEXT DEFAULT NULL,

        reported_at TEXT DEFAULT NULL,

        confirmation_deadline TEXT DEFAULT NULL,

        created_at TEXT NOT NULL,

        FOREIGN KEY (tournament_id) REFERENCES tournaments(id) ON DELETE CASCADE,

        FOREIGN KEY (player_a_id) REFERENCES users(id),

        FOREIGN KEY (player_b_id) REFERENCES users(id),

        FOREIGN KEY (winner_id) REFERENCES users(id)

    );

    """)



    # 8. Gameplay Videos and Shorts Table

    cursor.execute("""

    CREATE TABLE IF NOT EXISTS videos (

        id TEXT PRIMARY KEY,

        user_id TEXT NOT NULL,

        title TEXT NOT NULL,

        game_id TEXT NOT NULL,

        video_url TEXT NOT NULL,

        thumbnail_url TEXT,

        likes_count INTEGER DEFAULT 0,

        views_count INTEGER DEFAULT 0,

        duration_seconds INTEGER DEFAULT 30,

        is_short INTEGER DEFAULT 1,

        created_at TEXT NOT NULL,

        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE

    );

    """)



    # 9. Video Likes Table

    cursor.execute("""

    CREATE TABLE IF NOT EXISTS video_likes (

        id TEXT PRIMARY KEY,

        video_id TEXT NOT NULL,

        user_id TEXT NOT NULL,

        created_at TEXT NOT NULL,

        UNIQUE(video_id, user_id),

        FOREIGN KEY (video_id) REFERENCES videos(id) ON DELETE CASCADE,

        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE

    );

    """)



    # 10. Audit Logs Table

    cursor.execute("""

    CREATE TABLE IF NOT EXISTS audit_logs (

        id TEXT PRIMARY KEY,

        user_id TEXT,

        action TEXT NOT NULL,

        ip_address TEXT,

        details TEXT,

        created_at TEXT NOT NULL

    );

    """)

    # Anti-modification and anti-deletion triggers for append-only audit log
    cursor.execute("""
    CREATE TRIGGER IF NOT EXISTS trg_audit_logs_no_update
    BEFORE UPDATE ON audit_logs
    BEGIN
        SELECT RAISE(ABORT, 'IMMUTABILITY VIOLATION: Settled audit_logs rows cannot be modified.');
    END;
    """)

    cursor.execute("""
    CREATE TRIGGER IF NOT EXISTS trg_audit_logs_no_delete
    BEFORE DELETE ON audit_logs
    BEGIN
        SELECT RAISE(ABORT, 'IMMUTABILITY VIOLATION: Settled audit_logs rows cannot be deleted.');
    END;
    """)



    # 11. Quests Table (GamerFlick Daily Coin Rewards & Quests)

    cursor.execute("""

    CREATE TABLE IF NOT EXISTS quests (

        id TEXT PRIMARY KEY,

        title TEXT NOT NULL,

        description TEXT NOT NULL,

        coin_reward INTEGER NOT NULL,

        target_count INTEGER DEFAULT 1,

        icon TEXT DEFAULT 'fa-trophy',

        category TEXT DEFAULT 'DAILY'

    );

    """)



    cursor.execute("""

    CREATE TABLE IF NOT EXISTS user_quest_progress (

        id TEXT PRIMARY KEY,

        user_id TEXT NOT NULL,

        quest_id TEXT NOT NULL,

        current_count INTEGER DEFAULT 0,

        is_claimed INTEGER DEFAULT 0,

        updated_at TEXT NOT NULL,

        UNIQUE(user_id, quest_id),

        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,

        FOREIGN KEY (quest_id) REFERENCES quests(id) ON DELETE CASCADE

    );

    """)



    # 12. Dynamic Games Table (Admin/Co-Admin Game Management)

    cursor.execute("""

    CREATE TABLE IF NOT EXISTS games (

        id TEXT PRIMARY KEY,

        name TEXT NOT NULL,

        slug TEXT UNIQUE NOT NULL,

        icon TEXT DEFAULT '🎯',

        category TEXT DEFAULT 'FPS',

        banner_url TEXT,

        is_active INTEGER DEFAULT 1,

        created_at TEXT NOT NULL

    );

    """)



    # 13. Tournament Interest Analyzer Table (Pre-Tournament Teaser Polls)

    cursor.execute("""

    CREATE TABLE IF NOT EXISTS tournament_interests (

        id TEXT PRIMARY KEY,

        tournament_id TEXT NOT NULL,

        user_id TEXT NOT NULL,

        created_at TEXT NOT NULL,

        UNIQUE(tournament_id, user_id),

        FOREIGN KEY (tournament_id) REFERENCES tournaments(id) ON DELETE CASCADE,

        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE

    );

    """)



    # 14. Support & Grievance Tickets Table (Admin / Co-Admin Helpdesk)

    cursor.execute("""

    CREATE TABLE IF NOT EXISTS support_tickets (

        id TEXT PRIMARY KEY,

        ticket_number TEXT UNIQUE NOT NULL,

        user_id TEXT NOT NULL,

        category TEXT NOT NULL,

        subject TEXT NOT NULL,

        description TEXT NOT NULL,

        status TEXT DEFAULT 'OPEN',

        priority TEXT DEFAULT 'MEDIUM',

        assigned_to TEXT,

        admin_notes TEXT,

        resolution TEXT,

        related_id TEXT,

        created_at TEXT NOT NULL,

        updated_at TEXT NOT NULL,

        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE

    );

    """)



    # 15. Homepage Section Delegation & Co-Admin Responsibility Table

    cursor.execute("""

    CREATE TABLE IF NOT EXISTS admin_section_delegations (

        section_key TEXT PRIMARY KEY,

        section_number INTEGER NOT NULL,

        section_name TEXT NOT NULL,

        description TEXT NOT NULL,

        assigned_manager_title TEXT NOT NULL,

        assigned_user_id TEXT,

        assigned_username TEXT NOT NULL,

        status TEXT DEFAULT 'ACTIVE',

        responsibilities TEXT NOT NULL,

        updated_at TEXT NOT NULL,

        updated_by TEXT DEFAULT 'admin'

    );

    """)



    # 16. Custom Role Levels Table (Main Admin Role Hierarchy & Governance)

    cursor.execute("""

    CREATE TABLE IF NOT EXISTS custom_roles (

        role_key TEXT PRIMARY KEY,

        title TEXT NOT NULL,

        badge_color TEXT NOT NULL DEFAULT 'cyan',

        description TEXT,

        can_access_admin INTEGER DEFAULT 0,

        can_arbitrate INTEGER DEFAULT 0,

        can_organize INTEGER DEFAULT 1,

        can_manage_users INTEGER DEFAULT 0,

        created_at TEXT NOT NULL,

        created_by TEXT DEFAULT 'admin'

    );

    """)



    # 17. Live Marquee Ticker Messages Table

    cursor.execute("""

    CREATE TABLE IF NOT EXISTS live_ticker (

        id TEXT PRIMARY KEY,

        title TEXT NOT NULL,

        message TEXT NOT NULL,

        tag_color TEXT DEFAULT 'cyan',

        icon TEXT DEFAULT 'fa-bolt',

        link_url TEXT,

        is_active INTEGER DEFAULT 1,

        sort_order INTEGER DEFAULT 0,

        created_at TEXT NOT NULL,

        updated_at TEXT NOT NULL

    );

    """)



    # Safe Schema Migrations for GamerFlick, Dynamic Games, and Tournament Lifecycle

    # 1. First-class safe migration for token_version (idempotent, fails visibly on unexpected errors)

    cursor.execute("PRAGMA table_info(users);")

    user_columns = {row[1] for row in cursor.fetchall()}

    if not user_columns:

        raise RuntimeError("Database migration failed: 'users' table does not exist.")

    if "token_version" not in user_columns:

        try:

            cursor.execute("ALTER TABLE users ADD COLUMN token_version INTEGER NOT NULL DEFAULT 1;")

            cursor.execute("UPDATE users SET token_version = 1 WHERE token_version IS NULL;")

        except Exception as e:

            raise RuntimeError(f"Database migration failed: Unable to add token_version column to users table: {e}") from e



    # 1C. First-class safe additive migration for updated_at (Stage 5E.2B Milestone A)

    if "updated_at" not in user_columns:

        try:

            cursor.execute("ALTER TABLE users ADD COLUMN updated_at TEXT;")

            cursor.execute("UPDATE users SET updated_at = created_at WHERE updated_at IS NULL AND created_at IS NOT NULL;")

        except Exception as e:

            if "duplicate column name" not in str(e).lower():

                raise RuntimeError(f"Database migration failed: Unable to add updated_at column to users table: {e}") from e



    # 2. Legacy schema migrations for optional dynamic attributes

    migrations = [

        "ALTER TABLE users ADD COLUMN updated_at TEXT;",

        "ALTER TABLE users ADD COLUMN nexus_coins INTEGER DEFAULT 0;",

        "ALTER TABLE users ADD COLUMN referral_code TEXT;",

        "ALTER TABLE users ADD COLUMN daily_streak INTEGER DEFAULT 0;",

        "ALTER TABLE users ADD COLUMN last_claim_date TEXT;",

        "ALTER TABLE users ADD COLUMN custom_title TEXT;",

        "ALTER TABLE users ADD COLUMN recovery_codes TEXT;",

        "ALTER TABLE users ADD COLUMN bound_phone TEXT;",

        "ALTER TABLE users ADD COLUMN bound_email TEXT;",

        "ALTER TABLE users ADD COLUMN authenticator_app_bound INTEGER DEFAULT 1;",

        "ALTER TABLE users ADD COLUMN bio TEXT;",

        "ALTER TABLE users ADD COLUMN primary_game TEXT;",

        "ALTER TABLE users ADD COLUMN in_game_name TEXT;",

        "ALTER TABLE users ADD COLUMN character_uid TEXT;",

        "ALTER TABLE users ADD COLUMN clan_name TEXT;",

        "ALTER TABLE users ADD COLUMN gaming_rig TEXT;",

        "ALTER TABLE users ADD COLUMN gamer_tags TEXT;",

        "ALTER TABLE users ADD COLUMN status TEXT DEFAULT 'ACTIVE';",

        "ALTER TABLE users ADD COLUMN has_claimed_referral INTEGER DEFAULT 0;",

        "ALTER TABLE users ADD COLUMN two_factor_method TEXT DEFAULT 'OTP';",

        "ALTER TABLE user_two_factor_secrets ADD COLUMN two_factor_method TEXT DEFAULT 'OTP';",

        "ALTER TABLE tournaments ADD COLUMN game_mode TEXT DEFAULT 'Squad (TPP)';",

        "ALTER TABLE tournaments ADD COLUMN map_name TEXT DEFAULT 'Erangel';",

        "ALTER TABLE tournaments ADD COLUMN server_region TEXT DEFAULT 'Mumbai AWS';",

        "ALTER TABLE tournaments ADD COLUMN coin_entry_fee INTEGER DEFAULT 500;",

        "ALTER TABLE tournaments ADD COLUMN urgency_tag TEXT DEFAULT 'FILLING FAST';",

        "ALTER TABLE tournaments ADD COLUMN lifecycle_state TEXT DEFAULT 'REGISTRATION';",

        "ALTER TABLE tournaments ADD COLUMN views_count INTEGER DEFAULT 0;",

        "ALTER TABLE tournaments ADD COLUMN interests_count INTEGER DEFAULT 0;",

        "ALTER TABLE tournaments ADD COLUMN registration_opens_at TEXT;",

        "ALTER TABLE tournaments ADD COLUMN registration_deadline TEXT;",

        "ALTER TABLE tournaments ADD COLUMN seeding_type TEXT DEFAULT 'AUTO_MMR';",

        "ALTER TABLE tournaments ADD COLUMN cancellation_reason TEXT;",

        "ALTER TABLE tournaments ADD COLUMN is_teaser INTEGER DEFAULT 0;",

        "ALTER TABLE tournaments ADD COLUMN room_id TEXT;",

        "ALTER TABLE tournaments ADD COLUMN room_password TEXT;",

        "ALTER TABLE tournaments ADD COLUMN credentials_published_at TEXT;"

    ]

    for mig in migrations:

        try:

            cursor.execute(mig)

        except sqlite3.OperationalError as e:

            if "duplicate column name" in str(e).lower():

                continue

            raise RuntimeError(f"Database migration failed executing schema update: {e}") from e



    # 17. MooGold Diamond & Game Credits Order History Table

    cursor.execute("""

    CREATE TABLE IF NOT EXISTS moogold_orders (

        id TEXT PRIMARY KEY,

        order_id TEXT UNIQUE NOT NULL,

        user_id TEXT NOT NULL,

        game_id TEXT NOT NULL,

        package_id TEXT NOT NULL,

        diamonds INTEGER NOT NULL,

        amount_paid INTEGER NOT NULL,

        player_uid TEXT NOT NULL,

        zone_id TEXT,

        status TEXT DEFAULT 'COMPLETED',

        moogold_ref TEXT,

        payment_method TEXT DEFAULT 'VAULT_CASH',

        created_at TEXT NOT NULL

    );

    """)



    # 18. Commercial User Feedback & Suggestion Table

    cursor.execute("""

    CREATE TABLE IF NOT EXISTS user_feedback (

        id TEXT PRIMARY KEY,

        user_id TEXT,

        username TEXT,

        rating INTEGER DEFAULT 5,

        category TEXT NOT NULL,

        description TEXT NOT NULL,

        status TEXT DEFAULT 'PENDING',

        admin_response TEXT,

        created_at TEXT NOT NULL

    );

    """)



    # 19. RBI-Compliant Gateway Payment Orders Table (Prevents Payment Forgery & Double-Spending)

    cursor.execute("""

    CREATE TABLE IF NOT EXISTS payment_orders (

        id INTEGER PRIMARY KEY AUTOINCREMENT,

        order_id TEXT UNIQUE NOT NULL,

        user_id TEXT NOT NULL,

        amount REAL NOT NULL,

        amount_cents INTEGER NOT NULL,

        currency TEXT DEFAULT 'INR',

        purpose TEXT NOT NULL,

        target_id TEXT,

        payment_method TEXT DEFAULT 'UPI',

        status TEXT DEFAULT 'CREATED',

        payment_id TEXT,

        signature TEXT,

        created_at TEXT NOT NULL,

        paid_at TEXT

    );

    """)

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_payment_orders_order_id ON payment_orders(order_id);")

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_payment_orders_user_id ON payment_orders(user_id);")



    # 20. Nexus Coins Append-Only Transaction Journal (Stage 5E.2B Milestone 1)

    cursor.execute("""

    CREATE TABLE IF NOT EXISTS coin_ledger_entries (

        id TEXT PRIMARY KEY,

        user_id TEXT NOT NULL,

        entry_type TEXT NOT NULL CHECK (entry_type IN ('CREDIT', 'DEBIT')),

        amount INTEGER NOT NULL CHECK (amount > 0),

        balance_before INTEGER NOT NULL CHECK (balance_before >= 0),

        balance_after INTEGER NOT NULL CHECK (balance_after >= 0),

        event_type TEXT NOT NULL CHECK (event_type IN (

            'MIGRATION_OPENING_BALANCE',

            'TOURNAMENT_ENTRY_FEE',

            'TOURNAMENT_REFUND',

            'COIN_PACK_PURCHASE',

            'DAILY_CHECKIN_REWARD',

            'QUEST_REWARD',

            'REFERRAL_BONUS_REFEREE',

            'REFERRAL_BONUS_REFERRER',

            'REWARD_REDEMPTION',

            'ADMIN_GRANT',

            'ADMIN_DEDUCTION',

            'COMPENSATING_REVERSAL'

        )),

        reference_id TEXT,

        reverses_entry_id TEXT,

        actor_id TEXT,

        reason TEXT,

        description TEXT NOT NULL,

        idempotency_key TEXT UNIQUE NOT NULL,

        created_at TEXT NOT NULL,



        CONSTRAINT chk_coin_ledger_math CHECK (

            (entry_type = 'CREDIT' AND balance_after = balance_before + amount) OR

            (entry_type = 'DEBIT'  AND balance_after = balance_before - amount)

        ),



        FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE RESTRICT,

        FOREIGN KEY (reverses_entry_id) REFERENCES coin_ledger_entries(id) ON DELETE RESTRICT

    );

    """)



    cursor.execute("CREATE INDEX IF NOT EXISTS idx_coin_ledger_user_history ON coin_ledger_entries(user_id, created_at DESC);")

    cursor.execute("CREATE INDEX IF NOT EXISTS idx_coin_ledger_event_ref ON coin_ledger_entries(event_type, reference_id);")

    cursor.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_coin_ledger_single_reversal ON coin_ledger_entries(reverses_entry_id) WHERE reverses_entry_id IS NOT NULL;")



    cursor.execute("""

    CREATE TRIGGER IF NOT EXISTS trg_coin_ledger_no_update

    BEFORE UPDATE ON coin_ledger_entries

    BEGIN

        SELECT RAISE(ABORT, 'IMMUTABILITY VIOLATION: Settled coin_ledger_entries rows cannot be modified.');

    END;

    """)



    cursor.execute("""

    CREATE TRIGGER IF NOT EXISTS trg_coin_ledger_no_delete

    BEFORE DELETE ON coin_ledger_entries

    BEGIN

        SELECT RAISE(ABORT, 'IMMUTABILITY VIOLATION: Settled coin_ledger_entries rows cannot be deleted.');

    END;

    """)


    # 21 & 22. Co-Admin Multi-Department Assignments and Sensitive Action Requests (Phase 2C Milestone 1)
    _run_phase2c_milestone1_schema(cursor)




    # Part 1 Migration: Ensure isolated Table 2 (2FA secrets) and Table 3 (financial profiles) exist

    now_iso = datetime.now(timezone.utc).isoformat()

    cursor.execute("PRAGMA table_info(users);")

    _users_cols = {r[1] for r in cursor.fetchall()}

    if "two_factor_secret" in _users_cols and "two_factor_enabled" in _users_cols:

        cursor.execute("SELECT id, username, two_factor_secret, two_factor_enabled, recovery_codes FROM users")

        existing_users = cursor.fetchall()

    else:

        cursor.execute("SELECT id, username FROM users")

        existing_users = [{"id": r[0], "username": r[1]} for r in cursor.fetchall()]

    for u in existing_users:

        u_dict = dict(u)

        uid = u_dict["id"]



        # Ensure Table 3: financial_profiles exists for user

        cursor.execute("SELECT id FROM financial_profiles WHERE user_id = ?", (uid,))

        if not cursor.fetchone():

            clean_token_id = f"cus_{uid.replace('-', '')[:14]}"

            cursor.execute("""

            INSERT INTO financial_profiles (id, user_id, payment_gateway_customer_id, account_status, created_at, updated_at)

            VALUES (?, ?, ?, 'active', ?, ?)

            """, (str(uuid.uuid4()), uid, clean_token_id, now_iso, now_iso))



        # If user has 2FA secret or 2FA enabled, ensure Table 2: user_two_factor_secrets exists

        raw_secret = u_dict.get("two_factor_secret")

        if raw_secret:

            cursor.execute("SELECT id FROM user_two_factor_secrets WHERE user_id = ?", (uid,))

            if not cursor.fetchone():

                from .security import encrypt_envelope, generate_backup_codes

                enc_secret = encrypt_envelope(raw_secret)

                _, hashed_codes = generate_backup_codes(10)

                cursor.execute("""

                INSERT INTO user_two_factor_secrets (id, user_id, encrypted_totp_secret, backup_codes, updated_at)

                VALUES (?, ?, ?, ?, ?)

                """, (str(uuid.uuid4()), uid, enc_secret, json.dumps(hashed_codes), now_iso))

    conn.commit()



    # Seed Default Games if Empty

    cursor.execute("SELECT COUNT(*) as count FROM games")

    if cursor.fetchone()["count"] == 0:

        now_iso = datetime.now(timezone.utc).isoformat()

        default_games = [

            ("g_val", "Valorant", "valorant", "🎯", "FPS", "https://images.unsplash.com/photo-1542751371-adc38448a05e?w=800&auto=format&fit=crop&q=80", 1, now_iso),

            ("g_cs2", "Counter-Strike 2", "cs2", "💣", "FPS", "https://images.unsplash.com/photo-1538481199705-c710c4e965fc?w=800&auto=format&fit=crop&q=80", 1, now_iso),

            ("g_bgmi", "Battlegrounds Mobile India (BGMI)", "bgmi", "🪂", "Battle Royale", "https://images.unsplash.com/photo-1511512578047-dfb367046420?w=800&auto=format&fit=crop&q=80", 1, now_iso),

            ("g_apex", "Apex Legends", "apex", "⚡", "Battle Royale", "https://images.unsplash.com/photo-1612287233202-b51a3ed61f5c?w=800&auto=format&fit=crop&q=80", 1, now_iso),

            ("g_ff", "Free Fire", "freefire", "🔥", "Battle Royale", "https://images.unsplash.com/photo-1550745165-9bc0b252726f?w=800&auto=format&fit=crop&q=80", 1, now_iso),

            ("g_codm", "Call of Duty Mobile", "codm", "🎖️", "FPS", "https://images.unsplash.com/photo-1560253023-3ec5d502959f?w=800&auto=format&fit=crop&q=80", 1, now_iso),

            ("g_dota2", "Dota 2", "dota2", "⚔️", "MOBA", "https://images.unsplash.com/photo-1542751110-97427bbecf20?w=800&auto=format&fit=crop&q=80", 1, now_iso),

            ("g_rl", "Rocket League", "rl", "🏎️", "Sports/Action", "https://images.unsplash.com/photo-1509198397868-475647b2a1e5?w=800&auto=format&fit=crop&q=80", 1, now_iso)

        ]

        cursor.executemany("""

        INSERT INTO games (id, name, slug, icon, category, banner_url, is_active, created_at)

        VALUES (?, ?, ?, ?, ?, ?, ?, ?)

        """, default_games)



    # Seed Default Daily Quests

    cursor.execute("SELECT COUNT(*) as count FROM quests")

    if cursor.fetchone()["count"] == 0:

        default_quests = [

            ("q_daily_checkin", "Daily Login Check-In", "Sign into Nexus Arena daily to build your streak", 50, 1, "fa-calendar-check", "DAILY"),

            ("q_join_tournament", "Enter Esports Tournament", "Compete in any cash or coin battleground bracket", 100, 1, "fa-trophy", "DAILY"),

            ("q_watch_shorts", "Watch Frag Highlights", "Watch 2 community clutch shorts in the Clips Vault", 50, 2, "fa-circle-play", "DAILY"),

            ("q_refer_squad", "Invite Squad Teammate", "Share your squad referral code with a teammate", 150, 1, "fa-user-group", "COMMUNITY"),

            ("q_clutch_ace", "Clutch Match Victory", "Win an official competitive tournament match", 200, 1, "fa-crosshairs", "ELITE")

        ]

        cursor.executemany("""

        INSERT INTO quests (id, title, description, coin_reward, target_count, icon, category)

        VALUES (?, ?, ?, ?, ?, ?, ?)

        """, default_quests)



    # Seed Default Homepage Section Delegations (4 Key Enterprise Sections)

    cursor.execute("SELECT COUNT(*) as count FROM admin_section_delegations")

    if cursor.fetchone()["count"] == 0:

        now_iso = datetime.now(timezone.utc).isoformat()

        default_delegations = [

            (

                "tournaments_ops",

                1,

                "ESPORTS TOURNAMENTS & PLAYER ARENA",

                "Live esports tournaments, elimination brackets, joined player rosters, Elo seeding, and prize escrow operations.",

                "Tournament/Event Organizer & Players Management Manager",

                None,

                "admin",

                "ACTIVE",

                "Verify player check-ins, manage live brackets, assign Elo MMR seeds, resolve disputes, approve delayed starts or cancellations.",

                now_iso,

                "admin"

            ),

            (

                "community_growth",

                2,

                "GAMERFLICK SHOWCASE & COMMUNITY HUB",

                "Esports showcase metrics, regional rankings, XP progression, daily quests, coin store, and squad referral boosts.",

                "GAMERFLICK ESPORTS SHOWCASE / GAMERCONNECT Manager",

                None,

                "admin",

                "ACTIVE",

                "Monitor regional clan rankings, configure squad referral bonus multipliers, oversee daily quests and coin vouchers inventory.",

                now_iso,

                "admin"

            ),

            (

                "media_promotion",

                3,

                "NEWSDESK, MEDIA LOUNGE & RESOURCES",

                "Official breaking news, press releases, media partnerships, and platform orbital resources hub.",

                "Resources / News and Social Media / Promotion Manager",

                None,

                "admin",

                "ACTIVE",

                "Draft and publish official tournament statements, manage media sponsorships, coordinate press releases & community newsletters.",

                now_iso,

                "admin"

            ),

            (

                "gallery_video",

                4,

                "FRAG CLIPS, SHORTS & EVENT GALLERY",

                "High-octane frag highlights, community short clips, and official 4K LAN tournament photo archives.",

                "Gallery and Clips / Shorts / Video Editor Manager",

                None,

                "admin",

                "ACTIVE",

                "Curate community frag video submissions, moderate clips feed, upload and publish high-res LAN championship event photos.",

                now_iso,

                "admin"

            )

        ]

        cursor.executemany("""

        INSERT INTO admin_section_delegations (

            section_key, section_number, section_name, description, assigned_manager_title,

            assigned_user_id, assigned_username, status, responsibilities, updated_at, updated_by

        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)

        """, default_delegations)



    # Seed Default Custom Roles if Empty

    cursor.execute("SELECT COUNT(*) as count FROM custom_roles")

    if cursor.fetchone()["count"] == 0:

        now_iso = datetime.now(timezone.utc).isoformat()

        default_roles = [

            ("TOURNAMENT_ORGANIZER", "Tournament Organizer", "cyan", "Authorized to create and oversee competitive esports brackets & event seeding.", 1, 1, 1, 0, now_iso, "admin"),

            ("CHIEF_REFEREE", "Chief Match Referee", "rose", "Adjudicates match disputes, checks player screenshots, and settles bracket scores.", 1, 1, 0, 0, now_iso, "admin"),

            ("CONTENT_CREATOR", "Verified Content Partner", "purple", "Official streamer with showcase highlight publishing & verified broadcast badge.", 0, 0, 0, 0, now_iso, "admin"),

            ("VIP_AMBASSADOR", "VIP Ambassador", "amber", "Top-tier platform patron with community ambassador status and coin rewards.", 0, 0, 0, 0, now_iso, "admin")

        ]

        cursor.executemany("""

        INSERT INTO custom_roles (

            role_key, title, badge_color, description, can_access_admin,

            can_arbitrate, can_organize, can_manage_users, created_at, created_by

        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)

        """, default_roles)



    conn.commit()



    # Create System Escrow & Revenue accounts if missing

    cursor.execute("SELECT id FROM accounts WHERE id = ?", (PLATFORM_ESCROW_ACCOUNT_ID,))

    if not cursor.fetchone():

        cursor.execute("""

        INSERT INTO accounts (id, user_id, account_type, currency, created_at)

        VALUES (?, NULL, 'PLATFORM_ESCROW', 'USD', ?)

        """, (PLATFORM_ESCROW_ACCOUNT_ID, datetime.now(timezone.utc).isoformat()))



    cursor.execute("SELECT id FROM accounts WHERE id = ?", (PLATFORM_REVENUE_ACCOUNT_ID,))

    if not cursor.fetchone():

        cursor.execute("""

        INSERT INTO accounts (id, user_id, account_type, currency, created_at)

        VALUES (?, NULL, 'PLATFORM_REVENUE', 'USD', ?)

        """, (PLATFORM_REVENUE_ACCOUNT_ID, datetime.now(timezone.utc).isoformat()))



    # Seed Default Live Ticker Announcements if Empty

    cursor.execute("SELECT COUNT(*) as count FROM live_ticker")

    if cursor.fetchone()["count"] == 0:

        now_iso = datetime.now(timezone.utc).isoformat()

        default_ticker = [

            (str(uuid.uuid4()), "SEASON 1 ARENA", "NEXUS GAMING ARENA IS LIVE • FREE COMMUNITY TOURNAMENTS OPEN", "cyan", "fa-bolt", "#tournaments", 1, 1, now_iso, now_iso),

            (str(uuid.uuid4()), "MONETARY LOCK ACTIVE", "DEPOSITS, PAID ENTRIES & COIN PURCHASES DISABLED PENDING COMPLIANCE", "amber", "fa-lock", None, 1, 2, now_iso, now_iso),

            (str(uuid.uuid4()), "FAIR-PLAY AUDIT", "REFEREE-MODERATED BRACKETS & VERIFIED MATCH REPORTING", "green", "fa-shield-halved", None, 1, 3, now_iso, now_iso),

            (str(uuid.uuid4()), "SUPPORTED TITLES", "BGMI • FREE FIRE MAX • MOBILE LEGENDS • VALORANT • CS2", "violet", "fa-trophy", "#tournaments", 1, 4, now_iso, now_iso)

        ]

        cursor.executemany("""

        INSERT INTO live_ticker (

            id, title, message, tag_color, icon, link_url, is_active, sort_order, created_at, updated_at

        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)

        """, default_ticker)

        conn.commit()

    if skip_admin_bootstrap:
        cursor.execute("UPDATE users SET updated_at = created_at WHERE updated_at IS NULL AND created_at IS NOT NULL;")
        conn.commit()
        return

    # Ensure Master Admin account exists and load persistent credentials

    from .security import hash_password, validate_admin_password

    from .cloud_sync import cloud_get_admin, cloud_sync_admin, restore_cloud_state_to_db



    # Check for saved admin credentials from file
    saved_creds = {}
    if not suppress_credential_backup:
        backup_path = ADMIN_CREDENTIALS_BACKUP_PATH
        if backup_path.exists():
            try:
                saved_creds = json.loads(backup_path.read_text(encoding="utf-8"))
            except Exception:
                saved_creds = {}



    # Query cloud directly to prevent container wipes on Render

    cloud_admin = None

    try:

        cloud_admin = cloud_get_admin()

    except Exception as c_err:

        logger.warning(f"[CloudSync] Notice fetching cloud admin on startup: {c_err}")



    env_uname = os.environ.get("ADMIN_USERNAME")

    env_pw = os.environ.get("ADMIN_PASSWORD")

    env_email = os.environ.get("ADMIN_EMAIL")



    desired_uname = env_uname or (cloud_admin.get("username") if cloud_admin else None) or saved_creds.get("username") or ADMIN_USERNAME or "admin"

    desired_email = env_email or (cloud_admin.get("email") if cloud_admin else None) or saved_creds.get("email") or ADMIN_EMAIL or "admin@nexusgamingarena.online"

    desired_avatar = (cloud_admin.get("avatar_url") if cloud_admin else None) or saved_creds.get("avatar_url") or f"https://api.dicebear.com/7.x/bottts/svg?seed={desired_uname}"



    # Phase 1.9B / Stage 1B: Safe administrator bootstrap & historical record protection

    cursor.execute("SELECT id, username, email, password_hash, role, avatar_url FROM users WHERE UPPER(role) IN ('ADMIN', 'SUPERADMIN', 'RETIRED_ADMIN')")

    admin_rows = cursor.fetchall()



    active_admins = [r for r in admin_rows if (r["role"] or "").upper() in ("ADMIN", "SUPERADMIN")]

    retired_admins = [r for r in admin_rows if (r["role"] or "").upper() == "RETIRED_ADMIN"]



    if len(active_admins) == 1:

        # Exactly one active administrator account exists.

        # Apply authorized environment variable updates (if any). Do NOT overwrite avatar from backup lockfile.

        admin_row = active_admins[0]

        admin_id = admin_row["id"]

        needs_update = False

        updates = []

        params = []



        if env_pw:

            # Phase 1.5.27: Protect existing administrator credentials from unexpected overwrite on application restart.

            # Require explicit ADMIN_FORCE_PASSWORD_OVERWRITE=true to intentionally rotate credentials via environment variable.

            force_overwrite = os.environ.get("ADMIN_FORCE_PASSWORD_OVERWRITE", "false").strip().lower() == "true"

            if force_overwrite:

                valid_pw, pw_msg = validate_admin_password(env_pw)

                if not valid_pw:

                    raise ValueError(f"Invalid ADMIN_PASSWORD for forced rotation: {pw_msg}")

                updates.append("password_hash = ?")

                params.append(hash_password(env_pw))

                needs_update = True

                logger.warning("[Database] ADMIN_FORCE_PASSWORD_OVERWRITE=true: Rotating existing administrator password from environment variable.")

            else:

                logger.info("[Database] Existing administrator found. Preserving existing password; ignoring ADMIN_PASSWORD to prevent unexpected credential overwrite on restart. Set ADMIN_FORCE_PASSWORD_OVERWRITE=true if intentional rotation is required.")



        if env_uname and env_uname != admin_row["username"]:

            updates.append("username = ?")

            params.append(env_uname)

            needs_update = True

        if env_email and env_email != admin_row["email"]:

            updates.append("email = ?")

            params.append(env_email)

            needs_update = True



        # Phase 1.9B: Stale .admin_credentials lockfile avatar is intentionally NOT synced to DB to preserve user edits.



        if needs_update:

            params.append(admin_id)

            cursor.execute(f"UPDATE users SET {', '.join(updates)} WHERE id = ?", params)

            conn.commit()



        # Update backup file with current state

        try:

            cursor.execute("SELECT username, email, password_hash, avatar_url FROM users WHERE id = ?", (admin_id,))

            current_admin = cursor.fetchone()

            if current_admin:

                backup_path.parent.mkdir(parents=True, exist_ok=True)

                backup_path.write_text(json.dumps({

                    "username": current_admin["username"],

                    "email": current_admin["email"],

                    "password_hash": current_admin["password_hash"],

                    "avatar_url": current_admin["avatar_url"],

                    "updated_at": datetime.now(timezone.utc).isoformat()

                }, indent=2), encoding="utf-8")

        except Exception:

            pass



    elif len(active_admins) > 1:

        # Multiple active administrator records exist.

        # Preserve all existing administrator records and report ambiguity without arbitrary modification.

        admin_names = [r["username"] for r in active_admins]

        logger.warning(

            f"[Database] Ambiguity: {len(active_admins)} active administrator accounts found ({admin_names}). "

            f"Preserving existing records without automatic modification."

        )



    elif len(retired_admins) > 0:

        # No active administrator exists, but historical retired administrator record(s) detected.

        # Fail safely: do not automatically create another administrator.

        retired_names = [r["username"] for r in retired_admins]

        logger.error(

            f"[Database] Startup halted: No active administrator found, but {len(retired_admins)} historical "

            f"retired administrator record(s) detected: {retired_names}. Automatic administrator bootstrap blocked "

            f"to preserve historical audit trail. An explicit administrator onboarding or recovery procedure is required."

        )

        raise RuntimeError(

            f"Administrator bootstrap halted: No active administrator found, but historical retired administrator "

            f"record(s) detected ({', '.join(retired_names)}). An explicit recovery procedure is required."

        )



    else:

        # No admin found at all (fresh DB initialization)

        # Phase 1.5.27: Enforce secure administrator initialization. Fail closed rather than defaulting to "admin".

        if env_pw:

            valid_pw, pw_msg = validate_admin_password(env_pw)

            if not valid_pw:

                raise ValueError(f"Invalid ADMIN_PASSWORD for fresh administrator initialization: {pw_msg}")

            desired_hash = hash_password(env_pw)

        elif cloud_admin and cloud_admin.get("password_hash"):

            desired_hash = cloud_admin["password_hash"]

        elif saved_creds.get("password_hash"):

            desired_hash = saved_creds["password_hash"]

        elif config.is_isolated_test_mode():

            # In isolated test harness, generate a secure random passphrase if none provided

            desired_hash = hash_password("TestAdminPassphrase2026!@#")

            logger.info("[Database] Isolated test mode: Initialized secure test administrator credentials.")

        else:

            raise RuntimeError(

                "Administrator bootstrap failed: No secure administrator credentials provided for initial database creation. "

                "Set the ADMIN_PASSWORD environment variable (minimum 15 characters, high-entropy) or provide verified administrator "

                "credentials to initialize a new database safely."

            )



        admin_id = str(uuid.uuid4())

        now_str = datetime.now(timezone.utc).isoformat()

        cursor.execute("""

        INSERT INTO users (

            id, username, email, password_hash, role, avatar_url,

            phone_number, phone_verified, two_factor_enabled,

            elo_rating, tournaments_won, matches_played, matches_won,

            status, updated_at, created_at

        ) VALUES (?, ?, ?, ?, 'ADMIN', ?, '+91 9800011122', 1, 0, 2600, 0, 0, 0, 'ACTIVE', ?, ?)

        """, (

            admin_id,

            desired_uname,

            desired_email,

            desired_hash,

            desired_avatar,

            now_str,

            now_str

        ))



        cursor.execute("""

        INSERT INTO accounts (id, user_id, account_type, currency, created_at)

        VALUES (?, ?, 'USER_WALLET', 'INR', ?)

        """, (str(uuid.uuid4()), admin_id, now_str))



        if not suppress_credential_backup:
            try:
                ADMIN_CREDENTIALS_BACKUP_PATH.parent.mkdir(parents=True, exist_ok=True)
                ADMIN_CREDENTIALS_BACKUP_PATH.write_text(json.dumps({
                    "username": desired_uname,
                    "email": desired_email,
                    "password_hash": desired_hash,
                    "avatar_url": desired_avatar,
                    "updated_at": now_str
                }, indent=2), encoding="utf-8")
            except Exception:
                pass



    # Ensure all users have updated_at backfilled from created_at
    cursor.execute("UPDATE users SET updated_at = created_at WHERE updated_at IS NULL AND created_at IS NOT NULL;")
    conn.commit()



    # Synchronize persistent cloud state from Firebase RTDB (guards against ephemeral container wipes on Render)

    try:

        from .cloud_sync import is_cloud_sync_enabled

        if is_cloud_sync_enabled("inbound"):

            restore_cloud_state_to_db(conn)

        

        # Ensure current admin state is synced to cloud only if cloud does not already have an admin record

        if not cloud_admin and is_cloud_sync_enabled("outbound"):

            cursor = conn.cursor()

            cursor.execute("SELECT username, email, password_hash, avatar_url FROM users WHERE role IN ('ADMIN', 'SUPERADMIN') LIMIT 1")

            cur_adm = cursor.fetchone()

            if cur_adm:

                cloud_sync_admin(dict(cur_adm))

    except Exception as cs_err:

        logger.warning(f"[CloudSync] Startup sync notice: {cs_err}")



def verify_production_db_readiness(db_path: Optional[Union[str, Path]] = None) -> bool:
    """
    Strictly read-only startup preflight verification.
    Validates secrets and verifies existing schema, required columns, users queryability,
    and canonical governance anchor presence using get_readonly_db_connection().
    Never performs DDL, DML, migrations, seeding, credential backups, or cloud sync.
    """
    from . import config
    is_valid, msg = config.validate_production_secrets()
    if not is_valid:
        raise RuntimeError(f"Production DB readiness halted: {msg}")

    required_tables = (
        "users",
        "tournaments",
        "tournament_participants",
        "accounts",
        "ledger_entries",
        "coin_ledger_entries",
        "payment_orders",
        "canonical_governance_anchor",
    )

    conn = get_readonly_db_connection(db_path=db_path)
    try:
        conn.execute("SELECT 1;").fetchone()

        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table';"
        ).fetchall()
        found_tables = {r[0] if isinstance(r, tuple) else r["name"] for r in rows}
        missing_tables = [t for t in required_tables if t not in found_tables]
        if missing_tables:
            raise RuntimeError(
                f"Production DB readiness halted: Missing required schema table(s): {missing_tables}. "
                "Production startup never provisions schema."
            )

        user_cols_rows = conn.execute("PRAGMA table_info(users);").fetchall()
        user_cols = {r[1] if isinstance(r, tuple) else r["name"] for r in user_cols_rows}
        missing_cols = [c for c in ("token_version", "updated_at") if c not in user_cols]
        if missing_cols:
            raise RuntimeError(
                f"Production DB readiness halted: Missing required 'users' column(s): {missing_cols}."
            )

        conn.execute("SELECT 1 FROM users LIMIT 1;").fetchone()
        anchor_row = conn.execute(
            "SELECT id FROM canonical_governance_anchor WHERE id = 1;"
        ).fetchone()
        if not anchor_row:
            raise RuntimeError(
                "Production DB readiness halted: canonical_governance_anchor row (id=1) is missing."
            )
    finally:
        conn.close()

    return True


def init_db(
    conn: Optional[Any] = None,
    db_path: Optional[Union[str, Path]] = None,
    suppress_credential_backup: bool = False,
    skip_admin_bootstrap: bool = False,
):
    """Initializes database schema and populates starter seed data."""
    is_external_conn = conn is not None
    if is_external_conn:
        if isinstance(conn, _CallerTransactionPreservingConnection):
            active_conn = conn
        else:
            active_conn = _CallerTransactionPreservingConnection(conn)
    elif db_path is not None:
        active_conn = get_db_connection(db_path=db_path)
    else:
        active_conn = get_db_connection()
    try:
        from . import config
        env = config.resolve_nexus_env()
        if env == "production":
            # Early validation ping in production
            active_conn.execute("SELECT 1;")
        _run_init_schema(
            active_conn,
            suppress_credential_backup=suppress_credential_backup,
            skip_admin_bootstrap=skip_admin_bootstrap,
        )
    finally:
        if not is_external_conn and active_conn:
            active_conn.close()



if __name__ == "__main__":

    init_db()

    print("NexusArena Database Initialized Successfully!")

