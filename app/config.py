import os

import sys

import base64

from typing import Tuple, Optional

from pathlib import Path



BASE_DIR = Path(__file__).resolve().parent.parent



# Server Settings

HOST = os.environ.get("NEXUS_HOST", "0.0.0.0")

PORT = int(os.environ.get("NEXUS_PORT", 8088))

DEBUG = os.environ.get("NEXUS_DEBUG", "false").strip().lower() == "true"
try:
    _raw_timeout = int(os.environ.get("NEXUS_MATCH_CONFIRMATION_TIMEOUT_SECONDS", "300"))
    MATCH_CONFIRMATION_TIMEOUT_SECONDS = max(10, _raw_timeout) if _raw_timeout > 0 else 300
except (ValueError, TypeError):
    MATCH_CONFIRMATION_TIMEOUT_SECONDS = 300



# Security & Cryptography

import hashlib

import secrets

import logging



_logger = logging.getLogger("nexus.config")



_env_secret = os.environ.get("NEXUS_SECRET_KEY")

_cloud_env = bool(
    os.environ.get("RENDER") == "true"
    or os.environ.get("RENDER_SERVICE_ID")
    or os.environ.get("AWS_EXECUTION_ENV")
    or os.environ.get("FLY_APP_NAME")
)
_raw_nexus_env = (os.environ.get("NEXUS_ENV") or "").strip().lower()
_is_prod_import = _cloud_env or (_raw_nexus_env == "production") or (
    not _raw_nexus_env
    and os.environ.get("NEXUS_ISOLATED_TEST_MODE") != "true"
    and not os.environ.get("NEXUS_TEST_DB_PATH")
    and not DEBUG
)

if _env_secret:
    SECRET_KEY = _env_secret
elif DEBUG and not _cloud_env and _raw_nexus_env not in ("production", "staging"):
    SECRET_KEY = "nexus_arena_dev_debug_secret_key_for_local_testing_only_2026"
    _logger.warning("⚠️ Running with developer debug SECRET_KEY in local DEBUG mode. Set NEXUS_SECRET_KEY in production.")
elif _is_prod_import:
    # Never create directories or write local secret files during production import.
    # Startup fails closed in validate_production_secrets() when NEXUS_SECRET_KEY is absent.
    SECRET_KEY = ""
else:
    # Local non-production development/test secret fallback
    _secret_file = BASE_DIR / "data" / ".nexus_secret"
    try:
        if _secret_file.exists():
            SECRET_KEY = _secret_file.read_text(encoding="utf-8").strip()
        else:
            SECRET_KEY = secrets.token_urlsafe(64)
            _secret_file.parent.mkdir(parents=True, exist_ok=True)
            _secret_file.write_text(SECRET_KEY, encoding="utf-8")
    except Exception:
        SECRET_KEY = secrets.token_urlsafe(64)



JWT_ALGORITHM = "HS256"

JWT_EXPIRATION_MINUTES = 60 * 24  # 24 hours





# AES-256-GCM Envelope Encryption Keys (32 bytes)

# Legacy derived key from SECRET_KEY (retained for backward-compatible decryption of existing records)

LEGACY_MASTER_ENCRYPTION_KEY: bytes = hashlib.sha256(SECRET_KEY.encode('utf-8')).digest()



def _resolve_master_encryption_key() -> Tuple[bytes, bool]:

    """

    Phase 1.5.9: Resolves dedicated server-side master encryption key independent of JWT secret.

    Returns: (key_bytes: bytes, is_dedicated: bool)

    """

    env_enc_key = os.environ.get("NEXUS_MASTER_ENCRYPTION_KEY") or os.environ.get("MASTER_ENCRYPTION_KEY")

    if env_enc_key:

        clean = env_enc_key.strip()

        # Format A: 64-character hexadecimal (standard 256-bit representation)

        if len(clean) == 64:

            try:

                parsed = bytes.fromhex(clean)

                if len(parsed) == 32:

                    return parsed, True

            except ValueError:

                pass

        # Format B: Base64-encoded 32 bytes (44 characters)

        if len(clean) in (43, 44):

            try:

                decoded = base64.b64decode(clean)

                if len(decoded) == 32:

                    return decoded, True

            except Exception:

                pass

        # Format C: Raw 32-byte string

        raw_bytes = clean.encode('utf-8')

        if len(raw_bytes) == 32:

            return raw_bytes, True



        _logger.error("NEXUS_MASTER_ENCRYPTION_KEY (or MASTER_ENCRYPTION_KEY) provided but invalid: Must be 64-char hex, base64 32-bytes, or raw 32-bytes.")

        raise ValueError("Invalid NEXUS_MASTER_ENCRYPTION_KEY configuration: Key must resolve to exactly 32 bytes.")



    # Backward compatibility: Default to legacy derived key if independent key is not configured

    return LEGACY_MASTER_ENCRYPTION_KEY, False



MASTER_ENCRYPTION_KEY, HAS_DEDICATED_MASTER_ENCRYPTION_KEY = _resolve_master_encryption_key()



# Database

_env_db_path = os.environ.get("NEXUS_TEST_DB_PATH")

if _env_db_path:

    DB_PATH = Path(_env_db_path).resolve()

    ADMIN_CREDENTIALS_BACKUP_PATH = DB_PATH.parent / ".test_admin_credentials"

else:

    DB_PATH = BASE_DIR / "data" / "nexus_arena.db"

    ADMIN_CREDENTIALS_BACKUP_PATH = BASE_DIR / "data" / ".admin_credentials"



# Central Financial Kill-Switch (Permanently locked False in all configurations)

FINANCIAL_LOCKED_DETAIL: str = "Monetary transactions are currently disabled pending regulatory and legal compliance."

FINANCIAL_TRANSACTIONS_ACTIVE: bool = False


def is_financial_transactions_active() -> bool:
    """
    Unconditional fail-closed financial lock.
    Always returns False regardless of environment variables or runtime module overrides.
    """
    return False


def is_timeout_worker_enabled() -> bool:
    """
    Fail-closed timeout reconciliation worker gate.
    Permanently disabled (False) in production — environment opt-in alone cannot authorize
    autonomous background DB writes. Preserved only in non-production isolated test/dev modes.
    """
    try:
        env = resolve_nexus_env()
    except Exception:
        return False
    if env == "production":
        return False
    if os.environ.get("NEXUS_ENABLE_TIMEOUT_WORKER", "").strip().lower() == "false":
        return False
    if env == "test" and (
        os.environ.get("NEXUS_ISOLATED_TEST_MODE") == "true"
        or bool(os.environ.get("NEXUS_TEST_DB_PATH"))
    ):
        return True
    return os.environ.get("NEXUS_ENABLE_TIMEOUT_WORKER", "").strip().lower() == "true"



# Cloud Sync Safety Configuration (Explicitly enforced in all environments)

# Master Cloud Sync Switch (Defaults strictly to True / Disabled)
NEXUS_DISABLE_CLOUD_SYNC: bool = os.environ.get("NEXUS_DISABLE_CLOUD_SYNC", "true").strip().lower() != "false"

# Directional Inbound Restore Switch (Defaults strictly to True / Disabled)
NEXUS_DISABLE_CLOUD_RESTORE: bool = os.environ.get("NEXUS_DISABLE_CLOUD_RESTORE", "true").strip().lower() != "false"

# Directional Outbound Sync Switch (Defaults strictly to True / Disabled)
NEXUS_DISABLE_CLOUD_SYNC_OUTBOUND: bool = os.environ.get("NEXUS_DISABLE_CLOUD_SYNC_OUTBOUND", "true").strip().lower() != "false"


def is_cloud_sync_disabled_in_config(direction: str = "both") -> bool:
    """
    Evaluates fail-closed cloud sync configuration flags dynamically from os.environ.
    Precedence:
    1. If master switch (NEXUS_DISABLE_CLOUD_SYNC) is True (disabled), both directions are disabled.
    2. If direction is 'inbound' or 'both' and NEXUS_DISABLE_CLOUD_RESTORE is True, restore is disabled.
    3. If direction is 'outbound' or 'both' and NEXUS_DISABLE_CLOUD_SYNC_OUTBOUND is True, sync is disabled.
    4. Missing, invalid, or ambiguous configuration values fail-closed to True (disabled).
    """
    master_val = os.environ.get("NEXUS_DISABLE_CLOUD_SYNC", "true").strip().lower()
    if master_val != "false":
        return True

    if direction in ("inbound", "both"):
        inbound_val = os.environ.get("NEXUS_DISABLE_CLOUD_RESTORE", "true").strip().lower()
        if inbound_val != "false":
            return True

    if direction in ("outbound", "both"):
        outbound_val = os.environ.get("NEXUS_DISABLE_CLOUD_SYNC_OUTBOUND", "true").strip().lower()
        if outbound_val != "false":
            return True

    return False



# Multi-Factor Operational Environment Resolution

def resolve_nexus_env() -> str:
    """
    Multi-Factor Operational Environment Resolver:
    Layer 1: Cloud Deployment Indicators (RENDER, AWS_EXECUTION_ENV, FLY_APP_NAME, RENDER_SERVICE_ID).
    Layer 2: Explicit NEXUS_ENV ('production', 'staging', 'development', 'test').
    Layer 3: Dynamic local test/debug flags (NEXUS_ISOLATED_TEST_MODE, NEXUS_TEST_MODE, NEXUS_TEST_DB_PATH, NEXUS_DEBUG).
    Fails closed on any production/cloud contradiction with debug/test overrides.
    """
    cloud_detected = bool(
        os.environ.get("RENDER") == "true"
        or os.environ.get("RENDER_SERVICE_ID")
        or os.environ.get("AWS_EXECUTION_ENV")
        or os.environ.get("FLY_APP_NAME")
    )
    raw_env = os.environ.get("NEXUS_ENV")
    clean_env = raw_env.strip().lower() if raw_env else None

    debug_active = (os.environ.get("NEXUS_DEBUG") or "").strip().lower() in ("true", "1", "yes")
    iso_active = (os.environ.get("NEXUS_ISOLATED_TEST_MODE") or "").strip().lower() in ("true", "1", "yes")
    test_mode_active = (os.environ.get("NEXUS_TEST_MODE") or "").strip().lower() in ("1", "true", "yes")
    test_db_path_active = bool((os.environ.get("NEXUS_TEST_DB_PATH") or "").strip())
    has_test_or_debug_override = debug_active or iso_active or test_mode_active or test_db_path_active

    # Contradiction Detection: Cloud indicator present while claiming dev/test
    if cloud_detected and clean_env in ("development", "test"):
        raise ValueError(
            "CONTRADICTION DETECTED: Cloud deployment environment detected while NEXUS_ENV is set to "
            f"'{clean_env}'. Production cannot run in development/test mode."
        )

    # Contradiction Detection: Production/staging or cloud markers cannot coexist with test/debug flags
    if (cloud_detected or clean_env in ("production", "staging")) and has_test_or_debug_override:
        raise ValueError(
            "CONTRADICTION DETECTED: Production/staging or cloud environment cannot coexist with "
            "NEXUS_DEBUG, NEXUS_ISOLATED_TEST_MODE, NEXUS_TEST_MODE, or NEXUS_TEST_DB_PATH."
        )

    if cloud_detected:
        return "production"

    if clean_env:
        if clean_env in ("production", "staging", "development", "test"):
            return clean_env
        raise ValueError(f"Ambiguous or unknown NEXUS_ENV '{clean_env}': Must be 'production', 'staging', 'development', or 'test'.")

    # Local fallback hierarchy (dynamic evaluation; never rely on stale import-time DEBUG)
    if iso_active or test_mode_active or test_db_path_active:
        return "test"

    if debug_active:
        return "development"

    # Fail closed to production
    return "production"


def is_isolated_test_mode() -> bool:
    """Returns True ONLY when NEXUS_ISOLATED_TEST_MODE='true' and resolved environment is 'test'."""
    if (os.environ.get("NEXUS_ISOLATED_TEST_MODE") or "").strip().lower() != "true":
        return False
    try:
        return resolve_nexus_env() == "test"
    except Exception:
        return False


# Module-level evaluated environment (fail closed; never swallow isolation errors into 'production')
NEXUS_ENV: str = resolve_nexus_env()



# Turso Cloud Database Configuration

TURSO_DATABASE_URL: str = os.environ.get("TURSO_DATABASE_URL", "").strip()

TURSO_AUTH_TOKEN: str = os.environ.get("TURSO_AUTH_TOKEN", "").strip()

TURSO_READONLY_AUTH_TOKEN: str = os.environ.get("TURSO_READONLY_AUTH_TOKEN", "").strip()

TURSO_REGION: str = os.environ.get("TURSO_REGION", "aws-ap-south-1").strip()

TEST_DATABASE_ENGINE: str = os.environ.get("TEST_DATABASE_ENGINE", "sqlite").strip().lower()



# Master Administrator Credential Locks (Configurable via Environment Variables)

ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "admin").strip()

ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "").strip()

ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "admin@nexusgamingarena.online").strip()



# Platform Financial Escrow Account ID

PLATFORM_ESCROW_ACCOUNT_ID = "00000000-0000-0000-0000-000000000001"

PLATFORM_REVENUE_ACCOUNT_ID = "00000000-0000-0000-0000-000000000002"



# Supported Esports Titles

SUPPORTED_GAMES = [

    {"id": "valorant", "name": "Valorant", "icon": "🎯", "category": "FPS"},

    {"id": "cs2", "name": "Counter-Strike 2", "icon": "💣", "category": "FPS"},

    {"id": "bgmi", "name": "Battlegrounds Mobile India (BGMI)", "icon": "🪂", "category": "Battle Royale"},

    {"id": "apex", "name": "Apex Legends", "icon": "⚡", "category": "Battle Royale"},

    {"id": "rl", "name": "Rocket League", "icon": "🏎️", "category": "Sports/Action"},

    {"id": "dota2", "name": "Dota 2", "icon": "⚔️", "category": "MOBA"},

]



def validate_production_secrets(strict: bool = False) -> Tuple[bool, str]:
    """
    Stage 3C.2.3: Fail-closed production secrets and cryptographic configuration validator.
    Ensures production and staging environments never run with missing, weak, or placeholder secrets.
    Permits '.nexus_secret' fallback ONLY in explicitly identified local development/test mode.
    Unknown or ambiguous deployment environments fail closed.
    Never exposes secret values in error or log output.
    """
    # 1. Resolve environment; unknown or ambiguous fails closed immediately
    try:
        env = resolve_nexus_env()
    except Exception as env_err:
        raise ValueError(f"FAIL-CLOSED: Production secret validation failed due to ambiguous deployment environment: {env_err}")

    raw_secret = os.environ.get("NEXUS_SECRET_KEY")
    secret = raw_secret.strip() if raw_secret else ""

    is_explicit_local_dev = (env in ("development", "test")) and not bool(
        os.environ.get("RENDER") == "true"
        or os.environ.get("RENDER_SERVICE_ID")
        or os.environ.get("AWS_EXECUTION_ENV")
        or os.environ.get("FLY_APP_NAME")
    )

    dev_placeholders = {
        "nexus_arena_dev_debug_secret_key_for_local_testing_only_2026",
        "secret",
        "change_me",
        "changeme",
        "default_secret",
        "admin",
        "password",
        "12345678",
        "nexus_secret_key",
    }

    errors = []

    # If NOT explicitly identified local development/test (i.e. production, staging, cloud, or strict mode):
    if not is_explicit_local_dev or strict or os.environ.get("NEXUS_STRICT_SECRETS_ENFORCEMENT", "").strip().lower() == "true":
        if not secret:
            errors.append(f"NEXUS_SECRET_KEY environment variable is not set. A high-entropy secret key (minimum 32 characters) is required in {env}.")
        elif secret.lower() in dev_placeholders:
            errors.append(f"NEXUS_SECRET_KEY is set to a known development or placeholder value, prohibited in {env}.")
        elif len(secret) < 32:
            errors.append(f"NEXUS_SECRET_KEY length ({len(secret)}) is insecure; minimum 32 characters required in {env}.")
    else:
        # Explicit local development or test mode
        if secret:
            if secret.lower() in dev_placeholders and strict:
                errors.append("NEXUS_SECRET_KEY is set to a placeholder value in strict mode.")
            elif len(secret) < 32 and strict:
                errors.append(f"NEXUS_SECRET_KEY length ({len(secret)}) is insecure in strict mode.")

    if errors:
        msg = "FAIL-CLOSED: Production secret validation failed: " + "; ".join(errors)
        raise ValueError(msg)

    if not secret:
        return True, "NEXUS_SECRET_KEY not set (permitted only in local development/test mode)."

    return True, "Production secrets validated successfully."
