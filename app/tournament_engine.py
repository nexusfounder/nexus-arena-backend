import json
import os
import uuid
import math
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Any, Optional
from .database import get_db_connection
from .ledger import record_transaction, get_or_create_user_account, MonetaryOperationsLockedError
from .coin_ledger import record_coin_transaction
from .config import (
    PLATFORM_ESCROW_ACCOUNT_ID, PLATFORM_REVENUE_ACCOUNT_ID,
    MATCH_CONFIRMATION_TIMEOUT_SECONDS, FINANCIAL_TRANSACTIONS_ACTIVE
)

# K-factor for Elo rating updates
ELO_K_FACTOR = 32

def calculate_elo(winner_rating: int, loser_rating: int) -> tuple[int, int]:
    """Calculates updated Elo ratings using standard chess/esports formula."""
    expected_winner = 1.0 / (1.0 + 10.0 ** ((loser_rating - winner_rating) / 400.0))
    expected_loser = 1.0 / (1.0 + 10.0 ** ((winner_rating - loser_rating) / 400.0))

    new_winner_rating = round(winner_rating + ELO_K_FACTOR * (1.0 - expected_winner))
    new_loser_rating = round(loser_rating + ELO_K_FACTOR * (0.0 - expected_loser))
    return max(100, new_winner_rating), max(100, new_loser_rating)

def generate_esports_seed_order(n: int) -> List[int]:
    """
    Generates standard professional esports seed pairings (e.g. 1 vs 8, 4 vs 5, 2 vs 7, 3 vs 6).
    Ensures top seeds (Seed 1 & Seed 2) can only meet in the Grand Final.
    """
    if n <= 1:
        return [1]
    rounds = int(math.log2(n))
    seed_list = [1, 2]
    for _ in range(rounds - 1):
        next_seeds = []
        target_sum = len(seed_list) * 2 + 1
        for s in seed_list:
            next_seeds.append(s)
            next_seeds.append(target_sum - s)
        seed_list = next_seeds
    return seed_list

def generate_single_elimination_bracket(
    tournament_id: str,
    participant_ids: List[str],
    seeding_type: str = "AUTO_MMR",
    conn: Optional[Any] = None
) -> List[str]:
    """
    Generates a full binary tree elimination bracket for N participants.
    Supports esports AUTO_MMR seeding (based on Elo) and MANUAL seeding.
    Returns list of generated match IDs.
    Participates in caller-owned transaction when conn is provided via savepoint.
    """
    num_participants = len(participant_ids)
    if num_participants < 2:
        raise ValueError("At least 2 participants required to generate a bracket.")

    is_external_conn = conn is not None
    active_conn = conn if is_external_conn else get_db_connection()
    sp_name = f"sp_gen_bracket_{uuid.uuid4().hex[:12]}" if is_external_conn else None

    if is_external_conn:
        active_conn.execute(f"SAVEPOINT {sp_name};")

    cursor = None
    try:
        cursor = active_conn.cursor()

        # Find next power of 2
        bracket_size = 1 << (num_participants - 1).bit_length()
        total_rounds = int(math.log2(bracket_size))

        # Seeding logic:
        # Fetch players with their Elo ratings and manual seed numbers
        cursor.execute("""
        SELECT u.id, u.elo_rating, tp.seed
        FROM users u
        LEFT JOIN tournament_participants tp ON u.id = tp.user_id AND tp.tournament_id = ?
        WHERE u.id IN ({})
        """.format(','.join(['?'] * num_participants)), (tournament_id, *participant_ids))
        player_rows = cursor.fetchall()
        player_map = {row["id"]: dict(row) for row in player_rows}

        if seeding_type == "AUTO_MMR":
            # Sort descending by Elo (Rank 1 = highest Elo MMR)
            ranked_players = sorted(participant_ids, key=lambda pid: player_map.get(pid, {}).get("elo_rating", 1000), reverse=True)
        elif seeding_type == "MANUAL":
            # Sort ascending by manual seed number (Seed 1, 2, 3...)
            ranked_players = sorted(participant_ids, key=lambda pid: player_map.get(pid, {}).get("seed", 999))
        else:
            ranked_players = list(participant_ids)

        # Update seeds in tournament_participants table
        for idx, pid in enumerate(ranked_players, start=1):
            cursor.execute("UPDATE tournament_participants SET seed = ? WHERE tournament_id = ? AND user_id = ?", (idx, tournament_id, pid))

        # Generate esports seed pairings
        seed_orders = generate_esports_seed_order(bracket_size)
        seeded_players: List[Optional[str]] = [None] * bracket_size

        for bracket_slot, seed_num in enumerate(seed_orders):
            if seed_num <= num_participants:
                seeded_players[bracket_slot] = ranked_players[seed_num - 1]
            else:
                seeded_players[bracket_slot] = None  # Bye

        match_ids = []

        # Round names mapping
        def get_round_name(round_num: int, total: int) -> str:
            distance_from_final = total - round_num
            if distance_from_final == 1:
                return "Grand Final"
            elif distance_from_final == 2:
                return "Semifinals"
            elif distance_from_final == 3:
                return "Quarterfinals"
            elif distance_from_final == 4:
                return "Round of 16"
            return f"Round {round_num}"

        # Build from Final backwards to link next_match_id correctly
        rounds_matches: Dict[int, List[Dict[str, Any]]] = {}

        for r in range(1, total_rounds + 1):
            matches_in_round = bracket_size // (2 ** r)
            rounds_matches[r] = []
            round_title = get_round_name(r, total_rounds)
            for m in range(matches_in_round):
                match_id = str(uuid.uuid4())
                rounds_matches[r].append({
                    "id": match_id,
                    "round_index": r,
                    "match_order": m,
                    "round_name": round_title,
                    "player_a_id": None,
                    "player_b_id": None,
                    "next_match_id": None,
                    "next_match_slot": None,
                    "status": "PENDING"
                })

        # Link parent matches
        for r in range(1, total_rounds):
            next_round = r + 1
            for m_idx, match in enumerate(rounds_matches[r]):
                parent_idx = m_idx // 2
                slot = "A" if m_idx % 2 == 0 else "B"
                parent_match = rounds_matches[next_round][parent_idx]
                match["next_match_id"] = parent_match["id"]
                match["next_match_slot"] = slot

        # Seed Round 1 participants
        for i in range(0, bracket_size, 2):
            match_idx = i // 2
            p_a = seeded_players[i]
            p_b = seeded_players[i + 1] if (i + 1) < len(seeded_players) else None
            rounds_matches[1][match_idx]["player_a_id"] = p_a
            rounds_matches[1][match_idx]["player_b_id"] = p_b

            # If both players present, status is READY
            if p_a and p_b:
                rounds_matches[1][match_idx]["status"] = "READY"
            elif p_a and not p_b:
                # Bye for player A: auto advance
                rounds_matches[1][match_idx]["winner_id"] = p_a
                rounds_matches[1][match_idx]["status"] = "COMPLETED"
            elif not p_a and p_b:
                # Bye for player B: auto advance
                rounds_matches[1][match_idx]["winner_id"] = p_b
                rounds_matches[1][match_idx]["status"] = "COMPLETED"

        # Save all matches to DB
        now = datetime.now(timezone.utc).isoformat()
        for r in range(1, total_rounds + 1):
            for m in rounds_matches[r]:
                cursor.execute("""
                INSERT INTO matches (
                    id, tournament_id, round_index, match_order, round_name,
                    player_a_id, player_b_id, winner_id, status,
                    next_match_id, next_match_slot, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    m["id"], tournament_id, m["round_index"], m["match_order"], m["round_name"],
                    m["player_a_id"], m["player_b_id"], m.get("winner_id"), m["status"],
                    m["next_match_id"], m["next_match_slot"], now
                ))
                match_ids.append(m["id"])

                # If Round 1 match had a bye, advance player to next match
                if m.get("winner_id") and m.get("next_match_id"):
                    slot = m["next_match_slot"]
                    col = "player_a_id" if slot == "A" else "player_b_id"
                    cursor.execute(f"UPDATE matches SET {col} = ? WHERE id = ?", (m["winner_id"], m["next_match_id"]))

        if is_external_conn:
            active_conn.execute(f"RELEASE SAVEPOINT {sp_name};")
        else:
            active_conn.commit()
        return match_ids
    except Exception:
        if is_external_conn:
            try:
                active_conn.execute(f"ROLLBACK TO SAVEPOINT {sp_name};")
                active_conn.execute(f"RELEASE SAVEPOINT {sp_name};")
            except Exception:
                pass
        else:
            try:
                active_conn.rollback()
            except Exception:
                pass
        raise
    finally:
        if cursor:
            try:
                cursor.close()
            except Exception:
                pass
        if not is_external_conn and active_conn:
            try:
                active_conn.close()
            except Exception:
                pass

def _finalize_match_winner_and_advance(
    cursor,
    match: Dict[str, Any],
    winner_id: str,
    loser_id: str,
    conn,
    actor_id: str,
    now_iso: str
) -> None:
    """
    Internal helper: updates user Elo ratings/stats and advances the winner
    to the next bracket match or marks the Grand Final complete.
    """
    # 1. Update Player Stats & Elo
    if winner_id and loser_id:
        cursor.execute("SELECT elo_rating, matches_won, matches_played FROM users WHERE id = ?", (winner_id,))
        winner_data = cursor.fetchone()
        cursor.execute("SELECT elo_rating, matches_played FROM users WHERE id = ?", (loser_id,))
        loser_data = cursor.fetchone()

        if winner_data and loser_data:
            new_w_elo, new_l_elo = calculate_elo(winner_data["elo_rating"], loser_data["elo_rating"])
            cursor.execute("""
            UPDATE users
            SET elo_rating = ?, matches_won = matches_won + 1, matches_played = matches_played + 1
            WHERE id = ?
            """, (new_w_elo, winner_id))

            cursor.execute("""
            UPDATE users
            SET elo_rating = ?, matches_played = matches_played + 1
            WHERE id = ?
            """, (new_l_elo, loser_id))

    # 2. Advance to next match if there is a parent match
    if match["next_match_id"] and match["next_match_slot"]:
        next_col = "player_a_id" if match["next_match_slot"] == "A" else "player_b_id"
        cursor.execute(f"UPDATE matches SET {next_col} = ? WHERE id = ?", (winner_id, match["next_match_id"]))

        # Check if both players are now populated in next match
        cursor.execute("SELECT player_a_id, player_b_id FROM matches WHERE id = ?", (match["next_match_id"],))
        next_m = cursor.fetchone()
        if next_m and next_m["player_a_id"] and next_m["player_b_id"]:
            cursor.execute("UPDATE matches SET status = 'READY' WHERE id = ?", (match["next_match_id"],))
    else:
        # Grand Final!
        tournament_id = match["tournament_id"]
        cursor.execute("SELECT * FROM tournaments WHERE id = ?", (tournament_id,))
        tournament = cursor.fetchone()

        if tournament:
            prize_pool_cents = tournament["prize_pool_cents"] or 0
            if prize_pool_cents > 0:
                cursor.execute("UPDATE tournaments SET status = 'COMPLETED_AWAITING_STAFF_VERIFICATION' WHERE id = ?", (tournament_id,))
            else:
                cursor.execute("UPDATE tournaments SET status = 'COMPLETED' WHERE id = ?", (tournament_id,))
            cursor.execute("UPDATE users SET tournaments_won = tournaments_won + 1 WHERE id = ?", (winner_id,))

            # Escrow Prize Payout Defense Guard:
            # Respect FINANCIAL_TRANSACTIONS_ACTIVE. In local/safe mode, record audit log instead of moving funds.
            cursor.execute("SELECT role FROM users WHERE id = ?", (actor_id,))
            actor_row = cursor.fetchone()
            is_staff = actor_row and actor_row["role"] in ("ADMIN", "CO_ADMIN", "SUPERADMIN", "REFEREE")

            if prize_pool_cents > 0:
                from .config import is_financial_transactions_active as _is_fin_active
                _fin_active_now = _is_fin_active()
                if _fin_active_now and is_staff:
                    winner_account_id = get_or_create_user_account(winner_id, conn)
                    idempotency_key = f"prize_payout_{tournament_id}_{winner_id}"
                    record_transaction(
                        debit_account_id=PLATFORM_ESCROW_ACCOUNT_ID,
                        credit_account_id=winner_account_id,
                        amount_cents=prize_pool_cents,
                        category="PRIZE_PAYOUT",
                        idempotency_key=idempotency_key,
                        description=f"1st Place Prize for {tournament['title']}",
                        check_balance=False,
                        conn=conn
                    )
                else:
                    cursor.execute("""
                    INSERT INTO audit_logs (id, user_id, action, ip_address, details, created_at)
                    VALUES (?, ?, 'GRAND_FINAL_REPORTED_PENDING_ESCROW_REVIEW', 'tournament_engine', ?, ?)
                    """, (str(uuid.uuid4()), actor_id, f"Tournament {tournament_id} escrow held for verification (financial_transactions_active={_fin_active_now})", now_iso))

def _clear_bracket_advancement_for_void(cursor, match: Dict[str, Any]) -> None:
    """
    Clears bracket slot in the downstream match if previously advanced,
    ensuring next round matches do not retain an invalid participant or ready state.
    Strictly prevents voiding if the downstream match has progressed to IN_PROGRESS, COMPLETED, or DISPUTED.
    """
    if match["next_match_id"] and match["next_match_slot"]:
        cursor.execute("SELECT id, status, player_a_id, player_b_id FROM matches WHERE id = ?", (match["next_match_id"],))
        next_m = cursor.fetchone()
        if next_m:
            next_status = (next_m["status"] or "").upper()
            if next_status in ("IN_PROGRESS", "COMPLETED", "DISPUTED"):
                raise ValueError(
                    f"Cannot void and replay match: downstream tournament bracket round match "
                    f"({match['next_match_id']}) has already commenced or completed (status: {next_status})."
                )
            
            # If the downstream match is in PENDING or READY state:
            # Clear only our slot (player_a_id or player_b_id) and mark PENDING
            next_col = "player_a_id" if match["next_match_slot"] == "A" else "player_b_id"
            cursor.execute(f"UPDATE matches SET {next_col} = NULL, status = 'PENDING' WHERE id = ?", (match["next_match_id"],))

def report_match_result(
    match_id: str,
    score_a: int,
    score_b: int,
    reported_by_user_id: str,
    evidence_url: Optional[str] = None,
    conn: Optional[Any] = None
) -> Dict[str, Any]:
    """
    Submits match scores.
    Staff reporting (Admin, Co-Admin, Referee) immediately finalizes the match.
    Player reporting introduces a confirmation window (PENDING_CONFIRMATION) to prevent
    the First-to-Report race condition (SEC-DISP-01).
    Serialized under exclusive BEGIN IMMEDIATE lock when standalone, or participates
    in caller-owned transaction via savepoint when external conn is supplied.
    """
    is_external_conn = conn is not None
    active_conn = conn if is_external_conn else get_db_connection()
    sp_name = f"sp_report_match_{uuid.uuid4().hex[:12]}" if is_external_conn else None

    def _finish_transaction(success: bool) -> None:
        if is_external_conn:
            if success:
                active_conn.execute(f"RELEASE SAVEPOINT {sp_name};")
            else:
                try:
                    active_conn.execute(f"ROLLBACK TO SAVEPOINT {sp_name};")
                    active_conn.execute(f"RELEASE SAVEPOINT {sp_name};")
                except Exception:
                    pass
        else:
            if success:
                active_conn.commit()
            else:
                try:
                    active_conn.rollback()
                except Exception:
                    pass

    if is_external_conn:
        active_conn.execute(f"SAVEPOINT {sp_name};")
    else:
        active_conn.execute("BEGIN IMMEDIATE;")

    cursor = None
    try:
        cursor = active_conn.cursor()
        cursor.execute("SELECT * FROM matches WHERE id = ?", (match_id,))
        match = cursor.fetchone()
        if not match:
            _finish_transaction(False)
            raise ValueError("Match not found.")

        if match["status"] == "COMPLETED":
            _finish_transaction(False)
            match_dict = dict(match)
            return {
                "status": "ALREADY_COMPLETED",
                "winner_id": match_dict.get("winner_id"),
                "score_a": match_dict.get("score_a", 0),
                "score_b": match_dict.get("score_b", 0),
                "is_final": match_dict.get("next_match_id") is None
            }

        if match["status"] == "DISPUTED":
            _finish_transaction(False)
            return {
                "status": "DISPUTED",
                "match_id": match_id,
                "winner_id": None,
                "detail": "Match is frozen under administrative dispute review."
            }

        # Check authorization
        cursor.execute("SELECT role FROM users WHERE id = ?", (reported_by_user_id,))
        reporter_row = cursor.fetchone()
        reporter_role = (reporter_row["role"] if reporter_row else "PLAYER").upper()
        is_staff = reporter_role in ("ADMIN", "CO_ADMIN", "SUPERADMIN", "REFEREE")
        is_player = reported_by_user_id in (match["player_a_id"], match["player_b_id"])

        if not (is_staff or is_player):
            _finish_transaction(False)
            raise ValueError("Unauthorized: Only match participants or authorized tournament officials can report match scores.")

        # Determine winner
        if score_a == score_b:
            _finish_transaction(False)
            raise ValueError("Ties are not allowed in elimination matches. Play overtime!")

        if score_a < 0 or score_b < 0:
            _finish_transaction(False)
            raise ValueError("Scores cannot be negative.")

        winner_id = match["player_a_id"] if score_a > score_b else match["player_b_id"]
        loser_id = match["player_b_id"] if score_a > score_b else match["player_a_id"]
        now_dt = datetime.now(timezone.utc)
        now_iso = now_dt.isoformat()

        # CASE 1: Staff reporting -> Immediate finalization
        if is_staff:
            cursor.execute("""
            UPDATE matches
            SET score_a = ?, score_b = ?, winner_id = ?, status = 'COMPLETED',
                evidence_url = COALESCE(?, evidence_url),
                reported_by_user_id = ?, reported_at = ?,
                confirmation_deadline = NULL
            WHERE id = ?
            """, (score_a, score_b, winner_id, evidence_url, reported_by_user_id, now_iso, match_id))

            _finalize_match_winner_and_advance(cursor, match, winner_id, loser_id, active_conn, reported_by_user_id, now_iso)

            cursor.execute("""
            INSERT INTO audit_logs (id, user_id, action, ip_address, details, created_at)
            VALUES (?, ?, 'STAFF_MATCH_FINALIZED', 'tournament_engine', ?, ?)
            """, (str(uuid.uuid4()), reported_by_user_id, f"Staff finalized match {match_id}: {score_a}-{score_b}", now_iso))

            _finish_transaction(True)
            return {
                "status": "COMPLETED",
                "match_id": match_id,
                "winner_id": winner_id,
                "score_a": score_a,
                "score_b": score_b,
                "is_final": match["next_match_id"] is None
            }

        # CASE 2: Match is already PENDING_CONFIRMATION
        if match["status"] == "PENDING_CONFIRMATION":
            existing_reporter = match["reported_by_user_id"]
            if existing_reporter and existing_reporter != reported_by_user_id:
                # Opponent is reporting scores
                if match["score_a"] == score_a and match["score_b"] == score_b:
                    # Mutual agreement! Check participant status before finalizing
                    cursor.execute(
                        "SELECT id, username, status FROM users WHERE id IN (?, ?)",
                        (match["player_a_id"], match["player_b_id"])
                    )
                    participant_rows = [dict(r) for r in cursor.fetchall()]
                    restricted_participants = [
                        p for p in participant_rows
                        if (p.get("status") or "").upper() in ("SUSPENDED", "BANNED")
                    ]
                    if restricted_participants:
                        restr_desc = ", ".join(f"{p['username']}:{p.get('status', 'RESTRICTED')}" for p in restricted_participants)
                        dispute_reason = f"Participant account restricted ({restr_desc}). Match frozen for manual Master Admin review."
                        cursor.execute("""
                        UPDATE matches
                        SET status = 'DISPUTED', confirmation_deadline = NULL,
                            dispute_reason = ?, disputed_at = ?, disputed_by_user_id = 'system_security_freeze'
                        WHERE id = ?
                        """, (dispute_reason, now_iso, match_id))
                        cursor.execute("""
                        INSERT INTO audit_logs (id, user_id, action, ip_address, details, created_at)
                        VALUES (?, ?, 'MATCH_FROZEN_RESTRICTED_PARTICIPANT', 'tournament_engine', ?, ?)
                        """, (str(uuid.uuid4()), reported_by_user_id, f"Match {match_id}: {dispute_reason}", now_iso))
                        _finish_transaction(True)
                        return {
                            "status": "DISPUTED",
                            "match_id": match_id,
                            "detail": dispute_reason,
                            "frozen": True,
                            "restricted_participants": [p["id"] for p in restricted_participants]
                        }

                    # Finalize immediately
                    cursor.execute("""
                    UPDATE matches
                    SET status = 'COMPLETED', confirmation_deadline = NULL
                    WHERE id = ?
                    """, (match_id,))

                    _finalize_match_winner_and_advance(cursor, match, winner_id, loser_id, active_conn, reported_by_user_id, now_iso)

                    cursor.execute("""
                    INSERT INTO audit_logs (id, user_id, action, ip_address, details, created_at)
                    VALUES (?, ?, 'MATCH_MUTUALLY_CONFIRMED', 'tournament_engine', ?, ?)
                    """, (str(uuid.uuid4()), reported_by_user_id, f"Both participants confirmed scores {score_a}-{score_b} for match {match_id}", now_iso))

                    _finish_transaction(True)
                    return {
                        "status": "COMPLETED",
                        "match_id": match_id,
                        "winner_id": winner_id,
                        "score_a": score_a,
                        "score_b": score_b,
                        "is_final": match["next_match_id"] is None
                    }
                else:
                    # Conflicting reports! Auto-transition to DISPUTED
                    dispute_msg = f"Conflicting scores reported: {existing_reporter} reported {match['score_a']}-{match['score_b']}, but {reported_by_user_id} reported {score_a}-{score_b}."
                    cursor.execute("""
                    UPDATE matches
                    SET status = 'DISPUTED', dispute_reason = ?, disputed_by_user_id = ?, disputed_at = ?,
                        confirmation_deadline = NULL
                    WHERE id = ?
                    """, (dispute_msg, reported_by_user_id, now_iso, match_id))

                    cursor.execute("""
                    INSERT INTO audit_logs (id, user_id, action, ip_address, details, created_at)
                    VALUES (?, ?, 'MATCH_DISPUTED_CONFLICTING_SCORES', 'tournament_engine', ?, ?)
                    """, (str(uuid.uuid4()), reported_by_user_id, f"Auto-disputed match {match_id} due to conflicting score reports.", now_iso))

                    _finish_transaction(True)
                    return {
                        "status": "DISPUTED",
                        "match_id": match_id,
                        "detail": "Conflicting scores reported. Match has been frozen for administrative dispute review."
                    }
            else:
                # Same reporter updating their submission
                deadline = (now_dt + timedelta(seconds=MATCH_CONFIRMATION_TIMEOUT_SECONDS)).isoformat()
                cursor.execute("""
                UPDATE matches
                SET score_a = ?, score_b = ?, winner_id = ?, evidence_url = COALESCE(?, evidence_url),
                    reported_at = ?, confirmation_deadline = ?
                WHERE id = ?
                """, (score_a, score_b, winner_id, evidence_url, now_iso, deadline, match_id))
                _finish_transaction(True)
                return {
                    "status": "PENDING_CONFIRMATION",
                    "match_id": match_id,
                    "score_a": score_a,
                    "score_b": score_b,
                    "winner_id": winner_id,
                    "reported_by_user_id": reported_by_user_id,
                    "confirmation_deadline": deadline,
                    "is_final": match["next_match_id"] is None
                }

        # CASE 3: Initial player report -> Set PENDING_CONFIRMATION
        deadline = (now_dt + timedelta(seconds=MATCH_CONFIRMATION_TIMEOUT_SECONDS)).isoformat()
        cursor.execute("""
        UPDATE matches
        SET score_a = ?, score_b = ?, winner_id = ?, status = 'PENDING_CONFIRMATION',
            evidence_url = COALESCE(?, evidence_url),
            reported_by_user_id = ?, reported_at = ?,
            confirmation_deadline = ?
        WHERE id = ?
        """, (score_a, score_b, winner_id, evidence_url, reported_by_user_id, now_iso, deadline, match_id))

        cursor.execute("""
        INSERT INTO audit_logs (id, user_id, action, ip_address, details, created_at)
        VALUES (?, ?, 'MATCH_RESULT_REPORTED', 'tournament_engine', ?, ?)
        """, (str(uuid.uuid4()), reported_by_user_id, f"Match {match_id} reported: {score_a}-{score_b}, pending confirmation until {deadline}", now_iso))

        _finish_transaction(True)
        return {
            "status": "PENDING_CONFIRMATION",
            "match_id": match_id,
            "score_a": score_a,
            "score_b": score_b,
            "winner_id": winner_id,
            "reported_by_user_id": reported_by_user_id,
            "confirmation_deadline": deadline,
            "is_final": match["next_match_id"] is None
        }
    except Exception:
        _finish_transaction(False)
        raise
    finally:
        if cursor:
            try:
                cursor.close()
            except Exception:
                pass
        if not is_external_conn and active_conn:
            try:
                active_conn.close()
            except Exception:
                pass

def confirm_match_result(
    match_id: str,
    user_id: str,
    evidence_url: Optional[str] = None,
    comments: Optional[str] = None
) -> Dict[str, Any]:
    """
    Confirms a match that is in PENDING_CONFIRMATION state.
    Allowed by:
    - The opponent participant at any time.
    - Tournament staff at any time.
    - System auto-confirmation at any time.
    - The original reporter if the confirmation deadline has expired (timeout auto-confirmation).
    """
    conn = get_db_connection()
    try:
        conn.execute("BEGIN IMMEDIATE;")
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM matches WHERE id = ?", (match_id,))
        match = cursor.fetchone()
        if not match:
            conn.rollback()
            raise ValueError("Match not found.")

        if match["status"] == "COMPLETED":
            conn.rollback()
            match_dict = dict(match)
            return {
                "status": "ALREADY_COMPLETED",
                "match_id": match_id,
                "winner_id": match_dict.get("winner_id"),
                "score_a": match_dict.get("score_a", 0),
                "score_b": match_dict.get("score_b", 0),
                "is_final": match_dict.get("next_match_id") is None
            }

        if match["status"] != "PENDING_CONFIRMATION":
            conn.rollback()
            raise ValueError(f"Match is not in PENDING_CONFIRMATION state (current status: {match['status']}).")

        cursor.execute("SELECT role FROM users WHERE id = ?", (user_id,))
        u_row = cursor.fetchone()
        user_role = (u_row["role"] if u_row else "PLAYER").upper()
        is_staff = user_role in ("ADMIN", "CO_ADMIN", "SUPERADMIN", "REFEREE") or user_id == "system_auto_confirm"
        is_player = user_id in (match["player_a_id"], match["player_b_id"])

        if not (is_staff or is_player):
            conn.rollback()
            raise ValueError("Unauthorized: Only match participants or tournament staff can confirm this match.")

        now_dt = datetime.now(timezone.utc)
        now_iso = now_dt.isoformat()

        # Check participants' account status under write lock
        cursor.execute(
            "SELECT id, username, status FROM users WHERE id IN (?, ?)",
            (match["player_a_id"], match["player_b_id"])
        )
        participant_rows = [dict(r) for r in cursor.fetchall()]
        restricted_participants = [
            p for p in participant_rows
            if (p.get("status") or "").upper() in ("SUSPENDED", "BANNED")
        ]
        if restricted_participants:
            # Participant is suspended or banned: do not auto-confirm or finalize. Freeze for manual review!
            restr_desc = ", ".join(f"{p['username']}:{p.get('status', 'RESTRICTED')}" for p in restricted_participants)
            dispute_reason = f"Participant account restricted ({restr_desc}). Match frozen for manual Master Admin review."

            cursor.execute("""
            UPDATE matches
            SET status = 'DISPUTED',
                confirmation_deadline = NULL,
                dispute_reason = ?,
                disputed_at = ?,
                disputed_by_user_id = 'system_security_freeze'
            WHERE id = ?
            """, (dispute_reason, now_iso, match_id))

            cursor.execute("""
            INSERT INTO audit_logs (id, user_id, action, ip_address, details, created_at)
            VALUES (?, ?, 'MATCH_FROZEN_RESTRICTED_PARTICIPANT', 'tournament_engine', ?, ?)
            """, (str(uuid.uuid4()), user_id, f"Match {match_id}: {dispute_reason}", now_iso))

            conn.commit()
            return {
                "status": "DISPUTED",
                "match_id": match_id,
                "detail": dispute_reason,
                "frozen": True,
                "restricted_participants": [p["id"] for p in restricted_participants]
            }

        # If user is the original reporter: only permitted if deadline expired (auto-confirmation)
        if not is_staff and user_id == match["reported_by_user_id"]:
            deadline_str = match["confirmation_deadline"]
            has_expired = False
            if deadline_str:
                try:
                    deadline_dt = datetime.fromisoformat(deadline_str.replace("Z", "+00:00"))
                    if now_dt >= deadline_dt:
                        has_expired = True
                except Exception:
                    has_expired = True
            if not has_expired:
                conn.rollback()
                raise ValueError("Cannot self-confirm match scores while the opponent confirmation window is still active.")

        winner_id = match["winner_id"]
        loser_id = match["player_b_id"] if winner_id == match["player_a_id"] else match["player_a_id"]

        cursor.execute("""
        UPDATE matches
        SET status = 'COMPLETED', confirmation_deadline = NULL,
            evidence_url = COALESCE(?, evidence_url)
        WHERE id = ?
        """, (evidence_url, match_id))

        _finalize_match_winner_and_advance(cursor, match, winner_id, loser_id, conn, user_id, now_iso)

        cursor.execute("""
        INSERT INTO audit_logs (id, user_id, action, ip_address, details, created_at)
        VALUES (?, ?, 'MATCH_RESULT_CONFIRMED', 'tournament_engine', ?, ?)
        """, (str(uuid.uuid4()), user_id, f"Match {match_id} confirmed by {user_id}. Winner: {winner_id}. Comments: {comments or 'None'}", now_iso))

        conn.commit()
        return {
            "status": "COMPLETED",
            "match_id": match_id,
            "winner_id": winner_id,
            "score_a": match["score_a"],
            "score_b": match["score_b"],
            "is_final": match["next_match_id"] is None
        }
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def raise_match_dispute(
    match_id: str,
    user_id: str,
    reason: str,
    evidence_url: Optional[str] = None,
    is_staff: bool = False
) -> Dict[str, Any]:
    """
    Freezes the match and notifies referees/admins of a disputed result.
    Allowed during READY, IN_PROGRESS, or PENDING_CONFIRMATION states.
    Guaranteed serialized execution under BEGIN IMMEDIATE lock.
    """
    conn = get_db_connection()
    try:
        conn.execute("BEGIN IMMEDIATE;")
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM matches WHERE id = ?", (match_id,))
        match = cursor.fetchone()
        if not match:
            conn.rollback()
            raise ValueError("Match not found.")

        if match["status"] == "COMPLETED":
            conn.rollback()
            raise ValueError("Cannot dispute a match that is already COMPLETED.")

        if match["status"] == "DISPUTED":
            conn.rollback()
            return {"status": "DISPUTED", "match_id": match_id, "reason": match["dispute_reason"] or reason}

        # Check caller role/ownership if not pre-verified as staff
        if not is_staff:
            cursor.execute("SELECT role FROM users WHERE id = ?", (user_id,))
            u_row = cursor.fetchone()
            user_role = (u_row["role"] if u_row else "PLAYER").upper()
            if user_role in ("ADMIN", "CO_ADMIN", "SUPERADMIN", "REFEREE"):
                is_staff = True

        if not is_staff and user_id not in (match["player_a_id"], match["player_b_id"]):
            conn.rollback()
            raise ValueError("Only match participants or authorized tournament officials can dispute this match.")

        now_iso = datetime.now(timezone.utc).isoformat()
        cursor.execute("""
        UPDATE matches
        SET status = 'DISPUTED', dispute_reason = ?, evidence_url = COALESCE(?, evidence_url),
            disputed_by_user_id = ?, disputed_at = ?, confirmation_deadline = NULL
        WHERE id = ?
        """, (reason, evidence_url, user_id, now_iso, match_id))

        cursor.execute("""
        INSERT INTO audit_logs (id, user_id, action, ip_address, details, created_at)
        VALUES (?, ?, 'MATCH_DISPUTED', 'tournament_engine', ?, ?)
        """, (str(uuid.uuid4()), user_id, f"Dispute raised on match {match_id}: {reason}", now_iso))

        conn.commit()
        return {
            "status": "DISPUTED",
            "match_id": match_id,
            "reason": reason,
            "disputed_by_user_id": user_id,
            "disputed_at": now_iso
        }
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def resolve_match_dispute(
    match_id: str,
    admin_user_id: str,
    action: str,
    winner_id: Optional[str] = None,
    score_a: Optional[int] = None,
    score_b: Optional[int] = None,
    resolution_notes: str = "",
    allow_restricted_winner: bool = False,
    request_ip: str = "internal",
    correlation_id: Optional[str] = None
) -> Dict[str, Any]:
    """
    Administrative dispute resolution engine.
    Supports three resolution actions:
    1. CONFIRM_REPORTED: Validates reported scores, marks COMPLETED, advances bracket & updates Elo.
    2. OVERRULE_RESULT: Overrules with administrator specified winner and scores, advances bracket & updates Elo.
    3. VOID_REPLAY: Resets match to READY with 0-0 scores and NULL winner. Clears next match slot. Zero Elo changes.
    Guaranteed serialized execution under BEGIN IMMEDIATE lock.
    """
    conn = get_db_connection()
    try:
        conn.execute("BEGIN IMMEDIATE;")
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM matches WHERE id = ?", (match_id,))
        match_row = cursor.fetchone()
        if not match_row:
            conn.rollback()
            raise ValueError("Match not found.")
        match = dict(match_row)

        # Verify match is in DISPUTED state (rejects duplicate resolutions)
        if match.get("status") != "DISPUTED":
            conn.rollback()
            raise ValueError(f"Match is not in DISPUTED state (current status: {match.get('status')}).")

        # Fetch tournament context for scope verification
        cursor.execute("SELECT * FROM tournaments WHERE id = ?", (match.get("tournament_id"),))
        tourn_row = cursor.fetchone()
        tournament = dict(tourn_row) if tourn_row else {}

        # Check participants' current database status to identify security-frozen matches
        cursor.execute(
            "SELECT id, username, status FROM users WHERE id IN (?, ?)",
            (match.get("player_a_id"), match.get("player_b_id"))
        )
        participant_rows = {r["id"]: dict(r) for r in cursor.fetchall()}
        restricted_participants = [
            p for p in participant_rows.values()
            if (p.get("status") or "").upper() in ("SUSPENDED", "BANNED")
        ]
        is_participant_restricted = bool(restricted_participants)

        # 1. Latest freeze record rowid for exact match_id
        cursor.execute("""
            SELECT COALESCE(MAX(rowid), 0) AS max_freeze_rowid
            FROM audit_logs
            WHERE (
                (action = 'MATCH_FROZEN_RESTRICTED_PARTICIPANT'
                 AND substr(details, 1, length('Match ' || ? || ': ')) = ('Match ' || ? || ': '))
                OR
                (action = 'MATCH_SECURITY_FREEZE_PRESERVED_ON_RESTORATION'
                 AND CASE WHEN json_valid(details) THEN json_extract(details, '$.match_id') ELSE NULL END = ?)
            )
        """, (match_id, match_id, match_id))
        freeze_row = cursor.fetchone()
        max_freeze_rowid = freeze_row["max_freeze_rowid"] if freeze_row else 0

        # 2. Latest resolution record rowid for exact match_id
        cursor.execute("""
            SELECT COALESCE(MAX(rowid), 0) AS max_resolved_rowid
            FROM audit_logs
            WHERE action IN ('DISPUTE_RESOLVED_CONFIRMED', 'DISPUTE_RESOLVED_OVERRULED', 'DISPUTE_RESOLVED_VOIDED_FOR_REPLAY')
              AND CASE WHEN json_valid(details) THEN json_extract(details, '$.match_id') ELSE NULL END = ?
        """, (match_id,))
        resolved_row = cursor.fetchone()
        max_resolved_rowid = resolved_row["max_resolved_rowid"] if resolved_row else 0

        # An episode is resolved in audit history if a resolution exists and no subsequent freeze has occurred
        is_episode_resolved = (max_resolved_rowid > 0 and max_resolved_rowid >= max_freeze_rowid)

        # Active audit freeze exists if a freeze event occurred strictly after the latest resolution
        has_active_audit_freeze = (max_freeze_rowid > 0 and max_freeze_rowid > max_resolved_rowid)

        # A match is security frozen if:
        # 1. A participant is currently restricted (SUSPENDED / BANNED), OR
        # 2. An active un-resolved freeze audit event exists, OR
        # 3. The match carries 'system_security_freeze' AND has NOT been resolved in audit history.
        is_security_frozen = (
            is_participant_restricted
            or has_active_audit_freeze
            or (match.get("disputed_by_user_id") == "system_security_freeze" and not is_episode_resolved)
        )

        # Revalidate acting user's current account status, role, and permissions inside the transaction
        cursor.execute("SELECT id, username, role, status FROM users WHERE id = ?", (admin_user_id,))
        admin_row = cursor.fetchone()
        if not admin_row:
            conn.rollback()
            raise PermissionError("Acting user account not found.")
        admin_dict = dict(admin_row)
        if (admin_dict.get("status") or "").upper() != "ACTIVE":
            conn.rollback()
            raise PermissionError("Acting user account is not active.")
        admin_role = (admin_dict.get("role") or "").upper()

        actor_authority = "UNSPECIFIED"

        if is_security_frozen:
            # SECURITY-FROZEN MATCH AUTHORIZATION:
            # 1. Master Admin retains full platform-wide match-resolution authority across all tournaments.
            if admin_role in ("ADMIN", "SUPERADMIN"):
                actor_authority = "MASTER_ADMIN"
            elif admin_role == "REFEREE":
                conn.rollback()
                raise PermissionError("Referees cannot independently resolve security-frozen matches. Master Admin or authorized Event Co-Admin required.")
            else:
                # Co-Admin or custom role:
                # Must be assigned organizer of this tournament scope
                is_assigned_organizer = bool(tournament and tournament.get("organizer_id") == admin_user_id)
                if not is_assigned_organizer:
                    conn.rollback()
                    raise PermissionError("Forbidden: Co-Admin is not authorized to resolve security-frozen matches outside their assigned tournament scope.")

                # Must possess active tournament ops assignment or custom role with organizer permissions
                cursor.execute("""
                    SELECT status FROM coadmin_department_assignments
                    WHERE user_id = ? AND department_key = 'TOURNAMENT_OPS'
                """, (admin_user_id,))
                dept_row = cursor.fetchone()
                if dept_row and dept_row["status"] != "ACTIVE":
                    conn.rollback()
                    raise PermissionError("Forbidden: Co-Admin tournament operations assignment is not active.")

                cursor.execute("""
                    SELECT can_organize, can_arbitrate, can_access_admin
                    FROM custom_roles
                    WHERE UPPER(role_key) = ?
                """, (admin_role,))
                custom_perm = cursor.fetchone()

                has_tourn_ops_perm = (
                    (dept_row is not None and dept_row["status"] == "ACTIVE")
                    or (custom_perm is not None and bool(custom_perm["can_arbitrate"]) and bool(custom_perm["can_organize"]))
                )
                if not has_tourn_ops_perm:
                    conn.rollback()
                    raise PermissionError("Forbidden: Co-Admin lacks active tournament operations and match-resolution permission for security-frozen matches.")

                actor_authority = "EVENT_COADMIN_ASSIGNED"
        else:
            # ORDINARY MATCH DISPUTE AUTHORIZATION:
            # Existing Co-Admin and Referee permissions are preserved for ordinary disputes
            is_staff = admin_role in ("ADMIN", "CO_ADMIN", "SUPERADMIN", "REFEREE")
            if not is_staff:
                cursor.execute("SELECT can_access_admin, can_arbitrate FROM custom_roles WHERE UPPER(role_key) = ?", (admin_role,))
                c_role = cursor.fetchone()
                if not (c_role and (c_role["can_access_admin"] or c_role["can_arbitrate"])):
                    conn.rollback()
                    raise PermissionError("Only administrators or referees can resolve match disputes.")
            actor_authority = "STAFF_ORDINARY_DISPUTE"

        act = (action or "").strip().upper()
        if act not in ("CONFIRM_REPORTED", "OVERRULE_RESULT", "VOID_REPLAY"):
            conn.rollback()
            raise ValueError(f"Invalid resolution action '{action}'. Must be CONFIRM_REPORTED, OVERRULE_RESULT, or VOID_REPLAY.")

        if not resolution_notes or len(resolution_notes.strip()) < 5:
            conn.rollback()
            raise ValueError("Resolution notes must be at least 5 characters detailing the administrative decision.")

        now_iso = datetime.now(timezone.utc).isoformat()
        is_winner_restricted = False
        winner_status_at_decision = None

        # Stale marker self-healing: if an old system marker is present on a match that was already resolved, heal it
        if match.get("disputed_by_user_id") == "system_security_freeze" and is_episode_resolved and not is_security_frozen:
            cursor.execute("UPDATE matches SET disputed_by_user_id = NULL WHERE id = ?", (match_id,))

        # ACTION 1: CONFIRM_REPORTED
        if act == "CONFIRM_REPORTED":
            rep_winner = match["winner_id"]
            rep_score_a = match["score_a"]
            rep_score_b = match["score_b"]

            if not rep_winner or rep_winner not in (match["player_a_id"], match["player_b_id"]):
                conn.rollback()
                raise ValueError("Cannot confirm reported scores: no valid winner was previously reported on this match.")

            # Recheck reported winner's current account status inside transaction
            cursor.execute("SELECT id, username, status FROM users WHERE id = ?", (rep_winner,))
            winner_row = cursor.fetchone()
            winner_status = (winner_row["status"] if winner_row else "UNKNOWN").upper()
            winner_status_at_decision = winner_status
            is_winner_restricted = winner_status in ("SUSPENDED", "BANNED")

            if is_winner_restricted:
                if not allow_restricted_winner:
                    conn.rollback()
                    raise ValueError(
                        f"Cannot confirm reported result: reported winner {winner_row['username']} is currently {winner_status}. "
                        f"An explicit exceptional decision (allow_restricted_winner=True) with a minimum 10-character documented justification is required."
                    )
                if len(resolution_notes.strip()) < 10:
                    conn.rollback()
                    raise ValueError("Exceptional confirmation of a restricted winner requires a detailed documented justification of at least 10 characters.")

            loser_id = match["player_b_id"] if rep_winner == match["player_a_id"] else match["player_a_id"]

            cursor.execute("""
            UPDATE matches
            SET status = 'COMPLETED', resolved_by_user_id = ?, resolved_at = ?,
                resolution_notes = ?, confirmation_deadline = NULL
            WHERE id = ?
            """, (admin_user_id, now_iso, resolution_notes.strip(), match_id))

            _finalize_match_winner_and_advance(cursor, match, rep_winner, loser_id, conn, admin_user_id, now_iso)

            audit_details = {
                "actor_id": admin_user_id,
                "actor_username": admin_dict["username"],
                "actor_role": admin_role,
                "actor_authority": actor_authority,
                "tournament_id": match["tournament_id"],
                "match_id": match_id,
                "previous_match_state": match["status"],
                "final_decision": act,
                "winner_id": rep_winner,
                "score_a": rep_score_a,
                "score_b": rep_score_b,
                "reported_winner_id": rep_winner,
                "reported_winner_status": winner_status_at_decision,
                "exceptional_restricted_winner_approval": bool(allow_restricted_winner and is_winner_restricted),
                "is_security_frozen": is_security_frozen,
                "reason": resolution_notes.strip(),
                "timestamp": now_iso,
                "ip_address": request_ip,
                "correlation_id": correlation_id
            }

            cursor.execute("""
            INSERT INTO audit_logs (id, user_id, action, ip_address, details, created_at)
            VALUES (?, ?, 'DISPUTE_RESOLVED_CONFIRMED', ?, ?, ?)
            """, (str(uuid.uuid4()), admin_user_id, request_ip, json.dumps(audit_details), now_iso))

            conn.commit()
            return {
                "status": "RESOLVED",
                "resolution_action": "CONFIRM_REPORTED",
                "match_id": match_id,
                "winner_id": rep_winner,
                "score_a": rep_score_a,
                "score_b": rep_score_b,
                "resolved_by": admin_user_id,
                "resolved_at": now_iso,
                "is_final": match["next_match_id"] is None,
                "exceptional_approval": bool(allow_restricted_winner and is_winner_restricted)
            }

        # ACTION 2: OVERRULE_RESULT
        elif act == "OVERRULE_RESULT":
            if not winner_id or winner_id not in (match["player_a_id"], match["player_b_id"]):
                conn.rollback()
                raise ValueError("Winner ID must be one of the match participants.")

            if score_a is None or score_b is None:
                conn.rollback()
                raise ValueError("score_a and score_b are required when overruling match result.")

            if score_a == score_b:
                conn.rollback()
                raise ValueError("Ties are not permitted in elimination matches.")

            expected_winner = match["player_a_id"] if score_a > score_b else match["player_b_id"]
            if winner_id != expected_winner:
                conn.rollback()
                raise ValueError(f"Declared winner {winner_id} does not match the provided scores ({score_a}-{score_b}).")

            # Recheck overruled winner's current account status inside transaction
            cursor.execute("SELECT id, username, status FROM users WHERE id = ?", (winner_id,))
            winner_row = cursor.fetchone()
            winner_status = (winner_row["status"] if winner_row else "UNKNOWN").upper()
            winner_status_at_decision = winner_status
            is_winner_restricted = winner_status in ("SUSPENDED", "BANNED")

            if is_winner_restricted:
                if not allow_restricted_winner:
                    conn.rollback()
                    raise ValueError(
                        f"Cannot award victory to {winner_row['username']}: participant is currently {winner_status}. "
                        f"An explicit exceptional decision (allow_restricted_winner=True) with a minimum 10-character documented justification is required."
                    )
                if len(resolution_notes.strip()) < 10:
                    conn.rollback()
                    raise ValueError("Exceptional award to a restricted participant requires a detailed documented justification of at least 10 characters.")

            loser_id = match["player_b_id"] if winner_id == match["player_a_id"] else match["player_a_id"]

            cursor.execute("""
            UPDATE matches
            SET score_a = ?, score_b = ?, winner_id = ?, status = 'COMPLETED',
                resolved_by_user_id = ?, resolved_at = ?, resolution_notes = ?,
                confirmation_deadline = NULL
            WHERE id = ?
            """, (score_a, score_b, winner_id, admin_user_id, now_iso, resolution_notes.strip(), match_id))

            _finalize_match_winner_and_advance(cursor, match, winner_id, loser_id, conn, admin_user_id, now_iso)

            audit_details = {
                "actor_id": admin_user_id,
                "actor_username": admin_dict["username"],
                "actor_role": admin_role,
                "actor_authority": actor_authority,
                "tournament_id": match["tournament_id"],
                "match_id": match_id,
                "previous_match_state": match["status"],
                "final_decision": act,
                "winner_id": winner_id,
                "score_a": score_a,
                "score_b": score_b,
                "reported_winner_id": match.get("winner_id"),
                "reported_winner_status": winner_status_at_decision,
                "exceptional_restricted_winner_approval": bool(allow_restricted_winner and is_winner_restricted),
                "is_security_frozen": is_security_frozen,
                "reason": resolution_notes.strip(),
                "timestamp": now_iso,
                "ip_address": request_ip,
                "correlation_id": correlation_id
            }

            cursor.execute("""
            INSERT INTO audit_logs (id, user_id, action, ip_address, details, created_at)
            VALUES (?, ?, 'DISPUTE_RESOLVED_OVERRULED', ?, ?, ?)
            """, (str(uuid.uuid4()), admin_user_id, request_ip, json.dumps(audit_details), now_iso))

            conn.commit()
            return {
                "status": "RESOLVED",
                "resolution_action": "OVERRULE_RESULT",
                "match_id": match_id,
                "winner_id": winner_id,
                "score_a": score_a,
                "score_b": score_b,
                "resolved_by": admin_user_id,
                "resolved_at": now_iso,
                "is_final": match["next_match_id"] is None,
                "exceptional_approval": bool(allow_restricted_winner and is_winner_restricted)
            }

        # ACTION 3: VOID_REPLAY
        elif act == "VOID_REPLAY":
            _clear_bracket_advancement_for_void(cursor, match)

            cursor.execute("""
            UPDATE matches
            SET score_a = 0, score_b = 0, winner_id = NULL, status = 'READY',
                dispute_reason = NULL, disputed_by_user_id = NULL, disputed_at = NULL,
                evidence_url = NULL, reported_by_user_id = NULL, reported_at = NULL,
                confirmation_deadline = NULL,
                resolved_by_user_id = ?, resolved_at = ?, resolution_notes = ?
            WHERE id = ?
            """, (admin_user_id, now_iso, resolution_notes.strip(), match_id))

            audit_details = {
                "actor_id": admin_user_id,
                "actor_username": admin_dict["username"],
                "actor_role": admin_role,
                "actor_authority": actor_authority,
                "tournament_id": match["tournament_id"],
                "match_id": match_id,
                "previous_match_state": match["status"],
                "final_decision": act,
                "winner_id": None,
                "score_a": 0,
                "score_b": 0,
                "reported_winner_id": match.get("winner_id"),
                "reported_winner_status": None,
                "exceptional_restricted_winner_approval": False,
                "is_security_frozen": is_security_frozen,
                "reason": resolution_notes.strip(),
                "timestamp": now_iso,
                "ip_address": request_ip,
                "correlation_id": correlation_id
            }

            cursor.execute("""
            INSERT INTO audit_logs (id, user_id, action, ip_address, details, created_at)
            VALUES (?, ?, 'DISPUTE_RESOLVED_VOIDED_FOR_REPLAY', ?, ?, ?)
            """, (str(uuid.uuid4()), admin_user_id, request_ip, json.dumps(audit_details), now_iso))

            conn.commit()
            return {
                "status": "RESOLVED",
                "resolution_action": "VOID_REPLAY",
                "match_id": match_id,
                "winner_id": None,
                "score_a": 0,
                "score_b": 0,
                "match_status": "READY",
                "resolved_by": admin_user_id,
                "resolved_at": now_iso
            }
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

def check_and_auto_confirm_expired_matches(tournament_id: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Finds and auto-confirms all matches in PENDING_CONFIRMATION whose confirmation_deadline has passed.
    Can be run by cron, background tasks, or during tournament status queries.
    """
    conn = get_db_connection()
    expired_ids = []
    try:
        cursor = conn.cursor()
        now_iso = datetime.now(timezone.utc).isoformat()
        if tournament_id:
            cursor.execute("""
            SELECT id FROM matches
            WHERE status = 'PENDING_CONFIRMATION'
              AND confirmation_deadline IS NOT NULL
              AND confirmation_deadline <= ?
              AND tournament_id = ?
            """, (now_iso, tournament_id))
        else:
            cursor.execute("""
            SELECT id FROM matches
            WHERE status = 'PENDING_CONFIRMATION'
              AND confirmation_deadline IS NOT NULL
              AND confirmation_deadline <= ?
            """, (now_iso,))
        expired_ids = [row["id"] for row in cursor.fetchall()]
    finally:
        conn.close()

    results = []
    for m_id in expired_ids:
        try:
            res = confirm_match_result(m_id, user_id="system_auto_confirm")
            results.append(res)
        except Exception:
            pass
    return results

def cancel_tournament_with_refunds(tournament_id: str, cancelled_by_user_id: str, reason: str = "Lack of participants", conn: Optional[Any] = None) -> Dict[str, Any]:
    """
    Cancels a tournament and executes guaranteed 100% automated refunds:
    1. Refunds cash entry fees from PLATFORM_ESCROW to all registered participants via double-entry ledger.
    2. Refunds Nexus Coins via centralized immutable coin ledger engine to all participants who paid coins.
    3. Releases and refunds organizer's prize pool escrow hold back to organizer's wallet.
    4. Marks tournament status = 'CANCELLED' and records audit log.
    """
    owns_conn = conn is None
    sp_name = None
    if owns_conn:
        conn = get_db_connection()
    try:
        if owns_conn:
            conn.execute("BEGIN IMMEDIATE;")
        else:
            sp_name = f"sp_cancel_{uuid.uuid4().hex[:8]}"
            conn.execute(f"SAVEPOINT {sp_name};")
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM tournaments WHERE id = ?", (tournament_id,))
        tournament = cursor.fetchone()
        if not tournament:
            raise ValueError("Tournament not found.")

        if tournament["status"] in ("CANCELLED", "COMPLETED"):
            raise ValueError(f"Tournament is already {tournament['status']}.")

        now_iso = datetime.now(timezone.utc).isoformat()
        entry_fee_cents = tournament["entry_fee_cents"] or 0
        prize_pool_cents = tournament["prize_pool_cents"] or 0
        organizer_id = tournament["organizer_id"]

        # Enforce central financial kill switch on monetary cancellation refunds
        from .config import is_financial_transactions_active as _is_fin_active_cancel
        if (entry_fee_cents > 0 or prize_pool_cents > 0) and not _is_fin_active_cancel():
            raise MonetaryOperationsLockedError(
                "Monetary transactions are currently disabled pending regulatory and legal compliance. "
                "Tournaments with cash entry fees or prize pool escrow cannot be cancelled with automated monetary refunds while financial transactions are locked."
            )

        # Fetch participants
        cursor.execute("SELECT user_id, status FROM tournament_participants WHERE tournament_id = ?", (tournament_id,))
        participants = cursor.fetchall()

        refunded_participants = 0
        total_cash_refunded_cents = 0
        total_coins_refunded = 0

        for p in participants:
            user_id = p["user_id"]
            if p["status"] == "REFUNDED":
                # Already refunded - skip to prevent duplicate refund
                continue

            was_charged = False

            # 1. Cash refund if cash fee was charged
            if entry_fee_cents > 0:
                user_account_id = get_or_create_user_account(user_id, conn)
                idempotency_key = f"tournament_cancel_refund_{tournament_id}_{user_id}"
                record_transaction(
                    debit_account_id=PLATFORM_ESCROW_ACCOUNT_ID,
                    credit_account_id=user_account_id,
                    amount_cents=entry_fee_cents,
                    category="TOURNAMENT_REFUND",
                    idempotency_key=idempotency_key,
                    description=f"100% Refund: Tournament '{tournament['title']}' cancelled ({reason})",
                    check_balance=False,
                    conn=conn
                )
                total_cash_refunded_cents += entry_fee_cents
                was_charged = True

            # 2. Check if participant paid coins entry fee via coin_ledger_entries (unreversed debit)
            cursor.execute("""
                SELECT id, amount FROM coin_ledger_entries
                WHERE user_id = ?
                  AND reference_id = ?
                  AND event_type = 'TOURNAMENT_ENTRY_FEE'
                  AND entry_type = 'DEBIT'
                  AND id NOT IN (
                      SELECT reverses_entry_id FROM coin_ledger_entries WHERE reverses_entry_id IS NOT NULL
                  )
                ORDER BY created_at DESC LIMIT 1
            """, (user_id, tournament_id))
            coin_debit_row = cursor.fetchone()

            if coin_debit_row:
                refund_coin_amount = coin_debit_row["amount"]
                coin_tx = record_coin_transaction(
                    user_id=user_id,
                    entry_type="CREDIT",
                    amount=refund_coin_amount,
                    event_type="TOURNAMENT_REFUND",
                    idempotency_key=f"tournament_cancel_coin_refund_{tournament_id}_{user_id}",
                    description=f"100% Refund: Tournament '{tournament['title']}' cancelled ({reason})",
                    reference_id=tournament_id,
                    reverses_entry_id=coin_debit_row["id"],
                    conn=conn
                )
                total_coins_refunded += refund_coin_amount
                was_charged = True

            # Mark participant status: REFUNDED if charged, or CANCELLED if never charged
            new_status = "REFUNDED" if was_charged else "CANCELLED"
            cursor.execute("UPDATE tournament_participants SET status = ? WHERE tournament_id = ? AND user_id = ?", (new_status, tournament_id, user_id))
            if was_charged:
                refunded_participants += 1

        # Organizer prize pool escrow refund
        if prize_pool_cents > 0 and organizer_id:
            org_account_id = get_or_create_user_account(organizer_id, conn)
            idempotency_key = f"organizer_prize_refund_{tournament_id}"
            record_transaction(
                debit_account_id=PLATFORM_ESCROW_ACCOUNT_ID,
                credit_account_id=org_account_id,
                amount_cents=prize_pool_cents,
                category="ESCROW_RELEASE",
                idempotency_key=idempotency_key,
                description=f"Prize pool escrow returned for cancelled tournament '{tournament['title']}'",
                check_balance=False,
                conn=conn
            )

        # Update tournament record
        cursor.execute("""
        UPDATE tournaments
        SET status = 'CANCELLED', lifecycle_state = 'CANCELLED', cancellation_reason = ?
        WHERE id = ?
        """, (reason, tournament_id))

        # Audit log
        cursor.execute("""
        INSERT INTO audit_logs (id, user_id, action, details, created_at)
        VALUES (?, ?, 'TOURNAMENT_CANCELLED', ?, ?)
        """, (
            str(uuid.uuid4()),
            cancelled_by_user_id,
            f"Tournament {tournament_id} cancelled. Reason: {reason}. Refunded {refunded_participants} players (${total_cash_refunded_cents/100:.2f}, {total_coins_refunded} coins).",
            now_iso
        ))

        if owns_conn:
            conn.commit()
        else:
            conn.execute(f"RELEASE SAVEPOINT {sp_name};")
        return {
            "status": "CANCELLED",
            "tournament_id": tournament_id,
            "refunded_players_count": refunded_participants,
            "total_cash_refunded": total_cash_refunded_cents / 100.0,
            "total_coins_refunded": total_coins_refunded,
            "cancellation_reason": reason
        }
    except Exception:
        if owns_conn:
            conn.rollback()
        elif sp_name:
            try:
                conn.execute(f"ROLLBACK TO SAVEPOINT {sp_name};")
                conn.execute(f"RELEASE SAVEPOINT {sp_name};")
            except Exception:
                pass
        raise
    finally:
        if owns_conn and conn is not None:
            conn.close()

def postpone_tournament(
    tournament_id: str,
    postponed_by_user_id: str,
    new_start_time: str,
    new_registration_deadline: Optional[str] = None,
    reason: str = "Registration window extended"
) -> Dict[str, Any]:
    """
    Extends/postpones tournament schedule and deadline.
    """
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM tournaments WHERE id = ?", (tournament_id,))
        tournament = cursor.fetchone()
        if not tournament:
            raise ValueError("Tournament not found.")

        now_iso = datetime.now(timezone.utc).isoformat()
        cursor.execute("""
        UPDATE tournaments
        SET start_time = ?,
            registration_deadline = COALESCE(?, registration_deadline),
            lifecycle_state = 'POSTPONED'
        WHERE id = ?
        """, (new_start_time, new_registration_deadline, tournament_id))

        cursor.execute("""
        INSERT INTO audit_logs (id, user_id, action, details, created_at)
        VALUES (?, ?, 'TOURNAMENT_POSTPONED', ?, ?)
        """, (
            str(uuid.uuid4()),
            postponed_by_user_id,
            f"Tournament {tournament_id} postponed to {new_start_time}. Reason: {reason}",
            now_iso
        ))

        conn.commit()
        return {
            "status": "POSTPONED",
            "tournament_id": tournament_id,
            "new_start_time": new_start_time,
            "new_registration_deadline": new_registration_deadline,
            "reason": reason
        }
    finally:
        conn.close()

def update_tournament_seeding(
    tournament_id: str,
    seeding_type: str,
    seed_assignments: Optional[List[Dict[str, Any]]] = None
) -> Dict[str, Any]:
    """
    Updates seeding configuration for a tournament (AUTO_MMR or MANUAL).
    If MANUAL, sets seeds according to seed_assignments.
    """
    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM tournaments WHERE id = ?", (tournament_id,))
        tournament = cursor.fetchone()
        if not tournament:
            raise ValueError("Tournament not found.")

        cursor.execute("UPDATE tournaments SET seeding_type = ? WHERE id = ?", (seeding_type, tournament_id))

        if seeding_type == "MANUAL" and seed_assignments:
            for item in seed_assignments:
                cursor.execute("""
                UPDATE tournament_participants
                SET seed = ?
                WHERE tournament_id = ? AND user_id = ?
                """, (item["seed"], tournament_id, item["user_id"]))

        conn.commit()
        return {
            "status": "SUCCESS",
            "tournament_id": tournament_id,
            "seeding_type": seeding_type
        }
    finally:
        conn.close()
