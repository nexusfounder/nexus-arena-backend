import json
import os
import re
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

import pytest
from fastapi.testclient import TestClient

# Isolated test defaults before app imports
os.environ.setdefault("NEXUS_ISOLATED_TEST_MODE", "true")
os.environ.setdefault("NEXUS_DISABLE_CLOUD_SYNC", "true")
os.environ.setdefault("NEXUS_DISABLE_CLOUD_RESTORE", "true")
os.environ.setdefault("NEXUS_SECRET_KEY", "r5918b_isolated_test_secret_key_min_32_bytes_ok")

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import app.config as config
import app.database as database
import app.main as main_mod
from app.security import create_jwt_token, hash_password


def _run_node_harness(test_script_js: str, hostname: str = "nexusgamingarena.online") -> dict:
    """
    Executes the real static/js/app.js bundle inside Node vm with a realistic DOM/storage/fetch harness
    and returns JSON output from test_script_js.
    """
    app_js_path = (REPO_ROOT / "static" / "js" / "app.js").resolve()
    driver = f"""
const fs = require('fs');
const vm = require('vm');
const assert = require('assert');

const appSrc = fs.readFileSync({json.dumps(str(app_js_path))}, 'utf8');

class MockClassList {{
    constructor(el) {{
        this.el = el;
        this._set = new Set();
    }}
    syncFromString(str) {{
        this._set = new Set(String(str || '').split(/\\s+/).filter(Boolean));
    }}
    add(...tokens) {{ tokens.forEach(t => this._set.add(t)); }}
    remove(...tokens) {{ tokens.forEach(t => this._set.delete(t)); }}
    toggle(t, force) {{
        if (force === undefined) {{
            if (this._set.has(t)) {{ this._set.delete(t); return false; }}
            this._set.add(t); return true;
        }}
        if (force) {{ this._set.add(t); return true; }}
        this._set.delete(t); return false;
    }}
    contains(t) {{ return this._set.has(t); }}
}}

class MockElement {{
    constructor(id, tagName = 'div') {{
        this._id = id;
        this.tagName = tagName.toUpperCase();
        this._className = '';
        this.classList = new MockClassList(this);
        this.style = {{ setProperty() {{}}, removeProperty() {{}}, getPropertyValue() {{ return ''; }} }};
        this.attributes = {{}};
        this.dataset = {{}};
        this.parentNode = null;
        this.children = [];
        this.disabled = false;
        this.value = '';
        this.innerText = '';
        this._innerHTML = '';
        this.src = '';
        this.href = '';
        this.checked = false;
        this.clickCount = 0;
    }}
    set id(v) {{
        this._id = String(v || '');
        if (this._id) elements.set(this._id, this);
    }}
    get id() {{ return this._id; }}
    set className(v) {{
        this._className = String(v || '');
        this.classList.syncFromString(this._className);
    }}
    get className() {{ return this._className; }}
    set innerHTML(v) {{
        this._innerHTML = String(v || '');
        // Hydrate child IDs parsed out of dynamically rendered templates (e.g., Admin Payments)
        const idRe = /<([a-zA-Z0-9]+)[^>]*\\sid=["']([^"']+)["']([^>]*)>/g;
        let m;
        while ((m = idRe.exec(this._innerHTML)) !== null) {{
            const tag = m[1];
            const cid = m[2];
            const attrs = m[3] || '';
            const child = ensureEl(cid, tag);
            const srcMatch = /\\bsrc=["']([^"']*)["']/.exec(attrs);
            if (srcMatch) child.src = srcMatch[1];
            if (/\\bdisabled\\b/.test(attrs)) child.disabled = true;
            const ariaDis = /\\baria-disabled=["']([^"']*)["']/.exec(attrs);
            if (ariaDis) child.setAttribute('aria-disabled', ariaDis[1]);
        }}
    }}
    get innerHTML() {{ return this._innerHTML; }}
    setAttribute(k, v) {{ this.attributes[k] = String(v); }}
    getAttribute(k) {{ return Object.prototype.hasOwnProperty.call(this.attributes, k) ? this.attributes[k] : null; }}
    removeAttribute(k) {{ delete this.attributes[k]; }}
    prepend(el) {{
        if (el) el.parentNode = this;
        this.children.unshift(el);
    }}
    insertBefore(el, refEl) {{
        if (el) el.parentNode = this;
        const idx = this.children.indexOf(refEl);
        if (idx >= 0) this.children.splice(idx, 0, el);
        else this.children.push(el);
        return el;
    }}
    appendChild(el) {{
        el.parentNode = this;
        this.children.push(el);
        createdLinks.push(el);
    }}
    focus() {{}}
    blur() {{}}
    removeChild(el) {{
        this.children = this.children.filter(c => c !== el);
    }}
    contains(el) {{ return this.children.includes(el); }}
    querySelector() {{ return null; }}
    querySelectorAll() {{ return []; }}
    click() {{ this.clickCount++; clickedUrls.push(this.href); }}
    addEventListener() {{}}
}}

const elements = new Map();
const createdLinks = [];
const clickedUrls = [];
const storageMap = new Map();
const fetchLog = [];
let locationHrefHistory = [];

function ensureEl(id, tag = 'div') {{
    if (!elements.has(id)) elements.set(id, new MockElement(id, tag));
    return elements.get(id);
}}

// Pre-seed core DOM elements used across registration, admin payments, tabs, and 2FA/guest flows
[
    ['modal-register', 'div'], ['reg-game-tag', 'span'], ['reg-title', 'h3'], ['reg-fee', 'p'], ['reg-prize', 'p'],
    ['reg-gw-cash-bal', 'p'], ['reg-cash-available', 'span'], ['reg-gw-coins-bal', 'p'], ['reg-coins-available', 'span'],
    ['reg-coins-cost', 'strong'], ['reg-upi-qr-img', 'img'], ['reg-crypto-usd-amt', 'span'],
    ['reg-payment-method-input', 'input'], ['reg-submit-btn', 'button'], ['reg-gw-detail-container', 'div'],
    ['reg-team-name', 'input'], ['reg-contact', 'input'], ['reg-upi-countdown', 'strong'],
    ['reg-upi-id-display', 'span'], ['reg-upi-copy-btn', 'button'], ['reg-selected-upi-app', 'input'],
    ['reg-gw-btn-UPI', 'button'], ['reg-gw-btn-CARD', 'button'], ['reg-gw-btn-NETBANKING', 'button'],
    ['reg-gw-btn-CASH', 'button'], ['reg-gw-btn-COINS', 'button'], ['reg-gw-btn-CRYPTO', 'button'],
    ['reg-panel-UPI', 'div'], ['reg-panel-CARD', 'div'], ['reg-panel-NETBANKING', 'div'],
    ['reg-panel-CASH', 'div'], ['reg-panel-COINS', 'div'], ['reg-panel-CRYPTO', 'div'],
    ['admin-tab-container', 'div'], ['landing-login-2fa-label', 'label'], ['btn-resend-landing-2fa', 'button'],
    ['tab-tournaments', 'div'], ['tab-leaderboard', 'div'], ['tab-trends', 'div'],
    ['nav-tournaments', 'button'], ['nav-leaderboard', 'button'], ['nav-trends', 'button'],
    ['toast-container', 'div'],
].forEach(([id, tag]) => ensureEl(id, tag));
ensureEl('reg-form-actions', 'div').appendChild(ensureEl('reg-submit-btn', 'button'));

const localStorageMock = {{
    getItem(k) {{ return storageMap.has(k) ? storageMap.get(k) : null; }},
    setItem(k, v) {{ storageMap.set(k, String(v)); }},
    removeItem(k) {{ storageMap.delete(k); }},
    clear() {{ storageMap.clear(); }},
}};

const locationObj = {{
    hostname: {json.dumps(hostname)},
    pathname: '/',
    _href: 'https://' + {json.dumps(hostname)} + '/',
    get href() {{ return this._href; }},
    set href(v) {{ locationHrefHistory.push(String(v)); this._href = String(v); }}
}};

let customFetchImpl = async (url, opts) => ({{
    ok: false,
    status: 503,
    json: async () => ({{ detail: 'Mock fetch default 503' }})
}});

const sandbox = {{
    console,
    setTimeout,
    clearTimeout,
    setInterval: () => 1,
    clearInterval: () => {{}},
    encodeURIComponent,
    decodeURIComponent,
    URL,
    Headers,
    Request: class Request {{ constructor(u, i = {{}}) {{ this.url = String(u); this.method = i.method || 'GET'; }} }},
    Response: class Response {{ constructor(body, init = {{}}) {{ this._body = body; this.status = init.status || 200; this.ok = this.status >= 200 && this.status < 300; }} async json() {{ return JSON.parse(this._body); }} }},
    AbortController,
    crypto: {{ randomUUID: () => '11111111-2222-4333-8444-555555555555' }},
    navigator: {{ userAgent: 'Mozilla/5.0 (Linux; Android 14)', clipboard: {{ writeText: async () => {{}} }} }},
    localStorage: localStorageMock,
    sessionStorage: localStorageMock,
    location: locationObj,
    document: {{
        readyState: 'complete',
        visibilityState: 'visible',
        body: new MockElement('body', 'body'),
        documentElement: new MockElement('html', 'html'),
        head: new MockElement('head', 'head'),
        title: 'Nexus Gaming Arena',
        getElementById: (id) => elements.get(id) || null,
        querySelector: () => null,
        querySelectorAll: () => [],
        createElement: (tag) => new MockElement('dyn_' + Math.random().toString(16).slice(2), tag),
        addEventListener: () => {{}},
    }},
    fetch: (input, init) => {{
        const url = typeof input === 'string' ? input : input.url;
        fetchLog.push({{ url, method: (init && init.method) || 'GET', body: init && init.body }});
        return customFetchImpl(url, init || {{}});
    }},
    WebSocket: class {{ close() {{}} }},
    AudioContext: class {{}},
    innerWidth: 1280,
    innerHeight: 800,
    addEventListener: () => {{}},
    removeEventListener: () => {{}},
    matchMedia: () => ({{ matches: false, addEventListener: () => {{}}, removeEventListener: () => {{}} }}),
    IntersectionObserver: class {{ observe() {{}} unobserve() {{}} disconnect() {{}} }},
    MutationObserver: class {{ observe() {{}} disconnect() {{}} }},
    requestAnimationFrame: () => 1,
    cancelAnimationFrame: () => {{}},
}};
sandbox.window = sandbox;
sandbox.self = sandbox;
// Silence auto DOMContentLoaded side-effects by stubs before running app.js
sandbox.initRememberMeCheckboxListeners = () => {{}};
sandbox.initCanvasParticles = () => {{}};
sandbox.initHeroCountdown = () => {{}};
sandbox.initFirebaseServices = () => {{}};
sandbox.loadLiveTicker = () => {{}};
sandbox.initWebSocket = () => {{}};
sandbox.initCurrentUser = () => {{}};
sandbox.loadTournaments = () => {{}};
sandbox.loadPopularityTrends = () => {{}};
sandbox.loadQuests = () => {{}};
sandbox.loadLeaderboard = () => {{}};
sandbox.loadVideos = () => {{}};
sandbox.loadTransactions = () => {{}};
sandbox.loadHomepageSections = () => {{}};
sandbox.initSidebarState = () => {{}};

const toasts = [];
sandbox.toasts = toasts;
sandbox.elements = elements;
sandbox.ensureEl = ensureEl;
sandbox.clickedUrls = clickedUrls;
sandbox.locationHrefHistory = locationHrefHistory;
sandbox.fetchLog = fetchLog;
sandbox.setFetch = (fn) => {{ customFetchImpl = fn; }};
sandbox.__emitResult = (obj) => process.stdout.write('__RESULT__:' + JSON.stringify(obj) + '\\n');

const ctx = vm.createContext(sandbox);
// Prevent boot-time startApp() from firing unmocked network before test installs customFetchImpl
vm.runInContext(appSrc.replace('startApp();', '// deferred in harness'), ctx);
sandbox.showToast = (msg, type) => toasts.push({{ msg: String(msg), type: String(type || '') }});
sandbox.playCyberSound = () => {{}};

const testRunnerSrc = `(async () => {{
{test_script_js}
}})()`;

Promise.resolve(vm.runInContext(testRunnerSrc, ctx)).catch((err) => {{
    console.error(err && err.stack ? err.stack : String(err));
    process.exit(1);
}});
"""
    proc = subprocess.run(["node", "-e", driver], capture_output=True, text=True)
    assert proc.returncode == 0, f"Node harness failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    lines = [l for l in proc.stdout.strip().splitlines() if l.startswith("__RESULT__:")]
    assert lines, f"Missing __RESULT__ output:\n{proc.stdout}"
    return json.loads(lines[-1][len("__RESULT__:"):])


def test_01_and_14_zero_qrserver_and_valid_csp_across_all_five_files():
    authorized_five = [
        REPO_ROOT / "static" / "js" / "app.js",
        REPO_ROOT / "templates" / "index.html",
        REPO_ROOT / "nexus_gaming_arena.html",
        REPO_ROOT / "firebase.json",
        REPO_ROOT / "scripts" / "nginx_rbi_payment_gateway.conf",
    ]
    for p in authorized_five:
        txt = p.read_text(encoding="utf-8")
        assert "api.qrserver.com" not in txt, f"Found forbidden api.qrserver.com in {p}"
        assert "qrserver.com" not in txt, f"Found forbidden qrserver.com in {p}"

    # Verify HTML byte parity (test 13)
    idx_txt = (REPO_ROOT / "templates" / "index.html").read_text(encoding="utf-8")
    root_txt = (REPO_ROOT / "nexus_gaming_arena.html").read_text(encoding="utf-8")
    assert idx_txt == root_txt, "templates/index.html and nexus_gaming_arena.html must remain byte-for-byte identical"

    # Verify CSP retains legitimate sources while excluding api.qrserver.com (test 14)
    fb_cfg = json.loads((REPO_ROOT / "firebase.json").read_text(encoding="utf-8"))
    fb_headers = {
        h["key"]: h["value"]
        for block in fb_cfg["hosting"]["headers"]
        for h in block.get("headers", [])
    }
    fb_csp = fb_headers["Content-Security-Policy"]
    for src in ("'self'", "data:", "blob:", "https://api.dicebear.com", "https://nexusgamingarena.online"):
        assert src in fb_csp
        assert src in idx_txt
    assert "api.qrserver.com" not in fb_csp

    nginx_txt = (REPO_ROOT / "scripts" / "nginx_rbi_payment_gateway.conf").read_text(encoding="utf-8")
    assert "img-src 'self' data: https:;" in nginx_txt


def test_02_03_04_05_09_qr_neutral_and_no_upi_intents_on_registration_and_admin():
    res = _run_node_harness("""
        state.user = { id: 'u1', username: 'proplayer', role: 'SUPERADMIN' };
        state.token = 'tok_1';
        state.tournaments = [{ id: 't_paid_1', title: 'Apex Paid Cup', entry_fee: 500, prize_pool: 50000 }];
        // Attempt compromised custom_qr_url in localStorage; must be ignored while locked
        localStorage.setItem('nexus_payment_config', JSON.stringify({
            upi_id: 'attacker@upi',
            custom_qr_url: 'https://api.qrserver.com/v1/create-qr-code/?size=160x160&data=evil'
        }));

        openRegisterModal('t_paid_1');
        const regQr = document.getElementById('reg-upi-qr-img').src;
        const submitDisabled = document.getElementById('reg-submit-btn').disabled;
        const upiBtnDisabled = document.getElementById('reg-gw-btn-UPI').disabled;
        const coinsBtnDisabled = document.getElementById('reg-gw-btn-COINS').disabled;
        const lockBannerHtml = document.getElementById('reg-financial-lock-banner')._innerHTML;

        // Try invoking UPI launchers directly and via form submit
        const r1 = launchUpiApp('phonepe', 500, 'Test', 'r1');
        const r2 = triggerRegUPIPayment('gpay');
        selectRegUpiApp('paytm', true);
        selectRegisterGateway('UPI');
        await submitTournamentRegistration({ preventDefault() {} });

        // Render Admin Payments and attempt diagnostics, live UPI preview update, UPI test, and refund
        await loadAdminPaymentsTab();
        const admContainerHtml = document.getElementById('admin-tab-container')._innerHTML;
        const admQrInitial = document.getElementById('adm-preview-qr-img').src;
        elements.set('adm-pay-custom-qr', Object.assign(ensureEl('adm-pay-custom-qr', 'input'), { value: 'https://api.qrserver.com/evil' }));
        updateAdminUpiPreview();
        const admQrAfterUpdate = document.getElementById('adm-preview-qr-img').src;
        const r3 = testAdminUpiIntent();
        runPaymentDiagnosticTest();
        handleAdminRefund({ preventDefault() {} });
        handleSaveUpiConfig({ preventDefault() {} });
        handleSaveBankConfig({ preventDefault() {} });
        handleSaveGatewayConfig({ preventDefault() {} });
        resetPaymentConfigDefaults();

        __emitResult({
            regQr, submitDisabled, upiBtnDisabled, coinsBtnDisabled, lockBannerHtml,
            r1, r2, r3,
            admContainerHtml, admQrInitial, admQrAfterUpdate,
            clickedUrls, locationHrefHistory, fetchLog,
            toastMsgs: toasts.map(t => t.msg),
            lockedFn: isFrontendFinancialLocked(),
            lockedConst: FRONTEND_FINANCIAL_TRANSACTIONS_ACTIVE,
        });
    """, hostname="nexusgamingarena.online")

    assert res["lockedFn"] is True
    assert res["lockedConst"] is False
    assert res["regQr"].startswith("data:image/svg+xml") and "PAYMENTS LOCKED" in res["regQr"]
    assert res["admQrInitial"].startswith("data:image/svg+xml")
    assert res["admQrAfterUpdate"].startswith("data:image/svg+xml")
    assert "api.qrserver.com" not in res["regQr"]
    assert "api.qrserver.com" not in res["admQrInitial"]
    assert "api.qrserver.com" not in res["admQrAfterUpdate"]
    assert "api.qrserver.com" not in res["admContainerHtml"]
    assert res["submitDisabled"] is True
    assert res["upiBtnDisabled"] is True
    assert res["coinsBtnDisabled"] is True
    assert "Monetary transactions are currently disabled pending regulatory and legal compliance." in res["lockBannerHtml"]
    assert "MONETARY TRANSACTIONS LOCKED" in res["admContainerHtml"]
    assert "ESTABLISHED & LIVE" not in res["admContainerHtml"]
    assert "100% ONLINE" not in res["admContainerHtml"]
    assert res["r1"] is None and res["r2"] is None and res["r3"] is None
    assert res["clickedUrls"] == []
    assert res["locationHrefHistory"] == []
    assert res["fetchLog"] == []  # Paid registration blocked before any HTTP call
    assert not any("queued" in m.lower() or "100% operational" in m.lower() for m in res["toastMsgs"])


def test_06_no_fake_reservations_on_any_registration_failure():
    res = _run_node_harness("""
        state.user = { id: 'u2', username: 'freeplayer' };
        state.token = 'tok_2';
        state.tournaments = [{ id: 't_free_1', title: 'Free Open Cup', entry_fee: 0, prize_pool: 0 }];
        state.userJoinedTournaments = [];

        const cases = [
            { name: 'http_503', fn: async () => new Response(JSON.stringify({ detail: FRONTEND_FINANCIAL_LOCK_DETAIL }), { status: 503 }) },
            { name: 'http_400', fn: async () => new Response(JSON.stringify({ detail: 'Tournament full' }), { status: 400 }) },
            { name: 'http_500', fn: async () => new Response(JSON.stringify({ detail: 'Server error' }), { status: 500 }) },
            { name: 'network_err', fn: async () => { throw new TypeError('Failed to fetch'); } },
            { name: 'timeout_err', fn: async () => { const e = new Error('The operation was aborted.'); e.name = 'AbortError'; throw e; } },
            { name: 'ok_without_success_status', fn: async () => new Response(JSON.stringify({ status: 'ERROR', detail: 'Not confirmed' }), { status: 200 }) },
            { name: 'ok_empty_json', fn: async () => new Response('{}', { status: 200 }) },
        ];

        const outcomes = [];
        for (const c of cases) {
            setFetch(c.fn);
            openRegisterModal('t_free_1');
            document.getElementById('modal-register').classList.remove('hidden');
            document.getElementById('reg-team-name').value = 'TeamFail';
            const toastBefore = toasts.length;
            await submitTournamentRegistration({ preventDefault() {} });
            outcomes.push({
                name: c.name,
                joinedLen: state.userJoinedTournaments.length,
                txKey: localStorage.getItem('nexus_tx_freeplayer'),
                modalStillOpen: !document.getElementById('modal-register').classList.contains('hidden'),
                newToast: toasts[toasts.length - 1] ? toasts[toasts.length - 1].type : '',
            });
        }
        __emitResult({ outcomes, clickedUrls, locationHrefHistory });
    """)

    for o in res["outcomes"]:
        assert o["joinedLen"] == 0, f"Fake tournament reservation created on {o['name']}"
        assert o["txKey"] is None, f"Fake localStorage tx created on {o['name']}"
        assert o["modalStillOpen"] is True, f"Modal closed despite failure on {o['name']}"
        assert o["newToast"] == "error", f"Non-error toast emitted on {o['name']}: {o}"
    assert res["clickedUrls"] == []
    assert res["locationHrefHistory"] == []


def test_07_and_08_health_api_mismatch_and_failure_never_unlock_frontend():
    res = _run_node_harness("""
        const results = [];

        // 1. Tampered health returning financial_transactions_active: true
        setFetch(async () => new Response(JSON.stringify({ status: 'HEALTHY', financial_transactions_active: true }), { status: 200 }));
        const rTrue = await checkFinancialHealthStatus();
        results.push({ case: 'health_true', ret: rTrue, locked: isFrontendFinancialLocked(), constVal: FRONTEND_FINANCIAL_TRANSACTIONS_ACTIVE, mismatch: state.financialLockMismatch, status: state.financialLockStatus });

        // 2. HTTP 503 unavailable health
        setFetch(async () => new Response(JSON.stringify({ detail: 'Unavailable' }), { status: 503 }));
        const r503 = await checkFinancialHealthStatus();
        results.push({ case: 'health_503', ret: r503, locked: isFrontendFinancialLocked(), status: state.financialLockStatus });

        // 3. Malformed JSON
        setFetch(async () => ({ ok: true, status: 200, json: async () => { throw new SyntaxError('Bad JSON'); } }));
        const rBadJson = await checkFinancialHealthStatus();
        results.push({ case: 'health_bad_json', ret: rBadJson, locked: isFrontendFinancialLocked(), status: state.financialLockStatus });

        // 4. Missing boolean field
        setFetch(async () => new Response(JSON.stringify({ status: 'HEALTHY' }), { status: 200 }));
        const rMissing = await checkFinancialHealthStatus();
        results.push({ case: 'health_missing_field', ret: rMissing, locked: isFrontendFinancialLocked(), status: state.financialLockStatus });

        // 5. Network rejection / timeout
        setFetch(async () => { throw new TypeError('Network failure'); });
        const rNet = await checkFinancialHealthStatus();
        results.push({ case: 'health_network_err', ret: rNet, locked: isFrontendFinancialLocked(), status: state.financialLockStatus });

        __emitResult({ results });
    """)

    by_case = {r["case"]: r for r in res["results"]}
    assert by_case["health_true"]["ret"] is False
    assert by_case["health_true"]["locked"] is True
    assert by_case["health_true"]["constVal"] is False
    assert by_case["health_true"]["mismatch"] is True
    assert by_case["health_true"]["status"] == "SECURITY_MISMATCH_LOCKED"
    for k in ("health_503", "health_bad_json", "health_missing_field", "health_network_err"):
        assert by_case[k]["ret"] is False
        assert by_case[k]["locked"] is True


def test_10_and_11_free_registration_works_and_coins_proven_locked(tmp_path):
    # 1. Verify COINS has monetary purchase/refund dependencies -> stays disabled
    coin_ledger_src = (REPO_ROOT / "app" / "coin_ledger.py").read_text(encoding="utf-8")
    main_src = (REPO_ROOT / "app" / "main.py").read_text(encoding="utf-8")
    assert "COIN_PACK_PURCHASE" in coin_ledger_src
    assert "/api/wallet/buy-coins" in main_src and "COIN_PURCHASE" in main_src

    # 2. Verify free tournament registration end-to-end against isolated tmp_path DB
    db_path = (tmp_path / "r5918b_free_reg.db").resolve()
    orig_cfg = config.DB_PATH
    orig_db = database.DB_PATH
    with mock.patch.dict(os.environ, {"NEXUS_ISOLATED_TEST_MODE": "true", "NEXUS_TEST_DB_PATH": str(db_path)}), \
         mock.patch.object(config, "DB_PATH", db_path), \
         mock.patch.object(database, "DB_PATH", db_path):
        database.init_db(db_path=db_path, suppress_credential_backup=True)
        now_iso = datetime.now(timezone.utc).isoformat()
        conn = sqlite3.connect(str(db_path))
        conn.execute(
            """
            INSERT INTO users (id, username, email, password_hash, role, status, nexus_coins, token_version, created_at)
            VALUES ('free_p1', 'free_p1', 'free_p1@test.local', ?, 'PLAYER', 'ACTIVE', 500, 1, ?)
            """,
            (hash_password("StrongFreePass!2026#"), now_iso),
        )
        conn.execute(
            """
            INSERT INTO tournaments (id, title, game_id, game_title, organizer_id, entry_fee_cents, prize_pool_cents, max_participants, status, format, rules, start_time, created_at)
            VALUES ('free_cup_1', 'Free Community Cup', 'valorant', 'Valorant', 'free_p1', 0, 0, 16, 'REGISTRATION', 'SINGLE_ELIMINATION', 'Standard Rules', ?, ?)
            """,
            (now_iso, now_iso),
        )
        conn.execute(
            """
            INSERT INTO tournaments (id, title, game_id, game_title, organizer_id, entry_fee_cents, prize_pool_cents, max_participants, status, format, rules, start_time, created_at)
            VALUES ('paid_cup_1', 'Paid Cup', 'valorant', 'Valorant', 'free_p1', 50000, 100000, 16, 'REGISTRATION', 'SINGLE_ELIMINATION', 'Paid Rules', ?, ?)
            """,
            (now_iso, now_iso),
        )
        conn.commit()
        conn.close()

        client = TestClient(main_mod.app)
        tok = create_jwt_token({"sub": "free_p1", "username": "free_p1", "role": "PLAYER", "token_version": 1})
        headers = {"Authorization": f"Bearer {tok}"}

        res_free = client.post(
            "/api/tournaments/free_cup_1/join",
            json={"tournament_id": "free_cup_1", "team_name": "FreeSquad", "idempotency_key": "free_idemp_1", "payment_type": "FREE"},
            headers=headers,
        )
        assert res_free.status_code == 200
        assert res_free.json()["status"] == "SUCCESS"

        # Paid tournament monetary attempt fails closed with exact 503 detail
        res_paid = client.post(
            "/api/tournaments/paid_cup_1/join",
            json={"tournament_id": "paid_cup_1", "team_name": "PaidSquad", "idempotency_key": "paid_idemp_1", "payment_type": "UPI"},
            headers=headers,
        )
        assert res_paid.status_code == 503
        assert res_paid.json()["detail"] == config.FINANCIAL_LOCKED_DETAIL

    # 3. Verify frontend free registration completes ONLY on authoritative status === "SUCCESS"
    js_res = _run_node_harness("""
        state.user = { id: 'free_p1', username: 'free_p1' };
        state.token = 'tok_free';
        state.tournaments = [{ id: 'free_cup_1', title: 'Free Community Cup', entry_fee: 0, prize_pool: 0 }];
        state.userJoinedTournaments = [];

        setFetch(async () => new Response(JSON.stringify({ status: 'SUCCESS', message: 'Successfully registered!' }), { status: 200 }));
        openRegisterModal('free_cup_1');
        const btnDisabled = document.getElementById('reg-submit-btn').disabled;
        const coinsDisabled = document.getElementById('reg-gw-btn-COINS').disabled;
        document.getElementById('reg-team-name').value = 'FreeSquad';
        await submitTournamentRegistration({ preventDefault() {} });

        __emitResult({
            btnDisabled,
            coinsDisabled,
            joined: state.userJoinedTournaments,
            fetchLog,
            clickedUrls,
        });
    """)
    assert js_res["btnDisabled"] is False
    assert js_res["coinsDisabled"] is True
    assert js_res["joined"] == ["free_cup_1"]
    assert js_res["clickedUrls"] == []
    join_calls = [c for c in js_res["fetchLog"] if c["url"].endswith("/join")]
    assert len(join_calls) == 1
    assert json.loads(join_calls[0]["body"])["payment_type"] == "FREE"


def test_12_navigation_guest_mode_login_and_2fa_wiring_intact():
    idx_txt = (REPO_ROOT / "templates" / "index.html").read_text(encoding="utf-8")
    for dom_id in (
        'id="landing-login-2fa-label"',
        'id="btn-resend-landing-2fa"',
        'id="reg-upi-qr-img"',
        'id="modal-register"',
        'id="reg-submit-btn"',
    ):
        assert dom_id in idx_txt

    res = _run_node_harness("""
        const hostCheck = [
            classifyHost('nexusgamingarena.online'),
            classifyHost('nexus-gaming-arena-28be9.web.app'),
            classifyHost('nexus-gaming-arena-28be9--pr1.web.app'),
            classifyHost('evil.example.com'),
        ];
        __emitResult({
            hostCheck,
            hasSwitchTab: typeof switchTab === 'function',
            hasLoginWithGoogle: typeof loginWithGoogle === 'function',
            hasEnterGuestMode: typeof handlePlayAsGuest === 'function' && typeof handleLandingPlayAsGuest === 'function' && typeof isGuestUser === 'function',
        });
    """)
    assert res["hostCheck"] == ["PRODUCTION", "FIREBASE_PROD", "FIREBASE_PREVIEW", "UNKNOWN_UNTRUSTED"]
    assert res["hasSwitchTab"] is True
    assert res["hasLoginWithGoogle"] is True
    assert res["hasEnterGuestMode"] is True
