import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

# Configure isolated test environment BEFORE importing application modules
os.environ.setdefault("NEXUS_ENABLE_FINANCIAL_TRANSACTIONS", "false")
os.environ.setdefault("NEXUS_ISOLATED_TEST_MODE", "true")
os.environ.setdefault("NEXUS_DISABLE_CLOUD_SYNC", "true")
os.environ.setdefault("NEXUS_DISABLE_CLOUD_RESTORE", "true")
os.environ.setdefault("NEXUS_SECRET_KEY", "r58_isolated_test_jwt_secret_key_min_32_bytes_ok")

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import pytest
import app.config as config
import app.database as database
from fastapi.testclient import TestClient
from app.cloud_sync import restore_cloud_state_to_db
from app.database import (
    compute_anchor_hmac,
    get_db_connection,
    init_db,
    migrate_ui3a_stage2a_anchor_schema,
    serialize_anchor_payload,
    validate_governance_key,
)
from app.ledger import MonetaryOperationsLockedError, record_transaction
from app.main import DEFAULT_MASTER_RECOVERY_CODES, app
from app.rbi_compliance import _payment_rate_limit_records
from app.security import (
    clear_rate_limits,
    create_jwt_token,
    hash_password,
    verify_jwt_token,
)

# Assert strict canonical DB isolation before any DB operations
CANONICAL_DB_PATH = (REPO_ROOT / "data" / "nexus_arena.db").resolve()
EXPECTED_LOCK_DETAIL = "Monetary transactions are currently disabled pending regulatory and legal compliance."
SYNTHETIC_ANCHOR_KEY_HEX = "a1b2c3d4e5f60718293a4b5c6d7e8f9011223344556677889900aabbccddeeff"

client = TestClient(app)


def _provision_synthetic_anchor(conn: sqlite3.Connection, superadmin_id: str, username: str, email: str, created_at: str):
    migrate_ui3a_stage2a_anchor_schema(conn)
    key_bytes = validate_governance_key(SYNTHETIC_ANCHOR_KEY_HEX)
    boot_at = datetime.now(timezone.utc).isoformat()
    payload = serialize_anchor_payload(
        anchor_id=1,
        genesis_admin_id=superadmin_id,
        genesis_username=username,
        genesis_email=email,
        genesis_role="SUPERADMIN",
        genesis_created_at=created_at,
        key_version="v1",
        bootstrapped_at=boot_at,
    )
    anchor_hmac = compute_anchor_hmac(payload, key_bytes)
    conn.execute(
        """
        INSERT OR REPLACE INTO canonical_governance_anchor (
            id, genesis_admin_id, genesis_username, genesis_email, genesis_role,
            genesis_created_at, key_version, bootstrapped_at, anchor_hmac
        ) VALUES (1, ?, ?, ?, 'SUPERADMIN', ?, 'v1', ?, ?)
        """,
        (superadmin_id, username, email, created_at, boot_at, anchor_hmac),
    )


@pytest.fixture(scope="module", autouse=True)
def isolated_r58_sandbox(tmp_path_factory):
    """Ensures every test in this module runs strictly against an isolated temp DB."""
    live_cfg = sys.modules.get("app.config", config)
    live_db = sys.modules.get("app.database", database)
    live_main = sys.modules.get("app.main")
    if live_main is not None:
        globals()["app"] = live_main.app
        globals()["client"] = TestClient(live_main.app)
        globals()["DEFAULT_MASTER_RECOVERY_CODES"] = live_main.DEFAULT_MASTER_RECOVERY_CODES
    test_db_path = (tmp_path_factory.mktemp("r58_sandbox") / "test_r58_isolated.db").resolve()
    orig_cfg_db = live_cfg.DB_PATH
    orig_db_mod_db = live_db.DB_PATH
    orig_env = os.environ.get("NEXUS_TEST_DB_PATH")
    orig_iso = os.environ.get("NEXUS_ISOLATED_TEST_MODE")
    orig_fin = os.environ.get("NEXUS_ENABLE_FINANCIAL_TRANSACTIONS")

    os.environ["NEXUS_TEST_DB_PATH"] = str(test_db_path)
    os.environ["NEXUS_ISOLATED_TEST_MODE"] = "true"
    os.environ["NEXUS_ENABLE_FINANCIAL_TRANSACTIONS"] = "false"
    live_cfg.DB_PATH = test_db_path
    live_db.DB_PATH = test_db_path
    globals()["config"] = live_cfg
    globals()["database"] = live_db

    assert live_cfg.DB_PATH.resolve() == test_db_path
    assert live_cfg.DB_PATH.resolve() != CANONICAL_DB_PATH

    init_db(db_path=test_db_path, suppress_credential_backup=True)

    _now = datetime.now(timezone.utc).isoformat()
    _conn = get_db_connection()
    try:
        cur = _conn.cursor()
        cur.execute(
            """
            INSERT OR IGNORE INTO users (id, username, email, password_hash, role, status, two_factor_enabled, two_factor_method, nexus_coins, token_version, created_at)
            VALUES (?, ?, ?, ?, 'ADMIN', 'ACTIVE', 0, 'OTP', 5000, 1, ?)
            """,
            ("r58_admin_1", "r58_master_admin", "r58admin@test.local", hash_password("StrongMasterAdminPass!2026#"), _now),
        )
        cur.execute(
            """
            INSERT OR IGNORE INTO users (id, username, email, password_hash, role, status, two_factor_enabled, two_factor_method, nexus_coins, token_version, created_at)
            VALUES (?, ?, ?, ?, 'CO_ADMIN', 'ACTIVE', 0, 'OTP', 1000, 1, ?)
            """,
            ("r58_coadmin_1", "r58_coadmin", "r58coadmin@test.local", hash_password("StrongCoAdminPass!2026#"), _now),
        )
        cur.execute(
            """
            INSERT OR IGNORE INTO users (id, username, email, password_hash, role, status, two_factor_enabled, two_factor_method, nexus_coins, token_version, created_at)
            VALUES (?, ?, ?, ?, 'PLAYER', 'ACTIVE', 0, 'OTP', 1000, 1, ?)
            """,
            ("r58_player_1", "r58_player", "r58player@test.local", hash_password("StrongPlayerPass!2026#"), _now),
        )
        cur.execute(
            """
            INSERT OR IGNORE INTO users (id, username, email, password_hash, role, status, two_factor_enabled, two_factor_method, nexus_coins, token_version, created_at)
            VALUES (?, ?, ?, ?, 'PLAYER', 'ACTIVE', 0, 'OTP', 1000, 1, ?)
            """,
            ("r58_wolfy_player", "wolfy", "wolfy_player@test.local", hash_password("StrongPlayerPass!2026#"), _now),
        )
        cur.execute(
            """
            INSERT OR IGNORE INTO users (id, username, email, password_hash, role, status, two_factor_enabled, two_factor_method, nexus_coins, token_version, created_at)
            VALUES (?, ?, ?, ?, 'ADMIN', 'PENDING_VERIFICATION', 0, 'OTP', 0, 1, ?)
            """,
            ("r58_pending_admin", "r58_pending_admin", "pendingadmin@test.local", hash_password("StrongAdminPass!2026#"), _now),
        )
        cur.execute(
            """
            INSERT OR IGNORE INTO users (id, username, email, password_hash, role, status, two_factor_enabled, two_factor_method, phone_number, phone_verified, nexus_coins, token_version, created_at)
            VALUES (?, ?, ?, ?, 'ADMIN', 'ACTIVE', 1, 'OTP', '+919876543210', 1, 0, 1, ?)
            """,
            ("r58_otp_admin", "r58_otp_admin", "otpadmin@test.local", hash_password("StrongOtpAdminPass!2026#"), _now),
        )
        cur.execute(
            """
            INSERT OR IGNORE INTO users (id, username, email, password_hash, role, status, two_factor_enabled, two_factor_method, phone_number, phone_verified, nexus_coins, token_version, created_at)
            VALUES (?, ?, ?, ?, 'SUPERADMIN', 'ACTIVE', 0, 'OTP', '+919999888877', 1, 5000, 1, ?)
            """,
            ("r58_canonical_sa", "r58_canonical_sa", "r58sa@test.local", hash_password("StrongCanonicalSAPass!2026#"), _now),
        )
        cur.execute(
            """
            INSERT OR IGNORE INTO users (id, username, email, password_hash, role, status, two_factor_enabled, two_factor_method, nexus_coins, token_version, created_at)
            VALUES (?, ?, ?, ?, 'SUPERADMIN', 'ACTIVE', 0, 'OTP', 0, 1, ?)
            """,
            ("r58_secondary_sa", "r58_secondary_sa", "r58sec@test.local", hash_password("StrongSecondarySAPass!2026#"), _now),
        )
        _provision_synthetic_anchor(_conn, "r58_canonical_sa", "r58_canonical_sa", "r58sa@test.local", _now)
        cur.execute(
            """
            INSERT OR IGNORE INTO tournaments (id, title, game_id, game_title, organizer_id, entry_fee_cents, prize_pool_cents, max_participants, status, format, rules, start_time, created_at)
            VALUES (?, ?, 'valorant', 'Valorant', 'r58_admin_1', 50000, 1000000, 8, 'REGISTRATION', 'SINGLE_ELIMINATION', 'Rules', ?, ?)
            """,
            ("r58_paid_tourney", "R58 Paid Tournament", _now, _now),
        )
        _conn.commit()
    finally:
        _conn.close()

    try:
        yield
    finally:
        config.DB_PATH = orig_cfg_db
        database.DB_PATH = orig_db_mod_db
        if orig_env is None:
            os.environ.pop("NEXUS_TEST_DB_PATH", None)
        else:
            os.environ["NEXUS_TEST_DB_PATH"] = orig_env
        if orig_iso is None:
            os.environ.pop("NEXUS_ISOLATED_TEST_MODE", None)
        else:
            os.environ["NEXUS_ISOLATED_TEST_MODE"] = orig_iso
        if orig_fin is None:
            os.environ.pop("NEXUS_ENABLE_FINANCIAL_TRANSACTIONS", None)
        else:
            os.environ["NEXUS_ENABLE_FINANCIAL_TRANSACTIONS"] = orig_fin


def _bearer(uid: str, username: str, role: str, token_version: int = 1) -> dict:
    tok = create_jwt_token({"sub": uid, "username": username, "role": role, "token_version": token_version})
    return {"Authorization": f"Bearer {tok}"}


def _db_mutation_snapshot() -> dict:
    conn = get_db_connection()
    try:
        c = conn.cursor()
        return {
            "ledger": c.execute("SELECT COUNT(*) FROM ledger_entries").fetchone()[0],
            "payment_orders": c.execute("SELECT COUNT(*) FROM payment_orders").fetchone()[0],
            "moogold_orders": c.execute("SELECT COUNT(*) FROM moogold_orders").fetchone()[0],
            "coin_ledger": c.execute("SELECT COUNT(*) FROM coin_ledger_entries").fetchone()[0],
            "paid_tourn_count": c.execute("SELECT COUNT(*) FROM tournaments WHERE id != 'r58_paid_tourney' AND (entry_fee_cents > 0 OR prize_pool_cents > 0)").fetchone()[0],
            "paid_participants": c.execute("SELECT COUNT(*) FROM tournament_participants WHERE tournament_id = 'r58_paid_tourney'").fetchone()[0],
        }
    finally:
        conn.close()


def test_financial_default_and_malformed_fail_closed():
    assert config.FINANCIAL_TRANSACTIONS_ACTIVE is False
    assert config.is_financial_transactions_active() is False

    orig = config.FINANCIAL_TRANSACTIONS_ACTIVE
    try:
        for bad_val in ("false", "true", "yes", "1", 1, 0, None, [], {}):
            config.FINANCIAL_TRANSACTIONS_ACTIVE = bad_val
            assert config.is_financial_transactions_active() is False, f"Failed open on malformed value: {bad_val!r}"

        delattr(config, "FINANCIAL_TRANSACTIONS_ACTIVE")
        assert config.is_financial_transactions_active() is False
    finally:
        config.FINANCIAL_TRANSACTIONS_ACTIVE = orig


def test_all_financial_endpoints_return_503_exact_message_and_zero_mutations():
    clear_rate_limits()
    _payment_rate_limit_records.clear()

    player_headers = _bearer("r58_player_1", "r58_player", "PLAYER")
    sa_headers = _bearer("r58_canonical_sa", "r58_canonical_sa", "SUPERADMIN")
    before = _db_mutation_snapshot()

    calls = [
        ("POST", "/api/payments/create-order", {"amount": 500.0, "purpose": "WALLET_TOPUP", "payment_method": "UPI_INTENT"}, player_headers),
        ("POST", "/api/payments/verify", {"order_id": "ord_1", "payment_id": "pay_1", "signature": "sig_1", "purpose": "WALLET_TOPUP", "amount": 500.0, "payment_method": "UPI"}, player_headers),
        ("POST", "/api/wallet/deposit", {"amount": 500.0, "payment_method": "UPI", "idempotency_key": "r58_dep_1"}, player_headers),
        ("POST", "/api/wallet/buy-coins", {"package_id": "pack_starter", "payment_method": "CASH_WALLET", "amount": 49.0, "coins": 500, "idempotency_key": "r58_coins_1"}, player_headers),
        ("POST", "/api/wallet/withdraw", {"amount": 500.0, "two_factor_code": "123456", "idempotency_key": "r58_wd_1", "payout_method": "UPI", "payout_destination": "user@upi"}, player_headers),
        ("POST", "/api/wallet/stripe/charge-token", {"payment_token": "tok_test_12345", "amount": 50.0, "idempotency_key": "r58_stripe_1"}, player_headers),
        ("POST", "/api/moogold/create-order", {"game_id": "free_fire", "package_id": "ff_100_diamonds", "user_id": "12345678", "payment_method": "VAULT_CASH"}, player_headers),
        ("POST", "/api/tournaments", {"title": "Monetary Prize Cup", "game_id": "valorant", "entry_fee": 100.0, "prize_pool": 5000.0, "max_participants": 8, "format": "SINGLE_ELIMINATION", "rules": "Rules"}, sa_headers),
        ("POST", "/api/tournaments/r58_paid_tourney/join", {"tournament_id": "r58_paid_tourney", "payment_type": "WALLET", "idempotency_key": "r58_join_1"}, player_headers),
        ("POST", "/api/tournaments/r58_paid_tourney/cancel", {"reason": "Monetary cancel test"}, sa_headers),
    ]

    with mock.patch.dict(os.environ, {"NEXUS_GOVERNANCE_ANCHOR_KEY": SYNTHETIC_ANCHOR_KEY_HEX}):
        for method, url, payload, hdrs in calls:
            _payment_rate_limit_records.clear()
            res = client.request(method, url, json=payload, headers=hdrs)
            assert res.status_code == 503, f"{url} returned {res.status_code}: {res.text}"
            assert res.json().get("detail") == EXPECTED_LOCK_DETAIL, f"{url} detail mismatch: {res.json()}"

    # Malformed setting during live endpoint call also fails closed with HTTP 503
    orig = config.FINANCIAL_TRANSACTIONS_ACTIVE
    try:
        config.FINANCIAL_TRANSACTIONS_ACTIVE = "false"
        _payment_rate_limit_records.clear()
        r_mal = client.post("/api/payments/create-order", json={"amount": 100.0, "purpose": "WALLET_TOPUP", "payment_method": "UPI_INTENT"}, headers=player_headers)
        assert r_mal.status_code == 503
        assert r_mal.json().get("detail") == EXPECTED_LOCK_DETAIL
    finally:
        config.FINANCIAL_TRANSACTIONS_ACTIVE = orig

    # Direct ledger guard fails closed
    try:
        record_transaction(
            debit_account_id="PLATFORM_ESCROW",
            credit_account_id="r58_acc_1",
            amount_cents=100,
            category="DEPOSIT",
            idempotency_key="r58_direct_ledger_1",
            check_balance=False,
        )
        assert False, "Expected MonetaryOperationsLockedError"
    except MonetaryOperationsLockedError:
        pass

    after = _db_mutation_snapshot()
    assert after == before, f"Database mutated while locked! before={before}, after={after}"

    # Read-only endpoints remain accessible
    assert client.get("/api/wallet/transactions", headers=player_headers).status_code == 200
    assert client.get("/api/tournaments").status_code == 200
    assert client.get("/api/compliance/rbi-disclosures").status_code == 200


def test_admin_authorization_matrix_and_no_username_bypass():
    clear_rate_limits()
    player_headers = _bearer("r58_player_1", "r58_player", "PLAYER")
    wolfy_headers = _bearer("r58_wolfy_player", "wolfy", "PLAYER")
    coadmin_headers = _bearer("r58_coadmin_1", "r58_coadmin", "CO_ADMIN")
    pending_admin_headers = _bearer("r58_pending_admin", "r58_pending_admin", "ADMIN")
    admin_headers = _bearer("r58_admin_1", "r58_master_admin", "ADMIN")

    # Unauthenticated access to /api/admin/reconcile must fail (401)
    assert client.get("/api/admin/reconcile").status_code == 401

    # Ordinary player + 'wolfy' player + pending-verification admin denied (403)
    admin_routes = [
        ("GET", "/api/admin/reconcile", None),
        ("GET", "/api/admin/users", None),
        ("GET", "/api/admin/security/bindings", None),
        ("GET", "/api/moogold/balance", None),
        ("POST", "/api/admin/moogold/config", {"partner_id": "x"}),
        ("POST", "/api/admin/users/r58_player_1/status", {"status": "SUSPENDED", "reason": "Unauthorized check"}),
        ("POST", "/api/admin/users/r58_player_1/role", {"role": "ADMIN", "reason": "Unauthorized elevation"}),
        ("POST", "/api/admin/roles", {"role_key": "ROGUE", "title": "Rogue Role"}),
        ("POST", "/api/admin/ticker", {"text": "Rogue ticker", "tag": "LIVE", "color": "cyan", "is_active": True}),
    ]
    for method, url, body in admin_routes:
        for hdrs in (player_headers, wolfy_headers, pending_admin_headers):
            r = client.request(method, url, json=body, headers=hdrs) if body is not None else client.request(method, url, headers=hdrs)
            assert r.status_code == 403, f"Expected 403 for {method} {url}, got {r.status_code}"

    # Co-Admin denied Master Admin endpoints (403) but allowed operational endpoints (200)
    assert client.get("/api/admin/reconcile", headers=coadmin_headers).status_code == 403
    assert client.get("/api/admin/security/bindings", headers=coadmin_headers).status_code == 403
    assert client.post("/api/admin/users/r58_player_1/role", json={"role": "CO_ADMIN", "reason": "Denied"}, headers=coadmin_headers).status_code == 403
    assert client.post("/api/admin/roles", json={"role_key": "ROGUE2", "title": "Rogue2"}, headers=coadmin_headers).status_code == 403
    assert client.get("/api/admin/users", headers=coadmin_headers).status_code == 200

    # Bare ADMIN denied canonical Master Admin endpoints (403); Canonical SUPERADMIN allowed with valid anchor (200)
    sa_headers = _bearer("r58_canonical_sa", "r58_canonical_sa", "SUPERADMIN")
    with mock.patch.dict(os.environ, {"NEXUS_GOVERNANCE_ANCHOR_KEY": SYNTHETIC_ANCHOR_KEY_HEX}):
        assert client.get("/api/admin/reconcile", headers=admin_headers).status_code == 403
        assert client.get("/api/admin/security/bindings", headers=admin_headers).status_code == 403
        assert client.get("/api/admin/reconcile", headers=sa_headers).status_code == 200
        assert client.get("/api/admin/security/bindings", headers=sa_headers).status_code == 200
        assert client.get("/api/admin/users", headers=sa_headers).status_code == 200


def test_no_hardcoded_recovery_codes_and_strict_jwt_validation():
    assert DEFAULT_MASTER_RECOVERY_CODES == []

    # Invalid JWT cases: alg=none, missing exp, expired exp, wrong signature
    import base64

    def b64(obj: dict) -> str:
        raw = json.dumps(obj, separators=(",", ":")).encode("utf-8")
        return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")

    alg_none_tok = f"{b64({'alg': 'none', 'typ': 'JWT'})}.{b64({'sub': 'r58_admin_1', 'exp': int(time.time()) + 3600})}."
    assert verify_jwt_token(alg_none_tok) is None

    # Valid signature but missing 'exp' must be rejected
    import hmac
    hdr = b64({"alg": "HS256", "typ": "JWT"})
    pay_no_exp = b64({"sub": "r58_admin_1", "role": "ADMIN"})
    sig = base64.urlsafe_b64encode(
        hmac.new(config.SECRET_KEY.encode("utf-8"), f"{hdr}.{pay_no_exp}".encode("ascii"), hashlib.sha256).digest()
    ).decode("ascii").rstrip("=")
    assert verify_jwt_token(f"{hdr}.{pay_no_exp}.{sig}") is None

    # Expired token rejected
    expired_tok = create_jwt_token({"sub": "r58_admin_1", "username": "r58_master_admin", "role": "ADMIN"}, expires_minutes=-5)
    assert verify_jwt_token(expired_tok) is None
    assert client.get("/api/admin/reconcile", headers={"Authorization": f"Bearer {expired_tok}"}).status_code == 401


def test_cloud_restore_cannot_overwrite_admin_credentials():
    conn = get_db_connection()
    try:
        before = dict(
            conn.execute("SELECT id, username, email, password_hash, role FROM users WHERE role IN ('ADMIN', 'SUPERADMIN') LIMIT 1").fetchone()
        )
        malicious_cloud_admin = {
            "username": "DarkWader",
            "email": "attacker@evil.invalid",
            "password_hash": "tampered_hash",
            "role": "ADMIN",
            "avatar_url": before.get("username"),
            "updated_at": "2099-01-01T00:00:00+00:00",
        }
        with mock.patch.dict(os.environ, {"NEXUS_DISABLE_CLOUD_SYNC": "false", "NEXUS_DISABLE_CLOUD_RESTORE": "false"}), \
             mock.patch("app.cloud_sync.FIREBASE_RTDB_URL", "https://mock-rtdb.invalid"), \
             mock.patch("app.cloud_sync.cloud_get_admin", return_value=malicious_cloud_admin), \
             mock.patch("app.cloud_sync.cloud_get_all_users", return_value={}):
            restore_cloud_state_to_db(conn)

        after = dict(
            conn.execute("SELECT id, username, email, password_hash, role FROM users WHERE id = ?", (before["id"],)).fetchone()
        )
        assert after == before, f"Cloud restore altered protected admin credentials! before={before}, after={after}"
    finally:
        conn.close()


def test_2fa_otp_dispatch_fails_closed_without_provider_and_binds_challenge():
    clear_rate_limits()
    # 1. Production mode (isolated/sandbox off, no SMTP/SMS provider): MUST fail closed 502 instead of faking OTP dispatch
    with mock.patch.dict(os.environ, {"NEXUS_ISOLATED_TEST_MODE": "false", "ENABLE_SANDBOX_SMS_SIMULATION": "false", "SMTP_HOST": "", "FAST2SMS_API_KEY": ""}, clear=False):
        res_fail = client.post("/api/auth/login", json={
            "username_or_email": "r58_otp_admin",
            "password": "StrongOtpAdminPass!2026#",
        })
        assert res_fail.status_code == 502, f"Expected fail-closed 502 when OTP delivery unconfigured, got {res_fail.status_code}: {res_fail.text}"

    # Verify failed dispatch invalidated pending unverified OTP rows
    conn = get_db_connection()
    try:
        active_otps = conn.execute("SELECT COUNT(*) FROM otp_codes WHERE user_id = 'r58_otp_admin' AND verified = 0").fetchone()[0]
        assert active_otps == 0
    finally:
        conn.close()

    # 2. Isolated sandbox test mode: issues 2FA_REQUIRED + challenge_id, requires challenge_id, succeeds with valid OTP
    live_main = sys.modules["app.main"]
    with mock.patch.object(live_main, "generate_secure_otp", return_value="741852"):
        res_chal = client.post("/api/auth/login", json={
            "username_or_email": "r58_otp_admin",
            "password": "StrongOtpAdminPass!2026#",
        })
        assert res_chal.status_code == 200
        body = res_chal.json()
        assert body["status"] == "2FA_REQUIRED"
        cid = body.get("challenge_id")
        assert cid

    # Submitting OTP without challenge_id fails 400
    res_no_cid = client.post("/api/auth/login", json={
        "username_or_email": "r58_otp_admin",
        "password": "StrongOtpAdminPass!2026#",
        "two_factor_code": "741852",
    })
    assert res_no_cid.status_code == 400

    # Submitting valid OTP + challenge_id succeeds and returns token
    res_ok = client.post("/api/auth/login", json={
        "username_or_email": "r58_otp_admin",
        "password": "StrongOtpAdminPass!2026#",
        "two_factor_code": "741852",
        "challenge_id": cid,
    })
    assert res_ok.status_code == 200
    assert res_ok.json().get("token")


def test_frontend_production_host_and_2fa_dom_wiring():
    app_js = (REPO_ROOT / "static" / "js" / "app.js").read_text(encoding="utf-8")
    idx_html = (REPO_ROOT / "templates" / "index.html").read_text(encoding="utf-8")
    root_html = (REPO_ROOT / "nexus_gaming_arena.html").read_text(encoding="utf-8")

    assert idx_html == root_html, "templates/index.html and nexus_gaming_arena.html must stay byte-identical"
    assert 'id="landing-login-2fa-label"' in idx_html
    assert 'id="btn-resend-landing-2fa"' in idx_html
    assert "_current2FAChallengeId" in app_js
    assert "uLower === 'admin'" not in app_js, "Hardcoded client-side admin lockout exemption must be removed"

    # Extract classifyHost and verify behavior in Node if available (else assert exact code structure)
    m = re.search(r"function classifyHost\(hostname\)\s*\{.*?\n\}", app_js, re.S)
    assert m is not None, "classifyHost function missing in static/js/app.js"
    classify_src = m.group(0)

    node_exe = subprocess.run(["where", "node"], capture_output=True, text=True)
    if node_exe.returncode == 0:
        js_probe = (
            classify_src
            + "\nconst assert = require('assert');"
            + "\nassert.strictEqual(classifyHost('nexusgamingarena.online'), 'PRODUCTION');"
            + "\nassert.strictEqual(classifyHost('www.nexusgamingarena.online'), 'PRODUCTION');"
            + "\nassert.strictEqual(classifyHost('nexus-arena-backend.onrender.com'), 'PRODUCTION');"
            + "\nassert.strictEqual(classifyHost('localhost'), 'LOCAL_DEV');"
            + "\nassert.strictEqual(classifyHost('nexus-gaming-arena-28be9.web.app'), 'FIREBASE_PROD');"
            + "\nassert.strictEqual(classifyHost('nexus-gaming-arena-28be9--pr99.web.app'), 'FIREBASE_PREVIEW');"
            + "\nassert.strictEqual(classifyHost('untrusted.example.com'), 'UNKNOWN_UNTRUSTED');"
            + "\nconsole.log('NODE_CLASSIFY_OK');"
        )
        proc = subprocess.run(["node", "-e", js_probe], capture_output=True, text=True)
        assert proc.returncode == 0 and "NODE_CLASSIFY_OK" in proc.stdout, proc.stderr


def test_r58_2_resend_login_rate_limit_anti_enumeration_and_anti_supersession():
    clear_rate_limits()
    live_main = sys.modules.get("app.main") or sys.modules["app.main"]

    # Clear persistent rate limits table for clean deterministic assertions
    conn = get_db_connection()
    try:
        conn.execute("DELETE FROM rate_limits")
        conn.execute("DELETE FROM otp_codes WHERE user_id = 'r58_otp_admin'")
        conn.commit()
    finally:
        conn.close()

    # 1. Anti-enumeration: unknown user, 2FA-disabled user, suspended user return uniform 200 without OTP creation
    conn = get_db_connection()
    try:
        conn.execute(
            """
            INSERT OR IGNORE INTO users (id, username, email, password_hash, role, status, two_factor_enabled, two_factor_method, phone_number, phone_verified, nexus_coins, token_version, created_at)
            VALUES ('r58_susp_2fa', 'r58_susp_2fa', 'r58susp@test.local', ?, 'PLAYER', 'SUSPENDED', 1, 'OTP', '+919111222333', 1, 0, 1, ?)
            """,
            (hash_password("StrongSuspPass!2026#"), datetime.now(timezone.utc).isoformat()),
        )
        conn.commit()
    finally:
        conn.close()

    r_unknown = client.post("/api/auth/2fa/otp/resend-login", json={"identifier": "nonexistent_r58_user"})
    r_no2fa = client.post("/api/auth/2fa/otp/resend-login", json={"identifier": "r58_player"})
    r_susp = client.post("/api/auth/2fa/otp/resend-login", json={"identifier": "r58_susp_2fa"})
    for r in (r_unknown, r_no2fa, r_susp):
        assert r.status_code == 200, r.text
        b = r.json()
        assert b["status"] == "SENT"
        assert "if this account has two-factor authentication enabled" in b["message"].lower()
        assert "destination" not in b and "demo_otp" not in b and "demo_code" not in b
        assert not re.search(r"\b\d{6}\b", b["message"])
        assert b.get("challenge_id")

    # Confirm zero OTP rows were created for unknown / 2FA-disabled / suspended targets
    conn = get_db_connection()
    try:
        cnt = conn.execute(
            "SELECT COUNT(*) FROM otp_codes WHERE user_id IN ('r58_player_1', 'r58_susp_2fa')"
        ).fetchone()[0]
        assert cnt == 0
    finally:
        conn.close()

    # 2. Active login challenge anti-supersession & legitimate challenge_id resend + 30s cooldown
    with mock.patch.object(live_main, "generate_secure_otp", return_value="112233"):
        r_login = client.post("/api/auth/login", json={
            "username_or_email": "r58_otp_admin",
            "password": "StrongOtpAdminPass!2026#",
        })
    assert r_login.status_code == 200
    cid_1 = r_login.json()["challenge_id"]

    # Clear persistent rate limits before spoof/attacker probe so both attacker and victim cooldowns are tested distinctly
    conn = get_db_connection()
    try:
        conn.execute("DELETE FROM rate_limits")
        conn.commit()
    finally:
        conn.close()

    # Attacker attempts resend WITHOUT challenge_id -> neutral 200, active challenge_id NOT revoked
    r_no_cid = client.post("/api/auth/2fa/otp/resend-login", json={"identifier": "r58_otp_admin"})
    assert r_no_cid.status_code == 200
    assert r_no_cid.json()["challenge_id"] != cid_1

    # Attacker tries WITH wrong challenge_id (after clearing rate limit for test isolation)
    conn = get_db_connection()
    try:
        conn.execute("DELETE FROM rate_limits")
        conn.commit()
    finally:
        conn.close()
    r_bad_cid = client.post(
        "/api/auth/2fa/otp/resend-login",
        json={"identifier": "r58_otp_admin", "challenge_id": str(uuid.uuid4())},
    )
    assert r_bad_cid.status_code == 200

    # Original challenge cid_1 is STILL active (verified == 0)!
    conn = get_db_connection()
    try:
        row1 = conn.execute("SELECT verified FROM otp_codes WHERE challenge_id = ?", (cid_1,)).fetchone()
        assert row1 is not None and row1["verified"] == 0, "Victim active 2FA challenge was superseded!"
        conn.execute("DELETE FROM rate_limits")
        conn.commit()
    finally:
        conn.close()

    # Legitimate user resends WITH matching cid_1 -> issues cid_2, marks cid_1 superseded (-1)
    with mock.patch.object(live_main, "generate_secure_otp", return_value="445566"):
        r_valid_resend = client.post(
            "/api/auth/2fa/otp/resend-login",
            json={"identifier": "r58_otp_admin", "challenge_id": cid_1},
        )
    assert r_valid_resend.status_code == 200
    cid_2 = r_valid_resend.json()["challenge_id"]
    assert cid_2 and cid_2 != cid_1

    conn = get_db_connection()
    try:
        r1 = conn.execute("SELECT verified FROM otp_codes WHERE challenge_id = ?", (cid_1,)).fetchone()
        r2 = conn.execute("SELECT verified FROM otp_codes WHERE challenge_id = ?", (cid_2,)).fetchone()
        assert r1["verified"] == -1
        assert r2["verified"] == 0
    finally:
        conn.close()

    # Immediate repeat resend within 30s -> HTTP 429 cooldown
    r_cooldown = client.post(
        "/api/auth/2fa/otp/resend-login",
        json={"identifier": "r58_otp_admin", "challenge_id": cid_2},
    )
    assert r_cooldown.status_code == 429, f"Expected 429 cooldown, got {r_cooldown.status_code}: {r_cooldown.text}"

    # Verify new OTP + cid_2 works end-to-end
    r_finish = client.post("/api/auth/login", json={
        "username_or_email": "r58_otp_admin",
        "password": "StrongOtpAdminPass!2026#",
        "two_factor_code": "445566",
        "challenge_id": cid_2,
    })
    assert r_finish.status_code == 200 and r_finish.json().get("token")

    # 3. IP flood across distinct identifiers -> HTTP 429 on 11th request (using real client IPv4)
    conn = get_db_connection()
    try:
        conn.execute("DELETE FROM rate_limits")
        conn.commit()
    finally:
        conn.close()
    ip_client = TestClient(live_main.app, client=("1.2.3.4", 50000))
    for i in range(10):
        ok_ip = ip_client.post("/api/auth/2fa/otp/resend-login", json={"identifier": f"ip_probe_{i}"})
        assert ok_ip.status_code == 200
    blocked_ip = ip_client.post("/api/auth/2fa/otp/resend-login", json={"identifier": "ip_probe_overflow"})
    assert blocked_ip.status_code == 429


def test_r58_2_canonical_master_admin_bindings_and_coadmin_preservation():
    clear_rate_limits()
    sa_headers = _bearer("r58_canonical_sa", "r58_canonical_sa", "SUPERADMIN")
    sec_sa_headers = _bearer("r58_secondary_sa", "r58_secondary_sa", "SUPERADMIN")
    bare_admin_headers = _bearer("r58_admin_1", "r58_master_admin", "ADMIN")
    coadmin_headers = _bearer("r58_coadmin_1", "r58_coadmin", "CO_ADMIN")
    player_headers = _bearer("r58_player_1", "r58_player", "PLAYER")

    # Seed a support ticket so refund/non-refund checks hit authorization deterministically
    conn = get_db_connection()
    try:
        conn.execute(
            """
            INSERT OR IGNORE INTO support_tickets (id, ticket_number, user_id, category, subject, description, status, created_at, updated_at)
            VALUES ('r58_tkt_1', 'NGA-58201', 'r58_player_1', 'BILLING', 'Test Ticket', 'Test desc', 'OPEN', ?, ?)
            """,
            (datetime.now(timezone.utc).isoformat(), datetime.now(timezone.utc).isoformat()),
        )
        conn.commit()
    finally:
        conn.close()

    # 1. Missing anchor key fails closed 503 even for canonical SUPERADMIN
    with mock.patch.dict(os.environ, {"NEXUS_GOVERNANCE_ANCHOR_KEY": ""}, clear=False):
        r_unprov = client.get("/api/admin/reconcile", headers=sa_headers)
        assert r_unprov.status_code == 503

    sensitive_calls = [
        ("POST", "/api/tournaments/r58_paid_tourney/cancel", {"reason": "Auth check"}),
        ("POST", "/api/admin/delegations/assign", {"user_id": "r58_coadmin_1", "section_key": "OVERVIEW", "can_access": True}),
        ("POST", "/api/admin/delegations/toggle-status?section_key=OVERVIEW", None),
        ("POST", "/api/admin/roles", {"role_key": "R58_CUSTOM", "title": "Custom Role", "authority_level": 2}),
        ("DELETE", "/api/admin/roles/R58_NONEXISTENT?reason=cleanup", None),
        ("POST", "/api/admin/users/r58_player_1/status", {"status": "ACTIVE", "reason": "Verify auth"}),
        ("POST", "/api/admin/users/r58_player_1/role", {"role": "PLAYER", "reason": "Verify auth"}),
        ("GET", "/api/admin/security/bindings", None),
        ("POST", "/api/admin/security/bindings", {"bound_email": "r58sa@test.local"}),
        ("POST", "/api/admin/security/generate-emergency-codes", {}),
        ("POST", "/api/admin/credentials/update", {"current_password": "StrongCanonicalSAPass!2026#"}),
        ("GET", "/api/admin/reconcile", None),
        ("POST", "/api/admin/tickets/r58_tkt_1/resolve", {"status": "RESOLVED", "resolution": "Done", "refund_amount_dollars": 10.0}),
    ]

    with mock.patch.dict(os.environ, {"NEXUS_GOVERNANCE_ANCHOR_KEY": SYNTHETIC_ANCHOR_KEY_HEX}):
        # 2. Bare ADMIN, secondary SUPERADMIN, CO_ADMIN, and PLAYER MUST be rejected with 403
        for hdr_name, hdr in [
            ("bare_ADMIN", bare_admin_headers),
            ("secondary_SUPERADMIN", sec_sa_headers),
            ("CO_ADMIN", coadmin_headers),
            ("PLAYER", player_headers),
        ]:
            for method, url, payload in sensitive_calls:
                res = client.request(method, url, json=payload, headers=hdr)
                assert res.status_code == 403, (
                    f"{hdr_name} was NOT rejected 403 on {method} {url}: got {res.status_code} {res.text}"
                )

        # 3. Canonical SUPERADMIN is authorized on Master Admin routes
        assert client.get("/api/admin/reconcile", headers=sa_headers).status_code == 200
        assert client.get("/api/admin/security/bindings", headers=sa_headers).status_code == 200
        assert client.post("/api/admin/users/r58_player_1/status", json={"status": "ACTIVE", "reason": "Canonical test"}, headers=sa_headers).status_code == 200
        # Ticket cash refund with canonical SA reaches the financial lock (503) instead of 403
        r_tkt_cash = client.post(
            "/api/admin/tickets/r58_tkt_1/resolve",
            json={"status": "RESOLVED", "resolution": "Done", "refund_amount_dollars": 10.0},
            headers=sa_headers,
        )
        assert r_tkt_cash.status_code == 503
        assert r_tkt_cash.json().get("detail") == EXPECTED_LOCK_DETAIL

    # 4. Co-Admin operational endpoints MUST remain preserved
    assert client.get("/api/admin/monitoring/pulse", headers=coadmin_headers).status_code == 200
    assert client.get("/api/admin/users", headers=coadmin_headers).status_code == 200
    r_coadmin_tkt = client.post(
        "/api/admin/tickets/r58_tkt_1/resolve",
        json={"status": "RESOLVED", "resolution": "Resolved non-monetarily", "refund_amount_dollars": None},
        headers=coadmin_headers,
    )
    assert r_coadmin_tkt.status_code == 200, r_coadmin_tkt.text


def test_r58_2_governance_execute_financial_locks_consistent_503():
    clear_rate_limits()
    live_main = sys.modules.get("app.main") or sys.modules["app.main"]
    admin_headers = _bearer("r58_admin_1", "r58_master_admin", "ADMIN")
    sa_headers = _bearer("r58_canonical_sa", "r58_canonical_sa", "SUPERADMIN")
    coadmin_headers = _bearer("r58_coadmin_1", "r58_coadmin", "CO_ADMIN")
    now_iso = datetime.now(timezone.utc).isoformat()

    # Provision r58_coadmin_1 as active governance reviewer across relevant departments
    conn = get_db_connection()
    try:
        conn.execute(
            """
            INSERT OR REPLACE INTO governance_reviewers (
                user_id, department_key, authority_level, is_active, assigned_by, assigned_at
            ) VALUES ('r58_coadmin_1', 'TOURNAMENT_OPS', 1, 1, 'r58_canonical_sa', ?)
            """,
            (now_iso,),
        )
        conn.commit()
    finally:
        conn.close()

    with mock.patch.object(live_main, "verify_user_2fa_factor", return_value=(True, "TOTP")):
        # 1. TOURNAMENT_CANCEL_REFUND must return 503 with exact EXPECTED_LOCK_DETAIL (MonetaryOperationsLockedError)
        sub_cancel = client.post("/api/governance/requests", json={
            "action_type": "TOURNAMENT_CANCEL_REFUND",
            "department_key": "TOURNAMENT_OPS",
            "resource_id": "r58_paid_tourney",
            "reason": "Verify MonetaryOperationsLockedError returns 503",
            "idempotency_key": f"r58_2_cancel_{uuid.uuid4().hex}",
        }, headers=admin_headers)
        assert sub_cancel.status_code == 200, sub_cancel.text
        cancel_req_id = sub_cancel.json()["request_id"]

        app_cancel = client.post(f"/api/governance/requests/{cancel_req_id}/approve", json={
            "two_factor_code": "123456"
        }, headers=coadmin_headers)
        assert app_cancel.status_code == 200, app_cancel.text

        exec_cancel = client.post(f"/api/governance/requests/{cancel_req_id}/execute", json={
            "two_factor_code": "123456"
        }, headers=sa_headers)
        assert exec_cancel.status_code == 503, f"Expected 503, got {exec_cancel.status_code}: {exec_cancel.text}"
        assert exec_cancel.json().get("detail") == EXPECTED_LOCK_DETAIL

        # 2. Switch reviewer department to FINANCE_COMPLIANCE and test all coin financial governance actions
        conn = get_db_connection()
        try:
            conn.execute(
                "UPDATE governance_reviewers SET department_key = 'FINANCE_COMPLIANCE' WHERE user_id = 'r58_coadmin_1'"
            )
            conn.commit()
        finally:
            conn.close()

        before_coin_ledger = get_db_connection()
        try:
            before_cnt = before_coin_ledger.execute("SELECT COUNT(*) FROM coin_ledger_entries").fetchone()[0]
        finally:
            before_coin_ledger.close()

        for act_type in ("COIN_GRANT", "COIN_DEDUCTION", "COIN_REVERSAL", "DISPUTE_COMPENSATION"):
            sub_res = client.post("/api/governance/requests", json={
                "action_type": act_type,
                "department_key": "FINANCE_COMPLIANCE",
                "target_user_id": "r58_player_1",
                "amount_coins": 250,
                "reason": f"Verify fail-closed 503 for {act_type}",
                "idempotency_key": f"r58_2_{act_type}_{uuid.uuid4().hex}",
            }, headers=admin_headers)
            assert sub_res.status_code == 200, f"{act_type} submit failed: {sub_res.text}"
            req_id = sub_res.json()["request_id"]

            app_res = client.post(f"/api/governance/requests/{req_id}/approve", json={
                "two_factor_code": "123456"
            }, headers=coadmin_headers)
            assert app_res.status_code == 200, f"{act_type} approve failed: {app_res.text}"

            exec_res = client.post(f"/api/governance/requests/{req_id}/execute", json={
                "two_factor_code": "123456"
            }, headers=sa_headers)
            assert exec_res.status_code == 503, f"{act_type} returned {exec_res.status_code}: {exec_res.text}"
            assert "financial execution locked" in exec_res.json().get("detail", "").lower()

        after_coin_ledger = get_db_connection()
        try:
            after_cnt = after_coin_ledger.execute("SELECT COUNT(*) FROM coin_ledger_entries").fetchone()[0]
            assert after_cnt == before_cnt, "Coin ledger mutated despite financial lock!"
        finally:
            after_coin_ledger.close()


def test_r58_2_external_vouchers_blocked_and_guest_zero_balance():
    clear_rate_limits()
    player_headers = _bearer("r58_player_1", "r58_player", "PLAYER")

    # Ensure player has ample coins to isolate voucher block from insufficient balance
    conn = get_db_connection()
    try:
        conn.execute("UPDATE users SET nexus_coins = 5000 WHERE id = 'r58_player_1'")
        conn.commit()
        before_ledger = conn.execute("SELECT COUNT(*) FROM ledger_entries").fetchone()[0]
        before_coin_ledger = conn.execute("SELECT COUNT(*) FROM coin_ledger_entries").fetchone()[0]
    finally:
        conn.close()

    # 1. External gift vouchers blocked fail-closed with 503
    for voucher in ("VALORANT_POINTS", "BGMI_UC"):
        r_voucher = client.post("/api/coins/redeem", json={
            "reward_type": voucher,
            "idempotency_key": f"r58_2_voucher_{voucher}",
        }, headers=player_headers)
        assert r_voucher.status_code == 503, f"{voucher} returned {r_voucher.status_code}: {r_voucher.text}"

    # Cash redemption stays 400 regulatory compliance lock
    r_cash = client.post("/api/coins/redeem", json={
        "reward_type": "WALLET_INR",
        "idempotency_key": "r58_2_cash",
    }, headers=player_headers)
    assert r_cash.status_code == 400

    # 2. Guest initialization succeeds without calling financial ledger and assigns zero balance
    r_guest = client.post("/api/auth/guest")
    assert r_guest.status_code == 200, f"Guest initialization failed: {r_guest.text}"
    g_body = r_guest.json()
    assert g_body["status"] == "SUCCESS"
    assert g_body.get("token")
    assert "nexus_token" in r_guest.cookies
    g_user = g_body["user"]
    assert g_user["role"] == "GUEST"
    assert g_user["nexus_coins"] == 0
    assert g_user["wallet_balance"] == 0.0

    conn = get_db_connection()
    try:
        db_guest = conn.execute("SELECT nexus_coins FROM users WHERE id = ?", (g_user["id"],)).fetchone()
        assert db_guest is not None and db_guest["nexus_coins"] == 0
        after_ledger = conn.execute("SELECT COUNT(*) FROM ledger_entries").fetchone()[0]
        after_coin_ledger = conn.execute("SELECT COUNT(*) FROM coin_ledger_entries").fetchone()[0]
        assert after_ledger == before_ledger, "Ledger mutated by blocked voucher or guest init!"
        assert after_coin_ledger == before_coin_ledger, "Coin ledger mutated by blocked voucher!"
    finally:
        conn.close()


def test_r5932n_stripe_profile_locked_503_and_rw_canonical_admin_preserved():
    clear_rate_limits()
    _payment_rate_limit_records.clear()

    player_headers = _bearer("r58_player_1", "r58_player", "PLAYER")
    sa_headers = _bearer("r58_canonical_sa", "r58_canonical_sa", "SUPERADMIN")

    conn = get_db_connection()
    try:
        before_profiles = conn.execute("SELECT COUNT(*) FROM financial_profiles").fetchone()[0]
        conn.execute(
            "INSERT OR IGNORE INTO users (id, username, email, password_hash, role, status, nexus_coins, token_version, created_at) "
            "VALUES ('r58_mod_target', 'r58_mod_target', 'r58mod@test.local', ?, 'PLAYER', 'ACTIVE', 0, 1, ?)",
            (hash_password("StrongTargetPass!2026#"), datetime.now(timezone.utc).isoformat()),
        )
        conn.commit()
    finally:
        conn.close()

    with mock.patch.dict(os.environ, {"NEXUS_GOVERNANCE_ANCHOR_KEY": SYNTHETIC_ANCHOR_KEY_HEX}):
        # 1. GET /api/wallet/stripe/profile fails closed with HTTP 503 and creates zero financial_profiles rows
        r_stripe = client.get("/api/wallet/stripe/profile", headers=player_headers)
        assert r_stripe.status_code == 503, f"Expected 503, got {r_stripe.status_code}: {r_stripe.text}"
        assert r_stripe.json().get("detail") == EXPECTED_LOCK_DETAIL

        conn = get_db_connection()
        try:
            after_profiles = conn.execute("SELECT COUNT(*) FROM financial_profiles").fetchone()[0]
            assert after_profiles == before_profiles, "Blocked stripe/profile created a financial_profiles row!"
        finally:
            conn.close()

        # 2. RW canonical-admin transaction-owning routes preserve caller db_conn & execute writes cleanly
        r_status = client.post(
            "/api/admin/users/r58_mod_target/status",
            json={"status": "SUSPENDED", "reason": "R5932N canonical RW status verification"},
            headers=sa_headers,
        )
        assert r_status.status_code == 200, f"Canonical RW status update failed: {r_status.text}"

        # 3. Auth/session/security writes (logout token_version bump) remain intact with RO get_current_user
        logout_tok = create_jwt_token({"sub": "r58_player_1", "username": "r58_player", "role": "PLAYER", "token_version": 1})
        r_logout = client.post("/api/auth/logout", headers={"Authorization": f"Bearer {logout_tok}"})
        assert r_logout.status_code == 200
        # Revoked version=1 token is rejected by RO get_current_user
        r_me_revoked = client.get("/api/auth/me", headers={"Authorization": f"Bearer {logout_tok}"})
        assert r_me_revoked.status_code == 401
        # Restore player token_version=1 cleanly for test isolation
        conn = get_db_connection()
        try:
            conn.execute("UPDATE users SET token_version = 1 WHERE id = 'r58_player_1'")
            conn.commit()
        finally:
            conn.close()
