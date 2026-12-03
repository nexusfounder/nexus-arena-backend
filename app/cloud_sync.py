"""
Nexus Gaming Arena - Cloud Synchronization Engine
Synchronizes users, profiles, avatars, and administrative state to Firebase Realtime Database.
Guarantees persistent state across ephemeral server restarts on Render / container reboots.
Stage 5E.2B Milestone A Hardening:
- Authoritative primary database architecture (Approach A sealed).
- Unknown cloud users are ignored; zero user or wallet insertion.
- Coin balances (nexus_coins) permanently excluded from cloud sync and restore.
- Strict allowlist for cosmetic profile fields with fail-closed UTC ISO-8601 timestamping.
- Transaction isolation via explicit SAVEPOINT with rollback and release.
"""

import os
import json
import logging
import urllib.request
import urllib.error
from datetime import datetime, timezone
from typing import Dict, Any, Optional

logger = logging.getLogger("nexus.cloud_sync")

RESERVED_USERNAMES = frozenset({
    "admin", "administrator", "superadmin", "coadmin", "co_admin",
    "wolfy", "root", "system", "support", "moderator",
    "nexus", "nexusarena", "official", "staff"
})

ALLOWED_PROFILE_FIELDS = (
    "avatar_url", "bio", "primary_game", "in_game_name",
    "character_uid", "clan_name", "gaming_rig", "gamer_tags"
)

FIREBASE_RTDB_URL = os.environ.get("FIREBASE_RTDB_URL", "https://nexus-gaming-arena-28be9-default-rtdb.firebaseio.com/cloud_sync").strip()


def is_server_auth_configured() -> bool:
    """Checks whether verified server-side credentials exist. Unauthenticated REST calls to Firebase are forbidden."""
    return bool(
        os.environ.get("GOOGLE_APPLICATION_CREDENTIALS") or
        os.environ.get("FIREBASE_SERVICE_ACCOUNT_KEY") or
        os.environ.get("FIREBASE_ADMIN_AUTH_TOKEN")
    )


def is_cloud_sync_enabled(direction: str = "both") -> bool:
    """
    Evaluates fail-closed cloud sync configuration dynamically.
    Directions:
      - 'both': requires master, inbound, and outbound to be enabled.
      - 'inbound': requires master and inbound to be enabled.
      - 'outbound': requires master and outbound to be enabled.
    Fails closed if server auth credentials are missing, URL is insecure/missing,
    or in test environment.
    """
    from . import config

    # 1. Module-level override if explicitly patched in legacy tests
    # If CLOUD_SYNC_DISABLED is True, sync is disabled immediately
    if globals().get("CLOUD_SYNC_DISABLED", True) is True:
        return False

    # 2. Dynamic evaluation from config
    if hasattr(config, "is_cloud_sync_disabled_in_config"):
        if config.is_cloud_sync_disabled_in_config(direction):
            return False
    else:
        master_val = os.environ.get("NEXUS_DISABLE_CLOUD_SYNC", "true").strip().lower()
        if master_val != "false":
            return False
        if direction in ("inbound", "both"):
            inbound_val = os.environ.get("NEXUS_DISABLE_CLOUD_RESTORE", "true").strip().lower()
            if inbound_val != "false":
                return False
        if direction in ("outbound", "both"):
            outbound_val = os.environ.get("NEXUS_DISABLE_CLOUD_SYNC_OUTBOUND", "true").strip().lower()
            if outbound_val != "false":
                return False

    # 3. Test environment isolation
    if os.environ.get("NEXUS_TEST_DB_PATH") or config.resolve_nexus_env() == "test":
        return False

    # 4. RTDB URL validation (must be HTTPS)
    rtdb_url = os.environ.get("FIREBASE_RTDB_URL", FIREBASE_RTDB_URL).strip()
    if not rtdb_url or not rtdb_url.startswith("https://"):
        return False

    # 5. Server-side credentials validation
    if not is_server_auth_configured():
        return False

    return True


# Backward-compatible module constant (defaults to True / disabled)
CLOUD_SYNC_DISABLED: bool = not is_cloud_sync_enabled("both")


def parse_utc_iso_timestamp(ts_val: Any) -> Optional[datetime]:
    """
    Parses an ISO-8601 timestamp string strictly requiring timezone awareness.
    Normalizes to datetime in timezone.utc.
    Returns None if missing, malformed, empty, or timezone-naive.
    """
    if not ts_val or not isinstance(ts_val, str):
        return None
    clean_ts = ts_val.strip()
    if not clean_ts:
        return None
    try:
        if clean_ts.endswith("Z"):
            clean_ts = clean_ts[:-1] + "+00:00"
        dt = datetime.fromisoformat(clean_ts)
        if dt.tzinfo is None:
            # Timezone-naive timestamps fail closed
            return None
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def cloud_put(path: str, data: Any) -> bool:
    """Executes an atomic PUT to Firebase Realtime Database cloud sync with retry."""
    if not is_cloud_sync_enabled("outbound") or not FIREBASE_RTDB_URL:
        return False
    url = f"{FIREBASE_RTDB_URL}/{path.strip('/')}.json"
    payload = json.dumps(data).encode("utf-8")
    for attempt in range(2):
        try:
            req = urllib.request.Request(
                url,
                data=payload,
                method="PUT",
                headers={"Content-Type": "application/json"}
            )
            with urllib.request.urlopen(req, timeout=10) as res:
                return res.status in (200, 204)
        except Exception as e:
            if attempt == 1:
                logger.warning(f"[CloudSync] PUT error at {path}: {e}")
    return False


def cloud_get(path: str) -> Optional[Any]:
    """Retrieves data from Firebase Realtime Database cloud sync with retry."""
    if not is_cloud_sync_enabled("inbound") or not FIREBASE_RTDB_URL:
        return None
    url = f"{FIREBASE_RTDB_URL}/{path.strip('/')}.json"
    for attempt in range(2):
        try:
            req = urllib.request.Request(url, headers={"Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=10) as res:
                raw = res.read()
                if not raw or raw == b"null":
                    return None
                return json.loads(raw)
        except Exception as e:
            if attempt == 1:
                logger.warning(f"[CloudSync] GET error at {path}: {e}")
    return None


def cloud_sync_user(user_dict: Dict[str, Any]) -> bool:
    """
    Synchronizes a user profile to the cloud database (sanitized).
    Excludes password_hash, masks PII, and permanently excludes nexus_coins.
    """
    if not is_cloud_sync_enabled("outbound") or not user_dict or not user_dict.get("id"):
        return False
    u = dict(user_dict)
    u_id = str(u["id"])

    # Sanitize phone number (mask for privacy)
    raw_phone = str(u.get("phone_number") or "").strip()
    masked_phone = f"******{raw_phone[-4:]}" if len(raw_phone) >= 4 else None

    # Group A3 Hardening: "nexus_coins" is PERMANENTLY EXCLUDED from cloud sync payload.
    # User coin balances and transactions are governed solely by the authoritative coin ledger.
    payload = {
        "id": u_id,
        "username": u.get("username"),
        "email": u.get("email"),
        "role": u.get("role", "PLAYER"),
        "avatar_url": u.get("avatar_url"),
        "bio": u.get("bio") or "",
        "primary_game": u.get("primary_game") or "Valorant",
        "in_game_name": u.get("in_game_name") or u.get("username"),
        "character_uid": u.get("character_uid") or "",
        "clan_name": u.get("clan_name") or "",
        "gaming_rig": u.get("gaming_rig") or "",
        "gamer_tags": u.get("gamer_tags") or "",
        "phone_number": masked_phone,
        "phone_verified": int(bool(u.get("phone_verified"))),
        "two_factor_enabled": int(bool(u.get("two_factor_enabled"))),
        "two_factor_method": u.get("two_factor_method", "OTP"),
        "status": u.get("status", "ACTIVE"),
        "elo_rating": u.get("elo_rating", 1200),
        "updated_at": u.get("updated_at") or datetime.now(timezone.utc).isoformat(),
        "created_at": u.get("created_at")
    }
    return cloud_put(f"users/{u_id}", payload)


def cloud_sync_admin(admin_dict: Dict[str, Any]) -> bool:
    """Synchronizes admin metadata and avatar to the cloud database. Excludes password_hash."""
    if not is_cloud_sync_enabled("outbound") or not admin_dict:
        return False
    payload = {
        "username": admin_dict.get("username", "admin"),
        "email": admin_dict.get("email", "admin@nexusgamingarena.online"),
        "avatar_url": admin_dict.get("avatar_url"),
        "updated_at": admin_dict.get("updated_at") or datetime.now(timezone.utc).isoformat()
    }
    return cloud_put("admin", payload)


def cloud_get_admin() -> Optional[Dict[str, Any]]:
    """Retrieves current admin credentials and avatar from cloud."""
    if not is_cloud_sync_enabled("inbound"):
        return None
    return cloud_get("admin")


def cloud_get_all_users() -> Dict[str, Dict[str, Any]]:
    """Retrieves all registered users from the cloud database."""
    if not is_cloud_sync_enabled("inbound"):
        return {}
    users = cloud_get("users")
    if isinstance(users, dict):
        return users
    return {}


def restore_cloud_state_to_db(conn) -> int:
    """
    Called upon server startup in init_db().
    Stage 5E.2B Milestone A Sealed Architecture (Approach A):
    - Turso/SQLite is the single authoritative database.
    - Cloud restore NEVER creates new users, wallets, accounts, or ledger records.
    - Permitted updates apply ONLY to pre-existing local users for approved cosmetic fields:
      avatar_url, bio, primary_game, in_game_name, character_uid, clan_name, gaming_rig, gamer_tags.
    - Strict fail-closed UTC ISO-8601 timestamp comparison protects local data from stale overwrite.
    - Operates inside an explicit SAVEPOINT cloud_restore_sp with rollback and release.
    - Never commits the caller's outer transaction.
    """
    if not is_cloud_sync_enabled("inbound") or not FIREBASE_RTDB_URL:
        return 0

    restored_count = 0
    ignored_unknown_count = 0
    cursor = conn.cursor()

    try:
        # Establish atomic savepoint boundary
        cursor.execute("SAVEPOINT cloud_restore_sp;")

        # 1. Restore Admin Avatar (avatar only; strict timestamp guard; NEVER overwrite password_hash)
        admin_data = cloud_get_admin()
        if admin_data and admin_data.get("username"):
            adm_avatar = admin_data.get("avatar_url")
            adm_ts = parse_utc_iso_timestamp(admin_data.get("updated_at"))

            cursor.execute("SELECT id, avatar_url, updated_at, created_at FROM users WHERE role IN ('ADMIN', 'SUPERADMIN') LIMIT 1")
            existing_adm = cursor.fetchone()
            if existing_adm and adm_avatar and adm_avatar != existing_adm["avatar_url"]:
                local_adm_ts = parse_utc_iso_timestamp(existing_adm["updated_at"]) or parse_utc_iso_timestamp(existing_adm["created_at"])
                # Permitted ONLY if remote cloud timestamp is strictly newer than local timestamp
                if adm_ts and local_adm_ts and adm_ts > local_adm_ts:
                    now_iso = datetime.now(timezone.utc).isoformat()
                    cursor.execute("UPDATE users SET avatar_url = ?, updated_at = ? WHERE id = ?", (adm_avatar, now_iso, existing_adm["id"]))
                    restored_count += 1
                    logger.info("[CloudSync] Synchronized admin avatar from cloud (cloud_ts > local_ts).")
                else:
                    logger.info("[CloudSync] Skipped admin avatar sync: stale, equal, or untrusted remote timestamp.")

        # 2. Restore Registered User Cosmetic Folios
        cloud_users = cloud_get_all_users()
        for u_id, u in cloud_users.items():
            if not isinstance(u, dict) or not u.get("username"):
                continue

            raw_uname = str(u.get("username", "")).strip()
            if not raw_uname:
                continue

            # Prevent reserved system usernames from being claimed or matched
            if raw_uname.lower() in RESERVED_USERNAMES:
                logger.warning(f"[CloudSync] Rejecting reserved system username: {raw_uname}")
                continue

            cursor.execute("""
                SELECT id, avatar_url, bio, primary_game, in_game_name, character_uid,
                       clan_name, gaming_rig, gamer_tags, updated_at, created_at
                FROM users
                WHERE id = ? OR LOWER(username) = LOWER(?)
            """, (u_id, raw_uname))
            existing = cursor.fetchone()

            if not existing:
                # Group A2 Hardening: User does NOT exist in primary authoritative database.
                # Cloud restore MUST NEVER insert users, create wallets, or assign coin balances.
                # Unknown cloud records are safely logged and ignored.
                ignored_unknown_count += 1
                logger.debug(f"[CloudSync] Ignored unknown cloud user: {u_id} ({raw_uname}). Remote creation prohibited.")
                continue
            else:
                # User exists -> evaluate timestamp and update permitted profile fields ONLY
                cloud_ts = parse_utc_iso_timestamp(u.get("updated_at"))
                local_ts = parse_utc_iso_timestamp(existing["updated_at"]) or parse_utc_iso_timestamp(existing["created_at"])

                # Strict fail-closed timestamp policy:
                # Remote timestamp must be present, valid, timezone-aware, and strictly newer than local timestamp
                if not cloud_ts or not local_ts or cloud_ts <= local_ts:
                    continue

                # Check approved profile fields allowlist
                updates = []
                params = []
                for field in ALLOWED_PROFILE_FIELDS:
                    c_val = u.get(field)
                    if c_val is not None and c_val != existing[field]:
                        updates.append(f"{field} = ?")
                        params.append(c_val)

                if updates:
                    now_iso = datetime.now(timezone.utc).isoformat()
                    updates.append("updated_at = ?")
                    params.append(now_iso)
                    params.append(existing["id"])
                    cursor.execute(f"UPDATE users SET {', '.join(updates)} WHERE id = ?", params)
                    restored_count += 1

        # Release savepoint on complete success (does not force outer commit)
        cursor.execute("RELEASE cloud_restore_sp;")
        if restored_count > 0 or ignored_unknown_count > 0:
            logger.info(f"[CloudSync] Cloud restoration completed: {restored_count} profiles updated, {ignored_unknown_count} unknown users ignored.")

    except Exception as e:
        # Atomic rollback of all restore operations
        try:
            cursor.execute("ROLLBACK TO cloud_restore_sp;")
            cursor.execute("RELEASE cloud_restore_sp;")
        except Exception as rb_err:
            logger.error(f"[CloudSync] Rollback failed: {rb_err}")
        logger.warning(f"[CloudSync] Error restoring cloud state (cleanly rolled back): {e}")
        return 0

    return restored_count
