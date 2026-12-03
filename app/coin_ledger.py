"""
Nexus Gaming Arena - Centralized Coin Ledger Engine
Module: app.coin_ledger

Provides the immutable, atomic, double-entry style ledger engine for
in-game virtual currency (Nexus Coins).

Guarantees:
1. Strict CREDIT / DEBIT balance accounting.
2. 64-bit signed integer bounds [0, 9223372036854775807].
3. Prevention of negative balances and arithmetic overflows.
4. Idempotency enforcement via unique keys.
5. Exact balance chaining: balance_after = balance_before +/- amount.
6. Atomic dual-write: coin_ledger_entries row + users.nexus_coins.
7. Safe transaction ownership (SAVEPOINT for caller-owned connections,
   BEGIN IMMEDIATE / COMMIT for self-managed connections).
8. Fail-closed rollback on any error.
9. Support for reference IDs, audit fields, and reversal tracking.
"""

import uuid
import sqlite3
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List

from .database import get_db_connection

MAX_SQLITE_INT = 9223372036854775807  # Signed 64-bit maximum (2^63 - 1)

APPROVED_COIN_EVENT_TYPES = frozenset({
    "MIGRATION_OPENING_BALANCE",
    "TOURNAMENT_ENTRY_FEE",
    "TOURNAMENT_REFUND",
    "COIN_PACK_PURCHASE",
    "DAILY_CHECKIN_REWARD",
    "QUEST_REWARD",
    "REFERRAL_BONUS_REFEREE",
    "REFERRAL_BONUS_REFERRER",
    "REWARD_REDEMPTION",
    "ADMIN_GRANT",
    "ADMIN_DEDUCTION",
    "COMPENSATING_REVERSAL"
})

# Whitelisted virtual gameplay events exempt from the financial kill switch
NON_FINANCIAL_GAMEPLAY_EVENT_TYPES = frozenset({
    "DAILY_CHECKIN_REWARD",
    "QUEST_REWARD",
    "REFERRAL_BONUS_REFEREE",
    "REFERRAL_BONUS_REFERRER",
    "REWARD_REDEMPTION",
    "TOURNAMENT_ENTRY_FEE",
    "MIGRATION_OPENING_BALANCE"
})


class CoinLedgerError(Exception):
    """Base exception for all coin ledger operations."""
    pass


class InsufficientCoinsError(CoinLedgerError):
    """Raised when user balance is insufficient for a debit operation."""
    pass


class CoinOverflowError(CoinLedgerError):
    """Raised when an operation would cause a 64-bit integer overflow."""
    pass


class DuplicateCoinIdempotencyError(CoinLedgerError):
    """Raised when an idempotency key is reused with conflicting parameters."""
    pass


class CoinUserNotFoundError(CoinLedgerError):
    """Raised when the specified user ID does not exist."""
    pass


class CoinLedgerValidationError(CoinLedgerError):
    """Raised when input parameters fail type, value, or domain validation."""
    pass


class CoinReversalError(CoinLedgerError):
    """Raised when a compensating reversal operation is invalid."""
    pass


def _row_to_dict(row: Any, cols: List[str]) -> Dict[str, Any]:
    """Safely converts a database row (sqlite3.Row or tuple) to a dict."""
    if isinstance(row, sqlite3.Row) or isinstance(row, dict):
        return dict(row)
    return dict(zip(cols, row))


def record_coin_transaction(
    user_id: str,
    entry_type: str,
    amount: int,
    event_type: str,
    idempotency_key: str,
    description: Optional[str] = None,
    reference_id: Optional[str] = None,
    reverses_entry_id: Optional[str] = None,
    actor_id: Optional[str] = "SYSTEM",
    reason: Optional[str] = None,
    conn: Optional[sqlite3.Connection] = None
) -> Dict[str, Any]:
    """
    Executes an atomic coin ledger transaction updating both users.nexus_coins
    and inserting an immutable row into coin_ledger_entries.

    Transaction ownership rules:
    - If conn is None: acquires a self-managed connection, opens a BEGIN IMMEDIATE
      transaction, commits on success, rolls back on error, and closes the connection.
    - If conn is provided: uses a SQLite SAVEPOINT, releases the savepoint on success,
      and rolls back to the savepoint on failure. NEVER begins a nested transaction
      or commits/rolls back the caller's surrounding transaction.
    """
    # ---------------------------------------------------------
    # 1. Parameter Validation (Fail-Closed before acquiring lock)
    # ---------------------------------------------------------
    if not user_id or not isinstance(user_id, str) or not user_id.strip():
        raise CoinLedgerValidationError("user_id must be a non-empty string.")
    clean_user_id = user_id.strip()

    if not entry_type or not isinstance(entry_type, str):
        raise CoinLedgerValidationError("entry_type must be a non-empty string ('CREDIT' or 'DEBIT').")
    clean_entry_type = entry_type.strip().upper()
    if clean_entry_type not in ("CREDIT", "DEBIT"):
        raise CoinLedgerValidationError(f"Invalid entry_type '{entry_type}'. Must be 'CREDIT' or 'DEBIT'.")

    # In Python, isinstance(True, int) is True, so explicitly disallow bool
    if not isinstance(amount, int) or isinstance(amount, bool) or amount <= 0:
        raise CoinLedgerValidationError(
            f"Amount must be a positive integer strictly greater than zero, got {type(amount).__name__}: {amount!r}."
        )
    if amount > MAX_SQLITE_INT:
        raise CoinOverflowError(
            f"Amount {amount} exceeds maximum 64-bit signed integer limit ({MAX_SQLITE_INT})."
        )

    if not event_type or not isinstance(event_type, str):
        raise CoinLedgerValidationError("event_type must be a non-empty string.")
    clean_event_type = event_type.strip()

    # Central Fail-Closed Financial Invariant
    # Any coin transaction that is not an explicitly whitelisted non-financial
    # virtual gameplay event (such as administrative grants/deductions, compensating
    # reversals, coin purchases, tournament refunds, or unclassified types)
    # is treated as a financial operation and requires FINANCIAL_TRANSACTIONS_ACTIVE == True.
    if clean_event_type not in NON_FINANCIAL_GAMEPLAY_EVENT_TYPES:
        from .config import is_financial_transactions_active
        if not is_financial_transactions_active():
            raise CoinLedgerError(
                f"Coin transaction rejected: Event type '{clean_event_type}' is disabled while financial transactions are locked."
            )

    if clean_event_type not in APPROVED_COIN_EVENT_TYPES:
        raise CoinLedgerValidationError(
            f"Invalid event_type '{event_type}'. Must be one of: {sorted(APPROVED_COIN_EVENT_TYPES)}."
        )

    if not idempotency_key or not isinstance(idempotency_key, str) or not idempotency_key.strip():
        raise CoinLedgerValidationError("idempotency_key must be a non-empty string.")
    clean_idempotency_key = idempotency_key.strip()

    if description is None or not str(description).strip():
        clean_description = f"{clean_event_type} - {clean_entry_type} {amount} coins"
    else:
        clean_description = str(description).strip()

    clean_actor_id = str(actor_id).strip() if actor_id is not None else "SYSTEM"
    clean_reference_id = str(reference_id).strip() if reference_id is not None else None
    clean_reason = str(reason).strip() if reason is not None else None
    clean_reverses_entry_id = str(reverses_entry_id).strip() if reverses_entry_id is not None else None

    # ---------------------------------------------------------
    # 2. Connection and Transaction Boundary Setup
    # ---------------------------------------------------------
    close_conn = False
    if conn is None:
        conn = get_db_connection()
        close_conn = True

    savepoint_name = f"sp_coin_{uuid.uuid4().hex[:12]}"
    ledger_cols = [
        "id", "user_id", "entry_type", "amount", "balance_before", "balance_after",
        "event_type", "reference_id", "reverses_entry_id", "actor_id", "reason",
        "description", "idempotency_key", "created_at"
    ]

    try:
        cursor = conn.cursor()

        # Idempotency pre-check (read check)
        cursor.execute("""
            SELECT id, user_id, entry_type, amount, balance_before, balance_after,
                   event_type, reference_id, reverses_entry_id, actor_id, reason,
                   description, idempotency_key, created_at
            FROM coin_ledger_entries
            WHERE idempotency_key = ?
        """, (clean_idempotency_key,))
        existing_row = cursor.fetchone()

        if existing_row:
            existing = _row_to_dict(existing_row, ledger_cols)
            # Validate payload consistency
            if (existing["user_id"] != clean_user_id or
                existing["entry_type"] != clean_entry_type or
                existing["amount"] != amount):
                raise DuplicateCoinIdempotencyError(
                    f"Idempotency key '{clean_idempotency_key}' was already used for a conflicting transaction "
                    f"(existing: user={existing['user_id']}, type={existing['entry_type']}, amount={existing['amount']}; "
                    f"requested: user={clean_user_id}, type={clean_entry_type}, amount={amount})."
                )
            return {
                "status": "IDEMPOTENT_HIT",
                "entry_id": existing["id"],
                "user_id": existing["user_id"],
                "entry_type": existing["entry_type"],
                "amount": existing["amount"],
                "balance_before": existing["balance_before"],
                "balance_after": existing["balance_after"],
                "event_type": existing["event_type"],
                "reference_id": existing["reference_id"],
                "reverses_entry_id": existing["reverses_entry_id"],
                "actor_id": existing["actor_id"],
                "reason": existing["reason"],
                "description": existing["description"],
                "idempotency_key": existing["idempotency_key"],
                "created_at": existing["created_at"],
            }

        # Establish transaction or savepoint respecting caller ownership
        if close_conn:
            cursor.execute("BEGIN IMMEDIATE;")
        else:
            cursor.execute(f"SAVEPOINT {savepoint_name};")

        # ---------------------------------------------------------
        # 3. Reversal Validation (if reverses_entry_id provided)
        # ---------------------------------------------------------
        if clean_reverses_entry_id:
            cursor.execute("""
                SELECT id, user_id, entry_type, amount, balance_before, balance_after,
                       event_type, reverses_entry_id
                FROM coin_ledger_entries
                WHERE id = ?
            """, (clean_reverses_entry_id,))
            target_row = cursor.fetchone()
            if not target_row:
                raise CoinReversalError(
                    f"Target entry '{clean_reverses_entry_id}' for reversal does not exist."
                )
            target = _row_to_dict(target_row, [
                "id", "user_id", "entry_type", "amount", "balance_before", "balance_after",
                "event_type", "reverses_entry_id"
            ])

            if target["user_id"] != clean_user_id:
                raise CoinReversalError(
                    f"Target entry '{clean_reverses_entry_id}' belongs to user '{target['user_id']}', "
                    f"cannot reverse for user '{clean_user_id}'."
                )

            # Prevent double-reversals
            cursor.execute("""
                SELECT id FROM coin_ledger_entries WHERE reverses_entry_id = ?
            """, (clean_reverses_entry_id,))
            already_reversed = cursor.fetchone()
            if already_reversed:
                rev_id = already_reversed["id"] if isinstance(already_reversed, (sqlite3.Row, dict)) else already_reversed[0]
                raise CoinReversalError(
                    f"Target entry '{clean_reverses_entry_id}' has already been reversed by entry '{rev_id}'."
                )

            # Reversals cannot themselves be reversed
            if target.get("reverses_entry_id") is not None:
                raise CoinReversalError(
                    f"Target entry '{clean_reverses_entry_id}' is itself a reversal; cannot reverse a reversal."
                )

        # ---------------------------------------------------------
        # 4. User Balance Lookup & Mathematical Chaining
        # ---------------------------------------------------------
        cursor.execute("SELECT id, nexus_coins FROM users WHERE id = ?", (clean_user_id,))
        user_row = cursor.fetchone()
        if not user_row:
            raise CoinUserNotFoundError(f"User '{clean_user_id}' does not exist.")

        raw_coins = user_row["nexus_coins"] if isinstance(user_row, (sqlite3.Row, dict)) else user_row[1]
        if not isinstance(raw_coins, int) or isinstance(raw_coins, bool) or raw_coins < 0:
            raise CoinLedgerError(
                f"User '{clean_user_id}' has invalid corrupted balance in users table: {raw_coins!r}."
            )
        balance_before = raw_coins

        if clean_entry_type == "CREDIT":
            if balance_before > MAX_SQLITE_INT - amount:
                raise CoinOverflowError(
                    f"Credit of {amount} coins would cause 64-bit integer overflow "
                    f"(current balance {balance_before}, max {MAX_SQLITE_INT})."
                )
            balance_after = balance_before + amount
        else:  # DEBIT
            if balance_before < amount:
                raise InsufficientCoinsError(
                    f"Insufficient nexus coins: current balance {balance_before}, required {amount}."
                )
            balance_after = balance_before - amount

        # ---------------------------------------------------------
        # 5. Atomic Dual-Write: Ledger Entry Insert & User Balance Update
        # ---------------------------------------------------------
        entry_id = str(uuid.uuid4())
        now_iso = datetime.now(timezone.utc).isoformat()

        cursor.execute("""
            INSERT INTO coin_ledger_entries (
                id, user_id, entry_type, amount, balance_before, balance_after,
                event_type, reference_id, reverses_entry_id, actor_id, reason,
                description, idempotency_key, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            entry_id, clean_user_id, clean_entry_type, amount, balance_before, balance_after,
            clean_event_type, clean_reference_id, clean_reverses_entry_id, clean_actor_id,
            clean_reason, clean_description, clean_idempotency_key, now_iso
        ))

        cursor.execute("""
            UPDATE users SET nexus_coins = ? WHERE id = ?
        """, (balance_after, clean_user_id))

        if cursor.rowcount != 1:
            raise CoinLedgerError(
                f"Failed to update nexus_coins for user '{clean_user_id}': updated {cursor.rowcount} rows."
            )

        # ---------------------------------------------------------
        # 6. Commit / Savepoint Release
        # ---------------------------------------------------------
        if close_conn:
            cursor.execute("COMMIT;")
        else:
            cursor.execute(f"RELEASE SAVEPOINT {savepoint_name};")

        return {
            "status": "SUCCESS",
            "entry_id": entry_id,
            "user_id": clean_user_id,
            "entry_type": clean_entry_type,
            "amount": amount,
            "balance_before": balance_before,
            "balance_after": balance_after,
            "event_type": clean_event_type,
            "reference_id": clean_reference_id,
            "reverses_entry_id": clean_reverses_entry_id,
            "actor_id": clean_actor_id,
            "reason": clean_reason,
            "description": clean_description,
            "idempotency_key": clean_idempotency_key,
            "created_at": now_iso
        }

    except Exception as e:
        # Roll back changes safely respecting transaction ownership
        if close_conn:
            try:
                conn.execute("ROLLBACK;")
            except Exception:
                pass
        else:
            try:
                conn.execute(f"ROLLBACK TO SAVEPOINT {savepoint_name};")
                conn.execute(f"RELEASE SAVEPOINT {savepoint_name};")
            except Exception:
                pass

        # Concurrent insert handling for unique idempotency_key constraint
        if isinstance(e, sqlite3.IntegrityError) and "idempotency_key" in str(e).lower():
            try:
                c2 = conn.cursor()
                c2.execute("""
                    SELECT id, user_id, entry_type, amount, balance_before, balance_after,
                           event_type, reference_id, reverses_entry_id, actor_id, reason,
                           description, idempotency_key, created_at
                    FROM coin_ledger_entries
                    WHERE idempotency_key = ?
                """, (clean_idempotency_key,))
                concurrent_row = c2.fetchone()
                if concurrent_row:
                    concurrent_entry = _row_to_dict(concurrent_row, ledger_cols)
                    if (concurrent_entry["user_id"] == clean_user_id and
                        concurrent_entry["entry_type"] == clean_entry_type and
                        concurrent_entry["amount"] == amount):
                        return {
                            "status": "IDEMPOTENT_HIT",
                            "entry_id": concurrent_entry["id"],
                            "user_id": concurrent_entry["user_id"],
                            "entry_type": concurrent_entry["entry_type"],
                            "amount": concurrent_entry["amount"],
                            "balance_before": concurrent_entry["balance_before"],
                            "balance_after": concurrent_entry["balance_after"],
                            "event_type": concurrent_entry["event_type"],
                            "reference_id": concurrent_entry["reference_id"],
                            "reverses_entry_id": concurrent_entry["reverses_entry_id"],
                            "actor_id": concurrent_entry["actor_id"],
                            "reason": concurrent_entry["reason"],
                            "description": concurrent_entry["description"],
                            "idempotency_key": concurrent_entry["idempotency_key"],
                            "created_at": concurrent_entry["created_at"],
                        }
                    else:
                        raise DuplicateCoinIdempotencyError(
                            f"Idempotency key '{clean_idempotency_key}' conflict on concurrent insert."
                        ) from e
            except DuplicateCoinIdempotencyError:
                raise
            except Exception:
                pass
            raise DuplicateCoinIdempotencyError(
                f"Duplicate idempotency key '{clean_idempotency_key}' detected."
            ) from e

        raise e
    finally:
        if close_conn:
            try:
                conn.close()
            except Exception:
                pass


def get_user_coin_balance(user_id: str, conn: Optional[sqlite3.Connection] = None) -> int:
    """
    Returns the current nexus coin balance for a user.
    Raises CoinUserNotFoundError if the user does not exist.
    """
    if not user_id or not isinstance(user_id, str) or not user_id.strip():
        raise CoinLedgerValidationError("user_id must be a non-empty string.")

    close_conn = False
    if conn is None:
        conn = get_db_connection()
        close_conn = True

    try:
        cursor = conn.cursor()
        cursor.execute("SELECT nexus_coins FROM users WHERE id = ?", (user_id.strip(),))
        row = cursor.fetchone()
        if not row:
            raise CoinUserNotFoundError(f"User '{user_id}' does not exist.")
        val = row["nexus_coins"] if isinstance(row, (sqlite3.Row, dict)) else row[0]
        return int(val)
    finally:
        if close_conn:
            try:
                conn.close()
            except Exception:
                pass


def get_user_coin_history(
    user_id: str,
    limit: int = 50,
    conn: Optional[sqlite3.Connection] = None
) -> List[Dict[str, Any]]:
    """
    Returns chronological list of coin ledger entries for a user (most recent first).
    """
    if not user_id or not isinstance(user_id, str) or not user_id.strip():
        raise CoinLedgerValidationError("user_id must be a non-empty string.")

    if not isinstance(limit, int) or isinstance(limit, bool) or limit <= 0:
        limit = 50

    close_conn = False
    if conn is None:
        conn = get_db_connection()
        close_conn = True

    ledger_cols = [
        "id", "user_id", "entry_type", "amount", "balance_before", "balance_after",
        "event_type", "reference_id", "reverses_entry_id", "actor_id", "reason",
        "description", "idempotency_key", "created_at"
    ]

    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, user_id, entry_type, amount, balance_before, balance_after,
                   event_type, reference_id, reverses_entry_id, actor_id, reason,
                   description, idempotency_key, created_at
            FROM coin_ledger_entries
            WHERE user_id = ?
            ORDER BY created_at DESC, rowid DESC
            LIMIT ?
        """, (user_id.strip(), limit))
        rows = cursor.fetchall()
        return [_row_to_dict(r, ledger_cols) for r in rows]
    finally:
        if close_conn:
            try:
                conn.close()
            except Exception:
                pass
