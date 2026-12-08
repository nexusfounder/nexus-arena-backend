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


def test_13_custom_domain_and_firebase_api_and_ws_routing():
    routed_hosts = [
        ("nexusgamingarena.online", "PRODUCTION"),
        ("www.nexusgamingarena.online", "PRODUCTION"),
        ("nexus-gaming-arena-28be9.web.app", "FIREBASE_PROD"),
        ("nexus-gaming-arena-28be9.firebaseapp.com", "FIREBASE_PROD"),
    ]
    for hostname, expected_env in routed_hosts:
        res = _run_node_harness(
            """
            const wsUrls = [];
            WebSocket = class MockWS {
                constructor(u) { wsUrls.push(u); }
                close() {}
            };
            setFetch(async (url, opts) => new Response(JSON.stringify({ status: 'ok', tournaments: [] }), { status: 200 }));
            const resp = await window.fetch('/api/tournaments');
            initWebSocket();
            __emitResult({
                env: classifyHost(location.hostname),
                shouldRoute: shouldRouteApiToProdBackend(location.hostname, classifyHost(location.hostname)),
                status: resp.status,
                fetchLog,
                wsUrls,
            });
            """,
            hostname=hostname,
        )
        assert res["env"] == expected_env
        assert res["shouldRoute"] is True
        assert res["status"] == 200
        assert [c["url"] for c in res["fetchLog"]] == [
            "https://nexus-arena-backend.onrender.com/api/tournaments"
        ]
        assert res["wsUrls"] == ["wss://nexus-arena-backend.onrender.com/ws/live"]

    native_hosts = [
        ("nexus-arena-backend.onrender.com", "PRODUCTION", "wss://nexus-arena-backend.onrender.com/ws/live"),
        ("localhost", "LOCAL_DEV", "wss://localhost/ws/live"),
    ]
    for hostname, expected_env, expected_ws in native_hosts:
        res = _run_node_harness(
            """
            location.protocol = 'https:';
            location.host = location.hostname;
            const wsUrls = [];
            WebSocket = class MockWS {
                constructor(u) { wsUrls.push(u); }
                close() {}
            };
            setFetch(async (url, opts) => new Response(JSON.stringify({ status: 'ok', tournaments: [] }), { status: 200 }));
            const resp = await window.fetch('/api/tournaments');
            initWebSocket();
            __emitResult({
                env: classifyHost(location.hostname),
                shouldRoute: shouldRouteApiToProdBackend(location.hostname, classifyHost(location.hostname)),
                status: resp.status,
                fetchLog,
                wsUrls,
            });
            """,
            hostname=hostname,
        )
        assert res["env"] == expected_env
        assert res["shouldRoute"] is False
        assert res["status"] == 200
        assert [c["url"] for c in res["fetchLog"]] == ["/api/tournaments"]
        assert res["wsUrls"] == [expected_ws]


def test_14_preview_and_unknown_hosts_never_route_to_prod_backend():
    isolated_hosts = [
        ("nexus-gaming-arena-28be9--pr1.web.app", "FIREBASE_PREVIEW"),
        ("evil.example.com", "UNKNOWN_UNTRUSTED"),
    ]
    for hostname, expected_env in isolated_hosts:
        res = _run_node_harness(
            """
            const wsUrls = [];
            WebSocket = class MockWS {
                constructor(u) { wsUrls.push(u); }
                close() {}
            };
            setFetch(async (url, opts) => {
                throw new Error('Network call leaked from isolated env: ' + url);
            });
            const [rGet, rPost] = await Promise.all([
                window.fetch('/api/tournaments'),
                window.fetch('/api/auth/login', { method: 'POST', body: '{}' }),
            ]);
            const getRes = { status: rGet.status, body: await rGet.json() };
            const postRes = { status: rPost.status, body: await rPost.json() };
            initWebSocket();
            __emitResult({
                env: classifyHost(location.hostname),
                shouldRoute: shouldRouteApiToProdBackend(location.hostname, classifyHost(location.hostname)),
                getRes,
                postRes,
                fetchLog,
                wsUrls,
            });
            """,
            hostname=hostname,
        )
        assert res["env"] == expected_env
        assert res["shouldRoute"] is False
        assert res["getRes"]["status"] == 200
        assert res["postRes"]["status"] == 403
        assert res["fetchLog"] == []
        assert res["wsUrls"] == []


def test_15_batch1_honest_financial_lock_copy_and_source_parity():
    tmpl_bytes = (REPO_ROOT / "templates" / "index.html").read_bytes()
    root_bytes = (REPO_ROOT / "nexus_gaming_arena.html").read_bytes()
    dist_bytes = (REPO_ROOT / "dist" / "index.html").read_bytes()
    assert tmpl_bytes == root_bytes == dist_bytes

    js_bytes = (REPO_ROOT / "static" / "js" / "app.js").read_bytes()
    dist_js_bytes = (REPO_ROOT / "dist" / "static" / "js" / "app.js").read_bytes()
    assert js_bytes == dist_js_bytes

    html_txt = tmpl_bytes.decode("utf-8")
    js_txt = js_bytes.decode("utf-8")

    forbidden_html = [
        "100% ESCROW PROTECTED",
        "RBI-COMPLIANT ESCROW POOL",
        "₹50,000 Bal",
        "Zero-Loss Refund",
        "Deposit Escrow & Launch Tournament",
        "+500 COINS ON THE LINE",
        "1-Click Instant Conversion",
        "Instant Escrow Refund Policy",
        "Cash Prize Pool Guaranteed by Automated Escrow",
    ]
    for marker in forbidden_html:
        assert marker not in html_txt, f"Misleading marker still present in HTML: {marker}"

    for synthetic in ("|| 50000", "|| 10000", "|| 5000"):
        assert synthetic not in html_txt, f"Synthetic boot balance still in HTML: {synthetic}"

    forbidden_js = [
        "total_escrow_inr",
        "RBI Escrow Nodal Protected",
        "Total Escrow Prize Pools",
        "100% Escrow Protected",
        "500 COINS",
    ]
    for marker in forbidden_js:
        assert marker not in js_txt, f"Misleading marker still present in JS: {marker}"

    assert "disabled pending regulatory and legal compliance" in html_txt.lower()


def test_16_admin_login_error_surfacing_2fa_and_modal_admin_routing():
    res = _run_node_harness(
        """
        const jsonResp = (status, body) => ({
            ok: status >= 200 && status < 300,
            status,
            headers: new Headers({ 'content-type': 'application/json' }),
            json: async () => body,
        });

        // 1. 502 OTP dispatch unconfigured -> exact detail shown, no false connection toast or attempt counter increment
        setFetch(async () => jsonResp(502, {
            detail: 'Two-factor verification dispatch failed: Email delivery service is unconfigured. Please contact support.'
        }));
        const r502 = await performUnifiedLogin('r58_otp_admin', 'StrongOtpAdminPass!2026#');
        const attemptsAfter502 = localStorage.getItem('nexus_attempts_r58_otp_admin');

        // 2. 403 suspended account -> exact detail shown
        setFetch(async () => jsonResp(403, {
            detail: 'Your account has been suspended or banned by an administrator.'
        }));
        const r403 = await performUnifiedLogin('r58_suspended_admin', 'StrongPass!123');
        const attemptsAfter403 = localStorage.getItem('nexus_attempts_r58_suspended_admin');

        // 3. 200 without JWT token -> fails closed
        setFetch(async () => jsonResp(200, {
            status: 'SUCCESS',
            user: { id: 'adm_no_tok', username: 'adm_no_tok', role: 'ADMIN' }
        }));
        const rNoTok = await performUnifiedLogin('adm_no_tok', 'StrongPass!123');
        const userAfterNoTok = state.user;

        // 4. 2FA OTP challenge -> resendLogin2FAOTP updates challenge_id cleanly
        setFetch(async () => jsonResp(200, {
            status: '2FA_REQUIRED',
            method: 'OTP',
            message: 'Two-Factor Authentication: code dispatched.',
            user_id: 'adm_2fa',
            identifier: 'adm@test.local',
            challenge_id: '11111111-1111-4111-8111-111111111111',
        }));
        const rChal = await performUnifiedLogin('adm_2fa', 'StrongPass!123');
        const cidBeforeResend = window._current2FAChallengeId;

        setFetch(async (url, opts) => jsonResp(200, {
            status: 'SENT',
            message: 'If this account has two-factor authentication enabled, a fresh verification code has been dispatched.',
            challenge_id: '22222222-2222-4222-8222-222222222222',
        }));
        await resendLogin2FAOTP(ensureEl('btn-resend-login-2fa', 'button'));
        const cidAfterResend = window._current2FAChallengeId;

        // 5. Real Admin login through handleLogin() keeps Admin on 'admin' tab (not overwritten with 'tournaments')
        ensureEl('login-username', 'input').value = 'real_admin';
        ensureEl('login-password', 'input').value = 'StrongAdminPass!123';
        ensureEl('login-2fa-code', 'input').value = '654321';
        setFetch(async (url, opts) => {
            if (url.endsWith('/api/auth/login')) {
                return jsonResp(200, {
                    status: 'SUCCESS',
                    token: 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJhZG1fMSJ9.sig',
                    user: { id: 'adm_1', username: 'real_admin', email: 'adm@test.local', role: 'ADMIN', two_factor_enabled: true },
                });
            }
            return jsonResp(200, { status: 'HEALTHY', user: { id: 'adm_1', username: 'real_admin', role: 'ADMIN' }, wallet: { balance: 0 } });
        });
        const rAdminLogin = await handleLogin({ preventDefault() {} });
        const tabAfterAdminLogin = currentActiveTab;

        __emitResult({
            r502,
            attemptsAfter502,
            r403,
            attemptsAfter403,
            rNoTok,
            userAfterNoTok,
            rChal,
            cidBeforeResend,
            cidAfterResend,
            rAdminLogin,
            tabAfterAdminLogin,
            cidClearedAfterLogin: window._current2FAChallengeId,
            toastMsgs: toasts.map(t => t.msg),
        });
        """,
        hostname="localhost",
    )
    assert res["r502"] is False
    assert res["attemptsAfter502"] is None
    assert any("Email delivery service is unconfigured" in m for m in res["toastMsgs"])
    assert not any("Authentication service unavailable" in m for m in res["toastMsgs"])
    assert res["r403"] is False
    assert res["attemptsAfter403"] is None
    assert any("suspended or banned" in m for m in res["toastMsgs"])
    assert res["rNoTok"] is False
    assert res["userAfterNoTok"] is None
    assert res["rChal"] is False
    assert res["cidBeforeResend"] == "11111111-1111-4111-8111-111111111111"
    assert res["cidAfterResend"] == "22222222-2222-4222-8222-222222222222"
    assert res["rAdminLogin"] is True
    assert res["tabAfterAdminLogin"] == "admin"
    assert res["cidClearedAfterLogin"] is None


def test_17_persistent_session_token_never_injected_and_cookie_auth_works(tmp_path):
    # 1. Verify frontend never sets or injects synthetic "persistent_session_token"
    res = _run_node_harness(
        """
        const seenRequests = [];
        setFetch(async (url, opts) => {
            const h = {};
            if (opts && opts.headers) {
                if (typeof opts.headers.entries === 'function') {
                    for (const [k, v] of opts.headers.entries()) h[k.toLowerCase()] = v;
                } else {
                    for (const [k, v] of Object.entries(opts.headers)) h[k.toLowerCase()] = v;
                }
            }
            seenRequests.push({ url, headers: h });
            return {
                ok: true,
                status: 200,
                headers: new Headers({ 'content-type': 'application/json' }),
                json: async () => ({ user: { id: 'adm_1', username: 'cookie_admin', role: 'ADMIN' }, wallet: { balance: 0 } }),
            };
        });

        localStorage.setItem('nexus_user', JSON.stringify({ id: 'adm_1', username: 'cookie_admin', role: 'ADMIN' }));
        localStorage.setItem('nexus_remember_me', 'true');
        localStorage.removeItem('nexus_token');
        await initCurrentUser();
        const tokenWithoutStoredJwt = state.token;

        // Also ensure login/resend skip attaching a stale Bearer header
        state.token = 'stale.jwt.token';
        localStorage.setItem('nexus_token', 'stale.jwt.token');
        await window.fetch('/api/auth/login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
        await window.fetch('/api/auth/2fa/otp/resend-login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });

        __emitResult({ tokenWithoutStoredJwt, seenRequests });
        """,
        hostname="localhost",
    )
    assert res["tokenWithoutStoredJwt"] is None
    me_reqs = [r for r in res["seenRequests"] if r["url"] == "/api/auth/me"]
    assert me_reqs, "fetchFreshUserProfile should still verify cookie-authenticated session via /api/auth/me"
    for r in me_reqs:
        assert "authorization" not in r["headers"]
    for r in res["seenRequests"]:
        if r["url"] in ("/api/auth/login", "/api/auth/2fa/otp/resend-login"):
            assert "authorization" not in r["headers"]

    # 2. Backend isolated DB test: login + cookie /api/auth/me + admin role vs governance separation
    db_path = (tmp_path / "r5933_admin_login.db").resolve()
    with mock.patch.dict(
        os.environ,
        {
            "NEXUS_ISOLATED_TEST_MODE": "true",
            "NEXUS_TEST_DB_PATH": str(db_path),
            "NEXUS_GOVERNANCE_ANCHOR_KEY": "",
        },
        clear=False,
    ), mock.patch.object(config, "DB_PATH", db_path), mock.patch.object(database, "DB_PATH", db_path):
        database.init_db(db_path=db_path, suppress_credential_backup=True)
        now_iso = datetime.now(timezone.utc).isoformat()
        conn = sqlite3.connect(str(db_path))
        conn.execute(
            """
            INSERT INTO users (id, username, email, password_hash, role, status, two_factor_enabled, two_factor_method, nexus_coins, token_version, created_at)
            VALUES ('batch2_adm', 'batch2_adm', 'batch2adm@test.local', ?, 'ADMIN', 'ACTIVE', 0, 'OTP', 0, 1, ?)
            """,
            (hash_password("StrongBatch2Admin!2026#"), now_iso),
        )
        conn.commit()
        conn.close()

        test_client = TestClient(main_mod.app)
        login_res = test_client.post(
            "/api/auth/login",
            json={"username_or_email": "batch2_adm", "password": "StrongBatch2Admin!2026#"},
        )
        assert login_res.status_code == 200
        body = login_res.json()
        assert body["status"] == "SUCCESS" and body.get("token")
        assert "nexus_token" in test_client.cookies

        # Cookie auth works when bogus Bearer header is absent
        me_cookie = test_client.get("/api/auth/me")
        assert me_cookie.status_code == 200
        assert me_cookie.json()["user"]["username"] == "batch2_adm"

        # Bogus persistent_session_token Bearer is strictly rejected 401
        me_bogus = test_client.get("/api/auth/me", headers={"Authorization": "Bearer persistent_session_token"})
        assert me_bogus.status_code == 401

        # Operational admin endpoint succeeds (200), while canonical Master Admin endpoint fails closed (403 for bare ADMIN)
        assert test_client.get("/api/admin/monitoring/pulse").status_code == 200
        sec_res = test_client.get("/api/admin/security/bindings")
        assert sec_res.status_code == 403

        # HTTPS / X-Forwarded-Proto=https still enforces Secure attribute on nexus_token cookie
        https_login = test_client.post(
            "/api/auth/login",
            json={"username_or_email": "batch2_adm", "password": "StrongBatch2Admin!2026#"},
            headers={"X-Forwarded-Proto": "https"},
        )
        assert https_login.status_code == 200
        set_cookie_hdr = https_login.headers.get("set-cookie", "")
        assert "HttpOnly" in set_cookie_hdr and "SameSite=strict" in set_cookie_hdr and "Secure" in set_cookie_hdr


def test_18_admin_tabs_surface_401_403_503_instead_of_masking_failures():
    res = _run_node_harness(
        """
        const jsonResp = (status, body) => ({
            ok: status >= 200 && status < 300,
            status,
            headers: new Headers({ 'content-type': 'application/json' }),
            json: async () => body,
        });

        state.user = { id: 'adm_bare', username: 'bare_admin', role: 'ADMIN' };
        state.token = 'jwt_tok';
        ensureEl('admin-user-role-badge', 'span');
        ensureEl('admin-btn-security', 'button');
        ensureEl('admin-btn-roles', 'button');
        updateAdminNavVisibility();
        const badgeForAdmin = document.getElementById('admin-user-role-badge').textContent;

        state.user.role = 'SUPERADMIN';
        updateAdminNavVisibility();
        const badgeForSuperadmin = document.getElementById('admin-user-role-badge').textContent;

        // 1. 403 on Security Bindings (bare ADMIN) must render error panel, never FAKE 'ACTIVE & SYNCED'
        setFetch(async () => jsonResp(403, { detail: 'Forbidden: Canonical Master Admin authority required' }));
        await loadAdminSecurityTab();
        const sec403Html = document.getElementById('admin-tab-container').innerHTML;

        // 2. 503 on Security Bindings (governance anchor unprovisioned) must render 503 panel
        setFetch(async () => jsonResp(503, { detail: 'Service Unavailable: Governance anchor unavailable' }));
        await loadAdminSecurityTab();
        const sec503Html = document.getElementById('admin-tab-container').innerHTML;

        // 3. 401 on Users Directory must render session expired panel with Sign In Again, never fake localStorage users
        setFetch(async () => jsonResp(401, { detail: 'Invalid or expired session token.' }));
        await loadAdminUsersTab();
        const users401Html = document.getElementById('admin-tab-container').innerHTML;

        __emitResult({
            badgeForAdmin,
            badgeForSuperadmin,
            sec403Html,
            sec503Html,
            users401Html,
        });
        """,
        hostname="localhost",
    )
    assert res["badgeForAdmin"] == "ROLE: ADMIN"
    assert res["badgeForSuperadmin"] == "ROLE: SUPERADMIN (MASTER)"
    assert "HTTP 403" in res["sec403Html"]
    assert "Canonical Master Admin authority required" in res["sec403Html"]
    assert "ACTIVE &amp; SYNCED" not in res["sec403Html"]
    assert "HTTP 503" in res["sec503Html"]
    assert "GOVERNANCE OR SERVICE UNAVAILABLE" in res["sec503Html"]
    assert "HTTP 401" in res["users401Html"]
    assert "Sign In Again" in res["users401Html"]


def test_19_batch3_public_browse_honest_ui_and_no_synthetic_claims():
    idx_txt = (REPO_ROOT / "templates" / "index.html").read_text(encoding="utf-8")
    root_txt = (REPO_ROOT / "nexus_gaming_arena.html").read_text(encoding="utf-8")
    app_txt = (REPO_ROOT / "static" / "js" / "app.js").read_text(encoding="utf-8")

    assert idx_txt == root_txt, "Canonical HTML mismatch between templates/index.html and nexus_gaming_arena.html"
    for forbidden in (
        "UPI cash prize notifications",
        "EARN +50 NEXUS COINS ON SUBMISSION",
        "Submit Feedback &bull; Claim 50 Coins",
        "GAMERFLICK COIN VAULT",
        "Total Prize Escrow",
        "+20% Traffic",
    ):
        assert forbidden not in idx_txt, f"Forbidden copy '{forbidden}' still in HTML"
        assert forbidden not in app_txt, f"Forbidden copy '{forbidden}' still in app.js"

    for required_id in (
        'id="btn-browse-public-arena"',
        'id="section-rules-faq"',
        'id="live-matches-schedule-panel"',
        'id="modal-media-lightbox"',
        'id="modal-info-article"',
    ):
        assert required_id in idx_txt, f"Missing expected UI marker {required_id}"

    res = _run_node_harness(
        """
        ensureEl('gateway-landing-view', 'div');
        ensureEl('main-arena-app', 'div');
        ensureEl('header-vault-pill', 'div');
        ensureEl('header-coins-pill', 'div');
        ensureEl('header-user-badge-wrap', 'div');
        ensureEl('header-register-btn', 'button');
        ensureEl('hero-signin-btn', 'button');
        ensureEl('header-login-btn', 'button');
        ensureEl('header-logout-btn', 'button');

        enterPublicBrowseMode();
        const visitorUser = state.user;
        const visitorVaultDisplay = document.getElementById('header-vault-pill').style.display;
        const visitorCoinsDisplay = document.getElementById('header-coins-pill').style.display;
        const visitorLogoutDisplay = document.getElementById('header-logout-btn').style.display;
        const visitorLoginHtml = document.getElementById('header-login-btn')._innerHTML;

        state.user = { id: 'p1', username: 'player1', role: 'PLAYER', wallet_balance: 0, nexus_coins: 0 };
        enterArenaApp(false);
        const signedRegisterDisplay = document.getElementById('header-register-btn').style.display;
        const signedHeroBtnDisplay = document.getElementById('hero-signin-btn').style.display;

        const trendsZero = (
            Array.isArray(DEMO_POPULARITY_TRENDS.top_trending_games) &&
            DEMO_POPULARITY_TRENDS.top_trending_games.length === 0 &&
            DEMO_POPULARITY_TRENDS.community_pulse.active_gamers === null
        );

        ensureEl('tournaments-grid', 'div');
        state.user = null;
        state.tournaments = [{ id: 'cup1', title: 'Free Scrim Cup', game_title: 'BGMI', entry_fee: 0, prize_pool: 0, participants_count: 0, max_participants: 16 }];
        renderTournaments('all', '');
        const cardsCount = document.getElementById('tournaments-grid').children.length;
        const cardHtml = cardsCount > 0 ? document.getElementById('tournaments-grid').children[0]._innerHTML : '';

        __emitResult({
            visitorUser,
            visitorVaultDisplay,
            visitorCoinsDisplay,
            visitorLogoutDisplay,
            visitorLoginHtml,
            signedRegisterDisplay,
            signedHeroBtnDisplay,
            trendsZero,
            cardsCount,
            cardHtml,
        });
        """,
        hostname="localhost",
    )
    assert res["visitorUser"] is None
    assert res["visitorVaultDisplay"] == "none"
    assert res["visitorCoinsDisplay"] == "none"
    assert res["visitorLogoutDisplay"] == "none"
    assert "SIGN IN" in res["visitorLoginHtml"]
    assert res["signedRegisterDisplay"] == "none"
    assert res["signedHeroBtnDisplay"] == "none"
    assert res["trendsZero"] is True
    assert res["cardsCount"] == 1
    assert "0/16 Slots Locked" in res["cardHtml"]
    assert "Sign In to Join" in res["cardHtml"]
    assert "500 Coins" not in res["cardHtml"]


def test_20_batch5_quests_ticker_seed_and_favicon(tmp_path):
    idx_txt = (REPO_ROOT / "templates" / "index.html").read_text(encoding="utf-8")
    assert '<link rel="icon" type="image/png" href="static/icons/icon-192.png">' in idx_txt

    # 1. Frontend: anonymous loadQuests must never call /api/quests; authenticated loadQuests must call it
    res = _run_node_harness(
        """
        const seenUrls = [];
        setFetch(async (url) => {
            seenUrls.push(String(url));
            return {
                ok: true,
                status: 200,
                headers: new Headers({ 'content-type': 'application/json' }),
                json: async () => ({ quests: [], nexus_coins: 0, daily_streak: 1 }),
            };
        });
        ensureEl('quests-container', 'div');
        state.user = null;
        state.token = null;
        await loadQuests();
        const anonFetchCount = seenUrls.filter(u => u.includes('/api/quests')).length;
        const anonQuestsHtml = document.getElementById('quests-container')._innerHTML;

        state.user = { id: 'q_guest', username: 'guest_u', role: 'GUEST', is_guest: true };
        await loadQuests();
        const guestFetchCount = seenUrls.filter(u => u.includes('/api/quests')).length;

        state.user = { id: 'q_u1', username: 'real_player', role: 'PLAYER', is_guest: false };
        state.token = 'jwt_header_tok';
        await loadQuests();
        const authFetchCount = seenUrls.filter(u => u.includes('/api/quests')).length;

        __emitResult({ anonFetchCount, guestFetchCount, authFetchCount, anonQuestsHtml });
        """,
        hostname="localhost",
    )
    assert res["anonFetchCount"] == 0
    assert res["guestFetchCount"] == 0
    assert res["authFetchCount"] == 1
    assert "Sign In to View Daily Quests" in res["anonQuestsHtml"]

    # 2. Backend isolated DB: /favicon.ico 200, /api/quests still 401 anon & 200 auth, /api/ticker clean seed
    db_path = (tmp_path / "r5933_batch5_fix.db").resolve()
    with mock.patch.dict(
        os.environ,
        {
            "NEXUS_ENV": "test",
            "NEXUS_ISOLATED_TEST_MODE": "true",
            "NEXUS_TEST_DB_PATH": str(db_path),
            "NEXUS_GOVERNANCE_ANCHOR_KEY": "",
        },
        clear=False,
    ), mock.patch.object(config, "DB_PATH", db_path), mock.patch.object(database, "DB_PATH", db_path):
        database.init_db(db_path=db_path, suppress_credential_backup=True, skip_admin_bootstrap=True)
        now_iso = datetime.now(timezone.utc).isoformat()
        conn = sqlite3.connect(str(db_path))
        conn.execute(
            """
            INSERT INTO users (id, username, email, password_hash, role, status, two_factor_enabled, two_factor_method, nexus_coins, token_version, created_at)
            VALUES ('b5_p1', 'b5_p1', 'b5p1@test.local', ?, 'PLAYER', 'ACTIVE', 0, 'OTP', 0, 1, ?)
            """,
            (hash_password("Batch5Player!2026#"), now_iso),
        )
        conn.commit()
        conn.close()

        client = TestClient(main_mod.app)
        fav = client.get("/favicon.ico")
        assert fav.status_code == 200
        assert len(fav.content) > 0

        q_anon = client.get("/api/quests")
        assert q_anon.status_code == 401

        tok = create_jwt_token({"sub": "b5_p1", "username": "b5_p1", "role": "PLAYER", "token_version": 1})
        q_auth = client.get("/api/quests", headers={"Authorization": f"Bearer {tok}"})
        assert q_auth.status_code == 200
        assert "quests" in q_auth.json()

        ticker = client.get("/api/ticker")
        assert ticker.status_code == 200
        ticker_text = json.dumps(ticker.json())
        assert "GAMERFLICK COIN VAULT" not in ticker_text
        assert "CLAIM DAILY +50 NEXUS COINS" not in ticker_text
        assert "PRIZE ESCROW 100%" not in ticker_text
        assert "MONETARY LOCK ACTIVE" in ticker_text


def test_21_r5935_financial_lock_ui_consistency():
    for rel in ("templates/index.html", "nexus_gaming_arena.html", "dist/index.html"):
        html_txt = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert "+50 COINS" not in html_txt, f"Forbidden '+50 COINS' present in {rel}"
        assert ">BUY NEXUS COINS<" not in html_txt, f"Forbidden '>BUY NEXUS COINS<' present in {rel}"
        assert ">Buy Pack<" not in html_txt, f"Forbidden '>Buy Pack<' present in {rel}"
        assert 'id="quests-coin-packs-section"' in html_txt
        start = html_txt.index('id="quests-coin-packs-section"')
        end = html_txt.index('id="quests-redeem-store-section"', start)
        packs_section = html_txt[start:end]
        for forbidden in ("₹49", "₹119", "₹299", "₹799", "Buy Pack", "promptBuyCoinPackage"):
            assert forbidden not in packs_section, f"Forbidden '{forbidden}' in Coin Packs section of {rel}"
        assert "Nexus Coin purchases are currently unavailable." in packs_section

    app_txt = (REPO_ROOT / "static" / "js" / "app.js").read_text(encoding="utf-8")
    assert "Claimed +70 Nexus Coins" not in app_txt

    res = _run_node_harness(
        """
        ensureEl('modal-feedback', 'div');
        openFeedbackModal();
        const feedbackOpened = !document.getElementById('modal-feedback').classList.contains('hidden');

        // Daily check-in network error must show error toast, never success
        setFetch(async () => { throw new Error('network down'); });
        await claimDailyCheckinReward();

        // Daily check-in 401/503 HTTP error must show error toast, never success
        setFetch(async () => ({
            ok: false,
            status: 401,
            headers: new Headers({ 'content-type': 'application/json' }),
            json: async () => ({ detail: 'Not authenticated' }),
        }));
        await claimDailyCheckinReward();

        __emitResult({ feedbackOpened, toasts });
        """,
        hostname="localhost",
    )
    assert res["feedbackOpened"] is True
    assert len(res["toasts"]) == 2
    assert all(t["type"] == "error" for t in res["toasts"])
    assert not any("Claimed +70" in t["msg"] or t["type"] == "success" for t in res["toasts"])


def test_22_r5937_locked_economy_and_modal_close_scope():
    css_txt = (REPO_ROOT / "static" / "css" / "style.css").read_text(encoding="utf-8")
    assert '.fixed.inset-0[id^="modal-"] button[onclick*="closeModal"]' not in css_txt
    assert ".modal-close-btn {" in css_txt

    for rel in ("templates/index.html", "nexus_gaming_arena.html", "dist/index.html"):
        html_txt = (REPO_ROOT / rel).read_text(encoding="utf-8")
        for forbidden in (
            "GamerFlick Dual-Economy Vault",
            "Live Rewards Active",
            "Redeem tokens for real wallet cash",
            "₹100 Cash Wallet Credit",
            "1,000 Valorant Points",
            "300 BGMI Unknown Cash (UC)",
            "Official tournament prize earnings",
            ">Prize Earnings<",
            "Pay via BillDesk / UPI",
        ):
            assert forbidden not in html_txt, f"Forbidden claim '{forbidden}' present in {rel}"
        assert 'id="quests-redeem-store-section"' in html_txt
        s_idx = html_txt.index('id="quests-redeem-store-section"')
        e_idx = html_txt.index('id="tab-leaderboard"', s_idx)
        redeem_sec = html_txt[s_idx:e_idx]
        assert "Rewards redemption is currently unavailable." in redeem_sec
        assert "redeemReward(" not in redeem_sec
        assert ">Redeem<" not in redeem_sec

    app_txt = (REPO_ROOT / "static" / "js" / "app.js").read_text(encoding="utf-8")
    assert "Reward redeemed successfully!" not in app_txt

    res = _run_node_harness(
        """
        setFetch(async () => { throw new Error('offline'); });
        await redeemReward('WALLET_INR');

        setFetch(async () => ({
            ok: false,
            status: 503,
            headers: new Headers({ 'content-type': 'application/json' }),
            json: async () => ({ detail: 'Monetary transactions are currently disabled pending regulatory and legal compliance.' }),
        }));
        await redeemReward('WALLET_INR');

        ensureEl('leaderboard-tbody', 'tbody');
        ensureEl('podium-container', 'div');
        state.leaderboard = [{ username: 'champ1', elo_rating: 1450, matches_played: 10, matches_won: 7, tournaments_won: 2 }];
        renderLeaderboard();
        const lbHtml = document.getElementById('leaderboard-tbody').children[0]?._innerHTML || '';

        __emitResult({ toasts, lbHtml });
        """,
        hostname="localhost",
    )
    assert len(res["toasts"]) == 2
    assert all(t["type"] == "error" for t in res["toasts"])
    assert not any(t["type"] == "success" for t in res["toasts"])
    assert "₹" not in res["lbHtml"]
    assert "2 Titles" in res["lbHtml"]


def test_23_r5939_wallet_modals_and_redeem_503(tmp_path):
    for rel in ("templates/index.html", "nexus_gaming_arena.html", "dist/index.html"):
        html_txt = (REPO_ROOT / rel).read_text(encoding="utf-8")
        wallet_start = html_txt.index('id="modal-wallet"')
        wallet_end = html_txt.index('id="modal-rbi-compliance"', wallet_start)
        wallet_sec = html_txt[wallet_start:wallet_end]

        for forbidden in (
            "₹49",
            "₹119",
            "₹299",
            "₹799",
            "Instant Vault Credit",
            "NPCI Verified",
            "PRO ELITE &bull; ACTIVE",
            "recharge-tile-100",
            "recharge-amount-input",
            "withdraw-amount",
            "withdraw-destination",
            "withdraw-2fa-code",
            "BillDesk",
        ):
            assert forbidden not in wallet_sec, f"Forbidden '{forbidden}' in #modal-wallet of {rel}"

        assert "Coin purchases are currently unavailable pending regulatory and legal compliance." in wallet_sec
        assert "Deposits &amp; Wallet Recharges Unavailable" in wallet_sec or "Wallet Recharges &amp; Deposits Locked" in wallet_sec
        assert "Withdrawals Unavailable" in wallet_sec

    app_txt = (REPO_ROOT / "static" / "js" / "app.js").read_text(encoding="utf-8")
    for forbidden_js in (
        "50,000 INR (Simulated)",
        "25,000 INR (Simulated)",
        "organized with prize escrow!",
        "Escrow Disbursed:",
        "PRO ELITE &bull; ACTIVE",
        "UPI handle prefilled",
    ):
        assert forbidden_js not in app_txt, f"Forbidden JS string '{forbidden_js}' still in static/js/app.js"

    js_res = _run_node_harness(
        """
        ensureEl('reg-game-tag', 'span');
        ensureEl('reg-title', 'h3');
        ensureEl('reg-fee', 'span');
        ensureEl('reg-prize', 'span');
        ensureEl('reg-coins-cost', 'span');
        ensureEl('reg-gw-btn-COINS', 'button');
        ensureEl('reg-submit-btn', 'button');
        ensureEl('coin-checkout-submit-text', 'span');

        state.tournaments = [{ id: 'free_t1', title: 'Community Cup', entry_fee: 0, prize_pool: 0 }];
        openRegisterModal('free_t1');
        const regPrize = document.getElementById('reg-prize').innerText;

        await executeCoinCheckoutPurchase();
        selectUpiApp('gpay');
        disburseTournamentEscrow('free_t1');
        dispatchAdminTestTopup({ preventDefault() {} });

        __emitResult({
            regPrize,
            submitText: document.getElementById('coin-checkout-submit-text').innerText,
            toasts,
        });
        """,
        hostname="localhost",
    )
    assert js_res["regPrize"] == "Free Community Bracket"
    assert not any(t["type"] == "success" for t in js_res["toasts"])

    # Backend middleware / auth / CSRF / validation / financial-lock order on /api/coins/redeem
    db_path = tmp_path / "r5939_redeem.db"
    with mock.patch.dict(
        os.environ,
        {
            "NEXUS_ENV": "test",
            "NEXUS_ISOLATED_TEST_MODE": "true",
            "NEXUS_TEST_DB_PATH": str(db_path),
            "NEXUS_GOVERNANCE_ANCHOR_KEY": "",
        },
        clear=False,
    ), mock.patch.object(config, "DB_PATH", db_path), mock.patch.object(database, "DB_PATH", db_path):
        database.init_db(db_path=db_path, suppress_credential_backup=True, skip_admin_bootstrap=True)
        now_iso = datetime.now(timezone.utc).isoformat()
        conn = sqlite3.connect(str(db_path))
        conn.execute(
            """
            INSERT INTO users (id, username, email, password_hash, role, status, two_factor_enabled, two_factor_method, nexus_coins, token_version, created_at)
            VALUES ('r39_p1', 'r39_p1', 'r39p1@test.local', ?, 'PLAYER', 'ACTIVE', 0, 'OTP', 5000, 1, ?)
            """,
            (hash_password("R5939Player!2026#"), now_iso),
        )
        conn.commit()
        conn.close()

        client = TestClient(main_mod.app)
        tok = create_jwt_token({"sub": "r39_p1", "username": "r39_p1", "role": "PLAYER", "token_version": 1})

        # 1. Unauthenticated -> 401
        r_unauth = client.post("/api/coins/redeem", json={"reward_type": "WALLET_INR"})
        assert r_unauth.status_code == 401

        # 2. Cookie without Origin/Referer -> 403 CSRF
        client.cookies.set("nexus_token", tok)
        r_csrf = client.post("/api/coins/redeem", json={"reward_type": "WALLET_INR"})
        assert r_csrf.status_code == 403
        client.cookies.clear()

        # 3. Authenticated missing field -> 422 Pydantic validation
        headers = {"Authorization": f"Bearer {tok}"}
        r_422 = client.post("/api/coins/redeem", json={}, headers=headers)
        assert r_422.status_code == 422

        # 4. Authenticated valid reward types -> 503 FINANCIAL_LOCKED_DETAIL and 0 coin ledger writes
        for rtype in ("WALLET_INR", "TOURNAMENT_PASS", "VALORANT_POINTS", "BGMI_UC"):
            r_503 = client.post(
                "/api/coins/redeem",
                json={"reward_type": rtype, "idempotency_key": f"r5939_{rtype}"},
                headers=headers,
            )
            assert r_503.status_code == 503, f"{rtype} -> {r_503.status_code}: {r_503.text}"
            assert r_503.json().get("detail") == config.FINANCIAL_LOCKED_DETAIL

        chk = sqlite3.connect(str(db_path))
        assert chk.execute("SELECT COUNT(*) FROM coin_ledger_entries").fetchone()[0] == 0
        assert chk.execute("SELECT nexus_coins FROM users WHERE id = 'r39_p1'").fetchone()[0] == 5000
        chk.close()

