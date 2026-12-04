import os
import sys
import uuid
import stat
import hmac
import tempfile
import sqlite3
from pathlib import Path
from typing import Dict, Any, Set, Tuple, Optional, List, Union
from datetime import datetime, timezone

from .database import (
    get_db_connection,
    init_db,
    _run_init_schema,
    _CallerTransactionPreservingConnection,
    migrate_ui3a_stage2a_anchor_schema,
    migrate_ui3a_department_expiry,
    serialize_anchor_payload,
    compute_anchor_hmac,
    validate_governance_key,
    NexusGovernanceKeyError,
)
from .security import hash_password
from .ledger import get_or_create_user_account, record_transaction
from .config import PLATFORM_ESCROW_ACCOUNT_ID
from .tournament_engine import generate_single_elimination_bracket, report_match_result


# =========================================================================
# Custom Seeder Exceptions
# =========================================================================

class SeederSafetyError(RuntimeError):
    """Base class for all seeder safety gate violations."""
    pass

class SeederRoutingError(SeederSafetyError):
    """Raised when environment or database path routing is invalid."""
    pass

class SeederConfigurationError(SeederSafetyError):
    """Raised when application configuration conflicts with safe seeding."""
    pass

class SeederSecurityError(SeederSafetyError):
    """Raised on filesystem security violations (symlinks, junctions, reparse points)."""
    pass

class SeederSchemaIntegrityError(SeederSafetyError):
    """Raised when target database schema fails parity with canonical dynamic references."""
    pass


# =========================================================================
# Schema Validation & Dynamic Reference Engine
# =========================================================================

EXPECTED_SEED_USERNAMES = {
    "Wolfy", "admin", "NexusCoAdmin", "CyberPhoenix",
    "ShadowStriker", "ViperQueen", "NexusTitan", "PixelSniper", "ApexPredator"
}

EXPECTED_SEED_TOURNAMENTS = {
    "Valorant Pro Champions Cup",
    "BGMI National Championship Masters",
    "CS2 Elite Showdown Arena",
    "Free Fire Apex Rumble",
    "Apex Legends Nexus Clash",
    "Free Fire Mega League 2026 (Teaser)"
}

ZERO_COUNT_PRE_SEED_TABLES = [
    "tournaments", "matches", "tournament_participants",
    "tournament_interests", "support_tickets", "videos",
    "video_likes", "ledger_entries", "coin_ledger_entries",
    "payment_orders", "moogold_orders", "user_feedback",
    "user_quest_progress", "coadmin_department_assignments",
    "sensitive_action_requests", "otp_codes", "audit_logs"
]


def _validate_path_confinement_and_reparse(target_path: Optional[Any] = None) -> Path:
    """
    Validates routing, environment, financial switch, and filesystem safety
    BEFORE any database connection or init_db() invocation.
    Supports validating an explicitly passed target path or falls back to config.DB_PATH.
    """
    from . import config

    # 1. Environment Guard
    if config.resolve_nexus_env() != "test":
        raise SeederRoutingError(
            f"seed_database() is strictly prohibited outside 'test' environment "
            f"(current: '{config.resolve_nexus_env()}')."
        )

    # 2. Engine Guard
    engine = os.environ.get("TEST_DATABASE_ENGINE", getattr(config, "TEST_DATABASE_ENGINE", "sqlite")).strip().lower()
    if engine == "turso":
        raise SeederRoutingError("seed_database() cannot target Turso cloud database instances.")

    # 3. Absolute Financial Hard-Stop Invariant
    fin_active = getattr(config, "FINANCIAL_TRANSACTIONS_ACTIVE", None)
    if fin_active is not False or config.is_financial_transactions_active():
        raise SeederConfigurationError(
            f"FINANCIAL_TRANSACTIONS_ACTIVE must be strictly False (found {repr(fin_active)}): "
            "seed_database() must never run in an environment with active or unverified financial processing."
        )

    # 4. Raw Path & Protocol Scheme Check (Pre-Resolve)
    raw_path_str = str(target_path) if target_path is not None else str(config.DB_PATH)
    if any(raw_path_str.lower().startswith(proto) for proto in ("file:", "libsql:", "http:", "https:")):
        raise SeederSecurityError(f"Protocol URI paths are prohibited: {raw_path_str}")

    raw_path = Path(raw_path_str)

    # 5. Pre-Resolve Ancestor Walk for Reparse Points, Junctions, and Symlinks
    check_path = raw_path
    while check_path != check_path.parent:
        if check_path.exists():
            st = os.lstat(str(check_path))
            is_reparse = (getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT) != 0
            if is_reparse or os.path.islink(str(check_path)):
                raise SeederSecurityError(f"Reparse point or link detected in path hierarchy at: {check_path}")
        check_path = check_path.parent

    # 6. Approved Isolated Temporary Root Confinement
    approved_root = Path(tempfile.gettempdir()).resolve()
    resolved_target = raw_path.resolve()
    if not resolved_target.is_relative_to(approved_root) or resolved_target == approved_root:
        raise SeederSecurityError(
            f"Path confinement failure: '{resolved_target}' is outside approved root '{approved_root}'."
        )

    # 7. Production Database Blacklist Check
    prod_path = (config.BASE_DIR / "data" / "nexus_arena.db").resolve()
    if resolved_target == prod_path:
        raise SeederRoutingError("FATAL: Target database resolves to production database (data/nexus_arena.db)!")

    # 8. Pre-Init Hardlink Check on Existing Target File
    if raw_path.exists():
        if os.stat(str(resolved_target)).st_nlink > 1:
            raise SeederSecurityError(f"Hardlinks detected on target database file '{resolved_target}'.")

    return resolved_target


def _verify_trigger_exact_parity(target_sql: str, ref_sql: str) -> bool:
    """
    Direct, lossless SQL comparison between target database and dynamic reference.
    Tolerates exactly one optional terminal semicolon difference on END, rejecting
    all other whitespace, literal, or logic differences.
    """
    if target_sql == ref_sql:
        return True

    t_clean = target_sql.rstrip()
    r_clean = ref_sql.rstrip()

    if t_clean.endswith(";") and not t_clean.endswith(";;"):
        t_clean = t_clean[:-1].rstrip()
    if r_clean.endswith(";") and not r_clean.endswith(";;"):
        r_clean = r_clean[:-1].rstrip()

    return t_clean == r_clean


def _build_dynamic_reference(state_code: str) -> Dict[str, Any]:
    """
    Executes authoritative initialization functions in an ephemeral in-memory
    SQLite database to construct the 100% exact canonical reference for comparison.
    Captures:
    - Table names and exact CREATE TABLE DDL (including CHECK, UNIQUE, DEFAULT, COLLATE).
    - Explicit Index DDL (exact CREATE INDEX SQL, uniqueness, partial-index WHERE).
    - Autoindex mappings and indexed column lists.
    - Foreign key definitions via PRAGMA foreign_key_list.
    - Canonical triggers and exact DDL.
    """
    mem_conn = sqlite3.connect(":memory:")
    try:
        # Build baseline State A
        _run_init_schema(mem_conn)

        if state_code == "B":
            migrate_ui3a_stage2a_anchor_schema(mem_conn)
        elif state_code == "C":
            migrate_ui3a_department_expiry(mem_conn)

        c = mem_conn.cursor()

        # 1. Canonical Tables & Exact DDL
        c.execute("SELECT name, sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name;")
        tables_ddl = {r[0]: r[1] for r in c.fetchall()}

        # 2. Canonical Column Signatures per Table
        columns = {}
        for tbl in tables_ddl.keys():
            c.execute(f"PRAGMA table_info({tbl});")
            # Tuple: (name, upper(type), notnull, dflt_value, pk)
            columns[tbl] = {(r[1], str(r[2]).upper(), r[3], str(r[4]) if r[4] is not None else None, r[5]) for r in c.fetchall()}

        # 3. Canonical Explicit Indexes & Exact DDL
        c.execute("SELECT name, tbl_name, sql FROM sqlite_master WHERE type='index' AND sql IS NOT NULL ORDER BY name;")
        explicit_indexes = {r[0]: (r[1], r[2]) for r in c.fetchall()}

        # 4. Canonical Autoindexes (sql IS NULL)
        c.execute("SELECT name, tbl_name FROM sqlite_master WHERE type='index' AND sql IS NULL ORDER BY name;")
        autoindexes = {}
        for r in c.fetchall():
            idx_name, tbl = r[0], r[1]
            c.execute(f"PRAGMA index_info({idx_name});")
            cols = tuple(row[2] for row in c.fetchall())
            autoindexes[idx_name] = (tbl, cols)

        # 5. Canonical Foreign Key Definitions per Table
        foreign_keys = {}
        for tbl in tables_ddl.keys():
            c.execute(f"PRAGMA foreign_key_list({tbl});")
            # row: (id, seq, table, from, to, on_update, on_delete, match)
            fk_entries = []
            for row in c.fetchall():
                fk_entries.append((
                    row[0], row[1], row[2], row[3], row[4],
                    str(row[5]).upper(), str(row[6]).upper(), str(row[7]).upper()
                ))
            foreign_keys[tbl] = sorted(fk_entries, key=lambda x: (x[0], x[1]))

        # 6. Canonical Triggers & Exact DDL
        c.execute("SELECT name, sql FROM sqlite_master WHERE type='trigger' ORDER BY name;")
        triggers = {r[0]: r[1] for r in c.fetchall()}

        return {
            "tables_ddl": tables_ddl,
            "columns": columns,
            "explicit_indexes": explicit_indexes,
            "autoindexes": autoindexes,
            "foreign_keys": foreign_keys,
            "triggers": triggers,
        }
    finally:
        mem_conn.close()


def _detect_and_verify_schema(conn: sqlite3.Connection) -> str:
    """
    Determines whether the target database matches State A, B, or C, and validates
    exact table DDL, column signatures, index DDL, autoindexes, foreign key definitions,
    and trigger parity against the dynamic reference.
    """
    cursor = conn.cursor()

    # Disallow views and virtual tables completely
    cursor.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='view';")
    if cursor.fetchone()[0] > 0:
        raise SeederSchemaIntegrityError("Unauthorized views detected in target database schema.")

    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';")
    existing_tables = set(r[0] for r in cursor.fetchall())

    has_anchor_tbl = "canonical_governance_anchor" in existing_tables
    has_schema_migrations = "schema_migrations" in existing_tables

    cursor.execute("SELECT name FROM sqlite_master WHERE type='index' AND name NOT LIKE 'sqlite_%';")
    existing_index_names = set(r[0] for r in cursor.fetchall())
    has_expiry_idx = "idx_coadmin_dept_expiry" in existing_index_names

    # Collision Check: Anchor and Expiry migrations cannot coexist
    if has_anchor_tbl and has_expiry_idx:
        raise SeederSchemaIntegrityError(
            "Collision state detected: canonical_governance_anchor and idx_coadmin_dept_expiry "
            "cannot coexist due to schema_migrations column collision."
        )

    # State Resolution
    if has_anchor_tbl:
        if not has_schema_migrations:
            raise SeederSchemaIntegrityError("State B mismatch: canonical_governance_anchor exists without schema_migrations.")
        
        # Verify schema_migrations has column 'migration_id'
        cursor.execute("PRAGMA table_info(schema_migrations);")
        sm_cols = {r[1] for r in cursor.fetchall()}
        if "migration_id" not in sm_cols:
            raise SeederSchemaIntegrityError("State B mismatch: schema_migrations does not have column 'migration_id'.")

        cursor.execute("SELECT 1 FROM schema_migrations WHERE migration_id = 'ui3a_stage2a_anchor_schema_v1';")
        if not cursor.fetchone():
            raise SeederSchemaIntegrityError("State B mismatch: missing 'ui3a_stage2a_anchor_schema_v1' record.")
        detected_state = "B"

    elif has_expiry_idx:
        if not has_schema_migrations:
            raise SeederSchemaIntegrityError("State C mismatch: idx_coadmin_dept_expiry exists without schema_migrations.")

        # Verify schema_migrations has column 'version'
        cursor.execute("PRAGMA table_info(schema_migrations);")
        sm_cols = {r[1] for r in cursor.fetchall()}
        if "version" not in sm_cols:
            raise SeederSchemaIntegrityError("State C mismatch: schema_migrations does not have column 'version'.")

        cursor.execute("SELECT 1 FROM schema_migrations WHERE version = 'ui3a_department_expiry_v1';")
        if not cursor.fetchone():
            raise SeederSchemaIntegrityError("State C mismatch: missing 'ui3a_department_expiry_v1' record.")
        detected_state = "C"

    else:
        if has_schema_migrations:
            raise SeederSchemaIntegrityError("State A mismatch: schema_migrations exists in baseline unmigrated state.")
        detected_state = "A"

    # Build Dynamic Canonical Reference for the Detected State
    ref = _build_dynamic_reference(detected_state)

    # 1. Table Parity & Exact Table DDL Comparison
    cursor.execute("SELECT name, sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name;")
    existing_tables_ddl = {r[0]: r[1] for r in cursor.fetchall()}

    target_table_names = set(existing_tables_ddl.keys())
    ref_table_names = set(ref["tables_ddl"].keys())

    if target_table_names != ref_table_names:
        diff_extra = target_table_names - ref_table_names
        diff_missing = ref_table_names - target_table_names
        raise SeederSchemaIntegrityError(
            f"Table parity failure in State {detected_state}. Missing: {diff_missing}, Extra: {diff_extra}."
        )

    for tbl_name, ref_sql in ref["tables_ddl"].items():
        target_sql = existing_tables_ddl[tbl_name]
        if target_sql != ref_sql:
            raise SeederSchemaIntegrityError(
                f"Table DDL mismatch on '{tbl_name}' in State {detected_state}."
            )

    # 2. Column Signature Parity (name, type, notnull, default, pk)
    for tbl in ref_table_names:
        cursor.execute(f"PRAGMA table_info({tbl});")
        target_cols = {(r[1], str(r[2]).upper(), r[3], str(r[4]) if r[4] is not None else None, r[5]) for r in cursor.fetchall()}
        ref_cols = ref["columns"][tbl]
        if target_cols != ref_cols:
            col_missing = ref_cols - target_cols
            col_extra = target_cols - ref_cols
            raise SeederSchemaIntegrityError(
                f"Column parity failure on table '{tbl}' in State {detected_state}. Missing: {col_missing}, Extra: {col_extra}."
            )

    # 3. Explicit Index DDL Parity (Table mapping, SQL, Uniqueness, WHERE predicates)
    cursor.execute("SELECT name, tbl_name, sql FROM sqlite_master WHERE type='index' AND sql IS NOT NULL ORDER BY name;")
    existing_explicit_indexes = {r[0]: (r[1], r[2]) for r in cursor.fetchall()}

    target_idx_names = set(existing_explicit_indexes.keys())
    ref_idx_names = set(ref["explicit_indexes"].keys())

    if target_idx_names != ref_idx_names:
        diff_extra = target_idx_names - ref_idx_names
        diff_missing = ref_idx_names - target_idx_names
        raise SeederSchemaIntegrityError(
            f"Index parity failure in State {detected_state}. Missing: {diff_missing}, Extra: {diff_extra}."
        )

    for idx_name, (ref_tbl, ref_sql) in ref["explicit_indexes"].items():
        target_tbl, target_sql = existing_explicit_indexes[idx_name]
        if target_tbl != ref_tbl or target_sql != ref_sql:
            raise SeederSchemaIntegrityError(
                f"Index DDL mismatch on '{idx_name}' in State {detected_state}."
            )

    # 4. Autoindex Parity (Table mapping and indexed columns)
    cursor.execute("SELECT name, tbl_name FROM sqlite_master WHERE type='index' AND sql IS NULL ORDER BY name;")
    existing_autoindexes = {}
    for r in cursor.fetchall():
        idx_name, tbl = r[0], r[1]
        cursor.execute(f"PRAGMA index_info({idx_name});")
        cols = tuple(row[2] for row in cursor.fetchall())
        existing_autoindexes[idx_name] = (tbl, cols)

    if set(existing_autoindexes.keys()) != set(ref["autoindexes"].keys()):
        diff_extra = set(existing_autoindexes.keys()) - set(ref["autoindexes"].keys())
        diff_missing = set(ref["autoindexes"].keys()) - set(existing_autoindexes.keys())
        raise SeederSchemaIntegrityError(
            f"Autoindex parity failure in State {detected_state}. Missing: {diff_missing}, Extra: {diff_extra}."
        )

    for idx_name, ref_tuple in ref["autoindexes"].items():
        target_tuple = existing_autoindexes[idx_name]
        if target_tuple != ref_tuple:
            raise SeederSchemaIntegrityError(
                f"Autoindex column mismatch on '{idx_name}' in State {detected_state}."
            )

    # 5. Foreign Key Definition Parity (from, to, referenced table, on_update, on_delete, match)
    for tbl in ref_table_names:
        cursor.execute(f"PRAGMA foreign_key_list({tbl});")
        target_fk_entries = []
        for row in cursor.fetchall():
            target_fk_entries.append((
                row[0], row[1], row[2], row[3], row[4],
                str(row[5]).upper(), str(row[6]).upper(), str(row[7]).upper()
            ))
        target_fks = sorted(target_fk_entries, key=lambda x: (x[0], x[1]))
        ref_fks = ref["foreign_keys"][tbl]
        if target_fks != ref_fks:
            raise SeederSchemaIntegrityError(
                f"Foreign key definition mismatch on table '{tbl}' in State {detected_state}. "
                f"Target: {target_fks}, Reference: {ref_fks}."
            )

    # 6. Trigger Parity (Name and Exact DDL)
    cursor.execute("SELECT name, sql FROM sqlite_master WHERE type='trigger' ORDER BY name;")
    existing_triggers = {r[0]: r[1] for r in cursor.fetchall()}

    if set(existing_triggers.keys()) != set(ref["triggers"].keys()):
        diff_extra = set(existing_triggers.keys()) - set(ref["triggers"].keys())
        diff_missing = set(ref["triggers"].keys()) - set(existing_triggers.keys())
        raise SeederSchemaIntegrityError(
            f"Trigger parity failure in State {detected_state}. Missing: {diff_missing}, Extra: {diff_extra}."
        )

    for trg_name, ref_sql in ref["triggers"].items():
        target_sql = existing_triggers[trg_name]
        if not _verify_trigger_exact_parity(target_sql, ref_sql):
            raise SeederSchemaIntegrityError(
                f"Trigger DDL mismatch on '{trg_name}' in State {detected_state}."
            )

    # 7. Foreign Key Integrity Check (Data-level referential consistency)
    cursor.execute("PRAGMA foreign_key_check;")
    fk_violations = cursor.fetchall()
    if fk_violations:
        raise SeederSchemaIntegrityError(f"Foreign key violations detected in schema: {fk_violations}")

    return detected_state


def _verify_canonical_governance_anchor(cursor: sqlite3.Cursor, admin_id: str, admin_row: Dict[str, Any]) -> None:
    """
    Validates canonical_governance_anchor integrity, singleton constraint, and
    cryptographically recomputes and compares the anchor HMAC in constant time.
    Fails closed on missing keys, malformed keys, corrupt anchors, or mismatches.
    """
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='canonical_governance_anchor';")
    if not cursor.fetchone():
        return

    anchor_required = False
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='schema_migrations';")
    if cursor.fetchone():
        cursor.execute("PRAGMA table_info(schema_migrations);")
        sm_cols = {row[1] for row in cursor.fetchall()}
        col_name = "migration_id" if "migration_id" in sm_cols else "version"
        cursor.execute(f"SELECT {col_name} FROM schema_migrations;")
        applied = {row[0] for row in cursor.fetchall()}
        if "ui3a_stage2a_anchor_provisioned_v1" in applied:
            anchor_required = True

    cursor.execute("SELECT * FROM canonical_governance_anchor;")
    anchor_rows = [dict(r) for r in cursor.fetchall()]

    if anchor_required and len(anchor_rows) == 0:
        raise SeederSafetyError("Canonical anchor required by 'ui3a_stage2a_anchor_provisioned_v1' migration, but table is empty.")

    if len(anchor_rows) == 0:
        return

    if len(anchor_rows) > 1:
        raise SeederSafetyError(f"Canonical anchor singleton violation: found {len(anchor_rows)} rows.")

    a_row = anchor_rows[0]
    if a_row.get("id") != 1:
        raise SeederSafetyError("Canonical anchor id must be integer 1.")
    if a_row.get("genesis_admin_id") != admin_id:
        raise SeederSafetyError("Canonical anchor genesis_admin_id does not match admin user ID.")
    if a_row.get("genesis_username") != admin_row.get("username"):
        raise SeederSafetyError("Canonical anchor genesis_username does not match admin username.")
    if (a_row.get("genesis_email") or "").lower().strip() != (admin_row.get("email") or "").lower().strip():
        raise SeederSafetyError("Canonical anchor genesis_email does not match admin email.")
    if a_row.get("genesis_role") != "SUPERADMIN":
        raise SeederSafetyError("Canonical anchor genesis_role must be SUPERADMIN.")
    if (admin_row.get("role") or "").upper() != "SUPERADMIN":
        raise SeederSafetyError("Admin role in users must be SUPERADMIN when governance anchor exists.")

    stored_hmac = a_row.get("anchor_hmac")
    if not stored_hmac or len(stored_hmac) != 64 or not all(c in "0123456789abcdefABCDEF" for c in stored_hmac):
        raise SeederSafetyError("Canonical anchor_hmac must be a valid 64-character hex string.")

    gov_key = os.environ.get("NEXUS_GOVERNANCE_ANCHOR_KEY")
    try:
        key_bytes = validate_governance_key(gov_key)
    except NexusGovernanceKeyError as nke:
        raise SeederSafetyError(f"Canonical anchor verification failed: NEXUS_GOVERNANCE_ANCHOR_KEY is invalid or unconfigured ({nke}).") from nke

    payload = serialize_anchor_payload(
        anchor_id=a_row["id"],
        genesis_admin_id=a_row["genesis_admin_id"],
        genesis_username=a_row["genesis_username"],
        genesis_email=a_row["genesis_email"],
        genesis_role=a_row["genesis_role"],
        genesis_created_at=a_row["genesis_created_at"],
        key_version=a_row["key_version"],
        bootstrapped_at=a_row["bootstrapped_at"]
    )
    expected_hmac = compute_anchor_hmac(payload, key_bytes)

    if not hmac.compare_digest(expected_hmac.lower(), stored_hmac.lower()):
        raise SeederSafetyError("Canonical anchor HMAC verification mismatch.")


def _check_database_data_state(conn: sqlite3.Connection) -> str:
    """
    Evaluates database records against exact source-backed field invariants to distinguish
    Clean Bootstrap from Fully Seeded state. Rejects partial seeds, corrupted states,
    or unexpected records fail-closed.
    """
    from . import config

    if conn.row_factory is None:
        conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute("""
        SELECT id, username, email, password_hash, role, status, phone_number,
               phone_verified, two_factor_enabled, two_factor_method, two_factor_secret,
               token_version
        FROM users
    """)
    user_rows = cursor.fetchall()
    user_map = {r["username"]: dict(r) for r in user_rows}
    user_names = set(user_map.keys())

    # Branch 1: Potential Fully Seeded State
    if user_names == EXPECTED_SEED_USERNAMES:
        # 1.1 Verify exact user roles and statuses
        admin_row = user_map.get("admin")
        if not admin_row or (admin_row["role"] or "").upper() not in ("ADMIN", "SUPERADMIN"):
            raise SeederSafetyError("Fully seeded admin role must be ADMIN or SUPERADMIN.")
        if admin_row.get("status") != "ACTIVE":
            raise SeederSafetyError("Fully seeded admin status must be ACTIVE.")

        coadmin_row = user_map.get("NexusCoAdmin")
        if not coadmin_row or (coadmin_row["role"] or "").upper() != "CO_ADMIN":
            raise SeederSafetyError("Fully seeded NexusCoAdmin role must be CO_ADMIN.")
        if coadmin_row.get("status") != "ACTIVE":
            raise SeederSafetyError("Fully seeded NexusCoAdmin status must be ACTIVE.")

        expected_players = EXPECTED_SEED_USERNAMES - {"admin", "NexusCoAdmin"}
        for uname in expected_players:
            p_row = user_map[uname]
            if (p_row["role"] or "").upper() != "PLAYER":
                raise SeederSafetyError(f"Fully seeded user '{uname}' must have role PLAYER.")
            if p_row.get("status") != "ACTIVE":
                raise SeederSafetyError(f"Fully seeded user '{uname}' must have status ACTIVE.")

        admin_id = admin_row["id"]

        # 1.2 Verify Canonical Governance Anchor consistency if table exists
        _verify_canonical_governance_anchor(cursor, admin_id, admin_row)

        # 1.3 Verify Tournaments
        cursor.execute("""
            SELECT id, title, organizer_id, status, is_teaser, lifecycle_state
            FROM tournaments
        """)
        t_rows = [dict(r) for r in cursor.fetchall()]
        if len(t_rows) != 6:
            raise SeederSafetyError(f"Fully seeded tournament count must equal 6 (found {len(t_rows)}).")

        t_by_title = {r["title"]: r for r in t_rows}
        if set(t_by_title.keys()) != EXPECTED_SEED_TOURNAMENTS:
            raise SeederSafetyError("Fully seeded tournament titles do not match expected catalog.")

        for t_title, t in t_by_title.items():
            if t["organizer_id"] != admin_id:
                raise SeederSafetyError(f"Tournament '{t_title}' organizer_id does not match admin ID.")

        active_t = t_by_title.get("Valorant Pro Champions Cup")
        if not active_t or active_t["status"] != "IN_PROGRESS" or active_t.get("is_teaser", 0) != 0:
            raise SeederSafetyError("Valorant Pro Champions Cup must have status IN_PROGRESS and is_teaser=0.")
        active_t_id = active_t["id"]

        teaser_t = t_by_title.get("Free Fire Mega League 2026 (Teaser)")
        if not teaser_t or teaser_t["id"] != "t_freefire_teaser" or teaser_t.get("is_teaser") != 1:
            raise SeederSafetyError("Teaser tournament must have id 't_freefire_teaser' and is_teaser=1.")
        if teaser_t["status"] != "REGISTRATION" or teaser_t.get("lifecycle_state") != "TEASER":
            raise SeederSafetyError("Teaser tournament must have status REGISTRATION and lifecycle_state TEASER.")

        other_titles = EXPECTED_SEED_TOURNAMENTS - {"Valorant Pro Champions Cup", "Free Fire Mega League 2026 (Teaser)"}
        for ot in other_titles:
            t = t_by_title[ot]
            if t["status"] != "REGISTRATION" or t.get("is_teaser", 0) != 0:
                raise SeederSafetyError(f"Tournament '{ot}' must have status REGISTRATION and is_teaser=0.")

        # 1.4 Verify Tournament Participants (Active Tournament)
        cursor.execute("SELECT id, tournament_id, user_id, checked_in FROM tournament_participants")
        part_rows = [dict(r) for r in cursor.fetchall()]
        if len(part_rows) != 8:
            raise SeederSafetyError(f"Fully seeded tournament participants count must equal 8 (found {len(part_rows)}).")

        expected_participant_uids = {
            user_map["Wolfy"]["id"],
            user_map["CyberPhoenix"]["id"],
            user_map["ShadowStriker"]["id"],
            user_map["ViperQueen"]["id"],
            user_map["NexusTitan"]["id"],
            user_map["PixelSniper"]["id"],
            user_map["ApexPredator"]["id"],
            admin_id
        }
        for p in part_rows:
            if p["tournament_id"] != active_t_id:
                raise SeederSafetyError("Participant registered to unexpected tournament.")
            if p["checked_in"] != 1:
                raise SeederSafetyError(f"Participant user {p['user_id']} checked_in flag must equal 1.")

        found_part_uids = {p["user_id"] for p in part_rows}
        if found_part_uids != expected_participant_uids:
            raise SeederSafetyError("Fully seeded participant user mappings do not match expected roster.")

        # 1.5 Verify Matches (Active Tournament Single Elimination)
        cursor.execute("""
            SELECT id, tournament_id, round_index, match_order, player_a_id, player_b_id,
                   score_a, score_b, winner_id, status, reported_by_user_id
            FROM matches
            ORDER BY round_index ASC, match_order ASC
        """)
        match_rows = [dict(r) for r in cursor.fetchall()]
        if len(match_rows) != 7:
            raise SeederSafetyError(f"Fully seeded match count must equal 7 (found {len(match_rows)}).")

        for m in match_rows:
            if m["tournament_id"] != active_t_id:
                raise SeederSafetyError("Match mapped to unexpected tournament ID.")

        r1_matches = [m for m in match_rows if m["round_index"] == 1]
        r2_matches = [m for m in match_rows if m["round_index"] == 2]
        r3_matches = [m for m in match_rows if m["round_index"] == 3]

        if len(r1_matches) != 4 or len(r2_matches) != 2 or len(r3_matches) != 1:
            raise SeederSafetyError("Match round distribution mismatch (expected 4 in R1, 2 in R2, 1 in R3).")

        expected_scores = {(13, 8), (13, 11), (13, 9), (13, 6)}
        actual_scores = set()
        r1_winners = set()
        for m in r1_matches:
            if m["status"] != "COMPLETED":
                raise SeederSafetyError(f"Round 1 match {m['id']} must have status COMPLETED.")
            if m["reported_by_user_id"] != admin_id:
                raise SeederSafetyError(f"Round 1 match {m['id']} must be reported by admin ID.")
            sa, sb = m["score_a"], m["score_b"]
            actual_scores.add((sa, sb))
            if sa > sb:
                expected_winner = m["player_a_id"]
            else:
                expected_winner = m["player_b_id"]
            if m["winner_id"] != expected_winner:
                raise SeederSafetyError(f"Round 1 match {m['id']} winner_id does not match winning score.")
            r1_winners.add(m["winner_id"])

        if actual_scores != expected_scores:
            raise SeederSafetyError(f"Round 1 match scores do not match expected set: {actual_scores}")

        # Round 2 verification
        r2_players = set()
        for m in r2_matches:
            if m["status"] != "READY":
                raise SeederSafetyError(f"Round 2 match {m['id']} must have status READY.")
            if m["winner_id"] is not None:
                raise SeederSafetyError(f"Round 2 match {m['id']} winner_id must be None.")
            if not m["player_a_id"] or not m["player_b_id"]:
                raise SeederSafetyError(f"Round 2 match {m['id']} players must be populated from Round 1.")
            r2_players.add(m["player_a_id"])
            r2_players.add(m["player_b_id"])

        if r2_players != r1_winners:
            raise SeederSafetyError("Round 2 players do not match Round 1 winners.")

        # Round 3 verification
        r3_match = r3_matches[0]
        if r3_match["status"] != "PENDING":
            raise SeederSafetyError(f"Round 3 match {r3_match['id']} must have status PENDING.")
        if r3_match["winner_id"] is not None:
            raise SeederSafetyError("Round 3 match winner_id must be None.")

        # 1.6 Verify Support Tickets
        cursor.execute("""
            SELECT id, ticket_number, user_id, category, status, priority, assigned_to
            FROM support_tickets
        """)
        tkt_rows = [dict(r) for r in cursor.fetchall()]
        if len(tkt_rows) != 3:
            raise SeederSafetyError(f"Fully seeded support tickets count must equal 3 (found {len(tkt_rows)}).")

        tkt_by_num = {r["ticket_number"]: r for r in tkt_rows}
        if set(tkt_by_num.keys()) != {"TICK-8001", "TICK-8002", "TICK-8003"}:
            raise SeederSafetyError("Support ticket numbers do not match expected seed catalog.")

        t1 = tkt_by_num["TICK-8001"]
        if (t1["category"], t1["status"], t1["priority"]) != ("FINANCIAL", "OPEN", "HIGH"):
            raise SeederSafetyError("TICK-8001 fields (category, status, priority) mismatch.")
        if t1["user_id"] != user_map["CyberPhoenix"]["id"]:
            raise SeederSafetyError("TICK-8001 user_id mismatch.")

        t2 = tkt_by_num["TICK-8002"]
        if (t2["category"], t2["status"], t2["priority"]) != ("MATCH_DISPUTE", "IN_PROGRESS", "MEDIUM"):
            raise SeederSafetyError("TICK-8002 fields (category, status, priority) mismatch.")
        if t2["user_id"] != user_map["ShadowStriker"]["id"] or t2["assigned_to"] != user_map["NexusCoAdmin"]["id"]:
            raise SeederSafetyError("TICK-8002 user_id or assigned_to mismatch.")

        t3 = tkt_by_num["TICK-8003"]
        if (t3["category"], t3["status"], t3["priority"]) != ("ACCOUNT_2FA", "RESOLVED", "LOW"):
            raise SeederSafetyError("TICK-8003 fields (category, status, priority) mismatch.")
        if t3["user_id"] != user_map["PixelSniper"]["id"] or t3["assigned_to"] != admin_id:
            raise SeederSafetyError("TICK-8003 user_id or assigned_to mismatch.")

        # 1.7 Verify Videos
        cursor.execute("SELECT id, user_id, title, is_short FROM videos")
        vid_rows = [dict(r) for r in cursor.fetchall()]
        if len(vid_rows) != 2:
            raise SeederSafetyError(f"Fully seeded videos count must equal 2 (found {len(vid_rows)}).")

        vid_by_title = {r["title"]: r for r in vid_rows}
        expected_vid_titles = {
            "Insane 1v5 Vandal Ace in Grand Finals!",
            "1000m Headshot Sniper Clutch on Miramar"
        }
        if set(vid_by_title.keys()) != expected_vid_titles:
            raise SeederSafetyError("Video titles do not match expected seed catalog.")

        v1 = vid_by_title["Insane 1v5 Vandal Ace in Grand Finals!"]
        if v1["user_id"] != user_map["Wolfy"]["id"] or v1.get("is_short") != 1:
            raise SeederSafetyError("Video 1 owner or is_short mismatch.")

        v2 = vid_by_title["1000m Headshot Sniper Clutch on Miramar"]
        if v2["user_id"] != user_map["CyberPhoenix"]["id"] or v2.get("is_short") != 1:
            raise SeederSafetyError("Video 2 owner or is_short mismatch.")

        # 1.8 Verify Tournament Interests
        cursor.execute("SELECT id, tournament_id, user_id FROM tournament_interests")
        ti_rows = [dict(r) for r in cursor.fetchall()]
        if len(ti_rows) != 3:
            raise SeederSafetyError(f"Fully seeded tournament interests count must equal 3 (found {len(ti_rows)}).")

        expected_ti_uids = {
            user_map["Wolfy"]["id"],
            user_map["CyberPhoenix"]["id"],
            user_map["ShadowStriker"]["id"]
        }
        for ti in ti_rows:
            if ti["tournament_id"] != "t_freefire_teaser":
                raise SeederSafetyError("Tournament interest not mapped to t_freefire_teaser.")
        if {ti["user_id"] for ti in ti_rows} != expected_ti_uids:
            raise SeederSafetyError("Tournament interest user mappings mismatch.")

        # 1.9 Verify Accounts
        cursor.execute("SELECT id, user_id, account_type, currency FROM accounts")
        acc_rows = [dict(r) for r in cursor.fetchall()]
        if len(acc_rows) != 11:
            raise SeederSafetyError(f"Fully seeded accounts count must equal 11 (found {len(acc_rows)}).")

        escrow_id = getattr(config, "PLATFORM_ESCROW_ACCOUNT_ID", "00000000-0000-0000-0000-000000000001")
        revenue_id = getattr(config, "PLATFORM_REVENUE_ACCOUNT_ID", "00000000-0000-0000-0000-000000000002")

        escrow_acc = [a for a in acc_rows if a["id"] == escrow_id]
        if len(escrow_acc) != 1 or escrow_acc[0]["user_id"] is not None or escrow_acc[0]["account_type"] != "PLATFORM_ESCROW" or escrow_acc[0]["currency"] != "USD":
            raise SeederSafetyError("Platform Escrow account identity, type, or currency mismatch.")

        revenue_acc = [a for a in acc_rows if a["id"] == revenue_id]
        if len(revenue_acc) != 1 or revenue_acc[0]["user_id"] is not None or revenue_acc[0]["account_type"] != "PLATFORM_REVENUE" or revenue_acc[0]["currency"] != "USD":
            raise SeederSafetyError("Platform Revenue account identity, type, or currency mismatch.")

        admin_wallet = [a for a in acc_rows if a["user_id"] == admin_id]
        if len(admin_wallet) != 1 or admin_wallet[0]["account_type"] != "USER_WALLET" or admin_wallet[0]["currency"] != "INR":
            raise SeederSafetyError("Admin wallet account type or currency mismatch.")

        user_wallets = [a for a in acc_rows if a["account_type"] == "USER_WALLET" and a["user_id"] != admin_id]
        if len(user_wallets) != 8:
            raise SeederSafetyError("Fully seeded player wallets count mismatch.")
        for uw in user_wallets:
            if uw["currency"] != "USD":
                raise SeederSafetyError(f"Player wallet {uw['id']} currency must be USD.")
        if {uw["user_id"] for uw in user_wallets} != {user_map[u]["id"] for u in expected_players | {"NexusCoAdmin"}}:
            raise SeederSafetyError("Player wallet user mappings mismatch.")

        # 1.10 Verify Audit Logs
        cursor.execute("SELECT id, user_id, action, details FROM audit_logs")
        audit_rows = [dict(r) for r in cursor.fetchall()]
        match_audits = [a for a in audit_rows if a["action"] in ("STAFF_MATCH_FINALIZED", "MATCH_RESULT_REPORTED")]
        if len(match_audits) != 4:
            raise SeederSafetyError(f"Fully seeded match result audit logs count must equal 4 (found {len(match_audits)}).")
        for a in match_audits:
            if a["user_id"] != admin_id:
                raise SeederSafetyError("Audit log actor must be admin ID.")

        return "FULLY_SEEDED"

    # Branch 2: Potential Clean Bootstrap State
    if len(user_rows) == 1:
        admin_row = dict(user_rows[0])
        admin_id = admin_row["id"]
        admin_uname = admin_row["username"]

        if (admin_row["role"] or "").upper() not in ("ADMIN", "SUPERADMIN"):
            raise SeederSafetyError(f"Bootstrap user role must be ADMIN or SUPERADMIN (found '{admin_row['role']}').")
        if admin_row.get("status") != "ACTIVE":
            raise SeederSafetyError("Bootstrap user status must be ACTIVE.")
        if admin_row.get("phone_number") != "+91 9800011122":
            raise SeederSafetyError("Bootstrap admin phone_number mismatch.")
        if admin_row.get("phone_verified") != 1:
            raise SeederSafetyError("Bootstrap admin phone_verified must be 1.")
        if admin_row.get("two_factor_enabled") != 0:
            raise SeederSafetyError("Bootstrap admin two_factor_enabled must be 0.")
        if admin_row.get("two_factor_method") != "OTP":
            raise SeederSafetyError("Bootstrap admin two_factor_method must be OTP.")
        if admin_row.get("two_factor_secret") is not None:
            raise SeederSafetyError("Bootstrap admin two_factor_secret must be NULL.")
        if admin_row.get("token_version") != 1:
            raise SeederSafetyError("Bootstrap admin token_version must be 1.")

        pwd_hash = admin_row.get("password_hash")
        if not pwd_hash or len(pwd_hash) < 50 or not pwd_hash.startswith(("$argon2id$", "$2")):
            raise SeederSafetyError("Bootstrap admin password_hash format invalid.")

        # Canonical Governance Anchor check
        _verify_canonical_governance_anchor(cursor, admin_id, admin_row)

        # Exactly 3 bootstrap accounts
        cursor.execute("SELECT id, user_id, account_type, currency FROM accounts")
        acc_rows = [dict(r) for r in cursor.fetchall()]
        if len(acc_rows) != 3:
            raise SeederSafetyError(f"Clean bootstrap requires exactly 3 accounts (found {len(acc_rows)}).")

        escrow_id = getattr(config, "PLATFORM_ESCROW_ACCOUNT_ID", "00000000-0000-0000-0000-000000000001")
        revenue_id = getattr(config, "PLATFORM_REVENUE_ACCOUNT_ID", "00000000-0000-0000-0000-000000000002")

        escrow_acc = [a for a in acc_rows if a["id"] == escrow_id]
        if len(escrow_acc) != 1 or escrow_acc[0]["user_id"] is not None or escrow_acc[0]["account_type"] != "PLATFORM_ESCROW" or escrow_acc[0]["currency"] != "USD":
            raise SeederSafetyError("Bootstrap Escrow account identity, type, or currency mismatch.")

        revenue_acc = [a for a in acc_rows if a["id"] == revenue_id]
        if len(revenue_acc) != 1 or revenue_acc[0]["user_id"] is not None or revenue_acc[0]["account_type"] != "PLATFORM_REVENUE" or revenue_acc[0]["currency"] != "USD":
            raise SeederSafetyError("Bootstrap Revenue account identity, type, or currency mismatch.")

        admin_wallet = [a for a in acc_rows if a["user_id"] == admin_id]
        if len(admin_wallet) != 1 or admin_wallet[0]["account_type"] != "USER_WALLET" or admin_wallet[0]["currency"] != "INR":
            raise SeederSafetyError("Bootstrap Admin wallet account type or currency mismatch.")

        # Financial profiles (0 on fresh run, 1 on idempotent re-run)
        cursor.execute("SELECT id, user_id, account_status FROM financial_profiles")
        fp_rows = [dict(r) for r in cursor.fetchall()]
        if len(fp_rows) not in (0, 1):
            raise SeederSafetyError(f"Clean bootstrap financial_profiles count must be 0 or 1 (found {len(fp_rows)}).")
        if len(fp_rows) == 1:
            if fp_rows[0]["user_id"] != admin_id or fp_rows[0]["account_status"] != "active":
                raise SeederSafetyError("Bootstrap financial profile user or status mismatch.")

        # 2FA secrets: strictly 0
        cursor.execute("SELECT COUNT(*) FROM user_two_factor_secrets")
        if cursor.fetchone()[0] != 0:
            raise SeederSafetyError("Clean bootstrap user_two_factor_secrets must have 0 rows.")

        # Games catalog: 8 rows
        cursor.execute("SELECT COUNT(*), SUM(is_active) FROM games")
        g_cnt, g_act = cursor.fetchone()
        if g_cnt != 8 or g_act != 8:
            raise SeederSafetyError(f"Clean bootstrap games catalog must have 8 active games (found {g_cnt}, active {g_act}).")

        # Quests catalog: 5 rows
        cursor.execute("SELECT COUNT(*) FROM quests")
        if cursor.fetchone()[0] != 5:
            raise SeederSafetyError("Clean bootstrap quests catalog must have 5 rows.")

        # Custom roles: 4 rows
        cursor.execute("SELECT COUNT(*) FROM custom_roles")
        if cursor.fetchone()[0] != 4:
            raise SeederSafetyError("Clean bootstrap custom_roles catalog must have 4 rows.")

        # Admin delegations: 4 rows
        cursor.execute("SELECT COUNT(*), COUNT(DISTINCT section_key) FROM admin_section_delegations")
        d_cnt, d_keys = cursor.fetchone()
        if d_cnt != 4 or d_keys != 4:
            raise SeederSafetyError("Clean bootstrap admin delegations must have 4 distinct sections.")

        # Live ticker: 4 rows
        cursor.execute("SELECT COUNT(*), SUM(is_active) FROM live_ticker")
        t_cnt, t_act = cursor.fetchone()
        if t_cnt != 4 or t_act != 4:
            raise SeederSafetyError("Clean bootstrap live_ticker must have 4 active rows.")

        # Application tables must be strictly 0
        for tbl in ZERO_COUNT_PRE_SEED_TABLES:
            cursor.execute(f"SELECT COUNT(*) FROM {tbl}")
            if cursor.fetchone()[0] > 0:
                raise SeederSafetyError(
                    f"Clean bootstrap violation: table '{tbl}' already contains application records. "
                    "Automatic deletion is prohibited."
                )

        return "CLEAN_BOOTSTRAP"

    # Branch 3: Any other state is partial, corrupted, or unexpected
    raise SeederSafetyError(
        f"Database state unrecognized or corrupted (found {len(user_rows)} users). "
        "Reseeding is prohibited on partially seeded or arbitrary populated databases."
    )

# =========================================================================
# Main Seeder Entry Point
# =========================================================================

def seed_database(
    force: bool = False,
    conn: Optional[Any] = None,
    db_path: Optional[Union[str, Path]] = None,
    suppress_credential_backup: bool = False
):
    """
    Seeds disposable test databases strictly within authorized temporary directories.
    Enforces dynamic schema validation, zero destructive DELETE operations,
    and absolute zero financial transaction execution.
    Supports explicit caller connection or path routing without mutable global state.
    """
    if conn is not None and db_path is not None:
        raise ValueError("Ambiguous invocation: provide either 'conn' or 'db_path', not both.")

    # Guard: Environment & Engine & Financial Check before anything
    from . import config
    if config.resolve_nexus_env() != "test":
        raise SeederRoutingError(
            f"seed_database() is strictly prohibited outside 'test' environment "
            f"(current: '{config.resolve_nexus_env()}')."
        )

    engine = os.environ.get("TEST_DATABASE_ENGINE", getattr(config, "TEST_DATABASE_ENGINE", "sqlite")).strip().lower()
    if engine == "turso":
        raise SeederRoutingError("seed_database() cannot target Turso cloud database instances.")

    fin_active = getattr(config, "FINANCIAL_TRANSACTIONS_ACTIVE", None)
    if fin_active is not False or config.is_financial_transactions_active():
        raise SeederConfigurationError(
            f"FINANCIAL_TRANSACTIONS_ACTIVE must be strictly False (found {repr(fin_active)}): "
            "seed_database() must never run in an environment with active or unverified financial processing."
        )

    # Standalone invocation: wrap in DisposableWorkspace
    if conn is None and db_path is None:
        from .disposable_workspace import DisposableWorkspace
        with DisposableWorkspace(prefix="disposable_seeder_") as ws:
            return seed_database(
                force=force,
                conn=ws.get_connection(),
                suppress_credential_backup=True,
            )

    is_external_conn = conn is not None
    sp_name = None
    raw_external_conn = None

    # GUARD 1: Path confinement, environment, and reparse checks BEFORE any DB interaction
    resolved_db_path = None
    if is_external_conn:
        raw_external_conn = conn
        cur = raw_external_conn.cursor()
        cur.execute("PRAGMA database_list;")
        main_row = [r for r in cur.fetchall() if r[1] == "main"]
        main_file = main_row[0][2] if main_row and len(main_row[0]) > 2 else ""
        if main_file:
            resolved_db_path = _validate_path_confinement_and_reparse(main_file)
        else:
            # In-memory connection: verify environment, engine, and financial switch
            if config.resolve_nexus_env() != "test":
                raise SeederRoutingError(
                    f"seed_database() is strictly prohibited outside 'test' environment "
                    f"(current: '{config.resolve_nexus_env()}')."
                )
            if fin_active is not False:
                raise SeederConfigurationError(
                    f"FINANCIAL_TRANSACTIONS_ACTIVE must be strictly False (found {repr(fin_active)}): "
                    "seed_database() must never run in an environment with active or unverified financial processing."
                )

        schema_state = None
        try:
            schema_state = _detect_and_verify_schema(raw_external_conn)
            data_state = _check_database_data_state(raw_external_conn)
            if data_state == "FULLY_SEEDED":
                print(f"[*] Database is already fully seeded (Schema State {schema_state}). Returning idempotently.")
                return
        except (SeederSchemaIntegrityError, SeederSafetyError):
            pass

        # Establish seeder-owned SAVEPOINT to protect caller parent transaction
        sp_name = f"sp_seeder_{uuid.uuid4().hex[:12]}"
        raw_external_conn.execute(f"SAVEPOINT {sp_name};")

        # Wrap external connection to preserve caller transaction boundaries
        # against intermediate commits in Step 9 (ledger) or nested helpers
        if isinstance(raw_external_conn, _CallerTransactionPreservingConnection):
            managed_conn = raw_external_conn
        else:
            managed_conn = _CallerTransactionPreservingConnection(raw_external_conn)
    elif db_path is not None:
        resolved_db_path = _validate_path_confinement_and_reparse(db_path)
    else:
        resolved_db_path = _validate_path_confinement_and_reparse(None)

    if not is_external_conn:
        # Determine if target database file already exists and is non-empty
        is_existing_db = resolved_db_path.exists() and resolved_db_path.stat().st_size > 0

        if is_existing_db:
            # STEP 2A: Existing database -> Safe Read-Only Inspection BEFORE any writes/DDL
            if os.stat(str(resolved_db_path)).st_nlink > 1:
                raise SeederSecurityError("Hardlinks detected on opened database file.")

            # Inspect in strict read-only mode to prevent PRAGMA journal_mode=WAL or header mutation
            ro_conn = sqlite3.connect(f"file:{resolved_db_path.as_posix()}?mode=ro", uri=True)
            ro_conn.row_factory = sqlite3.Row
            try:
                # GUARD 2A.1: Validate schema state against dynamic reference in read-only mode
                schema_state = _detect_and_verify_schema(ro_conn)

                # GUARD 2A.2: Check data state in read-only mode
                data_state = _check_database_data_state(ro_conn)
                if data_state == "FULLY_SEEDED":
                    print(f"[*] Database is already fully seeded (Schema State {schema_state}). Returning idempotently.")
                    return
            finally:
                ro_conn.close()

        else:
            # STEP 2B: Genuinely new empty disposable database -> Initialize schema via init_db()
            if db_path is not None:
                init_db(db_path=resolved_db_path, suppress_credential_backup=suppress_credential_backup)
            else:
                init_db(suppress_credential_backup=suppress_credential_backup)

            # Verify hardlinks post-init
            if os.stat(str(resolved_db_path)).st_nlink > 1:
                raise SeederSecurityError("Hardlinks detected on opened database file.")

            # Validate newly initialized schema on disposable target
            test_conn = sqlite3.connect(f"file:{resolved_db_path.as_posix()}?mode=ro", uri=True)
            test_conn.row_factory = sqlite3.Row
            try:
                schema_state = _detect_and_verify_schema(test_conn)
                data_state = _check_database_data_state(test_conn)
            finally:
                test_conn.close()

        # STEP 3: Now open managed read-write connection to execute seeder DML
        if db_path is not None:
            managed_conn = get_db_connection(db_path=resolved_db_path)
        else:
            managed_conn = get_db_connection()

    conn = managed_conn
    try:
        if is_external_conn and schema_state is None:
            # Initialize schema within the seeder SAVEPOINT if uninitialized
            try:
                schema_state = _detect_and_verify_schema(conn)
                data_state = _check_database_data_state(conn)
            except (SeederSchemaIntegrityError, SeederSafetyError):
                init_db(conn=conn, suppress_credential_backup=suppress_credential_backup)
                schema_state = _detect_and_verify_schema(conn)
                data_state = _check_database_data_state(conn)

        cursor = conn.cursor()
        # Verify opened SQLite path matches expected resolved path
        if resolved_db_path is not None:
            cursor.execute("PRAGMA database_list;")
            main_db_file = Path(cursor.fetchone()[2]).resolve()
            if main_db_file != resolved_db_path:
                raise SeederSecurityError(f"Opened database mismatch: {main_db_file} != {resolved_db_path}")

        print(f"[*] Clean bootstrap verified (Schema State {schema_state}). Seeding NexusArena synthetic records...")

        now = datetime.now(timezone.utc).isoformat()

        # Step 7: Map Bootstrap Administrator (Preserving canonical credentials)
        cursor.execute("SELECT id, username FROM users WHERE UPPER(role) IN ('ADMIN', 'SUPERADMIN')")
        admin_row = cursor.fetchone()
        admin_id = admin_row["id"]
        canonical_admin_username = admin_row["username"]

        user_ids = {
            "admin": admin_id,
            canonical_admin_username: admin_id
        }

        # Step 8: Seed Core Users (Updating admin profile, inserting players)
        users_data = [
            {
                "username": "Wolfy",
                "email": "wolfy@gaming.com",
                "password": "password123",
                "role": "PLAYER",
                "avatar_url": "https://images.unsplash.com/photo-1566492031773-4f4e44671857?w=100&auto=format&fit=crop&q=80",
                "elo_rating": 1850,
                "tournaments_won": 12,
                "matches_played": 145,
                "matches_won": 118,
                "discord_tag": "Wolfy#0001",
                "steam_id": "76561198000000001",
                "twitch_channel": "wolfy_gaming"
            },
            {
                "username": "admin",
                "email": "admin@nexusarena.com",
                "password": "password123",
                "role": "ADMIN",
                "avatar_url": "https://images.unsplash.com/photo-1535713875002-d1d0cf377fde?w=100&auto=format&fit=crop&q=80",
                "elo_rating": 2600,
                "tournaments_won": 45,
                "matches_played": 320,
                "matches_won": 298,
                "discord_tag": "NexusAdmin#9999",
                "steam_id": "76561198000000002",
                "twitch_channel": "nexus_official"
            },
            {
                "username": "NexusCoAdmin",
                "email": "coadmin@nexusarena.com",
                "password": "password123",
                "role": "CO_ADMIN",
                "avatar_url": "https://images.unsplash.com/photo-1570295999919-56ceb5ecca61?w=100&auto=format&fit=crop&q=80",
                "elo_rating": 2100,
                "tournaments_won": 18,
                "matches_played": 180,
                "matches_won": 140,
                "discord_tag": "CoAdmin#8888",
                "steam_id": "76561198000000003",
                "twitch_channel": "nexus_ops"
            },
            {
                "username": "CyberPhoenix",
                "email": "phoenix@gaming.com",
                "password": "password123",
                "role": "PLAYER",
                "avatar_url": "https://images.unsplash.com/photo-1570295999919-56ceb5ecca61?w=100&auto=format&fit=crop&q=80",
                "elo_rating": 1720,
                "tournaments_won": 8,
                "matches_played": 98,
                "matches_won": 72,
                "discord_tag": "Phoenix#1337",
                "steam_id": "76561198000000004",
                "twitch_channel": "cyber_phoenix"
            },
            {
                "username": "ShadowStriker",
                "email": "shadow@gaming.com",
                "password": "password123",
                "role": "PLAYER",
                "avatar_url": "https://images.unsplash.com/photo-1527980965255-d3b416303d12?w=100&auto=format&fit=crop&q=80",
                "elo_rating": 1680,
                "tournaments_won": 6,
                "matches_played": 112,
                "matches_won": 78,
                "discord_tag": "Shadow#4040",
                "steam_id": "76561198000000005",
                "twitch_channel": "shadow_strike"
            },
            {
                "username": "ViperQueen",
                "email": "viper@gaming.com",
                "password": "password123",
                "role": "PLAYER",
                "avatar_url": "https://images.unsplash.com/photo-1580489944761-15a19d654956?w=100&auto=format&fit=crop&q=80",
                "elo_rating": 1790,
                "tournaments_won": 9,
                "matches_played": 130,
                "matches_won": 95,
                "discord_tag": "Viper#9090",
                "steam_id": "76561198000000006",
                "twitch_channel": "viper_queen"
            },
            {
                "username": "NexusTitan",
                "email": "titan@gaming.com",
                "password": "password123",
                "role": "PLAYER",
                "avatar_url": "https://images.unsplash.com/photo-1507003211169-0a1dd7228f2d?w=100&auto=format&fit=crop&q=80",
                "elo_rating": 1640,
                "tournaments_won": 5,
                "matches_played": 88,
                "matches_won": 58,
                "discord_tag": "Titan#7777",
                "steam_id": "76561198000000007",
                "twitch_channel": "nexus_titan"
            },
            {
                "username": "PixelSniper",
                "email": "sniper@gaming.com",
                "password": "password123",
                "role": "PLAYER",
                "avatar_url": "https://images.unsplash.com/photo-1628157582853-a796fa650a6a?w=100&auto=format&fit=crop&q=80",
                "elo_rating": 1590,
                "tournaments_won": 3,
                "matches_played": 75,
                "matches_won": 46,
                "discord_tag": "Sniper#1111",
                "steam_id": "76561198000000008",
                "twitch_channel": "pixel_sniper"
            },
            {
                "username": "ApexPredator",
                "email": "apex@gaming.com",
                "password": "password123",
                "role": "PLAYER",
                "avatar_url": "https://images.unsplash.com/photo-1534528741775-53994a69daeb?w=100&auto=format&fit=crop&q=80",
                "elo_rating": 1750,
                "tournaments_won": 7,
                "matches_played": 105,
                "matches_won": 79,
                "discord_tag": "Apex#9990",
                "steam_id": "76561198000000009",
                "twitch_channel": "apex_pred"
            }
        ]

        for u in users_data:
            if u["username"] == "admin" or u["username"] == canonical_admin_username:
                # Update existing bootstrap admin non-sensitive fields; preserve existing credentials & ID
                cursor.execute("""
                UPDATE users SET
                    avatar_url = ?, elo_rating = ?, tournaments_won = ?,
                    matches_played = ?, matches_won = ?, discord_tag = ?,
                    steam_id = ?, twitch_channel = ?, updated_at = ?
                WHERE id = ?
                """, (
                    u["avatar_url"], u["elo_rating"], u["tournaments_won"],
                    u["matches_played"], u["matches_won"], u.get("discord_tag"),
                    u.get("steam_id"), u.get("twitch_channel"), now, admin_id
                ))
            else:
                uid = str(uuid.uuid4())
                user_ids[u["username"]] = uid
                cursor.execute("""
                INSERT INTO users (
                    id, username, email, password_hash, role, avatar_url,
                    phone_number, phone_verified, two_factor_enabled, two_factor_secret,
                    two_factor_method, elo_rating, tournaments_won, matches_played,
                    matches_won, discord_tag, steam_id, twitch_channel, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, NULL, 0, 0, NULL, 'OTP', ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    uid, u["username"], u["email"], hash_password(u["password"]), u["role"],
                    u["avatar_url"], u["elo_rating"], u["tournaments_won"], u["matches_played"],
                    u["matches_won"], u.get("discord_tag"), u.get("steam_id"), u.get("twitch_channel"),
                    now, now
                ))

        # Step 9: User Wallets Creation (Zero-Balance Invariant)
        # Absolutely NO calls to record_transaction(). Zero ledger rows.
        for uname, uid in user_ids.items():
            if uname not in ("admin", canonical_admin_username):
                get_or_create_user_account(uid, conn)

        # Step 10: Insert 6 Synthetic Tournaments
        tournaments = [
            {
                "id": str(uuid.uuid4()),
                "title": "Valorant Pro Champions Cup",
                "game_id": "valorant",
                "game_title": "Valorant",
                "organizer_id": admin_id,
                "entry_fee_cents": 50000,
                "prize_pool_cents": 15000000,
                "max_participants": 8,
                "status": "IN_PROGRESS",
                "format": "SINGLE_ELIMINATION",
                "rules": "5v5 Competitive ruleset. Standard active map pool. Anti-cheat required.",
                "start_time": now,
                "banner_url": "https://images.unsplash.com/photo-1542751371-adc38448a05e?w=800&auto=format&fit=crop&q=80"
            },
            {
                "id": str(uuid.uuid4()),
                "title": "BGMI National Championship Masters",
                "game_id": "bgmi",
                "game_title": "BGMI",
                "organizer_id": admin_id,
                "entry_fee_cents": 0,
                "prize_pool_cents": 25000000,
                "max_participants": 16,
                "status": "REGISTRATION",
                "format": "SINGLE_ELIMINATION",
                "rules": "Erangel & Miramar. Mobile devices only. Emulators strictly banned.",
                "start_time": now,
                "banner_url": "https://images.unsplash.com/photo-1511512578047-dfb367046420?w=800&auto=format&fit=crop&q=80"
            },
            {
                "id": str(uuid.uuid4()),
                "title": "CS2 Elite Showdown Arena",
                "game_id": "cs2",
                "game_title": "CS2",
                "organizer_id": admin_id,
                "entry_fee_cents": 30000,
                "prize_pool_cents": 7500000,
                "max_participants": 8,
                "status": "REGISTRATION",
                "format": "SINGLE_ELIMINATION",
                "rules": "MR12 format, active duty map pool. Captains veto in lobby.",
                "start_time": now,
                "banner_url": "https://images.unsplash.com/photo-1538481199705-c710c4e965fc?w=800&auto=format&fit=crop&q=80"
            },
            {
                "id": str(uuid.uuid4()),
                "title": "Free Fire Apex Rumble",
                "game_id": "freefire",
                "game_title": "Free Fire",
                "organizer_id": admin_id,
                "entry_fee_cents": 0,
                "prize_pool_cents": 5000000,
                "max_participants": 8,
                "status": "REGISTRATION",
                "format": "SINGLE_ELIMINATION",
                "rules": "Bermuda clash squad tournament. Mobile only.",
                "start_time": now,
                "banner_url": "https://images.unsplash.com/photo-1550745165-9bc0b252726f?w=800&auto=format&fit=crop&q=80"
            },
            {
                "id": str(uuid.uuid4()),
                "title": "Apex Legends Nexus Clash",
                "game_id": "apex",
                "game_title": "Apex Legends",
                "organizer_id": admin_id,
                "entry_fee_cents": 40000,
                "prize_pool_cents": 8000000,
                "max_participants": 8,
                "status": "REGISTRATION",
                "format": "SINGLE_ELIMINATION",
                "rules": "Trio squad battle royale scoring.",
                "start_time": now,
                "banner_url": "https://images.unsplash.com/photo-1560253023-3ec5d502959f?w=800&auto=format&fit=crop&q=80"
            },
            {
                "id": "t_freefire_teaser",
                "title": "Free Fire Mega League 2026 (Teaser)",
                "game_id": "freefire",
                "game_title": "Free Fire",
                "organizer_id": admin_id,
                "entry_fee_cents": 10000,
                "prize_pool_cents": 2500000,
                "max_participants": 16,
                "status": "REGISTRATION",
                "lifecycle_state": "TEASER",
                "format": "SINGLE_ELIMINATION",
                "rules": "Community voting teaser poll to evaluate squad demand before official announcement.",
                "start_time": now,
                "banner_url": "https://images.unsplash.com/photo-1550745165-9bc0b252726f?w=800&auto=format&fit=crop&q=80",
                "views_count": 210,
                "interests_count": 18,
                "is_teaser": 1
            }
        ]

        for t in tournaments:
            cursor.execute("""
            INSERT INTO tournaments (
                id, title, game_id, game_title, organizer_id, entry_fee_cents,
                prize_pool_cents, max_participants, status, format, rules,
                start_time, banner_url, created_at, lifecycle_state,
                views_count, interests_count, is_teaser, seeding_type
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                t["id"], t["title"], t["game_id"], t["game_title"], t["organizer_id"],
                t["entry_fee_cents"], t["prize_pool_cents"], t["max_participants"],
                t["status"], t["format"], t["rules"], t["start_time"], t["banner_url"], now,
                t.get("lifecycle_state", "REGISTRATION"), t.get("views_count", 45),
                t.get("interests_count", 6), t.get("is_teaser", 0), t.get("seeding_type", "AUTO_MMR")
            ))

        # Step 11: Register Participants for Active Tournament
        active_t_id = tournaments[0]["id"]
        bracket_participants = [
            user_ids["Wolfy"],
            user_ids["CyberPhoenix"],
            user_ids["ShadowStriker"],
            user_ids["ViperQueen"],
            user_ids["NexusTitan"],
            user_ids["PixelSniper"],
            user_ids["ApexPredator"],
            admin_id
        ]

        for p_id in bracket_participants:
            cursor.execute("""
            INSERT INTO tournament_participants (id, tournament_id, user_id, checked_in, registered_at)
            VALUES (?, ?, ?, 1, ?)
            """, (str(uuid.uuid4()), active_t_id, p_id, now))

        # Step 12: Generate Elimination Bracket via Helper (participating in caller transaction)
        generate_single_elimination_bracket(active_t_id, bracket_participants, conn=conn)

        # Step 13: Simulate Round 1 Matches via Helper (participating in caller transaction)
        cursor.execute("""
        SELECT id FROM matches
        WHERE tournament_id = ? AND round_index = 1 AND status = 'READY'
        ORDER BY match_order ASC
        """, (active_t_id,))
        r1_matches = cursor.fetchall()

        if len(r1_matches) >= 4:
            report_match_result(r1_matches[0]["id"], score_a=13, score_b=8, reported_by_user_id=admin_id, conn=conn)
            report_match_result(r1_matches[1]["id"], score_a=13, score_b=11, reported_by_user_id=admin_id, conn=conn)
            report_match_result(r1_matches[2]["id"], score_a=13, score_b=9, reported_by_user_id=admin_id, conn=conn)
            report_match_result(r1_matches[3]["id"], score_a=13, score_b=6, reported_by_user_id=admin_id, conn=conn)

        # Step 14: Gameplay Videos
        videos = [
            {
                "id": str(uuid.uuid4()),
                "user_id": user_ids["Wolfy"],
                "title": "Insane 1v5 Vandal Ace in Grand Finals!",
                "game_id": "valorant",
                "video_url": "https://commondatastorage.googleapis.com/gtv-videos-bucket/sample/ForBiggerBlazes.mp4",
                "thumbnail_url": "https://images.unsplash.com/photo-1542751371-adc38448a05e?w=800&auto=format&fit=crop&q=80",
                "likes_count": 1420,
                "views_count": 8920,
                "duration_seconds": 15,
                "is_short": 1
            },
            {
                "id": str(uuid.uuid4()),
                "user_id": user_ids["CyberPhoenix"],
                "title": "1000m Headshot Sniper Clutch on Miramar",
                "game_id": "bgmi",
                "video_url": "https://commondatastorage.googleapis.com/gtv-videos-bucket/sample/ForBiggerEscapes.mp4",
                "thumbnail_url": "https://images.unsplash.com/photo-1511512578047-dfb367046420?w=800&auto=format&fit=crop&q=80",
                "likes_count": 980,
                "views_count": 5400,
                "duration_seconds": 22,
                "is_short": 1
            }
        ]

        for v in videos:
            cursor.execute("""
            INSERT INTO videos (
                id, user_id, title, game_id, video_url, thumbnail_url,
                likes_count, views_count, duration_seconds, is_short, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                v["id"], v["user_id"], v["title"], v["game_id"], v["video_url"],
                v["thumbnail_url"], v["likes_count"], v["views_count"],
                v["duration_seconds"], v["is_short"], now
            ))

        # Step 15: Teaser Pre-Registration Interest Votes
        sample_interests = [
            (str(uuid.uuid4()), "t_freefire_teaser", user_ids["Wolfy"], now),
            (str(uuid.uuid4()), "t_freefire_teaser", user_ids["CyberPhoenix"], now),
            (str(uuid.uuid4()), "t_freefire_teaser", user_ids["ShadowStriker"], now)
        ]
        cursor.executemany("""
        INSERT INTO tournament_interests (id, tournament_id, user_id, created_at)
        VALUES (?, ?, ?, ?)
        """, sample_interests)

        # Step 16: Admin / Co-Admin Support Tickets
        sample_tickets = [
            (
                str(uuid.uuid4()),
                "TICK-8001",
                user_ids["CyberPhoenix"],
                "FINANCIAL",
                "Payment Gateway Escrow Verification Delay",
                "Razorpay UPI transaction of ₹1,000 for tournament entry pass is taking longer than 60 seconds to reflect in wallet balance.",
                "OPEN",
                "HIGH",
                None,
                "Awaiting automated webhook reconciliation.",
                None,
                "TXN-97211",
                now,
                now
            ),
            (
                str(uuid.uuid4()),
                "TICK-8002",
                user_ids["ShadowStriker"],
                "MATCH_DISPUTE",
                "Score Discrepancy in Quarterfinals Match",
                "Opposing team reported 13-9 but official match screenshots verify final score was 13-11. Requesting referee review.",
                "IN_PROGRESS",
                "MEDIUM",
                user_ids["NexusCoAdmin"],
                "Referee assigned. Screenshot evidence under review.",
                None,
                "m_val_qf1",
                now,
                now
            ),
            (
                str(uuid.uuid4()),
                "TICK-8003",
                user_ids["PixelSniper"],
                "ACCOUNT_2FA",
                "Google Authenticator Recovery Request",
                "Replaced mobile device and need backup verification code to re-link TOTP 2-Factor Authentication.",
                "RESOLVED",
                "LOW",
                admin_id,
                "Identity verified via registered SMS OTP.",
                "Backup 2FA seed regenerated and sent to verified email.",
                None,
                now,
                now
            )
        ]
        cursor.executemany("""
        INSERT INTO support_tickets (
            id, ticket_number, user_id, category, subject, description,
            status, priority, assigned_to, admin_notes, resolution, related_id,
            created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, sample_tickets)

        if is_external_conn:
            raw_external_conn.execute(f"RELEASE SAVEPOINT {sp_name};")
        else:
            conn.commit()
        print("[+] NexusArena successfully seeded with Wolfy's Arena tournaments and records!")

    except Exception:
        if is_external_conn:
            if sp_name is not None and raw_external_conn is not None:
                try:
                    raw_external_conn.execute(f"ROLLBACK TO SAVEPOINT {sp_name};")
                except Exception:
                    pass
                try:
                    raw_external_conn.execute(f"RELEASE SAVEPOINT {sp_name};")
                except Exception:
                    pass
        else:
            if conn:
                conn.rollback()
        raise
    finally:
        if not is_external_conn and conn:
            conn.close()


if __name__ == "__main__":
    seed_database(force=True)
