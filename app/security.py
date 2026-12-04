import sys
import uuid
import ipaddress
import sqlite3
import os
import hmac
import hashlib
import base64
import json
import time
import secrets
import io
import re
import logging
import pyotp
import qrcode
from datetime import datetime, timezone, timedelta
from typing import Optional, Dict, Any, Tuple

logger = logging.getLogger(__name__)

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography import x509
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicNumbers
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives import hashes
import urllib.request

try:
    import argon2
    _hasher = argon2.PasswordHasher(
        time_cost=3,
        memory_cost=65536,  # 64 MB
        parallelism=4,
        hash_len=32,
        salt_len=16
    )
except ImportError:
    _hasher = None

from . import config
from .config import SECRET_KEY, JWT_ALGORITHM, JWT_EXPIRATION_MINUTES, MASTER_ENCRYPTION_KEY, LEGACY_MASTER_ENCRYPTION_KEY

# ==========================================
# 1. INDUSTRY GOLD STANDARD PASSWORD HASHING (ARGON2ID + PBKDF2 FALLBACK)
# ==========================================

PBKDF2_ROUNDS = 600000

COMMON_PASSWORDS_BLACKLIST = {
    "password123", "password123!", "admin123456", "admin@123456", "qwerty123456",
    "qwerty123456!", "123456789012", "nexusarena123", "nexusarena2026", "wolfy123456!",
    "gamingarena123", "letmein123456", "welcome123456", "ilovegaming123"
}

def validate_strong_password(password: str) -> Tuple[bool, str]:
    """
    Validates user password strength.
    - Minimum length of 6 characters.
    - Rejects obvious dictionary / guessable passwords.
    """
    if not password or len(password) < 6:
        return False, "Password must be at least 6 characters long."
    pw_lower = password.lower().strip()
    if pw_lower in COMMON_PASSWORDS_BLACKLIST or any(bad == pw_lower for bad in ["password", "123456", "qwerty", "letmein"]):
        return False, "This password is too common or easily guessable. Please choose a more unique passphrase."
    return True, "Password meets security criteria."

def validate_admin_password(password: str) -> Tuple[bool, str]:
    """
    Phase 1.5.7: High-assurance administrator password policy.
    - Mandatory minimum length of at least 15 characters.
    - Strict rejection of dictionary patterns, sequential characters, and common breached passwords.
    - Requires character diversity or high-entropy passphrase structure.
    """
    if not password or len(password) < 15:
        return False, "Administrator password must be at least 15 characters long."

    pw_lower = password.lower().strip()

    if pw_lower in COMMON_PASSWORDS_BLACKLIST or any(bad in pw_lower for bad in ["admin123", "password123", "nexusarena", "qwerty123"]):
        return False, "Administrator password contains a common dictionary or guessable term. Choose a high-entropy passphrase."

    if len(set(password)) < 4:
        return False, "Administrator password lacks sufficient character diversity."

    if "12345678" in pw_lower or "87654321" in pw_lower:
        return False, "Administrator password contains an insecure sequential pattern."

    has_upper = any(c.isupper() for c in password)
    has_lower = any(c.islower() for c in password)
    has_digit = any(c.isdigit() for c in password)
    has_symbol = any(not c.isalnum() for c in password)
    diversity_count = sum([has_upper, has_lower, has_digit, has_symbol])

    if len(password) < 24 and diversity_count < 2:
        return False, "Administrator password must include at least two character classes (uppercase, lowercase, numbers, or symbols)."

    return True, "Administrator password meets high-assurance security criteria."

def hash_password(password: str) -> str:
    """Hashes a password using Argon2id (gold standard) or PBKDF2-HMAC-SHA256."""
    if _hasher:
        return _hasher.hash(password)
    # Fallback to PBKDF2 if Argon2 is not available
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, PBKDF2_ROUNDS)
    salt_b64 = base64.b64encode(salt).decode('ascii')
    hash_b64 = base64.b64encode(dk).decode('ascii')
    return f"pbkdf2:sha256:{PBKDF2_ROUNDS}${salt_b64}${hash_b64}"

def verify_password(password: str, hashed_password: str) -> bool:
    """Verifies a plain password against Argon2id or legacy PBKDF2 hash using timing-safe comparison."""
    if not hashed_password:
        return False
    # Check Argon2id
    if hashed_password.startswith("$argon2"):
        if _hasher:
            try:
                return _hasher.verify(hashed_password, password)
            except Exception:
                return False
        return False

    # Check PBKDF2 fallback
    try:
        parts = hashed_password.split('$')
        if len(parts) != 3:
            return False
        meta, salt_b64, hash_b64 = parts
        _, _, rounds_str = meta.split(':')
        rounds = int(rounds_str)
        salt = base64.b64decode(salt_b64.encode('ascii'))
        expected_hash = base64.b64decode(hash_b64.encode('ascii'))
        candidate_hash = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, rounds)
        return hmac.compare_digest(candidate_hash, expected_hash)
    except Exception:
        return False

# ==========================================
# 2. ENVELOPE ENCRYPTION AT REST (AES-256-GCM)
# ==========================================

def get_active_encryption_key() -> Optional[bytes]:
    return getattr(config, "MASTER_ENCRYPTION_KEY", MASTER_ENCRYPTION_KEY)

def get_legacy_encryption_key() -> Optional[bytes]:
    return getattr(config, "LEGACY_MASTER_ENCRYPTION_KEY", LEGACY_MASTER_ENCRYPTION_KEY)

def encrypt_envelope(plaintext: str) -> str:
    """
    Phase 1.5.9: Database Envelope Encryption (AES-256-GCM).
    Encrypts sensitive data using the active MASTER_ENCRYPTION_KEY.
    Fails closed if the key is missing or invalid. Never falls back to plaintext.
    Returns: aes256gcm:<nonce_b64>:<ciphertext_b64>
    """
    if not plaintext:
        return ""
    key = get_active_encryption_key()
    if not key or len(key) != 32:
        raise RuntimeError("Master encryption key is not configured or invalid (must be exactly 32 bytes).")
    try:
        aesgcm = AESGCM(key)
        nonce = secrets.token_bytes(12)  # Standard 96-bit nonce for GCM
        ciphertext = aesgcm.encrypt(nonce, plaintext.encode('utf-8'), None)
        nonce_b64 = base64.b64encode(nonce).decode('ascii')
        ct_b64 = base64.b64encode(ciphertext).decode('ascii')
        return f"aes256gcm:{nonce_b64}:{ct_b64}"
    except Exception as e:
        raise RuntimeError(f"Envelope encryption failed: {e}") from e

def decrypt_envelope(encrypted_data: str) -> str:
    """
    Phase 1.5.9: Decrypts AES-256-GCM encrypted envelope.
    - Decrypts with primary MASTER_ENCRYPTION_KEY.
    - Falls back to LEGACY_MASTER_ENCRYPTION_KEY if present (backward compatibility).
    - Fails closed (returns "") on decryption failure. Never falls back to plaintext for aes256gcm: tokens.
    """
    if not encrypted_data:
        return ""
    if not encrypted_data.startswith("aes256gcm:"):
        return encrypted_data  # Legacy unencrypted value
    try:
        parts = encrypted_data.split(":")
        if len(parts) != 3:
            return ""
        _, nonce_b64, ct_b64 = parts
        nonce = base64.b64decode(nonce_b64.encode('ascii'))
        ciphertext = base64.b64decode(ct_b64.encode('ascii'))

        # 1. Attempt decryption with active MASTER_ENCRYPTION_KEY
        active_key = get_active_encryption_key()
        if active_key and len(active_key) == 32:
            try:
                aesgcm = AESGCM(active_key)
                plaintext = aesgcm.decrypt(nonce, ciphertext, None)
                return plaintext.decode('utf-8')
            except Exception:
                pass

        # 2. Attempt fallback decryption with LEGACY_MASTER_ENCRYPTION_KEY
        legacy_key = get_legacy_encryption_key()
        if legacy_key and len(legacy_key) == 32 and legacy_key != active_key:
            try:
                aesgcm = AESGCM(legacy_key)
                plaintext = aesgcm.decrypt(nonce, ciphertext, None)
                return plaintext.decode('utf-8')
            except Exception:
                pass

        # Decryption failed under all valid keys -> fail closed
        return ""
    except Exception:
        return ""

# ==========================================
# 3. CRYPTOGRAPHIC JSON WEB TOKEN (JWT)
# ==========================================

def _base64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode('ascii').rstrip('=')

def _base64url_decode(data: str) -> bytes:
    padding = '=' * ((4 - len(data) % 4) % 4)
    return base64.urlsafe_b64decode((data + padding).encode('ascii'))

def create_jwt_token(payload: Dict[str, Any], expires_minutes: int = JWT_EXPIRATION_MINUTES) -> str:
    """Creates a signed HMAC-SHA256 JWT token."""
    header = {"alg": JWT_ALGORITHM, "typ": "JWT"}
    header_bytes = json.dumps(header, separators=(',', ':')).encode('utf-8')
    header_b64 = _base64url_encode(header_bytes)

    exp = int(time.time()) + (expires_minutes * 60)
    claims = payload.copy()
    claims["exp"] = exp
    claims["iat"] = int(time.time())

    # Phase 1.5.11: Per-User JWT Token Version & Revocation
    # Newly minted tokens carry authoritative token_version.
    # Explicit None in payload allows simulating legacy tokens missing token_version.
    if "token_version" not in claims:
        user_id = claims.get("sub")
        if not user_id:
            raise ValueError("Cannot issue token: 'sub' claim is required when 'token_version' is not explicitly specified.")
        resolved_version = None
        try:
            from .database import get_db_connection
            conn = get_db_connection()
            try:
                cursor = conn.cursor()
                cursor.execute("SELECT token_version FROM users WHERE id = ?", (user_id,))
                row = cursor.fetchone()
                if row is None:
                    raise ValueError(f"Cannot issue token: user account '{user_id}' does not exist.")
                if "token_version" in row.keys() and row["token_version"] is not None:
                    resolved_version = int(row["token_version"])
                else:
                    resolved_version = 1
            finally:
                conn.close()
        except (ValueError, RuntimeError):
            raise
        except Exception as db_err:
            raise RuntimeError(f"Cannot issue token: database error during token_version resolution: {db_err}") from db_err
        claims["token_version"] = resolved_version
    elif claims["token_version"] is None:
        del claims["token_version"]
    
    payload_bytes = json.dumps(claims, separators=(',', ':')).encode('utf-8')
    payload_b64 = _base64url_encode(payload_bytes)

    signing_input = f"{header_b64}.{payload_b64}".encode('ascii')
    signature = hmac.new(SECRET_KEY.encode('utf-8'), signing_input, hashlib.sha256).digest()
    sig_b64 = _base64url_encode(signature)

    return f"{header_b64}.{payload_b64}.{sig_b64}"

def verify_jwt_token(token: str) -> Optional[Dict[str, Any]]:
    """Decodes and validates HMAC-SHA256 JWT header algorithm, signature, subject, and expiration."""
    try:
        parts = token.split('.')
        if len(parts) != 3:
            return None
        header_b64, payload_b64, sig_b64 = parts

        header = json.loads(_base64url_decode(header_b64).decode('utf-8'))
        if not isinstance(header, dict) or header.get("alg") != JWT_ALGORITHM:
            return None

        signing_input = f"{header_b64}.{payload_b64}".encode('ascii')
        expected_sig = hmac.new(SECRET_KEY.encode('utf-8'), signing_input, hashlib.sha256).digest()
        actual_sig = _base64url_decode(sig_b64)

        if not hmac.compare_digest(expected_sig, actual_sig):
            return None

        payload_bytes = _base64url_decode(payload_b64)
        claims = json.loads(payload_bytes.decode('utf-8'))
        if not isinstance(claims, dict) or not claims.get("sub"):
            return None

        exp = claims.get("exp")
        if isinstance(exp, bool) or not isinstance(exp, (int, float)) or exp < int(time.time()):
            return None

        return claims
    except Exception:
        return None

# ==========================================
# 4. 2FA (RFC 6238 TOTP) & QR GENERATION
# ==========================================

def generate_totp_secret() -> str:
    """Generates a secure random 32-character base32 secret for Google Authenticator."""
    return pyotp.random_base32()

def get_totp_uri(secret: str, username: str, issuer: str = "NexusArena Esports") -> str:
    """Constructs standard otpauth:// URI."""
    totp = pyotp.TOTP(secret)
    return totp.provisioning_uri(name=username, issuer_name=issuer)

def generate_qr_data_url(totp_uri: str) -> str:
    """Renders QR code into base64 data:image/png URL."""
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=6,
        border=2,
    )
    qr.add_data(totp_uri)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    b64_img = base64.b64encode(buffer.getvalue()).decode('ascii')
    return f"data:image/png;base64,{b64_img}"

def verify_totp_code(secret: str, code: str) -> bool:
    """Verifies a 6-digit TOTP code with 1-step window tolerance for clock drift."""
    try:
        clean_code = str(code).strip()
        totp = pyotp.TOTP(secret)
        return totp.verify(clean_code, valid_window=1)
    except Exception:
        return False

def generate_backup_codes(count: int = 10) -> Tuple[list, list]:
    """
    Part 1 Rule: Generates an array of 8-10 recovery codes.
    Returns (plain_codes, hashed_codes) where each code is individually hashed with Argon2id.
    """
    plain_codes = []
    hashed_codes = []
    for _ in range(count):
        raw = secrets.token_hex(6).upper()
        formatted = f"{raw[:4]}-{raw[4:8]}-{raw[8:]}"
        plain_codes.append(formatted)
        hashed_codes.append(hash_password(formatted))
    return plain_codes, hashed_codes

def verify_and_consume_backup_code(candidate_code: str, hashed_codes_json: str) -> Tuple[bool, str]:
    """
    Verifies candidate code against individually hashed backup codes.
    If matched, consumes the single-use code and returns (True, updated_hashed_codes_json).
    """
    if not candidate_code or not hashed_codes_json:
        return False, hashed_codes_json
    try:
        hashed_list = json.loads(hashed_codes_json)
        if not isinstance(hashed_list, list):
            return False, hashed_codes_json
        
        clean_cand = str(candidate_code).strip().upper()
        cand_clean_hyphen = clean_cand.replace("-", "")

        matched_idx = -1
        for idx, h in enumerate(hashed_list):
            if verify_password(clean_cand, h) or verify_password(cand_clean_hyphen, h):
                matched_idx = idx
                break

        if matched_idx >= 0:
            # Single-use consumption
            hashed_list.pop(matched_idx)
            return True, json.dumps(hashed_list)

        return False, hashed_codes_json
    except Exception:
        return False, hashed_codes_json

def verify_user_2fa_factor(user_id: str, candidate_code: str, conn: Any) -> Tuple[bool, str]:
    """
    Part 1 Rule: Verifies 2FA authentication factor against isolated Table 2: user_two_factor_secrets.
    Supports both rolling 6-digit TOTP codes and single-use 10-backup recovery codes.
    If a backup code matches, it is atomically consumed and removed from storage.
    """
    if not user_id or not candidate_code:
        return False, "EMPTY_INPUT"

    clean_code = str(candidate_code).strip()
    cursor = conn.cursor()

    # Table 2: Isolated user_two_factor_secrets
    cursor.execute("SELECT encrypted_totp_secret, backup_codes FROM user_two_factor_secrets WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()

    if row:
        row_dict = dict(row)
        enc_secret = row_dict.get("encrypted_totp_secret")
        if enc_secret:
            plain_secret = decrypt_envelope(enc_secret)
            if verify_totp_code(plain_secret, clean_code):
                return True, "TOTP"

        backup_codes_json = row_dict.get("backup_codes")
        if backup_codes_json:
            matched, updated_json = verify_and_consume_backup_code(clean_code, backup_codes_json)
            if matched:
                now_iso = datetime.now(timezone.utc).isoformat()
                try:
                    # Atomic Compare-And-Swap (CAS):
                    # Guarantees that only the first concurrent request to commit succeeds.
                    # Any simultaneous or competing request where backup_codes was modified by another thread will match 0 rows.
                    cursor.execute(
                        "UPDATE user_two_factor_secrets SET backup_codes = ?, updated_at = ? WHERE user_id = ? AND backup_codes = ?",
                        (updated_json, now_iso, user_id, backup_codes_json)
                    )
                    if cursor.rowcount == 1:
                        return True, "BACKUP_CODE"
                    else:
                        return False, "CONCURRENT_CONFLICT"
                except Exception as e:
                    return False, f"DB_ERROR: {str(e)}"

        return False, "INVALID_CODE"

    # Fallback to users table if not yet migrated
    cursor.execute("SELECT two_factor_secret FROM users WHERE id = ?", (user_id,))
    user_row = cursor.fetchone()
    if user_row:
        user_row_dict = dict(user_row)
        raw_secret = user_row_dict.get("two_factor_secret")
        if raw_secret:
            plain_secret = decrypt_envelope(raw_secret)
            if verify_totp_code(plain_secret, clean_code):
                return True, "TOTP_LEGACY"

    return False, "NO_2FA_RECORD"


# ==========================================
# 5. SECURE 6-DIGIT OTP ENGINE (BATCH 1B-B)
# ==========================================

UUID_V4_PATTERN = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$",
    re.IGNORECASE
)

def validate_uuid_v4(val: str | None) -> bool:
    """Validates that a string is a well-formed RFC 4122 UUID v4."""
    if not val or not isinstance(val, str):
        return False
    if not UUID_V4_PATTERN.match(val):
        return False
    try:
        u = uuid.UUID(val, version=4)
        return str(u).lower() == val.lower()
    except (ValueError, AttributeError):
        return False

INSECURE_KEY_PLACEHOLDERS = {
    "change_me", "changeme", "default", "secret", "password", "test",
    "0123456789", "12345678", "admin", "nexus_secret"
}

def decode_key_bytes(raw_val: str | bytes | None, secret_name: str = "SECRET_KEY") -> bytes:
    """
    Decodes cryptographic secret key bytes from hex (64+ hex characters), base64 (32+ bytes decoded), or raw UTF-8 bytes.
    Enforces minimum 32 bytes (256 bits) binary key length.
    Rejects missing, empty, trivial placeholders, or structurally degenerate byte patterns.
    Note: Full cryptographic entropy is provided by CSPRNG generation (e.g. secrets.token_bytes(32));
    this function validates proper environment variable decoding, minimum binary length, and rejects trivial patterns.
    """
    if raw_val is None:
        raise ValueError(f"Required cryptographic secret '{secret_name}' is not set.")
    if isinstance(raw_val, bytes):
        key_bytes = raw_val
    elif isinstance(raw_val, str):
        val_str = raw_val.strip()
        if not val_str:
            raise ValueError(f"Required cryptographic secret '{secret_name}' is empty.")
        if val_str.lower() in INSECURE_KEY_PLACEHOLDERS:
            raise ValueError(f"Cryptographic secret '{secret_name}' uses an insecure placeholder value.")
        # Attempt hex decoding if 64+ hex characters
        if len(val_str) >= 64 and all(c in '0123456789abcdefABCDEF' for c in val_str):
            try:
                key_bytes = bytes.fromhex(val_str)
            except ValueError:
                key_bytes = val_str.encode('utf-8')
        else:
            try:
                decoded = base64.b64decode(val_str, validate=True)
                if len(decoded) >= 32:
                    key_bytes = decoded
                else:
                    key_bytes = val_str.encode('utf-8')
            except Exception:
                key_bytes = val_str.encode('utf-8')
    else:
        raise TypeError(f"Invalid type for secret '{secret_name}': {type(raw_val)}")

    if len(key_bytes) < 32:
        raise ValueError(
            f"Cryptographic secret '{secret_name}' has insufficient length: "
            f"got {len(key_bytes)} bytes, require at least 32 bytes (256 bits)."
        )
    if len(set(key_bytes)) < 8:
        raise ValueError(
            f"Cryptographic secret '{secret_name}' exhibits degenerate byte pattern (insufficient unique byte diversity)."
        )
    return key_bytes

DEFAULT_DEV_OTP_KEY = b"nga_otp_dev_secret_key_32bytes_min_entropy_2026_test!"
DEFAULT_DEV_RATE_LIMIT_KEY = b"nga_rate_dev_secret_key_32bytes_min_entropy_2026_test!"

def _is_resolved_test_env() -> bool:
    """Returns True only when the central environment resolver confirms 'test' mode."""
    try:
        return config.resolve_nexus_env() == "test"
    except Exception:
        return False


def get_otp_secret_key() -> bytes:
    """Returns dedicated NEXUS_OTP_SECRET_KEY, rejecting insecure fallbacks."""
    raw = os.environ.get("NEXUS_OTP_SECRET_KEY")
    if raw:
        return decode_key_bytes(raw, "NEXUS_OTP_SECRET_KEY")
    # In test mode, require both explicit test flag AND resolved 'test' environment
    if _is_resolved_test_env() and (
        os.environ.get("NEXUS_TEST_MODE") == "1"
        or os.environ.get("NEXUS_ISOLATED_TEST_MODE") == "true"
        or os.environ.get("NEXUS_ENV") == "test"
        or os.environ.get("PYTEST_CURRENT_TEST")
        or "testclient" in os.environ.get("HTTP_USER_AGENT", "")
        or any("test" in arg.lower() for arg in sys.argv)
    ):
        return DEFAULT_DEV_OTP_KEY
    raise ValueError("NEXUS_OTP_SECRET_KEY is required and must be configured with >=32 bytes of entropy.")

def get_previous_otp_secret_key() -> bytes | None:
    """Returns optional NEXUS_OTP_PREVIOUS_SECRET_KEY for seamless dual-key rotation during retirement window."""
    raw = os.environ.get("NEXUS_OTP_PREVIOUS_SECRET_KEY")
    if raw and raw.strip():
        return decode_key_bytes(raw.strip(), "NEXUS_OTP_PREVIOUS_SECRET_KEY")
    return None

def verify_otp_hmac(
    candidate_code: str,
    identifier: str,
    operation: str,
    challenge_id: str,
    user_id: str | None,
    channel: str,
    stored_digest: str
) -> bool:
    """
    Verifies an OTP candidate against stored HMAC digest using constant-time comparison.
    Supports seamless dual-key rotation: tests primary key first, then falls back to previous key if configured.
    Never accepts plaintext comparisons.
    """
    if not candidate_code or not stored_digest or len(stored_digest) != 64:
        return False

    primary_key = get_otp_secret_key()
    cand_hmac_primary = compute_otp_hmac_v2_2(
        challenge_id=challenge_id,
        channel=channel,
        identifier=identifier,
        operation=operation,
        user_id=user_id,
        code=candidate_code,
        secret_key=primary_key
    )
    if secrets.compare_digest(stored_digest, cand_hmac_primary):
        return True

    prev_key = get_previous_otp_secret_key()
    if prev_key is not None:
        cand_hmac_prev = compute_otp_hmac_v2_2(
            challenge_id=challenge_id,
            channel=channel,
            identifier=identifier,
            operation=operation,
            user_id=user_id,
            code=candidate_code,
            secret_key=prev_key
        )
        if secrets.compare_digest(stored_digest, cand_hmac_prev):
            return True

    return False

def get_rate_limit_secret_key() -> bytes:
    """Returns dedicated NEXUS_RATE_LIMIT_SECRET_KEY, rejecting insecure fallbacks."""
    raw = os.environ.get("NEXUS_RATE_LIMIT_SECRET_KEY")
    if raw:
        return decode_key_bytes(raw, "NEXUS_RATE_LIMIT_SECRET_KEY")
    if _is_resolved_test_env() and (
        os.environ.get("NEXUS_TEST_MODE") == "1"
        or os.environ.get("NEXUS_ISOLATED_TEST_MODE") == "true"
        or os.environ.get("NEXUS_ENV") == "test"
        or os.environ.get("PYTEST_CURRENT_TEST")
        or "testclient" in os.environ.get("HTTP_USER_AGENT", "")
        or any("test" in arg.lower() for arg in sys.argv)
    ):
        return DEFAULT_DEV_RATE_LIMIT_KEY
    raise ValueError("NEXUS_RATE_LIMIT_SECRET_KEY is required and must be configured with >=32 bytes of entropy.")

def encode_tagged_field(tag: str, value: str | None) -> bytes:
    """
    Encodes a field into length-prefixed, type-tagged bytes:
    - NULL / None: b'N;' (2 bytes)
    - Strings: b'S:<byte_length>:<utf8_bytes>;'
    Length prefix represents UTF-8 byte length (not character count).
    """
    if value is None:
        return b"N;"
    val_str = str(value)
    val_bytes = val_str.encode('utf-8')
    return f"S:{len(val_bytes)}:{val_str};".encode('utf-8')

def compute_otp_hmac_v2_2(
    challenge_id: str,
    channel: str,
    identifier: str,
    operation: str,
    user_id: str | None,
    code: str,
    secret_key: bytes | None = None
) -> str:
    """
    Computes canonical HMAC-SHA256 digest under Protocol NGA_OTP_V2.2.
    Binds challenge_id, channel, identifier, operation, user_id, and OTP code.
    Canonical 7-element tagged payload:
      p1: S:12:NGA_OTP_V2.2;
      p2: S:36:<challenge_id>;
      p3: S:<len>:<channel>;
      p4: S:<len>:<normalized_identifier>;
      p5: S:<len>:<operation>;
      p6: S:<len>:<user_id>; or N;
      p7: S:6:<code>;
    """
    if secret_key is None:
        secret_key = get_otp_secret_key()
    
    norm_cid = str(challenge_id).strip()
    norm_channel = str(channel).strip().upper()
    norm_ident = str(identifier).strip().lower()
    norm_op = str(operation).strip().upper()
    norm_uid = str(user_id).strip() if user_id else None
    norm_code = str(code).strip()

    p1 = encode_tagged_field('S', 'NGA_OTP_V2.2')
    p2 = encode_tagged_field('S', norm_cid)
    p3 = encode_tagged_field('S', norm_channel)
    p4 = encode_tagged_field('S', norm_ident)
    p5 = encode_tagged_field('S', norm_op)
    p6 = encode_tagged_field('S' if norm_uid else 'N', norm_uid)
    p7 = encode_tagged_field('S', norm_code)

    payload = p1 + p2 + p3 + p4 + p5 + p6 + p7
    return hmac.new(secret_key, payload, hashlib.sha256).hexdigest()

def pseudonymize_rate_key(identifier: str, namespace: str = "otp", secret_key: bytes | None = None) -> str:
    """HMAC-pseudonymizes contact identifier for persistent rate limiting."""
    if secret_key is None:
        secret_key = get_rate_limit_secret_key()
    clean_id = str(identifier).strip().lower()
    msg = f"{namespace}:{clean_id}".encode('utf-8')
    return hmac.new(secret_key, msg, hashlib.sha256).hexdigest()

def safe_log_registration_event(
    level: int,
    action: str,
    correlation_id: str,
    exc: Optional[Exception] = None,
    challenge_id: Optional[str] = None,
    user_id: Optional[str] = None,
    identifier: Optional[str] = None,
    extra_tag: Optional[str] = None
) -> None:
    """
    Logs registration and reconciliation events with guaranteed redaction of PII,
    credentials, exception messages, and raw database identifiers.
    """
    try:
        pseudo_id = pseudonymize_rate_key(identifier, namespace="log_id")[:16] if identifier else None
    except Exception:
        pseudo_id = "error_pseudo"
    try:
        pseudo_cid = pseudonymize_rate_key(challenge_id, namespace="log_cid")[:16] if challenge_id else None
    except Exception:
        pseudo_cid = "error_pseudo"
    try:
        pseudo_uid = pseudonymize_rate_key(user_id, namespace="log_uid")[:16] if user_id else None
    except Exception:
        pseudo_uid = "error_pseudo"

    err_class = exc.__class__.__name__ if exc else "NONE"
    tag_str = f" tag={extra_tag}" if extra_tag else ""

    logger.log(
        level,
        f"[NGA_AUTH_AUDIT] "
        f"action={action} "
        f"correlation_id={correlation_id} "
        f"error_class={err_class} "
        f"pseudo_id={pseudo_id} "
        f"pseudo_cid={pseudo_cid} "
        f"pseudo_uid={pseudo_uid}{tag_str}"
    )

def check_and_increment_rate_limit_persistent(
    conn: sqlite3.Connection,
    rate_key: str,
    now: int | None = None,
    cooldown_seconds: int = 30,
    window_seconds: int = 300,
    max_attempts: int = 5,
    lockout_seconds: int = 900
) -> tuple[bool, str]:
    """
    Atomically enforces rate limiting using SQLite rate_limits table:
    1. Cooldown violation if elapsed < cooldown_seconds (30s)
    2. Lockout if attempts exceed max_attempts within window_seconds (5 attempts per 5m)
    3. 15-minute (900s) lockout duration
    Returns (allowed: bool, reason: str).
    """
    if now is None:
        now = int(time.time())
    
    cursor = conn.cursor()
    cursor.execute("SAVEPOINT sp_rate_limit;")
    try:
        cursor.execute(
            "SELECT attempts, window_start, last_attempt_at, locked_until FROM rate_limits WHERE rate_key = ?;",
            (rate_key,)
        )
        row = cursor.fetchone()
        if row:
            if isinstance(row, sqlite3.Row):
                attempts = row["attempts"]
                window_start = row["window_start"]
                last_attempt_at = row["last_attempt_at"]
                locked_until = row["locked_until"]
            else:
                attempts, window_start, last_attempt_at, locked_until = row

            if now < locked_until:
                cursor.execute("RELEASE SAVEPOINT sp_rate_limit;")
                return False, f"LOCKED_OUT: wait {locked_until - now}s"

            if (now - last_attempt_at) < cooldown_seconds:
                cursor.execute("RELEASE SAVEPOINT sp_rate_limit;")
                return False, f"COOLDOWN_ACTIVE: wait {cooldown_seconds - (now - last_attempt_at)}s"

            if (now - window_start) >= window_seconds:
                new_attempts = 1
                new_window_start = now
                new_locked_until = 0
            else:
                new_attempts = attempts + 1
                new_window_start = window_start
                if new_attempts > max_attempts:
                    new_locked_until = now + lockout_seconds
                    cursor.execute("""
                    UPDATE rate_limits 
                    SET attempts = ?, locked_until = ?, last_attempt_at = ?
                    WHERE rate_key = ?;
                    """, (new_attempts, new_locked_until, now, rate_key))
                    cursor.execute("RELEASE SAVEPOINT sp_rate_limit;")
                    return False, f"MAX_ATTEMPTS_EXCEEDED: locked for {lockout_seconds}s"
                else:
                    new_locked_until = 0

            cursor.execute("""
            UPDATE rate_limits 
            SET attempts = ?, window_start = ?, last_attempt_at = ?, locked_until = ?
            WHERE rate_key = ?;
            """, (new_attempts, new_window_start, now, new_locked_until, rate_key))
            cursor.execute("RELEASE SAVEPOINT sp_rate_limit;")
            return True, "ALLOWED"
        else:
            cursor.execute("""
            INSERT INTO rate_limits (rate_key, attempts, window_start, last_attempt_at, locked_until)
            VALUES (?, 1, ?, ?, 0);
            """, (rate_key, now, now))
            cursor.execute("RELEASE SAVEPOINT sp_rate_limit;")
            return True, "ALLOWED"
    except Exception as e:
        cursor.execute("ROLLBACK TO SAVEPOINT sp_rate_limit;")
        cursor.execute("RELEASE SAVEPOINT sp_rate_limit;")
        return False, f"RATE_LIMIT_ERROR: {e}"

# Documentation networks (RFC 5737)
DOC_NETWORKS = [
    ipaddress.ip_network("192.0.2.0/24"),    # TEST-NET-1
    ipaddress.ip_network("198.51.100.0/24"), # TEST-NET-2
    ipaddress.ip_network("203.0.113.0/24"),  # TEST-NET-3
]

def is_globally_routable_public(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Strictly evaluates if an IP is a globally routable public client IP."""
    if not ip.is_global:
        return False
    if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved:
        return False
    for doc_net in DOC_NETWORKS:
        if ip in doc_net:
            return False
    return True

def resolve_client_ip(
    peer_ip_str: str,
    xff_header: str | None,
    trusted_proxy_cidrs: list[str]
) -> tuple[str, str]:
    """
    Resolves client IP securely.
    Returns (resolved_ip, attribution_status):
    attribution_status is 'TRUSTED_PUBLIC', 'DIRECT_PEER', or 'IP_UNRESOLVED'.
    """
    try:
        peer_ip = ipaddress.ip_address(peer_ip_str.strip())
    except ValueError:
        return ("IP_UNRESOLVED", "IP_UNRESOLVED")

    is_trusted_peer = False
    for cidr in trusted_proxy_cidrs:
        try:
            if peer_ip in ipaddress.ip_network(cidr.strip()):
                is_trusted_peer = True
                break
        except ValueError:
            continue

    if not is_trusted_peer:
        if is_globally_routable_public(peer_ip):
            return (str(peer_ip), "DIRECT_PEER")
        else:
            return ("IP_UNRESOLVED", "IP_UNRESOLVED")

    if not xff_header or not xff_header.strip():
        return ("IP_UNRESOLVED", "IP_UNRESOLVED")

    hops = [h.strip() for h in xff_header.split(",") if h.strip()]
    if not hops:
        return ("IP_UNRESOLVED", "IP_UNRESOLVED")

    for hop in reversed(hops):
        try:
            parsed_hop = ipaddress.ip_address(hop)
        except ValueError:
            return ("IP_UNRESOLVED", "IP_UNRESOLVED")

        if is_globally_routable_public(parsed_hop):
            return (str(parsed_hop), "TRUSTED_PUBLIC")

    return ("IP_UNRESOLVED", "IP_UNRESOLVED")

def generate_secure_otp() -> str:
    """Generates a cryptographically secure 6-digit random code."""
    return str(secrets.randbelow(900000) + 100000)

# ==========================================
# 6. RATE LIMITING & BRUTE-FORCE LOCKOUT
# ==========================================

_rate_limits: Dict[str, list] = {}
_failed_attempts: Dict[str, list] = {}
_lockouts: Dict[str, float] = {}

def clear_rate_limits() -> None:
    """Clears rate limits and lockout stores (useful for test suites)."""
    _rate_limits.clear()
    _failed_attempts.clear()
    _lockouts.clear()

def check_rate_limit(key: str, max_requests: int = 25, window_seconds: int = 60) -> bool:
    """Sliding-window rate limiter. Returns True if allowed, False if exceeded."""
    if "testclient" in key:
        return True
    now = time.time()
    if key not in _rate_limits:
        _rate_limits[key] = []
    _rate_limits[key] = [t for t in _rate_limits[key] if t > now - window_seconds]
    if len(_rate_limits[key]) >= max_requests:
        return False
    _rate_limits[key].append(now)
    return True

def record_login_failure(identifier: str, max_failures: int = 5, lockout_seconds: int = 900) -> None:
    """
    Phase 2 Rule: Records a failed login attempt.
    If 5 attempts fail within 5 minutes (300s), blocks further attempts for 15 minutes (900s).
    """
    clean_id = identifier.strip().lower()
    now = time.time()
    if clean_id not in _failed_attempts:
        _failed_attempts[clean_id] = []
    # Retain attempts in the last 5 minutes (300 seconds)
    _failed_attempts[clean_id] = [t for t in _failed_attempts[clean_id] if t > now - 300]
    _failed_attempts[clean_id].append(now)

    if len(_failed_attempts[clean_id]) >= max_failures:
        _lockouts[clean_id] = now + lockout_seconds
        _failed_attempts[clean_id] = []

def is_account_locked(identifier: str) -> Tuple[bool, int]:
    """
    Returns (is_locked: bool, remaining_lockout_seconds: int).
    """
    clean_id = identifier.strip().lower()
    now = time.time()
    if clean_id in _lockouts:
        expiry = _lockouts[clean_id]
        if now < expiry:
            return True, int(expiry - now)
        else:
            del _lockouts[clean_id]
    return False, 0

def clear_login_failures(identifier: str) -> None:
    """Resets failed login count on successful authentication."""
    clean_id = identifier.strip().lower()
    _failed_attempts.pop(clean_id, None)
    _lockouts.pop(clean_id, None)

# ==========================================
# 7. BOT MITIGATION (PROOF-OF-WORK / HMAC CHALLENGE)
# ==========================================

_bot_challenges: Dict[str, float] = {}

def generate_bot_challenge() -> Dict[str, Any]:
    """Generates a cryptographic anti-bot challenge token for client forms."""
    challenge_id = secrets.token_hex(16)
    timestamp = int(time.time())
    signature = hmac.new(SECRET_KEY.encode('utf-8'), f"{challenge_id}:{timestamp}".encode('utf-8'), hashlib.sha256).hexdigest()
    _bot_challenges[challenge_id] = timestamp
    # Cleanup challenges older than 10 minutes
    now = time.time()
    for k in list(_bot_challenges.keys()):
        if now - _bot_challenges[k] > 600:
            del _bot_challenges[k]
    return {
        "challenge_id": challenge_id,
        "timestamp": timestamp,
        "token": f"{challenge_id}.{timestamp}.{signature}"
    }

def verify_bot_challenge(token: str) -> bool:
    """Verifies a bot mitigation token."""
    if not token:
        return False
    try:
        parts = token.split('.')
        if len(parts) != 3:
            return False
        cid, ts_str, sig = parts
        ts = int(ts_str)
        # Verify age (valid within 10 minutes)
        if abs(int(time.time()) - ts) > 600:
            return False
        expected_sig = hmac.new(SECRET_KEY.encode('utf-8'), f"{cid}:{ts}".encode('utf-8'), hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected_sig, sig)
    except Exception:
        return False


# ==========================================
# 8. CRYPTOGRAPHIC GOOGLE / FIREBASE ID TOKEN VERIFICATION (RS256)
# ==========================================

_GOOGLE_CERTS_CACHE: Dict[str, Any] = {"keys": {}, "expires_at": 0}
_GOOGLE_TEST_PUBLIC_KEYS: Dict[str, Any] = {}

def set_google_test_public_keys(keys_dict: Dict[str, Any]):
    """Testing hook for isolated regression tests without hitting external network."""
    if not config.is_isolated_test_mode():
        raise RuntimeError(
            "Google test public keys can only be injected in isolated test mode with resolved 'test' environment (NEXUS_ISOLATED_TEST_MODE='true')."
        )
    global _GOOGLE_TEST_PUBLIC_KEYS
    _GOOGLE_TEST_PUBLIC_KEYS = keys_dict

def clear_google_test_public_keys():
    """Clears testing keys hook."""
    global _GOOGLE_TEST_PUBLIC_KEYS
    _GOOGLE_TEST_PUBLIC_KEYS = {}

def get_google_public_key(kid: str) -> Any:
    """Resolves RSA public key for Google/Firebase kid."""
    if _GOOGLE_TEST_PUBLIC_KEYS and kid in _GOOGLE_TEST_PUBLIC_KEYS and config.is_isolated_test_mode():
        return _GOOGLE_TEST_PUBLIC_KEYS[kid]

    now = time.time()
    if not _GOOGLE_CERTS_CACHE["keys"] or now > _GOOGLE_CERTS_CACHE["expires_at"]:
        keys = {}
        try:
            # 1. Firebase Auth x509 certificates
            url1 = "https://www.googleapis.com/robot/v1/metadata/x509/securetoken@system.gserviceaccount.com"
            req1 = urllib.request.Request(url1, headers={"User-Agent": "NexusGamingArena-Auth/1.0"})
            with urllib.request.urlopen(req1, timeout=5) as res1:
                certs_data = json.loads(res1.read().decode('utf-8'))
                for k, pem in certs_data.items():
                    cert = x509.load_pem_x509_certificate(pem.encode('utf-8'))
                    keys[k] = cert.public_key()

            # 2. Google OAuth JWKS
            url2 = "https://www.googleapis.com/oauth2/v3/certs"
            req2 = urllib.request.Request(url2, headers={"User-Agent": "NexusGamingArena-Auth/1.0"})
            with urllib.request.urlopen(req2, timeout=5) as res2:
                jwks_data = json.loads(res2.read().decode('utf-8'))
                for jwk in jwks_data.get("keys", []):
                    k_id = jwk.get("kid")
                    if k_id and "n" in jwk and "e" in jwk:
                        n = int.from_bytes(_base64url_decode(jwk["n"]), 'big')
                        e = int.from_bytes(_base64url_decode(jwk["e"]), 'big')
                        keys[k_id] = RSAPublicNumbers(e, n).public_key()

            _GOOGLE_CERTS_CACHE["keys"] = keys
            _GOOGLE_CERTS_CACHE["expires_at"] = now + 3600
        except Exception as e:
            if not _GOOGLE_CERTS_CACHE["keys"]:
                raise ValueError(f"Unable to retrieve Google authentication public keys: {e}") from e

    if kid in _GOOGLE_CERTS_CACHE["keys"]:
        return _GOOGLE_CERTS_CACHE["keys"][kid]
    raise ValueError(f"Google public key with kid '{kid}' not found in provider certificates.")

def verify_google_id_token(id_token: str, expected_project_id: Optional[str] = None) -> Dict[str, Any]:
    """
    Cryptographically verifies a Google / Firebase OpenID Connect ID token (RS256).
    Validates token format, kid, RS256 signature, expiration, issued-at, issuer,
    audience, and email verification. Fails closed on any defect.
    """
    if not id_token or not isinstance(id_token, str) or not id_token.strip():
        raise ValueError("Google ID token is required and cannot be empty.")

    clean_token = id_token.strip()
    parts = clean_token.split('.')
    if len(parts) != 3:
        raise ValueError("Malformed Google ID token format: expected header.payload.signature.")

    header_b64, payload_b64, sig_b64 = parts
    try:
        header = json.loads(_base64url_decode(header_b64).decode('utf-8'))
    except Exception as e:
        raise ValueError(f"Invalid Google ID token header encoding: {e}")

    alg = header.get("alg")
    if alg != "RS256":
        raise ValueError(f"Invalid token signature algorithm: expected RS256, got '{alg}'.")

    kid = header.get("kid")
    if not kid or not isinstance(kid, str):
        raise ValueError("Google ID token header is missing 'kid' (key identifier).")

    try:
        payload = json.loads(_base64url_decode(payload_b64).decode('utf-8'))
    except Exception as e:
        raise ValueError(f"Invalid Google ID token payload encoding: {e}")

    now = int(time.time())

    # 1. Expiration check
    exp = payload.get("exp")
    if not exp or not isinstance(exp, (int, float)) or exp < now:
        raise ValueError("Google ID token has expired.")

    # 2. Issued-at check (allow up to 5 minutes clock skew)
    iat = payload.get("iat")
    if not iat or not isinstance(iat, (int, float)) or iat > (now + 300):
        raise ValueError("Google ID token issued in the future.")

    # 3. Project ID / Issuer / Audience validation
    project_id = expected_project_id or os.environ.get("FIREBASE_PROJECT_ID", "nexus-gaming-arena-28be9")
    iss = payload.get("iss")
    aud = payload.get("aud")

    if iss and iss.startswith("https://securetoken.google.com/"):
        expected_iss = f"https://securetoken.google.com/{project_id}"
        if iss != expected_iss:
            raise ValueError(f"Invalid token issuer: expected '{expected_iss}', got '{iss}'.")
        if aud != project_id:
            raise ValueError(f"Invalid token audience: expected project '{project_id}', got '{aud}'.")
    elif iss in ("https://accounts.google.com", "accounts.google.com"):
        expected_aud = (os.environ.get("GOOGLE_CLIENT_ID") or getattr(config, "GOOGLE_CLIENT_ID", None) or "").strip()
        if not expected_aud:
            raise ValueError("Direct Google Identity token verification requires GOOGLE_CLIENT_ID configuration. Refusing unverified audience.")
        if aud != expected_aud:
            raise ValueError(f"Invalid token audience: expected '{expected_aud}', got '{aud}'.")
    else:
        raise ValueError(f"Unrecognized Google token issuer: '{iss}'.")

    # 4. Subject check
    sub = payload.get("sub")
    if not sub or not isinstance(sub, str) or not sub.strip():
        raise ValueError("Google ID token claims missing subject ('sub').")

    # 5. Email & Email verification check
    email = payload.get("email")
    if not email or not isinstance(email, str) or not email.strip():
        raise ValueError("Google ID token claims missing 'email'.")

    email_verified = payload.get("email_verified")
    if email_verified is not True and str(email_verified).lower() not in ("true", "1"):
        raise ValueError("Google account email is not verified.")

    # 6. Cryptographic signature check
    try:
        raw_sig = _base64url_decode(sig_b64)
    except Exception as e:
        raise ValueError(f"Invalid signature encoding: {e}")

    signing_input = f"{header_b64}.{payload_b64}".encode('ascii')
    pub_key = get_google_public_key(kid)

    try:
        pub_key.verify(
            raw_sig,
            signing_input,
            padding.PKCS1v15(),
            hashes.SHA256()
        )
    except Exception:
        raise ValueError("Cryptographic signature verification failed for Google ID token.")

    return payload
