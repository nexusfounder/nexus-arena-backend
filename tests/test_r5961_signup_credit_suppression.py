import hashlib
import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("NEXUS_ISOLATED_TEST_MODE", "true")
os.environ.setdefault("NEXUS_DISABLE_CLOUD_SYNC", "true")
os.environ.setdefault("NEXUS_DISABLE_CLOUD_RESTORE", "true")
os.environ.setdefault("NEXUS_SECRET_KEY", "r5961_isolated_test_secret_key_min_32_bytes_ok")

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import app.config as config
import app.database as database
import app.main as main_mod
from app.database import get_db_connection, init_db
from app.ledger import get_account_balance_cents, get_or_create_user_account, get_user_account_id_readonly
from app.security import clear_rate_limits, create_jwt_token, hash_password
from tests.test_r5918b_qr_and_locked_ux import _run_node_harness

CANONICAL_DB_PATH = (REPO_ROOT / "data" / "nexus_arena.db").resolve()
EXPECTED_LOCK_DETAIL = "Monetary transactions are currently disabled pending regulatory and legal compliance."


@pytest.fixture(scope="module", autouse=True)
def isolated_r5961_sandbox(tmp_path_factory):
    live_cfg = sys.modules.get("app.config", config)
    live_db = sys.modules.get("app.database", database)
    live_main = sys.modules.get("app.main", main_mod)

    test_db_path = (tmp_path_factory.mktemp("r5961_sandbox") / "test_r5961_isolated.db").resolve()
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
    globals()["main_mod"] = live_main

    assert live_cfg.DB_PATH.resolve() == test_db_path
    assert live_cfg.DB_PATH.resolve() != CANONICAL_DB_PATH

    init_db(db_path=test_db_path, suppress_credential_backup=True, skip_admin_bootstrap=True)
    clear_rate_limits()

    # Seed pre-existing users with historical ledger records to prove preservation
    now_iso = datetime.now(timezone.utc).isoformat()
    conn = get_db_connection()
    try:
        # Ensure platform escrow account row exists for FK/ledger queries
        conn.execute(
            """
            INSERT OR IGNORE INTO users (id, username, email, password_hash, role, status, nexus_coins, token_version, created_at)
            VALUES ('escrow_sys', 'escrow_sys', 'escrow@test.local', 'DISABLED', 'SYSTEM', 'ACTIVE', 0, 1, ?)
            """,
            (now_iso,),
        )
        conn.execute(
            """
            INSERT OR IGNORE INTO accounts (id, user_id, account_type, currency, created_at)
            VALUES (?, 'escrow_sys', 'PLATFORM_ESCROW', 'INR', ?)
            """,
            (live_cfg.PLATFORM_ESCROW_ACCOUNT_ID, now_iso),
        )

        # Existing email user with historical 25000 cents (₹250) deposit
        conn.execute(
            """
            INSERT INTO users (id, username, email, password_hash, role, status, two_factor_enabled, two_factor_method, nexus_coins, token_version, created_at)
            VALUES ('legacy_user_1', 'LegacyPlayerOne', 'legacy1@test.local', ?, 'PLAYER', 'ACTIVE', 0, 'OTP', 50, 1, ?)
            """,
            (hash_password("LegacyStrongPass!2026"), now_iso),
        )
        acc_1 = get_or_create_user_account("legacy_user_1", conn)
        conn.execute(
            """
            INSERT INTO ledger_entries (id, transaction_id, idempotency_key, debit_account_id, credit_account_id, amount_cents, category, description, created_at)
            VALUES (?, ?, 'legacy_hist_tx_1', ?, ?, 25000, 'DEPOSIT', 'Legacy Historical Credit', ?)
            """,
            (str(uuid.uuid4()), str(uuid.uuid4()), live_cfg.PLATFORM_ESCROW_ACCOUNT_ID, acc_1, now_iso),
        )

        # Existing Google-linked user with historical 35000 cents (₹350) deposit
        conn.execute(
            """
            INSERT INTO users (id, username, email, password_hash, role, status, two_factor_enabled, two_factor_method, nexus_coins, token_version, created_at)
            VALUES ('legacy_google_sub_1', 'LegacyGooglePro', 'legacygoogle@test.local', ?, 'PLAYER', 'ACTIVE', 0, 'OTP', 25, 1, ?)
            """,
            (hash_password("GoogleLegacyStrong!2026"), now_iso),
        )
        acc_g = get_or_create_user_account("legacy_google_sub_1", conn)
        conn.execute(
            """
            INSERT INTO ledger_entries (id, transaction_id, idempotency_key, debit_account_id, credit_account_id, amount_cents, category, description, created_at)
            VALUES (?, ?, 'legacy_hist_tx_g1', ?, ?, 35000, 'DEPOSIT', 'Legacy Google Historical Credit', ?)
            """,
            (str(uuid.uuid4()), str(uuid.uuid4()), live_cfg.PLATFORM_ESCROW_ACCOUNT_ID, acc_g, now_iso),
        )
        conn.commit()
    finally:
        conn.close()

    try:
        yield TestClient(live_main.app)
    finally:
        clear_rate_limits()
        live_cfg.DB_PATH = orig_cfg_db
        live_db.DB_PATH = orig_db_mod_db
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


def test_r5961_email_signup_pending_and_preverified_suppresses_welcome_credit(isolated_r5961_sandbox):
    client = isolated_r5961_sandbox
    captured_otps = []

    async def _mock_dispatch(identifier, code, otp_type="PHONE"):
        captured_otps.append((identifier, code, otp_type))
        return {"success": True, "provider": "MOCK_TEST", "message": "Dispatched"}

    # 1. Standard email registration without pre-verified OTP -> returns VERIFICATION_SENT with NO wallet_balance: 100.00
    with mock.patch("app.main.dispatch_otp_code", side_effect=_mock_dispatch):
        res_pending = client.post(
            "/api/auth/register",
            json={
                "username": "NewEmailPlayer1",
                "email": "newemail1@test.local",
                "password": "StrongEmailPass!2026#",
                "phone_number": "+919876500001",
            },
        )
    assert res_pending.status_code == 200, res_pending.text
    p_body = res_pending.json()
    assert p_body["status"] == "VERIFICATION_SENT"
    assert p_body["requires_verification"] is True
    assert "wallet_balance" not in p_body
    assert "user" not in p_body

    # Verify DB has account initialized, 0 balance, and ZERO signup_bonus / Welcome Sign-up ledger entries
    conn = get_db_connection()
    try:
        u1 = conn.execute("SELECT id, nexus_coins FROM users WHERE email = 'newemail1@test.local'").fetchone()
        assert u1 is not None
        acc1_id = get_user_account_id_readonly(u1["id"], conn)
        assert acc1_id is not None
        assert get_account_balance_cents(acc1_id, conn) == 0
        txs = conn.execute(
            "SELECT * FROM ledger_entries WHERE credit_account_id = ? OR debit_account_id = ?",
            (acc1_id, acc1_id),
        ).fetchall()
        assert txs == []
    finally:
        conn.close()

    # Complete activation via /api/auth/verify-account -> returns 0.0 balance & 0 coins
    _, activation_code, _ = captured_otps[-1]
    res_act = client.post(
        "/api/auth/verify-account",
        json={
            "identifier": "newemail1@test.local",
            "code": activation_code,
            "challenge_id": p_body["challenge_id"],
        },
    )
    assert res_act.status_code == 200, res_act.text
    act_body = res_act.json()
    assert act_body["user"]["wallet_balance"] == 0.0
    assert act_body["user"]["nexus_coins"] == 0
    assert act_body["wallet"]["balance"] == 0.0

    # /api/auth/me & /api/wallet/transactions show 0.0 balance and zero transactions
    hdrs1 = {"Authorization": f"Bearer {act_body['token']}"}
    me1 = client.get("/api/auth/me", headers=hdrs1)
    assert me1.status_code == 200
    assert me1.json()["wallet"]["balance"] == 0.0
    tx1 = client.get("/api/wallet/transactions", headers=hdrs1)
    assert tx1.status_code == 200
    assert tx1.json() == []

    # 2. Pre-verified email registration with OTP supplied inline -> immediate SUCCESS has 0.0 balance (NOT 100.00)
    with mock.patch("app.main.dispatch_otp_code", side_effect=_mock_dispatch):
        otp_send = client.post(
            "/api/auth/otp/send",
            json={"identifier": "newemail2@test.local", "otp_type": "EMAIL"},
        )
    assert otp_send.status_code == 200, otp_send.text
    _, pre_code, _ = captured_otps[-1]

    res_pre = client.post(
        "/api/auth/register",
        json={
            "username": "NewEmailPlayer2",
            "email": "newemail2@test.local",
            "password": "StrongEmailPass!2026#",
            "phone_number": "+919876500002",
            "otp_code": pre_code,
            "challenge_id": otp_send.json()["challenge_id"],
        },
    )
    assert res_pre.status_code == 200, res_pre.text
    pre_body = res_pre.json()
    assert pre_body["status"] == "SUCCESS"
    assert pre_body["user"]["wallet_balance"] == 0.0
    assert pre_body["user"]["nexus_coins"] == 0
    assert pre_body["wallet"]["balance"] == 0.0
    assert "100.0" not in str(pre_body)

    conn = get_db_connection()
    try:
        bonus_rows = conn.execute(
            "SELECT * FROM ledger_entries WHERE description LIKE '%Welcome Sign-up%' OR idempotency_key LIKE 'signup_bonus_%'"
        ).fetchall()
        assert bonus_rows == []
    finally:
        conn.close()


def test_r5961_google_signup_suppresses_welcome_credit(isolated_r5961_sandbox):
    client = isolated_r5961_sandbox

    with mock.patch(
        "app.main.verify_google_id_token",
        return_value={"email": "newgoogle1@test.local", "sub": "google_sub_new_991"},
    ):
        res = client.post("/api/auth/google", json={"id_token": "mock_valid_google_jwt"})

    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "SUCCESS"
    assert body["user"]["wallet_balance"] == 0.0
    assert body["user"]["nexus_coins"] == 0
    assert body["wallet"]["balance"] == 0.0

    hdrs = {"Authorization": f"Bearer {body['token']}"}
    me = client.get("/api/auth/me", headers=hdrs)
    assert me.status_code == 200
    assert me.json()["wallet"]["balance"] == 0.0
    txs = client.get("/api/wallet/transactions", headers=hdrs)
    assert txs.status_code == 200
    assert txs.json() == []

    conn = get_db_connection()
    try:
        u = conn.execute("SELECT id FROM users WHERE email = 'newgoogle1@test.local'").fetchone()
        acc_id = get_user_account_id_readonly(u["id"], conn)
        assert acc_id is not None
        assert get_account_balance_cents(acc_id, conn) == 0
        bonus_rows = conn.execute(
            "SELECT * FROM ledger_entries WHERE description LIKE '%Welcome Sign-up%' OR idempotency_key LIKE 'signup_bonus_%'"
        ).fetchall()
        assert bonus_rows == []
    finally:
        conn.close()


def test_r5961_existing_user_balances_and_history_preserved(isolated_r5961_sandbox):
    client = isolated_r5961_sandbox

    # Existing email user preserves ₹250 balance and historical transaction
    login_res = client.post(
        "/api/auth/login",
        json={"username_or_email": "LegacyPlayerOne", "password": "LegacyStrongPass!2026"},
    )
    assert login_res.status_code == 200, login_res.text
    tok = login_res.json()["token"]
    hdrs = {"Authorization": f"Bearer {tok}"}

    me = client.get("/api/auth/me", headers=hdrs)
    assert me.status_code == 200
    assert me.json()["wallet"]["balance"] == 250.0

    tx = client.get("/api/wallet/transactions", headers=hdrs)
    assert tx.status_code == 200
    rows = tx.json()
    assert len(rows) == 1
    assert rows[0]["amount"] == 250.0
    assert rows[0]["description"] == "Legacy Historical Credit"

    # Existing Google user preserves ₹350 balance and historical transaction
    with mock.patch(
        "app.main.verify_google_id_token",
        return_value={"email": "legacygoogle@test.local", "sub": "legacy_google_sub_1"},
    ):
        g_res = client.post("/api/auth/google", json={"id_token": "mock_legacy_google_jwt"})
    assert g_res.status_code == 200, g_res.text
    g_body = g_res.json()
    assert g_body["user"]["wallet_balance"] == 350.0
    assert g_body["wallet"]["balance"] == 350.0

    g_tx = client.get("/api/wallet/transactions", headers={"Authorization": f"Bearer {g_body['token']}"})
    assert g_tx.status_code == 200
    assert len(g_tx.json()) == 1
    assert g_tx.json()[0]["amount"] == 350.0
    assert g_tx.json()[0]["description"] == "Legacy Google Historical Credit"


def test_r5961_financial_lock_and_503_compliance_invariants_preserved(isolated_r5961_sandbox):
    client = isolated_r5961_sandbox
    assert config.FINANCIAL_TRANSACTIONS_ACTIVE is False
    assert config.is_financial_transactions_active() is False
    assert config.FINANCIAL_LOCKED_DETAIL == EXPECTED_LOCK_DETAIL

    token = create_jwt_token({"sub": "legacy_user_1", "username": "LegacyPlayerOne", "role": "PLAYER", "token_version": 1})
    hdrs = {"Authorization": f"Bearer {token}"}

    for method, path, payload in (
        ("POST", "/api/wallet/deposit", {"amount": 100.0, "idempotency_key": "r5961_dep_1", "payment_method": "RAZORPAY_UPI"}),
        ("POST", "/api/wallet/buy-coins", {"package_id": "pack_starter", "amount": 49.0, "coins": 500, "idempotency_key": "r5961_coins_1"}),
        ("POST", "/api/wallet/withdraw", {"amount": 100.0, "payout_method": "RAZORPAY_UPI", "payout_destination": "test@upi", "two_factor_code": "123456", "idempotency_key": "r5961_wd_1"}),
        ("POST", "/api/payments/create-order", {"amount": 100.0, "purpose": "WALLET_TOPUP", "payment_method": "UPI_INTENT"}),
    ):
        res = client.request(method, path, json=payload, headers=hdrs)
        assert res.status_code == 503
        assert res.json()["detail"] == EXPECTED_LOCK_DETAIL


def test_r5961_frontend_wallet_presentation_reflects_api_without_fabricated_100():
    src_js = REPO_ROOT / "static" / "js" / "app.js"
    dist_js = REPO_ROOT / "dist" / "static" / "js" / "app.js"
    assert src_js.read_bytes() == dist_js.read_bytes()
    assert hashlib.sha256(src_js.read_bytes()).hexdigest() == hashlib.sha256(dist_js.read_bytes()).hexdigest()

    res = _run_node_harness(
        """
        ensureEl('auth-actions', 'div');
        ensureEl('user-profile', 'div');
        const headerBal = ensureEl('header-wallet-balance', 'span');
        const drawerBal = ensureEl('drawer-wallet-balance', 'span');
        const modalBal = ensureEl('modal-wallet-balance', 'span');
        const accBal = ensureEl('account-vault-balance', 'p');
        const rechargeBal = ensureEl('recharge-vault-balance-val', 'span');
        const tbody = ensureEl('transaction-tbody', 'tbody');

        ensureEl('reg-new-username', 'input').value = 'FreshGamer1';
        ensureEl('reg-new-email', 'input').value = 'fresh1@test.local';
        ensureEl('reg-new-mobile', 'input').value = '+919999000011';
        ensureEl('reg-new-pass', 'input').value = 'StrongTestPass!2026';
        ensureEl('reg-new-confirm-pass', 'input').value = 'StrongTestPass!2026';

        // 1) Pre-verified registration API returns wallet_balance 0.0 -> renders ₹0, NOT ₹100
        setFetch(async (url) => {
            if (url.includes('/api/auth/register')) {
                return {
                    ok: true,
                    status: 200,
                    headers: new Headers({ 'content-type': 'application/json' }),
                    json: async () => ({
                        status: 'SUCCESS',
                        token: 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJuZXcxIn0.sig',
                        user: { id: 'new1', username: 'FreshGamer1', role: 'PLAYER', nexus_coins: 0, wallet_balance: 0.0 },
                        wallet: { balance: 0.0, currency: 'INR', financial_transactions_active: false },
                    }),
                };
            }
            if (url.includes('/api/wallet/transactions')) {
                return { ok: true, status: 200, headers: new Headers({ 'content-type': 'application/json' }), json: async () => ([]) };
            }
            if (url.includes('/api/auth/me')) {
                return {
                    ok: true,
                    status: 200,
                    headers: new Headers({ 'content-type': 'application/json' }),
                    json: async () => ({
                        user: { id: 'new1', username: 'FreshGamer1', role: 'PLAYER', nexus_coins: 0 },
                        wallet: { balance: 0.0, currency: 'INR' },
                    }),
                };
            }
            return { ok: true, status: 200, headers: new Headers({ 'content-type': 'application/json' }), json: async () => ({}) };
        });

        await handleRegisterWithOTP({ preventDefault() {} });
        await new Promise(r => setTimeout(r, 20));
        const afterRegHeader = headerBal.innerText;
        const afterRegModal = rechargeBal.innerText;
        const afterRegAcc = accBal.innerText;
        const afterRegTxHtml = tbody.innerHTML;

        // 2) If server omits wallet_balance & wallet.balance, frontend must NOT invent ₹100 or ₹0
        applyAuthWalletBalanceState({ user: { id: 'partial1', username: 'PartialUser', role: 'PLAYER' } });
        state.user = { id: 'partial1', username: 'PartialUser', role: 'PLAYER' };
        updateHeaderProfile();
        populateGamerAccountInfo();
        const omittedStatus = state.walletBalanceStatus;
        const omittedHeader = headerBal.innerText;
        const omittedModal = rechargeBal.innerText;

        // 3) Existing user historical ₹250 balance & transaction renders accurately
        setFetch(async (url) => {
            if (url.includes('/api/wallet/transactions')) {
                return {
                    ok: true,
                    status: 200,
                    headers: new Headers({ 'content-type': 'application/json' }),
                    json: async () => ([{
                        id: 'tx_leg_1',
                        idempotency_key: 'legacy_hist_tx_1',
                        type: 'CREDIT',
                        amount: 250.0,
                        description: 'Legacy Historical Credit',
                        created_at: '2026-10-01T00:00:00Z',
                    }]),
                };
            }
            return { ok: true, status: 200, headers: new Headers({ 'content-type': 'application/json' }), json: async () => ({}) };
        });
        state.token = 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJsZWcxIn0.sig';
        state.user = { id: 'legacy_user_1', username: 'LegacyPlayerOne', role: 'PLAYER', nexus_coins: 50, wallet_balance: 250.0 };
        applyAuthWalletBalanceState({ user: state.user, wallet: { balance: 250.0 } });
        updateHeaderProfile();
        populateGamerAccountInfo();
        await loadTransactions();
        const legacyHeader = headerBal.innerText;
        const legacyTxRows = (tbody.children || []).map(r => r.innerHTML);

        __emitResult({
            afterRegHeader,
            afterRegModal,
            afterRegAcc,
            afterRegTxHtml,
            omittedStatus,
            omittedHeader,
            omittedModal,
            legacyHeader,
            legacyTxRows,
        });
        """
    )

    assert res["afterRegHeader"] == "₹0"
    assert res["afterRegModal"] == "₹ 0"
    assert res["afterRegAcc"] == "₹0"
    assert "No transactions recorded for this account." in res["afterRegTxHtml"]
    assert "₹100" not in res["afterRegTxHtml"]
    assert "Welcome Sign-up" not in res["afterRegTxHtml"]

    assert res["omittedStatus"] == "unavailable"
    assert res["omittedHeader"] == "Unavailable"
    assert res["omittedModal"] == "Unavailable"

    assert res["legacyHeader"] == "₹250"
    legacy_joined = "\n".join(res["legacyTxRows"])
    assert "Legacy Historical Credit" in legacy_joined
    assert "+₹250" in legacy_joined
