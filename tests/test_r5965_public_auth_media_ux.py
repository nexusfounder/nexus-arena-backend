import hashlib
import os
import sys
import uuid
from pathlib import Path
from unittest import mock

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("NEXUS_ISOLATED_TEST_MODE", "true")
os.environ.setdefault("NEXUS_DISABLE_CLOUD_SYNC", "true")
os.environ.setdefault("NEXUS_DISABLE_CLOUD_RESTORE", "true")
os.environ.setdefault("NEXUS_SECRET_KEY", "r5965_isolated_test_secret_key_min_32_bytes_ok")

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import app.config as config
import app.database as database
import app.main as main_mod
from app.database import init_db
from app.security import clear_rate_limits, create_jwt_token, hash_password
from tests.test_r5918b_qr_and_locked_ux import _run_node_harness

CANONICAL_DB_PATH = (REPO_ROOT / "data" / "nexus_arena.db").resolve()


@pytest.fixture(scope="module", autouse=True)
def isolated_r5965_sandbox(tmp_path_factory):
    live_cfg = sys.modules.get("app.config", config)
    live_db = sys.modules.get("app.database", database)
    live_main = sys.modules.get("app.main", main_mod)

    test_db_path = (tmp_path_factory.mktemp("r5965_sandbox") / "test_r5965_isolated.db").resolve()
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

    try:
        yield test_db_path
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


def test_ux01_backend_guest_pass_and_authenticated_link_flow():
    """UX-01 backend: /api/auth/guest issues JWT, and guest link endpoints enforce Bearer auth and upgrade cleanly."""
    with TestClient(main_mod.app) as client:
        guest_res = client.post("/api/auth/guest")
        assert guest_res.status_code == 200
        guest_data = guest_res.json()
        assert guest_data["status"] == "SUCCESS"
        guest_token = guest_data.get("token") or ""
        assert len(guest_token.split(".")) == 3
        assert guest_data["user"]["role"] == "GUEST"
        assert guest_data["user"]["is_guest"] is True
        assert guest_data["user"]["wallet_balance"] == 0.0

        target_email = f"linked_{uuid.uuid4().hex[:8]}@example.com"
        target_user = f"Linked_{uuid.uuid4().hex[:6]}"

        # Unauthenticated calls must be rejected (401/403)
        unauth_otp = client.post("/api/auth/link-guest/otp/send", json={"email": target_email})
        assert unauth_otp.status_code in (401, 403)

        unauth_link = client.post(
            "/api/auth/link-guest",
            json={
                "new_username": target_user,
                "email": target_email,
                "password": "LinkPass!99",
                "otp_code": "123456",
                "challenge_id": str(uuid.uuid4()),
            },
        )
        assert unauth_link.status_code in (401, 403)

        captured = {}

        async def _capture_otp(identifier, code, channel="EMAIL"):
            captured["identifier"] = identifier
            captured["code"] = code
            captured["channel"] = channel
            return {"success": True}

        auth_headers = {"Authorization": f"Bearer {guest_token}"}
        with mock.patch.object(main_mod, "dispatch_otp_code", side_effect=_capture_otp):
            send_res = client.post(
                "/api/auth/link-guest/otp/send",
                json={"email": target_email},
                headers=auth_headers,
            )
        assert send_res.status_code == 200
        send_data = send_res.json()
        challenge_id = send_data["challenge_id"]
        assert captured.get("code")
        assert captured.get("identifier") == target_email.lower()

        link_res = client.post(
            "/api/auth/link-guest",
            json={
                "new_username": target_user,
                "email": target_email,
                "password": "LinkPass!99",
                "phone_number": "+919876543210",
                "otp_code": captured["code"],
                "challenge_id": challenge_id,
            },
            headers=auth_headers,
        )
        assert link_res.status_code == 200
        link_data = link_res.json()
        assert link_data["status"] == "SUCCESS"

        me_res = client.get("/api/auth/me", headers=auth_headers)
        assert me_res.status_code == 200
        me_data = me_res.json()
        assert me_data["user"]["role"] == "PLAYER"
        assert me_data["user"]["username"] == target_user


def test_ux01_frontend_guest_pass_jwt_and_fail_closed_behavior():
    """UX-01 frontend: Landing & modal guest entry obtain server JWT and fail closed without creating client-only guests."""
    result = _run_node_harness(
        """
        const toasts = [];
        const origShowToast = showToast;
        showToast = (msg, type) => { toasts.push({ msg: String(msg || ''), type }); return origShowToast(msg, type); };

        let enterCalls = 0;
        let switchedTab = null;
        enterArenaApp = () => { enterCalls++; };
        switchTab = (t) => { switchedTab = t; };
        const origCloseModal = closeModal;
        const closedModals = [];
        closeModal = (id) => { closedModals.push(id); return origCloseModal(id); };

        // 1) Landing Guest Pass success stores JWT and guest user cleanly
        setFetch(async (url, opts) => {
            if (url.includes('/api/auth/guest')) {
                return {
                    ok: true,
                    status: 200,
                    headers: new Headers({ 'content-type': 'application/json' }),
                    json: async () => ({
                        status: 'SUCCESS',
                        token: 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJnMSJ9.sig',
                        user: { id: 'g_srv_1', username: 'Guest_7711', role: 'GUEST', is_guest: true, wallet_balance: 0.0, nexus_coins: 0, elo_rating: 1000, rank_tier: 'BRONZE_RECRUIT', daily_streak: 1, referral_code: 'GUEST_7711' }
                    })
                };
            }
            return { ok: false, status: 404, headers: new Headers({ 'content-type': 'application/json' }), json: async () => ({}) };
        });

        await handleLandingPlayAsGuest();
        const landingOkState = {
            token: state.token,
            storedToken: localStorage.getItem('nexus_token'),
            isGuest: !!(state.user && state.user.is_guest),
            userId: state.user && state.user.id,
            walletBalance: state.walletBalance,
            walletStatus: state.walletBalanceStatus,
            enterCalls,
            lastToast: toasts[toasts.length - 1],
        };

        // Reset session before fail-closed checks
        state.user = null;
        state.token = null;
        localStorage.clear();
        sessionStorage.clear();

        // 2) HTTP 503 failure must fail closed without fake local guest
        setFetch(async () => ({
            ok: false,
            status: 503,
            headers: new Headers({ 'content-type': 'application/json' }),
            json: async () => ({ detail: 'Guest provisioning offline' })
        }));
        await handleLandingPlayAsGuest();
        const landing503State = {
            user: state.user,
            token: state.token,
            storedUser: localStorage.getItem('nexus_user'),
            storedToken: localStorage.getItem('nexus_token'),
            lastToast: toasts[toasts.length - 1],
        };

        // 3) Network rejection on modal guest entry must also fail closed
        setFetch(async () => { throw new Error('network down'); });
        await handlePlayAsGuest();
        const modalNetErrState = {
            user: state.user,
            token: state.token,
            storedUser: localStorage.getItem('nexus_user'),
            lastToast: toasts[toasts.length - 1],
        };

        // 4) Modal Guest Pass success clears gatekeeper and stores JWT
        const loginModal = ensureEl('modal-login', 'div');
        loginModal.dataset.gatekeeper = 'true';
        const closeBtn = ensureEl('modal-login-close-btn', 'button');
        closeBtn.style.display = 'none';
        setFetch(async () => ({
            ok: true,
            status: 200,
            headers: new Headers({ 'content-type': 'application/json' }),
            json: async () => ({
                status: 'SUCCESS',
                token: 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJnMiJ9.sig',
                user: { id: 'g_srv_2', username: 'Guest_8822', role: 'GUEST', is_guest: true, wallet_balance: 0.0, nexus_coins: 0 }
            })
        }));
        await handlePlayAsGuest();
        const modalOkState = {
            token: state.token,
            storedToken: localStorage.getItem('nexus_token'),
            userId: state.user && state.user.id,
            gatekeeperCleared: !loginModal.dataset.gatekeeper,
            closedModals: [...closedModals],
            switchedTab,
            enterCalls,
            lastToast: toasts[toasts.length - 1],
        };

        __emitResult({ landingOkState, landing503State, modalNetErrState, modalOkState, fetchLog });
        """
    )

    landing_ok = result["landingOkState"]
    assert landing_ok["token"] == "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJnMSJ9.sig"
    assert landing_ok["storedToken"] == landing_ok["token"]
    assert landing_ok["isGuest"] is True
    assert landing_ok["userId"] == "g_srv_1"
    assert landing_ok["walletBalance"] == 0
    assert landing_ok["walletStatus"] == "verified"
    assert landing_ok["enterCalls"] == 1
    assert landing_ok["lastToast"]["type"] == "success"

    landing_503 = result["landing503State"]
    assert landing_503["user"] is None
    assert landing_503["token"] is None
    assert landing_503["storedUser"] is None
    assert landing_503["storedToken"] is None
    assert landing_503["lastToast"]["type"] == "error"

    modal_err = result["modalNetErrState"]
    assert modal_err["user"] is None
    assert modal_err["token"] is None
    assert modal_err["storedUser"] is None
    assert modal_err["lastToast"]["type"] == "error"

    modal_ok = result["modalOkState"]
    assert modal_ok["token"] == "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJnMiJ9.sig"
    assert modal_ok["storedToken"] == modal_ok["token"]
    assert modal_ok["userId"] == "g_srv_2"
    assert modal_ok["gatekeeperCleared"] is True
    assert "modal-login" in modal_ok["closedModals"]
    assert modal_ok["switchedTab"] == "tournaments"
    assert modal_ok["enterCalls"] == 2
    assert modal_ok["lastToast"]["type"] == "success"


def test_ux01_frontend_link_guest_sends_bearer_and_handles_http_errors():
    """UX-01 frontend: handleLinkGuestAccount attaches Bearer JWT to both OTP & link calls and handles 401/403/5xx/network errors."""
    result = _run_node_harness(
        """
        const toasts = [];
        const origShowToast = showToast;
        showToast = (msg, type) => { toasts.push({ msg: String(msg || ''), type }); return origShowToast(msg, type); };
        const closedModals = [];
        const origCloseModal = closeModal;
        closeModal = (id) => { closedModals.push(id); return origCloseModal(id); };
        updateHeaderProfile = () => {};

        ensureEl('link-gamer-tag', 'input').value = 'ProPlayer99';
        ensureEl('link-mobile', 'input').value = '+919900001122';
        ensureEl('link-email', 'input').value = 'pro99@example.com';
        ensureEl('link-password', 'input').value = 'LinkStrong!99';
        ensureEl('link-confirm-password', 'input').value = 'LinkStrong!99';

        // 1) Missing token must abort before making any network calls
        state.user = { id: 'g1', username: 'Guest_1', role: 'GUEST', is_guest: true };
        state.token = null;
        await handleLinkGuestAccount({ preventDefault() {} });
        const missingTokenFetchCount = fetchLog.length;
        const missingTokenToast = toasts[toasts.length - 1];

        // Seed valid guest JWT
        const guestJwt = 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJnX2xpbmsifQ.sig';
        state.token = guestJwt;
        localStorage.setItem('nexus_token', guestJwt);

        // 2) HTTP 401 on /api/auth/link-guest/otp/send triggers auth expiry handling and stops
        setFetch(async () => ({
            ok: false,
            status: 401,
            headers: new Headers({ 'content-type': 'application/json' }),
            json: async () => ({ detail: 'Token expired' })
        }));
        await handleLinkGuestAccount({ preventDefault() {} });
        const otp401Toast = toasts[toasts.length - 1];

        // Re-seed valid guest JWT for subsequent 403/500/network/success verification
        state.user = { id: 'g1', username: 'Guest_1', role: 'GUEST', is_guest: true };
        state.token = guestJwt;
        localStorage.setItem('nexus_token', guestJwt);

        // 3) Valid OTP send attaches Bearer header
        const calls = [];
        setFetch(async (url, opts) => {
            calls.push({ url, headers: opts && opts.headers ? { ...opts.headers } : {}, body: opts && opts.body ? JSON.parse(opts.body) : null });
            if (url.includes('/api/auth/link-guest/otp/send')) {
                return {
                    ok: true,
                    status: 200,
                    headers: new Headers({ 'content-type': 'application/json' }),
                    json: async () => ({ status: 'SUCCESS', challenge_id: 'cid-guest-123' })
                };
            }
            if (url.includes('/api/auth/link-guest')) {
                return {
                    ok: false,
                    status: 403,
                    headers: new Headers({ 'content-type': 'application/json' }),
                    json: async () => ({ detail: 'Guest forbidden' })
                };
            }
            return { ok: false, status: 500, headers: new Headers({ 'content-type': 'application/json' }), json: async () => ({}) };
        });

        await handleLinkGuestAccount({ preventDefault() {} });
        const otpInput = ensureEl('link-otp-code', 'input');
        otpInput.value = '654321';

        // 4) Link step HTTP 403 keeps user as guest & modal open
        await handleLinkGuestAccount({ preventDefault() {} });
        const link403State = {
            stillGuest: !!(state.user && state.user.is_guest),
            closedCount: closedModals.length,
            lastToast: toasts[toasts.length - 1],
        };

        // 5) Link step HTTP 500 and network failure both fail closed without closing modal
        setFetch(async () => ({
            ok: false,
            status: 500,
            headers: new Headers({ 'content-type': 'application/json' }),
            json: async () => ({ detail: 'Server overloaded' })
        }));
        await handleLinkGuestAccount({ preventDefault() {} });
        const link500Toast = toasts[toasts.length - 1];

        setFetch(async () => { throw new Error('offline'); });
        await handleLinkGuestAccount({ preventDefault() {} });
        const linkNetToast = toasts[toasts.length - 1];

        // 6) Successful link upgrade preserves token and transitions user to PLAYER
        setFetch(async (url, opts) => {
            calls.push({ url, headers: opts && opts.headers ? { ...opts.headers } : {}, body: opts && opts.body ? JSON.parse(opts.body) : null });
            return {
                ok: true,
                status: 200,
                headers: new Headers({ 'content-type': 'application/json' }),
                json: async () => ({
                    status: 'SUCCESS',
                    user: { id: 'g1', username: 'ProPlayer99', email: 'pro99@example.com', role: 'PLAYER', is_guest: false }
                })
            };
        });
        await handleLinkGuestAccount({ preventDefault() {} });
        const linkOkState = {
            role: state.user && state.user.role,
            isGuest: state.user && state.user.is_guest,
            username: state.user && state.user.username,
            tokenPreserved: state.token === guestJwt && localStorage.getItem('nexus_token') === guestJwt,
            closedModals: [...closedModals],
            lastToast: toasts[toasts.length - 1],
            calls,
        };

        __emitResult({ missingTokenFetchCount, missingTokenToast, otp401Toast, link403State, link500Toast, linkNetToast, linkOkState });
        """
    )

    assert result["missingTokenFetchCount"] == 0
    assert result["missingTokenToast"]["type"] == "error"
    assert result["otp401Toast"]["type"] == "error"
    assert "expired" in result["otp401Toast"]["msg"].lower()

    assert result["link403State"]["stillGuest"] is True
    assert result["link403State"]["closedCount"] == 0
    assert result["link403State"]["lastToast"]["type"] == "error"
    assert result["link500Toast"]["type"] == "error"
    assert result["linkNetToast"]["type"] == "error"

    ok = result["linkOkState"]
    assert ok["role"] == "PLAYER"
    assert ok["isGuest"] is False
    assert ok["username"] == "ProPlayer99"
    assert ok["tokenPreserved"] is True
    assert "modal-link-account" in ok["closedModals"]
    assert ok["lastToast"]["type"] == "success"

    otp_call = next(c for c in ok["calls"] if c["url"].endswith("/api/auth/link-guest/otp/send"))
    link_calls = [c for c in ok["calls"] if c["url"].endswith("/api/auth/link-guest")]
    assert otp_call["headers"].get("Authorization") == "Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJnX2xpbmsifQ.sig"
    assert all(c["headers"].get("Authorization") == "Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJnX2xpbmsifQ.sig" for c in link_calls)
    assert link_calls[-1]["body"]["challenge_id"] == "cid-guest-123"


def test_ux02_password_policy_consistency_and_challenge_binding():
    """UX-02: Landing/modal password rules consistently enforce >=6 chars, remove stale 12+ strings, and send challenge_id on register."""
    # Mirror parity and landing HTML verification
    tpl_path = REPO_ROOT / "templates" / "index.html"
    root_html_path = REPO_ROOT / "nexus_gaming_arena.html"
    dist_html_path = REPO_ROOT / "dist" / "index.html"
    src_js_path = REPO_ROOT / "static" / "js" / "app.js"
    dist_js_path = REPO_ROOT / "dist" / "static" / "js" / "app.js"

    tpl_bytes = tpl_path.read_bytes()
    assert root_html_path.read_bytes() == tpl_bytes
    assert dist_html_path.read_bytes() == tpl_bytes
    assert hashlib.sha256(src_js_path.read_bytes()).hexdigest() == hashlib.sha256(dist_js_path.read_bytes()).hexdigest()

    tpl_text = tpl_bytes.decode("utf-8")
    assert 'id="landing-reg-pass"' in tpl_text
    assert 'id="landing-reg-req-len"' in tpl_text
    assert '8+ Chars' not in tpl_text
    assert 'id="landing-reg-req-len" class="flex items-center gap-1"><i class="fa-regular fa-circle text-[8px]"></i> <span>6+ Characters</span>' in tpl_text

    # No dead lines after return in handleRegisterWithOTP
    js_text = src_js_path.read_text(encoding="utf-8")
    reg_fn_start = js_text.index("async function handleRegisterWithOTP(")
    reg_fn_end = js_text.index("function openAccountVerificationModal(", reg_fn_start)
    reg_fn_body = js_text[reg_fn_start:reg_fn_end]
    assert 'return;\n    const lm = document.getElementById("modal-login");' not in reg_fn_body

    # Frontend Node VM checks
    result = _run_node_harness(
        """
        const toasts = [];
        const origShowToast = showToast;
        showToast = (msg, type) => { toasts.push({ msg: String(msg || ''), type }); return origShowToast(msg, type); };
        setAuthInlineStatus = () => {};
        enterArenaApp = () => {};
        updateHeaderProfile = () => {};
        populateGamerAccountInfo = () => {};
        loadTransactions = () => {};
        switchTab = () => {};

        const s5 = evaluatePasswordStrength('Ab1!x');
        const s6 = evaluatePasswordStrength('Ab1!xy');

        // Landing signup: 5-char fails client-side, 6-char reaches /api/auth/register
        const postedPayloads = [];
        setFetch(async (url, opts) => {
            postedPayloads.push({ url, body: JSON.parse(opts.body) });
            return {
                ok: true,
                status: 200,
                headers: new Headers({ 'content-type': 'application/json' }),
                json: async () => ({
                    status: 'VERIFICATION_SENT',
                    requires_verification: true,
                    challenge_id: 'cid-verify-next',
                    message: 'OTP sent'
                })
            };
        });

        ensureEl('landing-reg-username', 'input').value = 'LandingTester';
        ensureEl('landing-reg-mobile', 'input').value = '+919911223344';
        ensureEl('landing-reg-email', 'input').value = 'land@example.com';
        ensureEl('landing-reg-pass', 'input').value = 'Pass5';
        ensureEl('landing-reg-confirm-pass', 'input').value = 'Pass5';
        await handleLandingRegister({ preventDefault() {} });
        const countAfter5 = postedPayloads.length;

        ensureEl('landing-reg-pass', 'input').value = 'Pass6!';
        ensureEl('landing-reg-confirm-pass', 'input').value = 'Pass6!';
        await handleLandingRegister({ preventDefault() {} });
        const countAfter6 = postedPayloads.length;

        // Modal registration with verified OTP + challenge_id binding
        currentRegChallengeId = 'cid-reg-987';
        isRegOTPVerified = true;
        ensureEl('reg-new-username', 'input').value = 'ModalTester';
        ensureEl('reg-new-mobile', 'input').value = '+919911223355';
        ensureEl('reg-new-email', 'input').value = 'modalreg@example.com';
        ensureEl('reg-new-pass', 'input').value = 'Pass6!';
        ensureEl('reg-new-confirm-pass', 'input').value = 'Pass6!';
        ensureEl('reg-otp-code', 'input').value = '778899';

        setFetch(async (url, opts) => {
            postedPayloads.push({ url, body: JSON.parse(opts.body) });
            return {
                ok: true,
                status: 200,
                headers: new Headers({ 'content-type': 'application/json' }),
                json: async () => ({
                    status: 'SUCCESS',
                    token: 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJyMSJ9.sig',
                    user: { id: 'r1', username: 'ModalTester', role: 'PLAYER', nexus_coins: 0, wallet_balance: 0.0 },
                    wallet: { balance: 0.0, currency: 'INR', financial_transactions_active: false }
                })
            };
        });
        await handleRegisterWithOTP({ preventDefault() {} });

        __emitResult({
            s5,
            s6,
            countAfter5,
            countAfter6,
            postedPayloads,
            challengeResetAfterSuccess: currentRegChallengeId,
            verifiedResetAfterSuccess: isRegOTPVerified,
        });
        """
    )

    assert result["s5"]["meetsLength"] is False
    assert "At least 6 characters" in result["s5"]["missingRequirements"]
    assert "At least 12 characters" not in result["s5"]["missingRequirements"]

    assert result["s6"]["meetsLength"] is True
    assert result["s6"]["activeBars"] == 4
    assert result["s6"]["scoreText"] == "100%"
    assert "12+" not in result["s6"]["label"]

    assert result["countAfter5"] == 0
    assert result["countAfter6"] == 1
    assert len(result["postedPayloads"]) == 2
    modal_payload = result["postedPayloads"][1]["body"]
    assert modal_payload["password"] == "Pass6!"
    assert modal_payload["otp_code"] == "778899"
    assert modal_payload["challenge_id"] == "cid-reg-987"
    assert result["challengeResetAfterSuccess"] == ""
    assert result["verifiedResetAfterSuccess"] is False

    # Backend registration OTP + challenge_id binding verification with a 6-character password
    with TestClient(main_mod.app) as client:
        reg_email = f"sixchar_{uuid.uuid4().hex[:8]}@example.com"
        reg_user = f"SixChar_{uuid.uuid4().hex[:6]}"
        captured = {}

        async def _capture_reg_otp(identifier, code, channel="EMAIL"):
            captured["code"] = code
            return {"success": True}

        with mock.patch.object(main_mod, "dispatch_otp_code", side_effect=_capture_reg_otp):
            otp_res = client.post(
                "/api/auth/otp/send",
                json={"identifier": reg_email, "otp_type": "EMAIL"},
            )
        assert otp_res.status_code == 200
        reg_cid = otp_res.json()["challenge_id"]

        # Mismatched challenge_id must NOT pre-verify or activate immediately
        bad_reg = client.post(
            "/api/auth/register",
            json={
                "username": f"BadCid_{uuid.uuid4().hex[:6]}",
                "email": f"badcid_{uuid.uuid4().hex[:8]}@example.com",
                "password": "Px9!ab",
                "phone_number": "+919876543218",
                "otp_code": captured["code"],
                "challenge_id": str(uuid.uuid4()),
            },
        )
        assert bad_reg.status_code == 200
        bad_data = bad_reg.json()
        assert bad_data["status"] == "VERIFICATION_SENT"
        assert bad_data.get("requires_verification") is True
        assert not bad_data.get("token")

        # Valid 6-char password + matching challenge_id pre-verifies and activates immediately
        with mock.patch.object(main_mod, "dispatch_otp_code", side_effect=_capture_reg_otp):
            good_reg = client.post(
                "/api/auth/register",
                json={
                    "username": reg_user,
                    "email": reg_email,
                    "password": "Px9!ab",
                    "phone_number": "+919876543219",
                    "otp_code": captured["code"],
                    "challenge_id": reg_cid,
                },
            )
        assert good_reg.status_code == 200
        good_data = good_reg.json()
        assert good_data["status"] == "SUCCESS"
        assert good_data.get("token")


def test_ux05_clip_upload_auth_guards_and_error_handling():
    """UX-05: Clip upload blocks visitors & guests, sends Bearer JWT, disables in-flight submit, and surfaces 401/403/413/5xx/network errors without closing modal."""
    result = _run_node_harness(
        """
        const toasts = [];
        const origShowToast = showToast;
        showToast = (msg, type) => { toasts.push({ msg: String(msg || ''), type }); return origShowToast(msg, type); };
        const openedModals = [];
        const closedModals = [];
        let loginModalOpened = 0;
        let linkModalOpened = 0;
        let loadVideosCalled = 0;

        openModal = (id) => { openedModals.push(id); };
        closeModal = (id) => { closedModals.push(id); };
        openLoginModal = () => { loginModalOpened++; };
        openLinkAccountModal = () => { linkModalOpened++; };
        loadVideos = () => { loadVideosCalled++; };

        ensureEl('new-c-title', 'input').value = 'Clutch 1v4';
        ensureEl('new-c-url', 'input').value = 'https://example.com/clip.mp4';

        const submitBtn = { disabled: false, innerHTML: 'Publish Clip' };
        const fakeEvent = {
            preventDefault() {},
            target: {
                querySelector(sel) {
                    return sel === 'button[type="submit"]' ? submitBtn : null;
                }
            }
        };

        // 1) Visitor blocked cleanly
        state.user = null;
        state.token = null;
        openUploadClipModal();
        await handleUploadClip(fakeEvent);
        const visitorState = {
            openedUploadModal: openedModals.includes('modal-upload-clip'),
            loginModalOpened,
            fetchCount: fetchLog.length,
            lastToast: toasts[toasts.length - 1],
        };

        // 2) Guest blocked & guided to Link Account
        state.user = { id: 'g1', username: 'Guest_1', role: 'GUEST', is_guest: true };
        state.token = 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJnIn0.sig';
        openUploadClipModal();
        await handleUploadClip(fakeEvent);
        const guestState = {
            openedUploadModal: openedModals.includes('modal-upload-clip'),
            linkModalOpened,
            fetchCount: fetchLog.length,
            lastToast: toasts[toasts.length - 1],
        };

        // 3) Authenticated PLAYER passes gate & sends Bearer header
        const playerJwt = 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJwMSJ9.sig';
        state.user = { id: 'p1', username: 'ClipMaster', role: 'PLAYER', is_guest: false };
        state.token = playerJwt;
        openUploadClipModal();
        const playerModalOpened = openedModals.includes('modal-upload-clip');

        const errOutcomes = [];
        for (const errCase of [
            { kind: 'http', status: 401, detail: 'Expired token' },
            { kind: 'http', status: 403, detail: 'Forbidden upload' },
            { kind: 'http', status: 413, detail: 'Payload Too Large' },
            { kind: 'http', status: 500, detail: 'Internal error' },
            { kind: 'net' }
        ]) {
            state.user = { id: 'p1', username: 'ClipMaster', role: 'PLAYER', is_guest: false };
            state.token = playerJwt;
            let disabledDuringFetch = false;
            setFetch(async () => {
                disabledDuringFetch = submitBtn.disabled;
                if (errCase.kind === 'net') throw new Error('network failed');
                return {
                    ok: false,
                    status: errCase.status,
                    headers: new Headers({ 'content-type': 'application/json' }),
                    json: async () => ({ detail: errCase.detail })
                };
            });
            await handleUploadClip(fakeEvent);
            errOutcomes.push({
                label: errCase.kind === 'http' ? String(errCase.status) : 'net',
                disabledDuringFetch,
                restoredAfter: submitBtn.disabled === false && submitBtn.innerHTML === 'Publish Clip',
                modalClosed: closedModals.includes('modal-upload-clip'),
                toastType: toasts[toasts.length - 1].type,
                toastMsg: toasts[toasts.length - 1].msg,
            });
        }

        // 4) HTTP 200 closes modal, calls loadVideos, and emits success toast
        state.user = { id: 'p1', username: 'ClipMaster', role: 'PLAYER', is_guest: false };
        state.token = playerJwt;
        let authHeaderSent = null;
        setFetch(async (url, opts) => {
            authHeaderSent = opts && opts.headers ? opts.headers['Authorization'] : null;
            return {
                ok: true,
                status: 200,
                headers: new Headers({ 'content-type': 'application/json' }),
                json: async () => ({ status: 'SUCCESS', id: 'vid_1' })
            };
        });
        await handleUploadClip(fakeEvent);

        __emitResult({
            visitorState,
            guestState,
            playerModalOpened,
            errOutcomes,
            authHeaderSent,
            playerJwt,
            closedAfterOk: closedModals.includes('modal-upload-clip'),
            loadVideosCalled,
            okToast: toasts[toasts.length - 1],
        });
        """
    )

    assert result["visitorState"]["openedUploadModal"] is False
    assert result["visitorState"]["loginModalOpened"] == 2
    assert result["visitorState"]["fetchCount"] == 0
    assert result["visitorState"]["lastToast"]["type"] == "error"

    assert result["guestState"]["openedUploadModal"] is False
    assert result["guestState"]["linkModalOpened"] == 2
    assert result["guestState"]["fetchCount"] == 0
    assert result["guestState"]["lastToast"]["type"] == "error"

    assert result["playerModalOpened"] is True
    assert len(result["errOutcomes"]) == 5
    for item in result["errOutcomes"]:
        assert item["disabledDuringFetch"] is True
        assert item["restoredAfter"] is True
        assert item["modalClosed"] is False
        assert item["toastType"] == "error"
        assert "published to feed" not in item["toastMsg"].lower()

    assert result["authHeaderSent"] == f"Bearer {result['playerJwt']}"
    assert result["closedAfterOk"] is True
    assert result["loadVideosCalled"] == 1
    assert result["okToast"]["type"] == "success"

    # Verify backend /api/videos rejects unauthenticated and accepts authenticated player
    with TestClient(main_mod.app) as client:
        unauth_vid = client.post(
            "/api/videos",
            json={"title": "Unauth Clip", "game_id": "valorant", "video_url": "https://example.com/a.mp4"},
        )
        assert unauth_vid.status_code in (401, 403)

        player_id = f"clip_user_{uuid.uuid4().hex[:6]}"
        main_conn = database.get_db_connection()
        try:
            main_conn.execute(
                """
                INSERT INTO users (id, username, email, password_hash, role, status, nexus_coins, token_version, created_at)
                VALUES (?, ?, ?, ?, 'PLAYER', 'ACTIVE', 0, 1, datetime('now'))
                """,
                (player_id, player_id, f"{player_id}@example.com", hash_password("ClipPass!99")),
            )
            main_conn.commit()
        finally:
            main_conn.close()

        tok = create_jwt_token({"sub": player_id, "username": player_id, "role": "PLAYER", "token_version": 1})
        auth_vid = client.post(
            "/api/videos",
            json={"title": "Verified Clutch", "game_id": "valorant", "video_url": "https://example.com/a.mp4"},
            headers={"Authorization": f"Bearer {tok}"},
        )
        assert auth_vid.status_code in (200, 201)


def test_financial_lock_and_canonical_isolation_preserved():
    """Confirm financial lock remains permanently disabled and canonical DB untouched."""
    assert config.FINANCIAL_TRANSACTIONS_ACTIVE is False
    assert config.DB_PATH.resolve() != CANONICAL_DB_PATH
