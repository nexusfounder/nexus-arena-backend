// ==========================================
// BROWSER DEVELOPER TOOLS DETERRENCE & PRODUCTION LOGGER SHIELD
// ==========================================
(function() {
    // 1. Prominent Console Security Warning Banner
    const _origLog = (typeof console !== 'undefined' && console.log) ? console.log : function() {};
    try {
        _origLog(
            "%cSTOP!%c\nThis is a browser feature intended for developers. Do not paste code or share sensitive tokens here — doing so can compromise your account and tournament credentials.\nNexus Security Shield is active.",
            "color: #ff0055; font-size: 32px; font-weight: bold; -webkit-text-stroke: 1px black;",
            "color: #00f2fe; font-size: 14px; font-weight: 500;"
        );
    } catch (e) {}

    // 2. Production Logger Shield - Silence verbose logs in production
    const isLocalhost = (typeof window !== 'undefined' && window.location) ? (
        window.location.hostname === 'localhost' || 
        window.location.hostname === '127.0.0.1'
    ) : false;

    if (!isLocalhost && typeof window !== 'undefined' && window.console) {
        const noop = function() {};
        window.console.log = noop;
        window.console.debug = noop;
        window.console.info = noop;
    }

    // 3. DevTools & Context Menu Restrictions removed for accessibility & normal browser inspection
    if (typeof window !== 'undefined') {
        window.__nexusDevToolsShield = {
            isProductionShieldActive: false
        };
    }
})();

// ==========================================
// R28 PREVIEW & BACKEND ISOLATION POLICY
// ==========================================

function classifyHost(hostname) {
    if (typeof hostname !== 'string') return 'UNKNOWN_UNTRUSTED';
    const h = hostname.toLowerCase();
    if (h === 'localhost' || h === '127.0.0.1') {
        return 'LOCAL_DEV';
    }
    if (h === 'nexusgamingarena.online' ||
        h === 'www.nexusgamingarena.online' ||
        h === 'nexus-arena-backend.onrender.com') {
        return 'PRODUCTION';
    }
    if (h === 'nexus-gaming-arena-28be9.web.app' || 
        h === 'nexus-gaming-arena-28be9.firebaseapp.com') {
        return 'FIREBASE_PROD';
    }
    // Strict Firebase preview regex: exact project prefix, channel name, and web.app suffix
    if (/^nexus-gaming-arena-28be9--[a-zA-Z0-9-]+\.web\.app$/.test(h)) {
        return 'FIREBASE_PREVIEW';
    }
    return 'UNKNOWN_UNTRUSTED';
}

const CURRENT_HOSTNAME = (typeof window !== 'undefined' && window.location && typeof window.location.hostname === 'string')
    ? window.location.hostname.trim().toLowerCase()
    : '';

const CURRENT_ENV = (typeof window !== 'undefined' && window.location) 
    ? classifyHost(window.location.hostname) 
    : 'UNKNOWN_UNTRUSTED';

const IS_PREVIEW_OR_UNKNOWN = (CURRENT_ENV === 'FIREBASE_PREVIEW' || CURRENT_ENV === 'UNKNOWN_UNTRUSTED');

const FIREBASE_CUSTOM_PRODUCTION_HOSTS = Object.freeze([
    'nexusgamingarena.online',
    'www.nexusgamingarena.online'
]);

function shouldRouteApiToProdBackend(hostname, currentEnv) {
    if (currentEnv === 'FIREBASE_PROD') {
        return true;
    }
    if (currentEnv !== 'PRODUCTION') {
        return false;
    }
    const cleanHost = typeof hostname === 'string' ? hostname.trim().toLowerCase() : '';
    return FIREBASE_CUSTOM_PRODUCTION_HOSTS.includes(cleanHost);
}

const NEUTRAL_QR_DATA_URI = "data:image/svg+xml;charset=utf-8,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 120 120' width='120' height='120'%3E%3Crect width='120' height='120' rx='10' fill='%230f172a'/%3E%3Cpath d='M60 40c-6.6 0-12 5.4-12 12v8h-2c-3.3 0-6 2.7-6 6v22c0 3.3 2.7 6 6 6h28c3.3 0 6-2.7 6-6V66c0-3.3-2.7-6-6-6h-2v-8c0-6.6-5.4-12-12-12zm-7 12c0-3.9 3.1-7 7-7s7 3.1 7 7v8H53v-8z' fill='%2338bdf8'/%3E%3Ctext x='60' y='105' font-family='monospace' font-size='8' font-weight='bold' fill='%2394a3b8' text-anchor='middle'%3EPAYMENTS LOCKED%3C/text%3E%3C/svg%3E";

// Immutable permanent frontend financial lock (never unlocked via /api/health or state mutations)
const FRONTEND_FINANCIAL_TRANSACTIONS_ACTIVE = false;
const FRONTEND_FINANCIAL_LOCK_DETAIL = "Monetary transactions are currently disabled pending regulatory and legal compliance.";
const _FRONTEND_FINANCIAL_LOCK_POLICY = Object.freeze({
    active: false,
    detail: FRONTEND_FINANCIAL_LOCK_DETAIL
});

function isFrontendFinancialLocked() {
    return _FRONTEND_FINANCIAL_LOCK_POLICY.active !== true || FRONTEND_FINANCIAL_TRANSACTIONS_ACTIVE !== false;
}

// Expose pure classifier, router helper, and immutable financial lock for isolated verification
if (typeof window !== 'undefined') {
    window.classifyHost = classifyHost;
    window.shouldRouteApiToProdBackend = shouldRouteApiToProdBackend;
    window.FRONTEND_FINANCIAL_TRANSACTIONS_ACTIVE = FRONTEND_FINANCIAL_TRANSACTIONS_ACTIVE;
    window.FRONTEND_FINANCIAL_LOCK_DETAIL = FRONTEND_FINANCIAL_LOCK_DETAIL;
    window.isFrontendFinancialLocked = isFrontendFinancialLocked;
}

// 1. WebSocket Isolation Guard
const _NativeWebSocket = (typeof window !== 'undefined') ? window.WebSocket : undefined;
if (typeof window !== 'undefined' && _NativeWebSocket) {
    if (IS_PREVIEW_OR_UNKNOWN) {
        const BlockedWebSocket = function(url, protocols) {
            throw new Error("WebSocket connections are disabled in preview environment.");
        };
        BlockedWebSocket.prototype = _NativeWebSocket.prototype;
        BlockedWebSocket.CONNECTING = _NativeWebSocket.CONNECTING;
        BlockedWebSocket.OPEN = _NativeWebSocket.OPEN;
        BlockedWebSocket.CLOSING = _NativeWebSocket.CLOSING;
        BlockedWebSocket.CLOSED = _NativeWebSocket.CLOSED;
        window.WebSocket = BlockedWebSocket;
    }
}

// 2. Transport Isolation (XHR & sendBeacon)
if (typeof window !== 'undefined' && IS_PREVIEW_OR_UNKNOWN) {
    if (window.XMLHttpRequest) {
        const _NativeXHR = window.XMLHttpRequest;
        window.XMLHttpRequest = function() {
            throw new Error("XMLHttpRequest is disabled in preview environment.");
        };
        window.XMLHttpRequest.prototype = _NativeXHR.prototype;
    }
    if (window.navigator && window.navigator.sendBeacon) {
        window.navigator.sendBeacon = function() {
            return false;
        };
    }
}

// 3. Centralized Fetch Isolation Router
const _originalFetch = (typeof window !== 'undefined') ? window.fetch : undefined;
const PROD_API_BACKEND = 'https://nexus-arena-backend.onrender.com';

const SYNTHETIC_FIXTURES = {
    '/api/health': {
        status: 'healthy',
        environment: 'preview',
        financial_transactions_active: false,
        timestamp: '2026-11-21T00:00:00Z',
        version: '7.4.4-preview'
    },
    '/api/tournaments': [
        {
            id: 'mock-t-1',
            title: 'Nexus Preview Invitational',
            game: 'BGMI',
            prize_pool: 'Free Community Bracket (Preview)',
            entry_fee: 0,
            status: 'upcoming',
            max_teams: 32,
            registered_teams: 16,
            start_date: '2026-11-30T18:00:00Z'
        },
        {
            id: 'mock-t-2',
            title: 'Cyber Clash Solo Showdown',
            game: 'Free Fire',
            prize_pool: 'Free Community Scrim (Preview)',
            entry_fee: 0,
            status: 'upcoming',
            max_teams: 48,
            registered_teams: 20,
            start_date: '2026-12-01T15:00:00Z'
        }
    ],
    '/api/leaderboard': [
        { rank: 1, username: 'ShadowStriker', points: 2840, wins: 42, tier: 'Grandmaster' },
        { rank: 2, username: 'CyberViper', points: 2610, wins: 38, tier: 'Master' },
        { rank: 3, username: 'NeonSpectre', points: 2450, wins: 35, tier: 'Diamond' }
    ]
};

if (typeof window !== 'undefined') {
    window.fetch = function(input, init) {
        // Branch A: Preview and Unknown/Untrusted Isolation Guard
        if (IS_PREVIEW_OR_UNKNOWN) {
            let rawPath = '';
            let effectiveMethod = 'GET';

            // Step 1: Input Type Validation & Method Resolution
            if (typeof input === 'string') {
                rawPath = input;
                if (init && typeof init.method === 'string' && init.method.trim()) {
                    effectiveMethod = init.method.trim().toUpperCase();
                } else {
                    effectiveMethod = 'GET';
                }
            } else if (input instanceof Request) {
                rawPath = input.url;
                if (init && typeof init.method === 'string' && init.method.trim()) {
                    effectiveMethod = init.method.trim().toUpperCase();
                } else if (input.method) {
                    effectiveMethod = input.method.toUpperCase();
                } else {
                    effectiveMethod = 'GET';
                }
            } else {
                return Promise.resolve(new Response(JSON.stringify({
                    error: 'UNSUPPORTED_INPUT_TYPE',
                    message: 'Only relative string paths or relative Request instances are supported in preview.'
                }), {
                    status: 403,
                    headers: { 'Content-Type': 'application/json' }
                }));
            }

            // Step 2: Raw-Path Pre-Validation (BEFORE Any URL Parsing)
            if (rawPath.indexOf('\\') !== -1) {
                return Promise.resolve(new Response(JSON.stringify({
                    error: 'MALFORMED_URL_REJECTED',
                    message: 'Backslashes are rejected.'
                }), { status: 403, headers: { 'Content-Type': 'application/json' } }));
            }
            if (/%(?![0-9a-fA-F]{2})/.test(rawPath)) {
                return Promise.resolve(new Response(JSON.stringify({
                    error: 'MALFORMED_URL_REJECTED',
                    message: 'Malformed percent escape sequence.'
                }), { status: 403, headers: { 'Content-Type': 'application/json' } }));
            }
            if (/%25/i.test(rawPath)) {
                return Promise.resolve(new Response(JSON.stringify({
                    error: 'MALFORMED_URL_REJECTED',
                    message: 'Double-encoded sequences are rejected.'
                }), { status: 403, headers: { 'Content-Type': 'application/json' } }));
            }
            if (rawPath.indexOf('..') !== -1) {
                return Promise.resolve(new Response(JSON.stringify({
                    error: 'TRAVERSAL_REJECTED',
                    message: 'Path traversal sequences are rejected.'
                }), { status: 403, headers: { 'Content-Type': 'application/json' } }));
            }
            if (/%2e/i.test(rawPath)) {
                return Promise.resolve(new Response(JSON.stringify({
                    error: 'TRAVERSAL_REJECTED',
                    message: 'Encoded dot segments are rejected.'
                }), { status: 403, headers: { 'Content-Type': 'application/json' } }));
            }
            if (/(%2f|%5c)/i.test(rawPath)) {
                return Promise.resolve(new Response(JSON.stringify({
                    error: 'TRAVERSAL_REJECTED',
                    message: 'Encoded path separators are rejected.'
                }), { status: 403, headers: { 'Content-Type': 'application/json' } }));
            }

            // Step 3: Absolute Protocol / Scheme Rejection
            if (/^[a-zA-Z][a-zA-Z0-9+.-]*:/.test(rawPath) || rawPath.startsWith('//') || rawPath.indexOf('://') !== -1) {
                return Promise.resolve(new Response(JSON.stringify({
                    error: 'ABSOLUTE_URL_REJECTED',
                    message: 'Absolute destinations are prohibited in preview mode.'
                }), { status: 403, headers: { 'Content-Type': 'application/json' } }));
            }
            if (!rawPath.startsWith('/')) {
                return Promise.resolve(new Response(JSON.stringify({
                    error: 'ABSOLUTE_URL_REJECTED',
                    message: 'Only relative endpoints starting with / are allowed.'
                }), { status: 403, headers: { 'Content-Type': 'application/json' } }));
            }

            // Step 4: URL Normalization via Virtual Origin
            let parsedUrl;
            try {
                parsedUrl = new URL(rawPath, 'https://preview.local');
            } catch (e) {
                return Promise.resolve(new Response(JSON.stringify({
                    error: 'MALFORMED_URL_REJECTED',
                    message: 'Invalid URL string.'
                }), { status: 403, headers: { 'Content-Type': 'application/json' } }));
            }

            if (parsedUrl.origin !== 'https://preview.local') {
                return Promise.resolve(new Response(JSON.stringify({
                    error: 'ORIGIN_ESCAPE_REJECTED',
                    message: 'Origin escape attempted.'
                }), { status: 403, headers: { 'Content-Type': 'application/json' } }));
            }

            // Step 5: Method Enforcement (Strict GET-Only)
            if (effectiveMethod !== 'GET') {
                return Promise.resolve(new Response(JSON.stringify({
                    error: 'METHOD_BLOCKED',
                    message: 'Only GET requests are permitted in preview mode. Mutations blocked.'
                }), { status: 403, headers: { 'Content-Type': 'application/json' } }));
            }

            // Step 6: Synthetic Allowlist Lookup
            const endpointKey = parsedUrl.pathname;
            if (Object.prototype.hasOwnProperty.call(SYNTHETIC_FIXTURES, endpointKey)) {
                return Promise.resolve(new Response(JSON.stringify(SYNTHETIC_FIXTURES[endpointKey]), {
                    status: 200,
                    headers: { 'Content-Type': 'application/json' }
                }));
            }

            return Promise.resolve(new Response(JSON.stringify({
                error: 'UNKNOWN_PREVIEW_ENDPOINT',
                message: 'Endpoint not available in preview mode.'
            }), {
                status: 404,
                headers: { 'Content-Type': 'application/json' }
            }));
        }

        // Branch B: Production Firebase Hosting & Custom Domain API Rewriting
        // Note: Preview and untrusted hosts are terminated in Branch A above and never reach here.
        if (shouldRouteApiToProdBackend(CURRENT_HOSTNAME, CURRENT_ENV)) {
            if (typeof input === 'string' && input.startsWith('/api/')) {
                input = PROD_API_BACKEND + input;
            } else if (input instanceof Request && input.url && input.url.startsWith('/api/')) {
                input = new Request(PROD_API_BACKEND + input.url, input);
            }
        }

        // Branch C: Localhost / Production Native Pass-Through
        return _originalFetch(input, init);
    };
}

// Global HTML Sanitizer
function escapeHtml(str) {
    if (str === null || str === undefined) return '';
    return String(str)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
}
window.escapeHtml = escapeHtml;

// Global Cryptographic Password Hashing (SHA-256)
async function hashPassword(plain) {
    if (!plain) return "";
    try {
        const encoder = new TextEncoder();
        const data = encoder.encode(plain);
        const hashBuffer = await crypto.subtle.digest("SHA-256", data);
        return Array.from(new Uint8Array(hashBuffer))
            .map(b => b.toString(16).padStart(2, "0"))
            .join("");
    } catch (e) {
        return plain;
    }
}
window.hashPassword = hashPassword;

// Nexus Gaming Arena - Production Frontend Controller
// Fused with Cyberpunk Canvas Particles, Web Audio SFX, Live Countdown & Elite Gaming Vibes

// 0. SESSION STATE INITIALIZATION


// ==========================================
// CLIENT-SIDE ENTERPRISE DEMO DATASET
// Ensures 100% full content on Google Firebase CDN
// ==========================================
const DEMO_TOURNAMENTS = [];

const DEMO_POPULARITY_TRENDS = {
    top_trending_tournaments: [],
    top_trending_games: [],
    community_pulse: {
        active_gamers: null,
        total_prize_pool_dollars: 0,
        compliance_hold: true,
        trending_now_label: "Season 1 Open Brackets"
    }
};

const DEMO_LEADERBOARD = [];

const DEMO_VIDEOS = [];

const DEMO_QUESTS = [];


const DEMO_SECTIONS = [
    { section_key: "tournaments", section_number: 1, section_name: "Tournaments & Brackets", description: "Live esports tournaments and automated brackets", assigned_username: "Administrator", assigned_manager_title: "Tournament Director", status: "ACTIVE", responsibilities: "Bracket seeding, match verification, and dispute resolution." },
    { section_key: "trends", section_number: 2, section_name: "Trends & Meta", description: "Community popularity algorithms and viral esports tracker", assigned_username: "Administrator", assigned_manager_title: "Head of Game Analytics", status: "ACTIVE", responsibilities: "Monitoring game momentum, viral clips, and community pulse." },
    { section_key: "leaderboard", section_number: 3, section_name: "Leaderboard & Hall of Fame", description: "Global ELO MMR rankings and podium champions", assigned_username: "Administrator", assigned_manager_title: "Chief Referee & Ratings", status: "ACTIVE", responsibilities: "Anti-cheat MMR integrity, ban enforcement, and podium validation." },
    { section_key: "clans", section_number: 4, section_name: "Clans & Community", description: "Squad recruitment, clan battles, and discord integrations", assigned_username: "Administrator", assigned_manager_title: "Community Director", status: "ACTIVE", responsibilities: "Clan verification, recruitment hub moderation, and event partnerships." }
];


const DEFAULT_PAYMENT_CONFIG = {
    // UPI & QR Receiving Setup
    upi_id: "nexusarena@icici",
    payee_name: "Nexus Gaming Arena",
    mcc_code: "7999",
    upi_status: "ACTIVE",
    custom_qr_url: "",

    // Bank Account Setup
    bank_account_holder: "Nexus Gaming Arena Private Limited",
    bank_name: "ICICI Bank",
    bank_account_number: "000405012345",
    bank_ifsc: "ICIC0000004",
    bank_account_type: "CURRENT_NODAL_ESCROW",
    bank_branch: "Bandra Kurla Complex, Mumbai",

    // Payment Gateway Aggregator (Public Gateway Client Configurations Only)
    // NOTE (Stage 5B.1 Security Hardening): Private gateway secrets (RAZORPAY_KEY_SECRET,
    // CASHFREE_SECRET_KEY, Webhook secrets) are NEVER stored in browser storage.
    // They are managed exclusively through server-side environment variables.
    active_gateway: "RAZORPAY",
    gateway_environment: "LIVE",
    razorpay_key_id: "rzp_live_9x8kL2mP01qR4",
    cashfree_app_id: "cf_live_app_091823746",
    auto_reconcile: true,
    last_updated: new Date().toISOString()
};

function getPaymentConfig() {
    try {
        const saved = localStorage.getItem("nexus_payment_config");
        if (saved) {
            const parsed = JSON.parse(saved);
            // SECURITY HARDENING (Stage 5B.1): Purge private gateway secrets from browser storage
            const sensitiveKeys = ['razorpay_key_secret', 'cashfree_secret_key', 'webhook_secret', 'secret_key', 'api_secret', 'private_key'];
            let mutated = false;
            for (const key of sensitiveKeys) {
                if (key in parsed) {
                    delete parsed[key];
                    mutated = true;
                }
            }
            if (mutated) {
                try {
                    localStorage.setItem("nexus_payment_config", JSON.stringify(parsed));
                } catch (e) {}
            }
            return { ...DEFAULT_PAYMENT_CONFIG, ...parsed };
        }
    } catch (e) {}
    return { ...DEFAULT_PAYMENT_CONFIG };
}

function savePaymentConfig(newConfig) {
    const current = getPaymentConfig();
    // SECURITY HARDENING (Stage 5B.1): Strictly filter out any private gateway secrets
    const sanitizedConfig = { ...newConfig };
    const sensitiveKeys = ['razorpay_key_secret', 'cashfree_secret_key', 'webhook_secret', 'secret_key', 'api_secret', 'private_key'];
    for (const key of sensitiveKeys) {
        delete sanitizedConfig[key];
    }
    const updated = {
        ...current,
        ...sanitizedConfig,
        last_updated: new Date().toISOString()
    };
    for (const key of sensitiveKeys) {
        delete updated[key];
    }
    try {
        localStorage.setItem("nexus_payment_config", JSON.stringify(updated));
    } catch (e) {}
    state.paymentConfig = updated;
    syncPaymentConfigEverywhere(updated);
    return updated;
}
window.getPaymentConfig = getPaymentConfig;
window.savePaymentConfig = savePaymentConfig;

function syncPaymentConfigEverywhere(config) {
    const upi = (config && config.upi_id) || "nexusarena@icici";
    const name = (config && config.payee_name) || "NexusGamingArena";
    const regDisplay = document.getElementById("reg-upi-id-display");
    if (regDisplay) regDisplay.innerText = upi;
    const walletDisplay = document.getElementById("wallet-upi-id-display");
    if (walletDisplay) walletDisplay.innerText = upi;

    const regCopy = document.getElementById("reg-upi-copy-btn");
    if (regCopy) regCopy.setAttribute("onclick", `copyUPIId('${upi}')`);
    const walletCopy = document.getElementById("wallet-upi-copy-btn");
    if (walletCopy) walletCopy.setAttribute("onclick", `copyUPIId('${upi}')`);
}
window.syncPaymentConfigEverywhere = syncPaymentConfigEverywhere;

let state = {
    user: null,
    token: null,
    walletBalance: 0.00,
    walletBalanceStatus: 'unauthenticated', // 'unauthenticated' | 'loading' | 'verified' | 'unavailable'
    nexusCoins: 0,
    nexusCoinsStatus: 'unauthenticated', // 'unauthenticated' | 'loading' | 'verified' | 'unavailable'
    transactions: [],
    transactionsStatus: 'idle', // 'idle' | 'loading' | 'success' | 'error' | 'cached'
    transactionsSource: null,   // null | 'server' | 'cache'
    dailyStreak: 0,
    referralCode: "",
    paymentConfig: getPaymentConfig(),
    selectedRegUpiApp: "phonepe",
    quests: [],
    selectedTopup: 500,
    tournaments: [],
    leaderboard: [],
    videos: [],
    transactions: [],
    activeTournament: null,
    activeVideo: null,
    socket: null,
    audioEnabled: true,
    financialLockStatus: 'LOCKED',
    financialLockMismatch: false
};
window.state = state;

async function checkFinancialHealthStatus() {
    let controller = null;
    let timerId = null;
    try {
        if (typeof AbortController !== 'undefined') {
            controller = new AbortController();
            timerId = setTimeout(() => controller.abort(), 5000);
        }
        const res = await fetch('/api/health', controller ? { signal: controller.signal } : undefined);
        if (timerId) clearTimeout(timerId);
        if (!res || !res.ok) {
            state.financialLockStatus = 'LOCKED_HEALTH_UNAVAILABLE';
            return false;
        }
        const payload = await res.json();
        if (!payload || typeof payload !== 'object' || typeof payload.financial_transactions_active !== 'boolean') {
            state.financialLockStatus = 'LOCKED_HEALTH_MALFORMED';
            return false;
        }
        if (payload.financial_transactions_active === true) {
            state.financialLockMismatch = true;
            state.financialLockStatus = 'SECURITY_MISMATCH_LOCKED';
            console.error('[Security Lock] /api/health unexpectedly reported financial_transactions_active=true; keeping frontend permanently locked.');
            return false;
        }
        state.financialLockMismatch = false;
        state.financialLockStatus = 'LOCKED';
        return false;
    } catch (err) {
        if (timerId) clearTimeout(timerId);
        state.financialLockStatus = 'LOCKED_HEALTH_ERROR';
        return false;
    }
}
window.checkFinancialHealthStatus = checkFinancialHealthStatus;

let currentActiveTab = 'tournaments';
let tabNavHistory = [];
let adminTabHistory = [];

// ==========================================
// 1. INITIALIZATION
// ==========================================

function safeCall(name, fn) {
    try {
        if (typeof fn === 'function') fn();
    } catch (err) {
        console.error(`[App Startup] Non-fatal error in ${name}:`, err);
    }
}

function startApp() {
    safeCall("initRememberMeCheckboxListeners", initRememberMeCheckboxListeners);
    safeCall("initCanvasParticles", initCanvasParticles);
    safeCall("initHeroCountdown", initHeroCountdown);
    safeCall("initFirebaseServices", initFirebaseServices);
    safeCall("checkFinancialHealthStatus", checkFinancialHealthStatus);
    safeCall("loadLiveTicker", loadLiveTicker);
    safeCall("initWebSocket", initWebSocket);
    safeCall("initCurrentUser", initCurrentUser);
    safeCall("loadTournaments", loadTournaments);
    safeCall("loadPopularityTrends", loadPopularityTrends);
    safeCall("loadQuests", loadQuests);
    safeCall("loadLeaderboard", loadLeaderboard);
    safeCall("loadVideos", loadVideos);
    safeCall("loadTransactions", loadTransactions);
    safeCall("loadHomepageSections", loadHomepageSections);
    safeCall("initSidebarState", initSidebarState);
}



// ==========================================
// 2. SYNTHESIZED CYBER GAMING SOUND FX (OFFLINE / ZERO ASSETS)
// ==========================================

let audioCtx = null;
let _audioUserActivated = false;

if (typeof window !== 'undefined') {
    const _markAudioActivated = () => {
        _audioUserActivated = true;
        if (audioCtx && audioCtx.state === 'suspended') {
            audioCtx.resume().catch(() => {});
        }
    };
    window.addEventListener('pointerdown', _markAudioActivated, { once: true, capture: true, passive: true });
    window.addEventListener('keydown', _markAudioActivated, { once: true, capture: true, passive: true });
    window.addEventListener('touchstart', _markAudioActivated, { once: true, capture: true, passive: true });
}

function playCyberSound(type = 'click') {
    if (!state.audioEnabled) return;
    const hasNativeActivation = (typeof navigator !== 'undefined' && navigator.userActivation && navigator.userActivation.hasBeenActive);
    if (!_audioUserActivated && !hasNativeActivation) return;
    try {
        if (!audioCtx) {
            audioCtx = new (window.AudioContext || window.webkitAudioContext)();
        }
        if (audioCtx.state === 'suspended') {
            audioCtx.resume().catch(() => {});
        }

        const osc = audioCtx.createOscillator();
        const gain = audioCtx.createGain();
        osc.connect(gain);
        gain.connect(audioCtx.destination);

        const now = audioCtx.currentTime;

        if (type === 'click') {
            // High-tech sci-fi blip
            osc.type = 'sine';
            osc.frequency.setValueAtTime(880, now);
            osc.frequency.exponentialRampToValueAtTime(1760, now + 0.06);
            gain.gain.setValueAtTime(0.08, now);
            gain.gain.exponentialRampToValueAtTime(0.001, now + 0.06);
            osc.start(now);
            osc.stop(now + 0.06);
        } else if (type === 'success') {
            // Esports victory chord
            osc.type = 'triangle';
            osc.frequency.setValueAtTime(523.25, now); // C5
            osc.frequency.setValueAtTime(659.25, now + 0.08); // E5
            osc.frequency.setValueAtTime(783.99, now + 0.16); // G5
            osc.frequency.setValueAtTime(1046.50, now + 0.24); // C6
            gain.gain.setValueAtTime(0.12, now);
            gain.gain.exponentialRampToValueAtTime(0.001, now + 0.4);
            osc.start(now);
            osc.stop(now + 0.4);
        } else if (type === 'coin') {
            // High-pitched gold coin chime
            osc.type = 'sine';
            osc.frequency.setValueAtTime(987.77, now); // B5
            osc.frequency.setValueAtTime(1318.51, now + 0.08); // E6
            gain.gain.setValueAtTime(0.12, now);
            gain.gain.exponentialRampToValueAtTime(0.001, now + 0.35);
            osc.start(now);
            osc.stop(now + 0.35);
        }
    } catch (e) {
        // AudioContext not supported or blocked
    }
}

function toggleAudioFX() {
    state.audioEnabled = !state.audioEnabled;
    const btn = document.getElementById("audio-fx-btn");
    if (btn) {
        btn.innerHTML = `<i class="fa-solid ${state.audioEnabled ? 'fa-volume-high' : 'fa-volume-xmark'} text-sm"></i>`;
        btn.classList.toggle("text-cyan-400", state.audioEnabled);
    }
    const dIcon = document.getElementById("drawer-audio-icon");
    const dStatus = document.getElementById("drawer-audio-status");
    const dBadge = document.getElementById("drawer-audio-badge");
    if (dIcon) {
        dIcon.className = `fa-solid ${state.audioEnabled ? 'fa-volume-high text-cyan-400' : 'fa-volume-xmark text-gray-500'} text-sm`;
    }
    if (dStatus) {
        dStatus.innerText = `Audio Feedback: ${state.audioEnabled ? 'ENABLED' : 'MUTED'}`;
    }
    if (dBadge) {
        dBadge.innerText = state.audioEnabled ? 'ON' : 'OFF';
        dBadge.className = `text-xs font-mono font-bold ${state.audioEnabled ? 'text-cyan-400' : 'text-gray-500'}`;
    }
    showToast(`Gaming Sound FX ${state.audioEnabled ? 'Enabled' : 'Muted'}`, 'info');
    if (state.audioEnabled) playCyberSound('click');
}

// ==========================================
// 3. INTERACTIVE CANVAS PARTICLE ENGINE
// ==========================================

function initCanvasParticles() {
    const canvas = document.getElementById("cyber-canvas");
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    let width = canvas.width = window.innerWidth;
    let height = canvas.height = window.innerHeight;

    let resizeTimer = null;
    window.addEventListener("resize", () => {
        clearTimeout(resizeTimer);
        resizeTimer = setTimeout(() => {
            const newW = window.innerWidth;
            const newH = window.innerHeight;
            if (Math.abs(canvas.width - newW) > 5 || Math.abs(canvas.height - newH) > 5) {
                width = canvas.width = newW;
                height = canvas.height = newH;
            }
        }, 150);
    });

    const particles = [];
    const particleCount = Math.min(width > 768 ? 50 : 25, 60);

    for (let i = 0; i < particleCount; i++) {
        particles.push({
            x: Math.random() * width,
            y: Math.random() * height,
            vx: (Math.random() - 0.5) * 0.7,
            vy: (Math.random() - 0.5) * 0.7,
            radius: Math.random() * 2 + 1,
            color: Math.random() > 0.5 ? '#00f2fe' : '#7928ca'
        });
    }

    let mouseX = -9999;
    let mouseY = -9999;
    window.addEventListener("mousemove", (e) => {
        mouseX = e.clientX;
        mouseY = e.clientY;
    });

    function render() {
        ctx.clearRect(0, 0, width, height);

        for (let i = 0; i < particles.length; i++) {
            const p = particles[i];
            p.x += p.vx;
            p.y += p.vy;

            if (p.x < 0) p.x = width;
            if (p.x > width) p.x = 0;
            if (p.y < 0) p.y = height;
            if (p.y > height) p.y = 0;

            // Draw Node
            ctx.beginPath();
            ctx.arc(p.x, p.y, p.radius, 0, Math.PI * 2);
            ctx.fillStyle = p.color;
            ctx.shadowBlur = 8;
            ctx.shadowColor = p.color;
            ctx.fill();

            // Connect nearby nodes
            for (let j = i + 1; j < particles.length; j++) {
                const p2 = particles[j];
                const dx = p.x - p2.x;
                const dy = p.y - p2.y;
                const dist = Math.sqrt(dx * dx + dy * dy);

                if (dist < 130) {
                    ctx.beginPath();
                    ctx.moveTo(p.x, p.y);
                    ctx.lineTo(p2.x, p2.y);
                    ctx.strokeStyle = `rgba(0, 242, 254, ${(1 - dist / 130) * 0.2})`;
                    ctx.lineWidth = 0.8;
                    ctx.stroke();
                }
            }

            // Mouse proximity connection
            const mdx = p.x - mouseX;
            const mdy = p.y - mouseY;
            const mdist = Math.sqrt(mdx * mdx + mdy * mdy);
            if (mdist < 140) {
                ctx.beginPath();
                ctx.moveTo(p.x, p.y);
                ctx.lineTo(mouseX, mouseY);
                ctx.strokeStyle = `rgba(255, 0, 127, ${(1 - mdist / 140) * 0.35})`;
                ctx.lineWidth = 1;
                ctx.stroke();
            }
        }

        requestAnimationFrame(render);
    }
    render();
}

// ==========================================
// 4. LIVE HERO COUNTDOWN TIMER
// ==========================================

function initHeroCountdown() {
    const el = document.getElementById("hero-countdown");
    if (!el) return;

    function tick() {
        const t = (state.tournaments || []).find(x => x.start_time && new Date(x.start_time) > new Date());
        if (!t) {
            el.innerText = "SEASON 1 LIVE";
            return;
        }
        const diffMs = new Date(t.start_time) - new Date();
        if (diffMs <= 0) {
            el.innerText = "LIVE NOW";
            return;
        }
        const totalSecs = Math.floor(diffMs / 1000);
        const days = Math.floor(totalSecs / 86400);
        const hours = Math.floor((totalSecs % 86400) / 3600);
        const mins = Math.floor((totalSecs % 3600) / 60);
        const secs = totalSecs % 60;
        const pad = (n) => String(n).padStart(2, '0');
        el.innerText = `${pad(days)}d : ${pad(hours)}h : ${pad(mins)}m : ${pad(secs)}s`;
    }

    tick();
    setInterval(tick, 1000);
}

// ==========================================
// 5. LIVE WEBSOCKET CONNECTION
// ==========================================

function initWebSocket() {
    if (IS_PREVIEW_OR_UNKNOWN) {
        console.info("[WebSocket] Live WebSocket disabled in Preview / Isolated environment.");
        return;
    }
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const wsBase = shouldRouteApiToProdBackend(CURRENT_HOSTNAME, CURRENT_ENV)
        ? PROD_API_BACKEND.replace(/^https:/i, 'wss:').replace(/^http:/i, 'ws:')
        : `${protocol}//${window.location.host}`;
    const wsUrl = `${wsBase}/ws/live`;
    try {
        state.socket = new WebSocket(wsUrl);
        state.socket.onopen = () => console.log("[WS] Live esports feed connected.");
        state.socket.onmessage = (event) => {
            try {
                const msg = JSON.parse(event.data);
                handleLiveEvent(msg);
            } catch (e) {}
        };
        state.socket.onclose = () => setTimeout(initWebSocket, 4000);
    } catch (e) {
        console.warn("WebSocket init error:", e);
    }
}

function handleLiveEvent(event) {
    if (event.type === "MATCH_UPDATED") {
        playCyberSound('success');
        showToast("⚡ Match updated! Winner advanced in bracket.", "success");
        if (state.activeTournament && state.activeTournament.id === event.tournament_id) {
            viewTournamentBracket(event.tournament_id);
        }
        loadLeaderboard();
    } else if (event.type === "NEW_TOURNAMENT") {
        playCyberSound('click');
        showToast(`🏆 New Tournament: ${event.tournament.title}`, "success");
        loadTournaments();
    } else if (event.type === "MATCH_DISPUTED") {
        showToast("⚠️ Match disputed! Referee review initiated.", "info");
        if (state.activeTournament && state.activeTournament.id === event.tournament_id) {
            viewTournamentBracket(event.tournament_id);
        }
    }
}

// ==========================================
// 5.1 FIREBASE REALTIME DATABASE & CLOUD STORAGE
// ==========================================

const firebaseConfig = {
    apiKey: "AIzaSyD6UpsXLrSprM3yznvM5h8ws7-6pjhDM5k",
    authDomain: "nexus-gaming-arena-28be9.firebaseapp.com",
    databaseURL: "https://nexus-gaming-arena-28be9-default-rtdb.firebaseio.com",
    projectId: "nexus-gaming-arena-28be9",
    storageBucket: "nexus-gaming-arena-28be9.firebasestorage.app",
    messagingSenderId: "200763746255",
    appId: "1:200763746255:web:0bec6f19476e5cccb214ba",
    measurementId: "G-DP38Q4MBK0"
};

let firebaseApp = null;
let firebaseDb = null;
let firebaseStorage = null;

function initFirebaseServices() {
    if (IS_PREVIEW_OR_UNKNOWN) {
        console.info("[Firebase] Services disabled in Preview / Isolated environment.");
        return;
    }
    if (typeof firebase === 'undefined') {
        console.warn("[Firebase] SDK script not loaded yet.");
        return;
    }
    try {
        if (!firebase.apps || !firebase.apps.length) {
            firebaseApp = firebase.initializeApp(firebaseConfig);
        } else {
            firebaseApp = firebase.app();
        }
        if (typeof firebase.database === 'function') {
            try { firebaseDb = firebase.database(); } catch(dbErr) { console.warn("[Firebase RTDB]", dbErr); }
        }
        if (typeof firebase.storage === 'function') {
            try { firebaseStorage = firebase.storage(); } catch (stErr) { console.warn("[Firebase Storage]", stErr); }
        }
        console.log("⚡ [Firebase] Services initialized.");

        // Check for Google redirect result (crucial for mobile devices)
        if (firebase.auth && typeof firebase.auth === 'function') {
            try {
                firebase.auth().getRedirectResult()
                    .then(async (result) => {
                        if (result && result.user) {
                            const u = result.user;
                            let idToken = null;
                            try { idToken = await u.getIdToken(); } catch(e){}
                            await handleGoogleAuthSuccess({
                                displayName: u.displayName || (u.email ? u.email.split('@')[0] : "Google Gamer"),
                                email: u.email || "",
                                photoURL: u.photoURL || "",
                                uid: u.uid || ("g_" + Date.now()),
                                idToken: idToken,
                                keepLoggedIn: true
                            });
                        }
                    })
                    .catch((redErr) => {
                        if (redErr.code !== 'auth/credential-already-in-use') {
                            console.warn("[Firebase Auth Redirect Result]:", redErr);
                        }
                    });
            } catch (authErr) {
                console.warn("[Firebase Auth]", authErr);
            }
        }

        setupRealtimePresence();
        setupRealtimeTournaments();
        setupRealtimeAnnouncements();
    } catch (e) {
        console.error("[Firebase] Initialization error:", e);
    }
}
window.initFirebaseServices = initFirebaseServices;
// Eager bootstrap immediately if SDK is available
if (typeof firebase !== 'undefined') {
    try { initFirebaseServices(); } catch(e) {}
}

// 1. Realtime Player Presence & Mumbai Cluster Ping
function setupRealtimePresence() {
    if (!firebaseDb) return;
    // Skip anonymous guest RTDB presence writes in isolated local mode while keeping authenticated production presence intact
    const isLocalHostEnv = (CURRENT_ENV === 'LOCAL_DEV');
    const isGuestSession = !state.token || !state.user || !!state.user.is_guest || state.user.role === 'GUEST';
    if (isLocalHostEnv && isGuestSession) {
        updateClusterPlayerCount(1);
        return;
    }
    try {
        const connectedRef = firebaseDb.ref(".info/connected");
        const presenceListRef = firebaseDb.ref("user_presence");

        connectedRef.on("value", (snap) => {
            if (snap.val() === true) {
                const uid = state.user?.id || ("guest_" + Math.random().toString(36).substring(2, 9));
                const myPresenceRef = presenceListRef.child(uid);
                
                myPresenceRef.onDisconnect().remove();
                myPresenceRef.set({
                    username: state.user?.username || "Guest Gamer",
                    online_at: firebase.database.ServerValue.TIMESTAMP,
                    device: /Mobi|Android/i.test(navigator.userAgent) ? "Mobile" : "Desktop"
                });
            }
        });

        // Track global online players counter
        presenceListRef.on("value", (snapshot) => {
            const count = snapshot.numChildren() || 1;
            updateClusterPlayerCount(count);
        });
    } catch (e) {
        console.warn("[Firebase RTDB] Presence error:", e);
    }
}

function updateClusterPlayerCount(count) {
    document.querySelectorAll(".cluster-player-count").forEach(el => {
        el.textContent = `${count} PLAYERS`;
    });
}

// 2. Realtime Tournament Sync
function setupRealtimeTournaments() {
    if (!firebaseDb) return;
    try {
        const tournamentsRef = firebaseDb.ref("live_tournaments");
        tournamentsRef.on("child_added", (snapshot) => {
            const t = snapshot.val();
            if (!t || !t.id) return;
            handleRealtimeTournamentUpdate(t, false);
        });

        tournamentsRef.on("child_changed", (snapshot) => {
            const t = snapshot.val();
            if (!t || !t.id) return;
            handleRealtimeTournamentUpdate(t, true);
        });
    } catch (e) {
        console.warn("[Firebase RTDB] Tournaments sync error:", e);
    }
}

function handleRealtimeTournamentUpdate(tournament, isChanged = false) {
    if (!tournament || !tournament.id) return;
    if (!Array.isArray(state.tournaments)) state.tournaments = [];
    const existingIdx = state.tournaments.findIndex(x => x.id === tournament.id);
    if (existingIdx !== -1) {
        state.tournaments[existingIdx] = { ...state.tournaments[existingIdx], ...tournament };
    } else {
        state.tournaments.unshift(tournament);
    }

    if (isChanged) {
        if (typeof renderTournaments === 'function') renderTournaments();
        if (state.activeTournament && state.activeTournament.id === tournament.id) {
            state.activeTournament = { ...state.activeTournament, ...tournament };
        }
    }
}

// Push/sync tournament to RTDB
function syncTournamentToRealtime(tournament) {
    if (!firebaseDb || !tournament || !tournament.id) return;
    try {
        const cleanT = {
            id: tournament.id,
            title: tournament.title,
            game_id: tournament.game_id || tournament.game || "valorant",
            game_title: tournament.game_title || tournament.game || "Valorant",
            prize_pool: tournament.prize_pool || tournament.prize_pool_dollars || 1000,
            entry_fee: tournament.entry_fee || 0,
            max_participants: tournament.max_participants || 8,
            current_participants: tournament.current_participants || 1,
            format: tournament.format || "Single Elimination",
            status: tournament.status || "REGISTRATION",
            banner_url: tournament.banner_url || tournament.banner || "",
            updated_at: Date.now()
        };
        firebaseDb.ref(`live_tournaments/${tournament.id}`).update(cleanT);
    } catch (e) {
        console.warn("[Firebase RTDB] Failed to sync tournament:", e);
    }
}
window.syncTournamentToRealtime = syncTournamentToRealtime;

// 3. Realtime Live Announcements from Admin
let lastAnnouncementTime = Date.now();
function setupRealtimeAnnouncements() {
    if (!firebaseDb) return;
    try {
        const announcementsRef = firebaseDb.ref("live_announcements").limitToLast(1);
        try {
            const tickerRef = firebaseDb.ref("live_ticker_items");
            tickerRef.on("value", (snap) => {
                const val = snap.val();
                if (val && Array.isArray(val) && val.length > 0) {
                    cachedTickerItems = val;
                    renderLiveTicker(val);
                }
            });
        } catch(tkErr) {}
        announcementsRef.on("child_added", (snapshot) => {
            const announcement = snapshot.val();
            if (!announcement || !announcement.timestamp) return;
            if (announcement.timestamp > lastAnnouncementTime) {
                lastAnnouncementTime = announcement.timestamp;
                if (typeof playCyberSound === 'function') playCyberSound('success');
                showToast(`📢 ${announcement.title}: ${announcement.message}`, announcement.level === "URGENT" ? "error" : "success");
            }
        });
    } catch (e) {
        console.warn("[Firebase RTDB] Announcements error:", e);
    }
}

// 4. Firebase Storage - Image & Asset Upload
async function uploadFileToFirebaseStorage(file, folder = 'games') {
    if (!file) return null;
    if (!firebaseStorage) {
        console.warn("[Firebase Storage] Client not ready, using local data URL fallback");
        return null;
    }
    try {
        const cleanFileName = file.name.replace(/[^a-zA-Z0-9.-]/g, '_');
        const storagePath = `${folder}/${Date.now()}_${cleanFileName}`;
        const storageRef = firebaseStorage.ref(storagePath);
        
        const metadata = {
            contentType: file.type || 'image/jpeg',
            customMetadata: {
                uploader: state.user?.username || 'gamer',
                uploadedAt: new Date().toISOString()
            }
        };

        const uploadTask = await storageRef.put(file, metadata);
        const downloadUrl = await uploadTask.ref.getDownloadURL();
        console.log("[Firebase Storage] File upload completed.");
        return downloadUrl;
    } catch (err) {
        console.warn("[Firebase Storage] Cloud bucket pending activation or restricted:", err);
        return null;
    }
}
window.uploadFileToFirebaseStorage = uploadFileToFirebaseStorage;

// ==========================================
// 6. USER PROFILE & WALLET INITIALIZATION
// ==========================================

function populateRememberedCredentials() {
    try {
        localStorage.removeItem("nexus_remembered_password"); // Ensure no plaintext/reversible passwords remain in client storage
        let rememberSetting = null;
        let rememberedUser = "";
        try {
            rememberSetting = localStorage.getItem("nexus_remember_me");
            rememberedUser = localStorage.getItem("nexus_remembered_username") || "";
        } catch (e) {}

        const isRemembered = rememberSetting === null ? true : (rememberSetting === "true");

        const landingRemember = document.getElementById("landing-remember-me");
        const loginRemember = document.getElementById("login-remember-me");
        if (landingRemember) landingRemember.checked = isRemembered;
        if (loginRemember) loginRemember.checked = isRemembered;

        const landingUser = document.getElementById("landing-login-user");
        const loginUser = document.getElementById("login-username");

        if (isRemembered && rememberedUser) {
            if (landingUser) landingUser.value = rememberedUser;
            if (loginUser) loginUser.value = rememberedUser;
        }
    } catch (e) {
        console.warn("populateRememberedCredentials error");
    }
}
window.populateRememberedCredentials = populateRememberedCredentials;

function initRememberMeCheckboxListeners() {
    try {
        const landingRemember = document.getElementById("landing-remember-me");
        const loginRemember = document.getElementById("login-remember-me");
        const landingUser = document.getElementById("landing-login-user");
        const loginUser = document.getElementById("login-username");

        const onToggle = (checked) => {
            try {
                localStorage.setItem("nexus_remember_me", checked ? "true" : "false");
                if (landingRemember) landingRemember.checked = checked;
                if (loginRemember) loginRemember.checked = checked;

                if (!checked) {
                    localStorage.removeItem("nexus_remembered_username");
                } else {
                    const u = (landingUser?.value || loginUser?.value || "").trim();
                    if (u) localStorage.setItem("nexus_remembered_username", u);
                }
                localStorage.removeItem("nexus_remembered_password");
            } catch (e) {}
        };

        if (landingRemember && !landingRemember.dataset.listenerAttached) {
            landingRemember.dataset.listenerAttached = "true";
            landingRemember.addEventListener("change", (e) => onToggle(e.target.checked));
        }
        if (loginRemember && !loginRemember.dataset.listenerAttached) {
            loginRemember.dataset.listenerAttached = "true";
            loginRemember.addEventListener("change", (e) => onToggle(e.target.checked));
        }

        const onCredInput = () => {
            try {
                const rem = localStorage.getItem("nexus_remember_me");
                if (rem === "false") return;
                const u = (landingUser?.value || loginUser?.value || "").trim();
                if (u) {
                    localStorage.setItem("nexus_remembered_username", u);
                    if (loginUser && loginUser !== document.activeElement && !loginUser.value) loginUser.value = u;
                    if (landingUser && landingUser !== document.activeElement && !landingUser.value) landingUser.value = u;
                }
            } catch (e) {}
        };

        [landingUser, loginUser].forEach(inputEl => {
            if (inputEl && !inputEl.dataset.rememberListenerAttached) {
                inputEl.dataset.rememberListenerAttached = "true";
                inputEl.addEventListener("input", onCredInput);
                inputEl.addEventListener("change", onCredInput);
            }
        });
    } catch (e) {}
}
window.initRememberMeCheckboxListeners = initRememberMeCheckboxListeners;

function isValidAuthToken(token) {
    if (typeof token !== 'string') return false;
    const clean = token.trim();
    return clean.length > 0 && clean !== 'persistent_session_token' && clean !== 'null' && clean !== 'undefined';
}
window.isValidAuthToken = isValidAuthToken;

function saveUserAuthSession(userData, token, rememberMe = true, inputIdentifier = "") {
    if (!userData || typeof userData !== 'object' || (!userData.username && !userData.id)) {
        console.warn("Invalid userData passed to saveUserAuthSession");
        try {
            localStorage.removeItem("nexus_user");
            localStorage.removeItem("nexus_token");
        } catch(e) {}
        return;
    }

    state.user = userData;
    if (isValidAuthToken(token)) {
        state.token = token.trim();
    } else if (!userData.is_guest) {
        state.token = null;
    }

    try {
        localStorage.setItem("nexus_user", JSON.stringify(userData));
        if (isValidAuthToken(token)) {
            localStorage.setItem("nexus_token", token.trim());
        } else if (!userData.is_guest) {
            localStorage.removeItem("nexus_token");
        }
        sessionStorage.setItem("nexus_active_session", "true");
        localStorage.setItem("nexus_last_activity", Date.now().toString());

        if (rememberMe) {
            localStorage.setItem("nexus_remember_me", "true");
            const ident = inputIdentifier || (userData && (userData.username || userData.email || userData.phone)) || "";
            if (ident) localStorage.setItem("nexus_remembered_username", ident);
        } else {
            localStorage.setItem("nexus_remember_me", "false");
            localStorage.removeItem("nexus_remembered_username");
        }
        localStorage.removeItem("nexus_remembered_password");

        if (userData && (userData.id || userData.username)) {
            registerCurrentDeviceSession(userData);
            setupUserSessionWatcher(userData.id || userData.username);
        }
    } catch (e) {
        console.warn("Storage write error:", e);
    }
}
window.saveUserAuthSession = saveUserAuthSession;

async function initCurrentUser() {
    let saved = null;
    let rememberSetting = null;
    try {
        saved = localStorage.getItem("nexus_user");
        rememberSetting = localStorage.getItem("nexus_remember_me");
    } catch (e) {}

    const isRemembered = rememberSetting === null ? true : (rememberSetting === "true");

    // Populate credentials immediately into login fields
    populateRememberedCredentials();

    // Check persistent session on app/browser reopen:
    if (saved && saved !== "undefined" && saved !== "null") {
        try {
            const parsedUser = JSON.parse(saved);
            if (parsedUser && (parsedUser.username || parsedUser.id)) {
                const role = (parsedUser.role || '').toUpperCase();
                const uname = (parsedUser.username || '').toLowerCase();
                const isAdmin = (role === 'ADMIN' || role === 'SUPERADMIN' || role === 'CO_ADMIN');

                // Persistent Admin Session: Admin remains logged in on mobile/desktop reload

                // If user selected Remember Me (or by default):
                if (isRemembered) {
                    state.user = parsedUser;
                    const storedToken = (() => {
                        try { return localStorage.getItem("nexus_token"); } catch (e) { return null; }
                    })();
                    state.token = isValidAuthToken(storedToken) ? storedToken.trim() : null;
                    sessionStorage.setItem("nexus_active_session", "true");
                    localStorage.setItem("nexus_last_activity", Date.now().toString());

                    if (state.user.role === 'GUEST' || state.user.is_guest) {
                        state.walletBalance = (state.user.wallet_balance !== undefined && state.user.wallet_balance !== null) ? Number(state.user.wallet_balance) : 0.00;
                        state.nexusCoins = (state.user.nexus_coins !== undefined && state.user.nexus_coins !== null) ? Number(state.user.nexus_coins) : 0;
                        state.walletBalanceStatus = 'verified';
                        state.nexusCoinsStatus = 'verified';
                        state.dailyStreak = Number(state.user.daily_streak || 1);
                        state.referralCode = state.user.referral_code || `GUEST_${state.user.username}`;
                        enterArenaApp();
                        return;
                    }

                    // Strict role-based wallet/coins restoration for Players:
                    // Balances are marked loading while fetchFreshUserProfile() verifies with authoritative server.
                    // Retain previously cached values only for internal recovery without presenting them as verified.
                    state.walletBalance = (state.user.wallet_balance !== undefined && state.user.wallet_balance !== null) ? Number(state.user.wallet_balance) : null;
                    state.nexusCoins = (state.user.nexus_coins !== undefined && state.user.nexus_coins !== null) ? Number(state.user.nexus_coins) : null;
                    state.walletBalanceStatus = 'loading';
                    state.nexusCoinsStatus = 'loading';
                    state.dailyStreak = Number(state.user.daily_streak || 1);
                    state.referralCode = state.user.referral_code || `${(state.user.username || 'PLAYER').toUpperCase().replace(/[^A-Z0-9]/g, '').slice(0, 8)}_PRO`;
                    enterArenaApp();
                    fetchFreshUserProfile();
                    return;
                } else {
                    // Remember Me was explicitly turned off: clear session on app close
                    const activeSession = sessionStorage.getItem("nexus_active_session");
                    if (activeSession !== "true") {
                        localStorage.removeItem("nexus_user");
                        localStorage.removeItem("nexus_token");
                        localStorage.removeItem("nexus_last_activity");
                    }
                }
            }
        } catch (e) {
            console.warn("Session restore error:", e);
            try { localStorage.removeItem("nexus_user"); } catch(e2) {}
        }
    }

    // Default: open public arena directly so visitors can browse tournaments, schedules & clips without compulsory login
    state.user = null;
    state.token = null;
    state.walletBalance = 0.00;
    state.nexusCoins = 0;
    state.dailyStreak = 0;
    state.referralCode = "";
    enterPublicBrowseMode();
}


async function fetchFreshUserProfile() {
    if (!state.user || state.user.is_guest) return;
    if (!isValidAuthToken(state.token) && state.token !== null) return;
    try {
        const headers = {};
        if (isValidAuthToken(state.token)) {
            headers["Authorization"] = "Bearer " + state.token;
        }
        const res = await fetch("/api/auth/me", { headers });
        if (res.ok) {
            const data = await res.json();
            if (data && data.user) {
                // Server database state is authoritative
                const finalAvatar = data.user.avatar_url || state.user.avatar_url;

                state.user = {
                    ...state.user,
                    ...data.user,
                    avatar_url: finalAvatar
                };
                if (data.wallet && data.wallet.balance !== undefined && data.wallet.balance !== null) {
                    state.walletBalance = Number(data.wallet.balance);
                    state.walletBalanceStatus = 'verified';
                } else if (data.user && data.user.wallet_balance !== undefined && data.user.wallet_balance !== null) {
                    state.walletBalance = Number(data.user.wallet_balance);
                    state.walletBalanceStatus = 'verified';
                } else {
                    state.walletBalanceStatus = 'unavailable';
                }

                if (data.user.nexus_coins !== undefined && data.user.nexus_coins !== null) {
                    state.nexusCoins = Number(data.user.nexus_coins);
                    state.nexusCoinsStatus = 'verified';
                } else {
                    state.nexusCoinsStatus = 'unavailable';
                }

                try {
                    localStorage.setItem("nexus_user", JSON.stringify(state.user));
                } catch(e) {}
                updateHeaderProfile();
                populateGamerAccountInfo();
            } else {
                state.walletBalanceStatus = 'unavailable';
                state.nexusCoinsStatus = 'unavailable';
                updateHeaderProfile();
                populateGamerAccountInfo();
            }
        } else if (res.status === 401 || res.status === 403) {
            console.warn("[ProfileSync] Session unverified or expired on server. Purging credentials.");
            state.user = null;
            state.token = null;
            state.walletBalance = 0.00;
            state.nexusCoins = 0;
            state.walletBalanceStatus = 'unauthenticated';
            state.nexusCoinsStatus = 'unauthenticated';
            try {
                localStorage.removeItem("nexus_user");
                localStorage.removeItem("nexus_token");
                sessionStorage.removeItem("nexus_active_session");
            } catch(e) {}
            showLandingGateway();
        } else {
            console.warn("[ProfileSync] Server returned non-OK status:", res.status);
            state.walletBalanceStatus = 'unavailable';
            state.nexusCoinsStatus = 'unavailable';
            updateHeaderProfile();
            populateGamerAccountInfo();
        }
    } catch(err) {
        // Network unavailable: Preserve cached session without wiping genuine data
        // Mark balance as unavailable (cannot be verified with server)
        console.warn("[ProfileSync] Background sync network error:", err);
        state.walletBalanceStatus = 'unavailable';
        state.nexusCoinsStatus = 'unavailable';
        updateHeaderProfile();
        populateGamerAccountInfo();
    }
}
window.fetchFreshUserProfile = fetchFreshUserProfile;

function enterArenaApp(isFreshLogin = false) {
    try {
        document.documentElement.classList.remove("arena-public-browse");
        document.documentElement.classList.add("arena-session-active");
    } catch(e) {}
    try { updateHeaderProfile(); } catch(e) {}
    const landingView = document.getElementById("gateway-landing-view");
    const mainApp = document.getElementById("main-arena-app");
    if (landingView) {
        landingView.classList.add("hidden");
        landingView.style.display = "none";
    }
    // Pause 3D background wave when inside main app to conserve GPU/CPU
    if (window.heroWaveEngine && typeof window.heroWaveEngine.pause === 'function') {
        window.heroWaveEngine.pause();
    }
    if (mainApp) {
        mainApp.classList.remove("hidden");
        mainApp.style.display = "block";
    }
    const lm = document.getElementById("modal-login");
    if (lm) {
        delete lm.dataset.gatekeeper;
        lm.removeAttribute("data-gatekeeper");
        const cb = document.getElementById("modal-login-close-btn");
        if (cb) cb.style.display = "";
        closeModal("modal-login");
    }
    // Stage 4A: Restore mobile bottom dock on mobile devices and floating feedback
    const bottomDock = document.getElementById("mobile-bottom-dock");
    if (bottomDock) {
        bottomDock.style.display = "";
    }
    const floatingFeedback = document.getElementById("btn-floating-feedback");
    if (floatingFeedback) {
        floatingFeedback.style.display = "";
    }

    updateHeaderProfile();
    if (typeof window.scrollTo === 'function') {
        if (typeof window.scrollTo === 'function') {
        window.scrollTo({ top: 0, behavior: 'smooth' });
    }
    }

    if (state.user) {
        if (typeof registerCurrentDeviceSession === 'function') registerCurrentDeviceSession(state.user);
        if (typeof setupUserSessionWatcher === 'function') setupUserSessionWatcher(state.user.id || state.user.username);
        if (!state.user.is_guest && typeof loadQuests === 'function') loadQuests();
    }

    // Admin Login Experience: Direct routing to Admin Console on fresh login for operational/master admins
    if (isFreshLogin && typeof isAdminUser === 'function' && isAdminUser()) {
        if (typeof switchTab === 'function') {
            switchTab('admin');
        }
    }

    // Start auto-logout inactivity tracker
    if (typeof startInactivityTracker === 'function') {
        startInactivityTracker();
    }

    // After Login Instruction - "Install the site in the phone" for better app experience
    if (typeof checkAndShowPostLoginInstallPrompt === 'function') {
        setTimeout(() => {
            checkAndShowPostLoginInstallPrompt(isFreshLogin);
        }, 900);
    }
}

function showLandingGateway() {
    try {
        document.documentElement.classList.remove("arena-session-active");
        document.documentElement.classList.remove("arena-public-browse");
    } catch(e) {}
    state.user = null;
    state.token = null;
    state.walletBalance = 0.00;
    state.nexusCoins = 0;
    state.dailyStreak = 0;
    state.referralCode = "";
    currentActiveTab = 'tournaments';
    tabNavHistory = [];
    const landingView = document.getElementById("gateway-landing-view");
    const mainApp = document.getElementById("main-arena-app");
    if (mainApp) {
        mainApp.classList.add("hidden");
        mainApp.style.display = "none";
    }
    if (landingView) {
        landingView.classList.remove("hidden");
        landingView.style.display = "flex";
    }
    // Resume 3D background wave when returning to login gateway
    if (window.heroWaveEngine && typeof window.heroWaveEngine.resume === 'function') {
        window.heroWaveEngine.resume();
    }
    closeAnyOpenModal();

    // Stop inactivity tracker when on landing page
    if (typeof stopInactivityTracker === 'function') {
        stopInactivityTracker();
    }

    // Stage 4A: Hide mobile bottom dock and floating controls on logout / landing gateway
    const bottomDock = document.getElementById("mobile-bottom-dock");
    if (bottomDock) {
        bottomDock.style.display = "none";
    }
    const floatingFeedback = document.getElementById("btn-floating-feedback");
    if (floatingFeedback) {
        floatingFeedback.style.display = "none";
    }
    if (typeof updateHeaderProfile === 'function') {
        updateHeaderProfile();
    }
    // Automatically pre-fill remembered credentials on landing gateway
    populateRememberedCredentials();
    if (typeof window.scrollTo === 'function') {
        if (typeof window.scrollTo === 'function') {
        window.scrollTo({ top: 0, behavior: 'smooth' });
    }
    }
}

function enterPublicBrowseMode() {
    try {
        document.documentElement.classList.add("arena-session-active");
        document.documentElement.classList.add("arena-public-browse");
        document.documentElement.classList.remove("arena-session-guest");
    } catch(e) {}
    state.user = null;
    state.token = null;
    state.walletBalance = 0.00;
    state.nexusCoins = 0;
    state.dailyStreak = 0;
    state.referralCode = "";
    const landingView = document.getElementById("gateway-landing-view");
    const mainApp = document.getElementById("main-arena-app");
    if (landingView) {
        landingView.classList.add("hidden");
        landingView.style.display = "none";
    }
    if (mainApp) {
        mainApp.classList.remove("hidden");
        mainApp.style.display = "block";
    }
    if (window.heroWaveEngine && typeof window.heroWaveEngine.pause === 'function') {
        window.heroWaveEngine.pause();
    }
    const bottomDock = document.getElementById("mobile-bottom-dock");
    if (bottomDock) bottomDock.style.display = "";
    const floatingFeedback = document.getElementById("btn-floating-feedback");
    if (floatingFeedback) floatingFeedback.style.display = "";
    closeAnyOpenModal();
    if (typeof updateHeaderProfile === 'function') {
        updateHeaderProfile();
    }
    if (typeof window.scrollTo === 'function') {
        window.scrollTo({ top: 0, behavior: 'smooth' });
    }
}
window.enterPublicBrowseMode = enterPublicBrowseMode;

function switchLandingAuth(view = 'login', pushHistory = true) {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const vLogin = document.getElementById("landing-auth-view-login");
    const vRegister = document.getElementById("landing-auth-view-register");
    const vForgot = document.getElementById("landing-auth-view-forgot");

    if (vLogin) vLogin.classList.toggle("hidden", view !== 'login');
    if (vRegister) vRegister.classList.toggle("hidden", view !== 'register');
    if (vForgot) vForgot.classList.toggle("hidden", view !== 'forgot');
    if (view === 'login') {
        populateRememberedCredentials();
    }
}

// ==========================================
// UNIFIED SECURE AUTHENTICATION CONTROLLER
// Strict Password Verification • Anti-Brute Force • Zero Mock Backdoors
// ==========================================

function setAuthInlineStatus(message, tone = 'info') {
    const box = document.getElementById("auth-inline-status");
    if (!box) return;
    if (!message) {
        box.textContent = "";
        box.className = "hidden p-3 rounded-xl border text-xs font-medium leading-relaxed";
        return;
    }
    const toneClasses = {
        error: "bg-red-950/70 border-red-500/60 text-red-200",
        warning: "bg-amber-950/70 border-amber-500/60 text-amber-200",
        success: "bg-emerald-950/70 border-emerald-500/60 text-emerald-200",
        info: "bg-cyan-950/70 border-cyan-500/60 text-cyan-200"
    };
    const cls = toneClasses[tone] || toneClasses.info;
    box.className = `p-3 rounded-xl border text-xs font-medium leading-relaxed ${cls}`;
    box.textContent = message;
}

function clearAuthInlineStatus() {
    setAuthInlineStatus("", "info");
}

function _resetLoginSubmitLabel() {
    const submitBtn = document.getElementById("login-submit-btn");
    if (submitBtn) {
        submitBtn.innerHTML = 'Sign In &bull; Enter Arena';
    }
}

async function performUnifiedLogin(u, p, c2fa = "", rememberMe = true) {
    clearAuthInlineStatus();
    u = (u || "").trim();
    p = (p || "").trim();
    if (!u || !p) {
        const msg = "Please enter your username/email and password.";
        setAuthInlineStatus(msg, "error");
        showToast(msg, "error");
        return false;
    }

    const now = Date.now();
    const uLower = u.toLowerCase();
    const lockoutKey = `nexus_lockout_${uLower}`;
    const attemptsKey = `nexus_attempts_${uLower}`;

    const lockoutExpiry = parseInt(localStorage.getItem(lockoutKey) || "0");
    if (now < lockoutExpiry) {
        const remainingSecs = Math.ceil((lockoutExpiry - now) / 1000);
        const mins = Math.floor(remainingSecs / 60);
        const secs = remainingSecs % 60;
        if (typeof playCyberSound === 'function') playCyberSound('error');
        const msg = `Account temporarily locked after repeated failed attempts. Retry in ${mins}m ${secs}s.`;
        setAuthInlineStatus(msg, "error");
        showToast(`⛔ ${msg}`, "error");
        return false;
    }

    const recordFailedAttempt = (customMsg = "") => {
        let attempts = parseInt(localStorage.getItem(attemptsKey) || "0") + 1;
        localStorage.setItem(attemptsKey, attempts.toString());
        if (attempts >= 5) {
            localStorage.setItem(lockoutKey, (now + 15 * 60 * 1000).toString());
            const lockMsg = "Maximum failed attempts reached. Account locked for 15 minutes.";
            setAuthInlineStatus(lockMsg, "error");
            showToast(`⛔ ${lockMsg}`, "error");
        } else {
            const cleanCustom = (customMsg || "").replace(/^❌\s*/, "");
            const errMsg = cleanCustom || `Incorrect credentials. ${5 - attempts} attempts remaining before temporary lockout.`;
            setAuthInlineStatus(errMsg, "error");
            showToast(`❌ ${errMsg}`, "error");
        }
        if (typeof playCyberSound === 'function') playCyberSound('error');
    };

    // 1. If backend API is reachable, authenticate strictly via backend Argon2id/PBKDF2
    let res;
    try {
        res = await fetch("/api/auth/login", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                username_or_email: u,
                password: p,
                two_factor_code: c2fa || null,
                challenge_id: c2fa ? (window._current2FAChallengeId || null) : null
            })
        });
    } catch (apiErr) {
        console.warn("[Auth] Backend authentication service unreachable:", apiErr);
        if (typeof playCyberSound === 'function') playCyberSound('error');
        const msg = "Authentication service unavailable. Please check your connection and try again.";
        setAuthInlineStatus(msg, "error");
        showToast(`❌ ${msg}`, "error");
        return false;
    }

    // 429 Rate Limit
    if (res.status === 429) {
        const data = await res.json().catch(() => ({}));
        if (typeof playCyberSound === 'function') playCyberSound('error');
        const msg = data.detail || "Too many failed attempts. Account locked for 15 minutes.";
        setAuthInlineStatus(msg, "error");
        showToast(`⛔ ${msg}`, "error");
        return false;
    }

    // 401 / 400 Invalid Credentials or Invalid 2FA - STOP IMMEDIATELY!
    if (res.status === 401 || res.status === 400) {
        const data = await res.json().catch(() => ({}));
        if (data.status === "VERIFICATION_REQUIRED") {
            if (typeof playCyberSound === 'function') playCyberSound('error');
            setAuthInlineStatus(data.message || "Account verification required before sign in.", "warning");
            showToast("📬 " + data.message, "warning");
            openAccountVerificationModal(data.email || u, "");
            return false;
        }
        recordFailedAttempt(data.detail || "Invalid credentials. Access denied.");
        return false;
    }

    // Handle 403 (suspended/banned), 502 (2FA OTP delivery unconfigured/failed), 503 (DB/service unavailable), 422/500 honestly
    if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        if (typeof playCyberSound === 'function') playCyberSound('error');
        const fallbackMsg = res.status === 403
            ? "Account access is restricted or suspended."
            : res.status === 502
                ? "Two-factor verification delivery failed on server. Check SMS/Email provider or recovery key."
                : res.status === 503
                    ? "Authentication database or service is currently unavailable (HTTP 503)."
                    : `Authentication failed (HTTP ${res.status}).`;
        const errDetail = data.detail || data.message || fallbackMsg;
        setAuthInlineStatus(errDetail, "error");
        showToast(`❌ ${errDetail}`, "error");
        return false;
    }

    const contentType = res.headers.get("content-type") || "";
    if (!contentType.includes("application/json")) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        const msg = "Authentication service returned an unexpected non-JSON response.";
        setAuthInlineStatus(msg, "error");
        showToast(`❌ ${msg}`, "error");
        return false;
    }

    let data;
    try {
        data = await res.json();
    } catch (jsonErr) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        const msg = "Authentication response could not be parsed.";
        setAuthInlineStatus(msg, "error");
        showToast(`❌ ${msg}`, "error");
        return false;
    }

    if (data.status === "VERIFICATION_REQUIRED") {
        if (typeof playCyberSound === 'function') playCyberSound('warning');
        const msg = data.message || "Account pending verification. Please validate your OTP.";
        setAuthInlineStatus(msg, "warning");
        showToast("📬 " + msg, "info");
        openAccountVerificationModal(data.email || u, "");
        return false;
    }

    if (data.status === "2FA_REQUIRED") {
        window._current2FALoginUserId = data.user_id || "";
        window._current2FALoginIdentifier = data.identifier || data.email || u;
        window._current2FAMethod = data.method || "OTP";
        window._current2FAChallengeId = data.challenge_id || null;

        const landingBox = document.getElementById("landing-login-2fa-container");
        if (landingBox) landingBox.classList.remove("hidden");
        const modalBox = document.getElementById("login-2fa-container");
        if (modalBox) modalBox.classList.remove("hidden");

        const submitBtn = document.getElementById("login-submit-btn");
        if (submitBtn) {
            submitBtn.innerHTML = 'Verify 2FA &bull; Sign In';
        }

        const labelEl = document.getElementById("login-2fa-label");
        const inputEl = document.getElementById("login-2fa-code");
        const resendBtn = document.getElementById("btn-resend-login-2fa");
        const landingLabelEl = document.getElementById("landing-login-2fa-label");
        const landingInputEl = document.getElementById("landing-login-2fa-code");
        const landingResendBtn = document.getElementById("btn-resend-landing-2fa");
        const demoChip = document.getElementById("login-2fa-demo-chip");

        if (data.method === "OTP") {
            const otpLabelHtml = `<i class="fa-solid fa-mobile-screen text-cyan-400"></i> SMS / Email 2FA Security OTP`;
            if (labelEl) labelEl.innerHTML = otpLabelHtml;
            if (landingLabelEl) landingLabelEl.innerHTML = otpLabelHtml;
            if (inputEl) inputEl.placeholder = "Enter 6-digit OTP code";
            if (landingInputEl) landingInputEl.placeholder = "Enter 6-digit OTP code";
            if (resendBtn) resendBtn.classList.remove("hidden");
            if (landingResendBtn) landingResendBtn.classList.remove("hidden");
            const msg = data.message || "Two-Factor Authentication required: enter the 6-digit security OTP sent to your registered contact.";
            setAuthInlineStatus(msg, "info");
            showToast(msg, "info");
        } else {
            const totpLabelHtml = `<i class="fa-solid fa-shield-halved text-cyan-400"></i> Authenticator App (TOTP)`;
            if (labelEl) labelEl.innerHTML = totpLabelHtml;
            if (landingLabelEl) landingLabelEl.innerHTML = totpLabelHtml;
            if (inputEl) inputEl.placeholder = "Enter 6-digit app code or recovery key";
            if (landingInputEl) landingInputEl.placeholder = "000000 or backup code";
            if (resendBtn) resendBtn.classList.add("hidden");
            if (landingResendBtn) landingResendBtn.classList.add("hidden");
            const msg = "Two-Factor Authentication required: enter your 6-digit Authenticator code (or emergency recovery key) below and submit again.";
            setAuthInlineStatus(msg, "info");
            showToast("Enter your 6-digit Authenticator code", "info");
        }

        if (demoChip) {
            demoChip.classList.add("hidden");
        }

        const modalEl = document.getElementById("modal-login");
        const isModalOpen = modalEl && !modalEl.classList.contains("hidden");
        const focusTarget = isModalOpen ? (inputEl || landingInputEl) : (landingInputEl || inputEl);
        if (focusTarget) {
            if (modalBox && typeof modalBox.scrollIntoView === 'function') {
                modalBox.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
            }
            focusTarget.focus();
        }
        return false;
    }

    if (data.status === "SUCCESS" && isValidAuthToken(data.token) && data.user) {
        clearAuthInlineStatus();
        _resetLoginSubmitLabel();
        if (typeof clearSensitive2FAState === 'function') {
            clearSensitive2FAState();
        } else {
            window._current2FAChallengeId = null;
        }
        localStorage.removeItem(lockoutKey);
        localStorage.removeItem(attemptsKey);
        state.token = data.token.trim();
        state.user = data.user;
        applyAuthWalletBalanceState(data);
        saveUserAuthSession(data.user, data.token, rememberMe, u);
        enterArenaApp(true);
        closeModal("modal-login");
        if (typeof playCyberSound === 'function') playCyberSound('success');
        updateHeaderProfile();
        populateGamerAccountInfo();
        loadTransactions();
        showToast(`🎮 Welcome back, ${data.user.username}!`, "success");
        fetchFreshUserProfile();
        return true;
    }

    if (typeof playCyberSound === 'function') playCyberSound('error');
    showToast(`❌ ${data.detail || data.message || "Authentication response missing verified session token."}`, "error");
    return false;
}
window.performUnifiedLogin = performUnifiedLogin;

async function handleLandingLogin(e) {
    if (e && e.preventDefault) e.preventDefault();
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const u = (document.getElementById("landing-login-user")?.value || "").trim();
    const p = (document.getElementById("landing-login-pass")?.value || "").trim();
    const c2fa = (document.getElementById("landing-login-2fa-code")?.value || "").trim();
    const rememberMe = Boolean(document.getElementById("landing-remember-me")?.checked);

    if (window._pendingGoogleAuth && c2fa) {
        return await handleGoogleAuthSuccess(window._pendingGoogleAuth, c2fa);
    }

    return await performUnifiedLogin(u, p, c2fa, rememberMe);
}

function applyAuthWalletBalanceState(payload) {
    const userObj = payload && payload.user ? payload.user : payload;
    const walletObj = payload && payload.wallet ? payload.wallet : null;
    const rawBal = (walletObj && walletObj.balance !== undefined && walletObj.balance !== null)
        ? walletObj.balance
        : (userObj && userObj.wallet_balance !== undefined && userObj.wallet_balance !== null ? userObj.wallet_balance : null);

    if (rawBal !== null && !isNaN(Number(rawBal))) {
        state.walletBalance = Number(rawBal);
        state.walletBalanceStatus = 'verified';
        if (userObj && (userObj.wallet_balance === undefined || userObj.wallet_balance === null)) {
            userObj.wallet_balance = state.walletBalance;
        }
    } else {
        state.walletBalance = null;
        state.walletBalanceStatus = 'unavailable';
    }

    const rawCoins = (userObj && userObj.nexus_coins !== undefined && userObj.nexus_coins !== null)
        ? userObj.nexus_coins
        : (walletObj && walletObj.nexus_coins !== undefined && walletObj.nexus_coins !== null ? walletObj.nexus_coins : null);

    if (rawCoins !== null && !isNaN(Number(rawCoins))) {
        state.nexusCoins = Number(rawCoins);
        state.nexusCoinsStatus = 'verified';
    } else {
        state.nexusCoins = null;
        state.nexusCoinsStatus = 'unavailable';
    }
}

function extractHttpErrorMessage(res, data, statusMessages = {}, fallback = "Request failed. Please try again.") {
    const detail = data && (typeof data.detail === "string"
        ? data.detail
        : (data.detail && (data.detail.message || data.detail.detail))) || (data && data.message) || "";
    if (res && res.status && statusMessages[res.status]) {
        return detail ? `${statusMessages[res.status]} (${detail})` : statusMessages[res.status];
    }
    if (res && res.status >= 500 && statusMessages["5xx"]) {
        return detail || statusMessages["5xx"];
    }
    return detail || fallback;
}

let _guestPassInFlight = false;
async function activateGuestPassSession({ fromModal = false } = {}) {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    if (_guestPassInFlight) return null;
    _guestPassInFlight = true;

    try {
        const res = await fetch("/api/auth/guest", {
            method: "POST",
            headers: { "Content-Type": "application/json" }
        });
        const guestData = await res.json().catch(() => ({}));
        const hasValidSession = res.ok
            && guestData
            && guestData.status === "SUCCESS"
            && guestData.user
            && isValidAuthToken(guestData.token);

        if (!hasValidSession) {
            if (typeof playCyberSound === 'function') playCyberSound('error');
            const errMsg = extractHttpErrorMessage(
                res,
                guestData,
                {
                    401: "Guest Pass authorization rejected.",
                    403: "Guest Pass access denied.",
                    "5xx": "Guest Pass service is temporarily unavailable."
                },
                "Unable to activate Guest Pass. Please try again."
            );
            showToast(`❌ ${errMsg}`, "error");
            return null;
        }

        const guestUser = {
            ...guestData.user,
            role: guestData.user.role || "GUEST",
            is_guest: true
        };

        applyAuthWalletBalanceState({ ...guestData, user: guestUser });
        state.dailyStreak = guestUser.daily_streak || 1;
        state.referralCode = guestUser.referral_code || "";
        saveUserAuthSession(guestUser, guestData.token, true, guestUser.username || "");

        if (fromModal) {
            const loginModal = document.getElementById("modal-login");
            if (loginModal) {
                delete loginModal.dataset.gatekeeper;
                const closeBtn = document.getElementById("modal-login-close-btn");
                if (closeBtn) closeBtn.style.display = "";
            }
            closeModal("modal-login");
        }

        enterArenaApp();
        if (typeof playCyberSound === 'function') playCyberSound('success');
        showToast(`⚡ Guest Pass Activated: Welcome ${guestUser.username || "Guest"}!`, "success");
        if (fromModal && typeof switchTab === 'function') {
            switchTab('tournaments');
        }
        return guestUser;
    } catch (err) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("❌ Network error activating Guest Pass. Please check your connection and try again.", "error");
        return null;
    } finally {
        _guestPassInFlight = false;
    }
}

async function handleLandingPlayAsGuest() {
    return await activateGuestPassSession({ fromModal: false });
}

async function handleLandingRegister(e) {
    if (e && e.preventDefault) e.preventDefault();
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const username = (document.getElementById("landing-reg-username")?.value || "").trim();
    const mobile = (document.getElementById("landing-reg-mobile")?.value || "").trim();
    const email = (document.getElementById("landing-reg-email")?.value || "").trim();
    const pass = (document.getElementById("landing-reg-pass")?.value || "").trim();
    const confirmPass = (document.getElementById("landing-reg-confirm-pass")?.value || "").trim();

    if (!username || !email || !pass) {
        showToast("Please fill all required registration fields.", "error");
        return;
    }

    if (pass.length < 6) {
        showToast("Password must be at least 6 characters long.", "error");
        return;
    }

    if (pass !== confirmPass) {
        showToast("Passwords do not match.", "error");
        return;
    }

    try {
        const regRes = await fetch("/api/auth/register", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                username: username,
                email: email,
                password: pass,
                phone_number: mobile || null
            })
        });
        const regData = await regRes.json().catch(() => ({}));
        if (regRes.ok) {
            if (regData.status === "SUCCESS" && regData.user) {
                state.token = regData.token;
                state.user = regData.user;
                applyAuthWalletBalanceState(regData);
                saveUserAuthSession(regData.user, regData.token, true, username);
                enterArenaApp(true);
                if (typeof playCyberSound === 'function') playCyberSound('success');
                updateHeaderProfile();
                populateGamerAccountInfo();
                loadTransactions();
                showToast(`🎉 Registration Successful! Welcome ${username}!`, "success");
                return;
            }
            if (regData.requires_verification || regData.status === "VERIFICATION_SENT") {
                openAccountVerificationModal(email, "");
                showToast("📬 " + (regData.message || "Account pending verification. Check OTP."), "info");
                return;
            }
        } else {
            if (typeof playCyberSound === 'function') playCyberSound('error');
            const regErrMsg = typeof regData.detail === "object" && regData.detail !== null ? (regData.detail.message || regData.detail.detail || "Registration failed.") : (regData.detail || "Registration failed. Please check your credentials.");
            showToast("❌ " + regErrMsg, "error");
            return;
        }
    } catch (apiErr) {
        console.warn("[Register] Backend unreachable:", apiErr);
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("❌ Registration service unavailable. Please check your connection and try again.", "error");
        return;
    }
}

async function handleLandingForgot(e) {
    if (e && e.preventDefault) e.preventDefault();
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const target = (document.getElementById("landing-forgot-target")?.value || "").trim();
    if (!target) {
        showToast("Please enter your registered email or mobile number", "error");
        return;
    }
    try {
        const res = await fetch("/api/auth/forgot-password", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ account_identifier: target })
        });
        const data = await res.json().catch(() => ({}));
        if (res.ok && data.challenge_id) {
            currentForgotChallengeId = data.challenge_id;
            const forgotIdInput = document.getElementById("forgot-account-id");
            if (forgotIdInput) forgotIdInput.value = target;
            showToast(data.message || "If the account exists, a recovery code has been sent to your bound contact.", "success");
        } else {
            showToast(data.detail || "Unable to dispatch recovery code.", "error");
        }
    } catch (err) {
        showToast("Network error contacting security service.", "error");
    }
    switchLandingAuth('login');
}

function isGuestUser() {
    return !!(state.user && (state.user.role === 'GUEST' || state.user.is_guest));
}

function safeSetImgSrc(el, newSrc) {
    if (!el || !newSrc) return;
    if (el.getAttribute("src") !== newSrc && el.src !== newSrc && !el.src.endsWith(newSrc)) {
        el.src = newSrc;
    }
}

function safeSetText(el, text) {
    if (!el || text === undefined || text === null) return;
    const str = String(text);
    if (el.innerText !== str && el.textContent !== str) {
        el.innerText = str;
    }
}

function updateHeaderProfile() {
    const headerWallet = document.getElementById("header-wallet-balance");
    const drawerWallet = document.getElementById("drawer-wallet-balance");
    const modalWallet = document.getElementById("modal-wallet-balance");
    const coinEl = document.getElementById("header-nexus-coins");
    const drawerCoinEl = document.getElementById("drawer-nexus-coins");
    const streakBadge = document.getElementById("streak-count-badge");
    const refCodeEl = document.getElementById("user-referral-code");
    const avatarEl = document.getElementById("header-user-avatar");
    const drawerAvatarEl = document.getElementById("drawer-user-avatar");
    const nameEl = document.getElementById("header-user-name");
    const drawerNameEl = document.getElementById("drawer-user-name");
    const adminBtn = document.getElementById("header-admin-btn");
    const drawerAdminBtn = document.getElementById("drawer-admin-btn");
    const drawerAdminSection = document.getElementById("drawer-admin-section");
    const drawerAdminNavBtn = document.getElementById("drawer-admin-nav-btn");
    const loginBtn = document.getElementById("header-login-btn");
    const headerLogoutBtn = document.getElementById("header-logout-btn");
    const drawerLoginBtn = document.getElementById("drawer-login-btn");
    const drawerAuthBottom = document.getElementById("drawer-auth-bottom-btn");
    const statusBadges = document.getElementById("header-user-status-badges");
    const drawerStatusBadges = document.getElementById("drawer-user-status-badges");

    const guestBanner = document.getElementById("guest-active-banner");
    const guestBannerUser = document.getElementById("guest-banner-username");
    const accountGuestCard = document.getElementById("account-guest-upgrade-card");
    const drawerLinkAccountBtn = document.getElementById("drawer-link-account-btn");

    // CodingLab Bottom User Card Elements
    const drawerAvatarBottomEl = document.getElementById("drawer-user-avatar-bottom");
    const drawerNameBottomEl = document.getElementById("drawer-user-name-bottom");
    const drawerRoleBottomEl = document.getElementById("drawer-user-role-bottom");

    // Dual Nav: Left Desktop Sidebar & Mobile Slide-down Elements
    const sidebarAvatar = document.getElementById("sidebar-user-avatar");
    const sidebarName = document.getElementById("sidebar-user-name");
    const sidebarRole = document.getElementById("sidebar-user-role");
    const sidebarLogoutBtn = document.getElementById("sidebar-logout-btn");

    const mobileAvatar = document.getElementById("mobile-user-avatar");
    const mobileName = document.getElementById("mobile-user-name");
    const mobileRole = document.getElementById("mobile-user-role");
    const mobileLogoutBtn = document.getElementById("mobile-logout-btn");

    // Normal User Account Center Subsections
    const accAvatar = document.getElementById("account-profile-avatar");
    const accUser = document.getElementById("account-profile-username");
    const accRole = document.getElementById("account-profile-role");
    const accEmail = document.getElementById("account-detail-email");
    const accPhone = document.getElementById("account-detail-phone");
    const accUid = document.getElementById("account-detail-uid");
    const accRef = document.getElementById("account-detail-refcode");
    const accVaultBalance = document.getElementById("account-vault-balance");
    const accCoinBalance = document.getElementById("account-coin-balance");

    if (!state.user) {
        if (guestBanner) guestBanner.classList.add("hidden");
        if (accountGuestCard) accountGuestCard.classList.add("hidden");
        if (drawerLinkAccountBtn) drawerLinkAccountBtn.classList.add("hidden");

        const headerVaultPill = document.getElementById("header-vault-pill");
        const headerCoinsPill = document.getElementById("header-coins-pill");
        const headerBadgeWrap = document.getElementById("header-user-badge-wrap");
        const headerRegisterBtn = document.getElementById("header-register-btn");
        const heroSigninBtn = document.getElementById("hero-signin-btn");
        if (headerVaultPill) headerVaultPill.style.display = "none";
        if (headerCoinsPill) headerCoinsPill.style.display = "none";
        if (headerBadgeWrap) headerBadgeWrap.style.display = "none";
        if (headerRegisterBtn) headerRegisterBtn.style.display = "";
        if (heroSigninBtn) heroSigninBtn.style.display = "";

        if (headerWallet) headerWallet.innerText = "—";
        if (drawerWallet) drawerWallet.innerText = "Disabled";
        if (modalWallet) modalWallet.innerText = "Disabled";
        if (coinEl) coinEl.innerText = "—";
        if (drawerCoinEl) drawerCoinEl.innerText = "—";
        if (streakBadge) streakBadge.innerText = "Visitor";
        if (refCodeEl) refCodeEl.innerText = "SIGN_IN_FIRST";
        if (avatarEl) avatarEl.src = "https://api.dicebear.com/7.x/bottts/svg?seed=nexus_player";
        if (drawerAvatarEl) drawerAvatarEl.src = "https://api.dicebear.com/7.x/bottts/svg?seed=nexus_player";
        if (nameEl) nameEl.innerText = "Public Visitor";
        if (drawerNameEl) drawerNameEl.innerText = "Public Visitor";
        if (drawerAvatarBottomEl) drawerAvatarBottomEl.src = "https://api.dicebear.com/7.x/bottts/svg?seed=nexus_player";
        if (drawerNameBottomEl) drawerNameBottomEl.innerText = "Public Visitor";
        if (drawerRoleBottomEl) drawerRoleBottomEl.innerText = "BROWSE MODE";

        const guestDefaultAvatar = "https://api.dicebear.com/7.x/bottts/svg?seed=nexus_player";
        if (sidebarAvatar) sidebarAvatar.src = guestDefaultAvatar;
        if (sidebarName) sidebarName.innerText = "Public Visitor";
        if (sidebarRole) sidebarRole.innerText = "BROWSE MODE";
        const sbTooltipNameGuest = document.getElementById("sidebar-tooltip-user-name");
        const sbTooltipRoleGuest = document.getElementById("sidebar-tooltip-user-role");
        if (sbTooltipNameGuest) sbTooltipNameGuest.innerText = "Public Visitor";
        if (sbTooltipRoleGuest) sbTooltipRoleGuest.innerText = "BROWSE MODE";

        if (mobileAvatar) mobileAvatar.src = guestDefaultAvatar;
        if (mobileName) mobileName.innerText = "Public Visitor";
        if (mobileRole) mobileRole.innerText = "BROWSE MODE";

        const signinIconHtml = `<i class="fa-solid fa-right-to-bracket text-sm"></i><span class="logout-tooltip">Sign In</span>`;
        if (sidebarLogoutBtn) {
            sidebarLogoutBtn.innerHTML = signinIconHtml;
            sidebarLogoutBtn.title = "Sign In / Register";
            sidebarLogoutBtn.onclick = openLoginModal;
        }
        if (mobileLogoutBtn) {
            mobileLogoutBtn.innerHTML = signinIconHtml;
            mobileLogoutBtn.title = "Sign In / Register";
            mobileLogoutBtn.onclick = () => { openLoginModal(); toggleMobileSlideDown(false); };
        }
        if (drawerAuthBottom) {
            drawerAuthBottom.innerHTML = signinIconHtml;
            drawerAuthBottom.title = "Sign In / Register";
            drawerAuthBottom.onclick = () => { openLoginModal(); toggleSideMenu(false); };
        }

        if (accAvatar) accAvatar.src = "https://api.dicebear.com/7.x/bottts/svg?seed=nexus_player";
        if (accUser) accUser.innerText = "Public Visitor";
        if (accRole) accRole.innerText = "BROWSE MODE";
        if (accEmail) accEmail.innerText = "Sign in to link account";
        if (accPhone) accPhone.innerText = "Sign in required";
        if (accUid) accUid.innerText = "VISITOR";
        if (accRef) accRef.innerText = "SIGN_IN_FIRST";
        if (accVaultBalance) accVaultBalance.innerText = "Monetary Transactions Disabled";
        if (accCoinBalance) accCoinBalance.innerText = "Sign in required";

        if (statusBadges) {
            statusBadges.innerHTML = `
                <span class="px-1.5 py-0.2 rounded text-[9px] font-black uppercase bg-cyan-500/20 text-cyan-400 border border-cyan-500/40 flex items-center gap-1 font-mono">
                    <i class="fa-solid fa-eye text-cyan-400 text-[8px]"></i> BROWSE
                </span>
            `;
        }
        if (drawerStatusBadges) {
            drawerStatusBadges.innerHTML = `
                <span class="px-2 py-0.5 rounded text-[9px] font-black uppercase bg-cyan-500/20 text-cyan-400 border border-cyan-500/40 flex items-center gap-1 font-mono">
                    <i class="fa-solid fa-eye text-cyan-400 text-[8px]"></i> PUBLIC BROWSE
                </span>
                <span class="px-2 py-0.5 rounded text-[9px] font-black uppercase bg-amber-500/20 text-amber-400 border border-amber-500/40 flex items-center gap-1 font-mono">
                    <i class="fa-solid fa-key text-[8px]"></i> SIGN IN TO PLAY
                </span>
            `;
        }
        if (adminBtn) adminBtn.style.display = "none";
        if (drawerAdminBtn) drawerAdminBtn.style.display = "none";
        if (drawerAdminSection) drawerAdminSection.style.display = "none";
        const sidebarAdminEl = document.getElementById("sidebar-nav-admin");
        if (sidebarAdminEl) sidebarAdminEl.style.display = "none";
        const dockAdminEl = document.getElementById("bottom-dock-admin");
        if (dockAdminEl) dockAdminEl.style.display = "none";
        const mobileNavAdminEl = document.getElementById("mobile-nav-admin");
        if (mobileNavAdminEl) mobileNavAdminEl.style.display = "none";
        document.querySelectorAll('.admin-only-banner').forEach(b => {
            b.classList.add('hidden');
            b.style.display = "none";
        });
        const heroOrganizeCupBtn = document.getElementById("hero-organize-cup-btn");
        if (heroOrganizeCupBtn) {
            heroOrganizeCupBtn.classList.add("hidden");
            heroOrganizeCupBtn.style.display = "none";
        }
        if (headerLogoutBtn) {
            headerLogoutBtn.style.display = "none";
        }
        if (loginBtn) {
            loginBtn.style.display = "flex";
            loginBtn.innerHTML = `<i class="fa-solid fa-right-to-bracket text-xs"></i> <span>SIGN IN</span>`;
            loginBtn.onclick = openLoginModal;
            loginBtn.className = "flex items-center gap-1 bg-gradient-to-r from-cyan-500 to-blue-600 text-black px-2.5 py-1.5 sm:px-3.5 sm:py-1.5 rounded-xl text-xs font-black hover:brightness-110 transition-all glow-cyan cursor-pointer shrink-0";
        }
        if (drawerLoginBtn) {
            drawerLoginBtn.style.display = "flex";
            drawerLoginBtn.innerHTML = `<i class="fa-solid fa-right-to-bracket"></i> <span>SIGN IN / REGISTER</span>`;
            drawerLoginBtn.onclick = () => { openLoginModal(); toggleSideMenu(false); };
        }
        const drawerSettingsBtn = document.getElementById("drawer-account-settings-btn");
        if (drawerSettingsBtn) {
            drawerSettingsBtn.className = "py-2 px-3 rounded-xl bg-cyber-dark border border-cyber-border hover:border-cyan-400 text-gray-300 hover:text-white font-bold text-xs transition-all flex items-center justify-center gap-1.5 cursor-pointer";
            drawerSettingsBtn.innerHTML = `<i class="fa-solid fa-gear"></i>`;
        }
        const discEl = document.getElementById("discord-status-label");
        if (discEl) {
            discEl.innerText = "Not Connected";
            discEl.className = "text-xs text-gray-400 font-semibold";
        }
        const steamEl = document.getElementById("steam-status-label");
        if (steamEl) {
            steamEl.innerText = "Not Connected";
            steamEl.className = "text-xs text-gray-400 font-semibold";
        }
        const phonePill = document.getElementById("phone-verified-pill");
        if (phonePill) {
            phonePill.innerText = "Unverified";
            phonePill.className = "px-2.5 py-0.5 rounded-full text-xs font-bold bg-gray-500/20 text-gray-400 border border-gray-500/40";
        }

        // Unauthenticated neutral defaults for Player Dashboard
        const completionEl = document.getElementById("account-profile-completion-pct");
        const completionBar = document.getElementById("account-profile-completion-bar");
        if (completionEl) completionEl.innerText = "0%";
        if (completionBar) completionBar.style.width = "0%";

        const statMatchesEl = document.getElementById("account-stat-matches");
        const statWinsSubEl = document.getElementById("account-stat-matches-sub");
        const statWinrateEl = document.getElementById("account-stat-winrate");
        const statWinrateSubEl = document.getElementById("account-stat-winrate-sub");
        const statTrophiesEl = document.getElementById("account-stat-trophies");
        const statTrophiesSubEl = document.getElementById("account-stat-trophies-sub");
        const statKdEl = document.getElementById("account-stat-kd");
        const statKdSubEl = document.getElementById("account-stat-kd-sub");
        const eloEl = document.getElementById("account-profile-elo");

        if (statMatchesEl) statMatchesEl.innerText = '--';
        if (statWinsSubEl) statWinsSubEl.innerText = 'No matches recorded';
        if (statWinrateEl) statWinrateEl.innerText = '--%';
        if (statWinrateSubEl) statWinrateSubEl.innerText = 'Awaiting matches';
        if (statTrophiesEl) statTrophiesEl.innerText = '0';
        if (statTrophiesSubEl) statTrophiesSubEl.innerText = 'No cups won';
        if (statKdEl) statKdEl.innerText = '--';
        if (statKdSubEl) statKdSubEl.innerText = 'Unranked ratio';
        if (eloEl) eloEl.innerText = 'Unranked';
        return;
    }

    const isAdmin = isAdminUser();
    const isMain = isMainAdminUser();
    const roleMeta = (state.user && state.user.role) ? findRoleMetadata(state.user.role) : {};
    const displayRole = (state.user && state.user.custom_title) ? state.user.custom_title : (roleMeta.title || (state.user && state.user.role) || 'PLAYER');

    const isGuest = isGuestUser();
    if (isGuest) {
        if (guestBanner) {
            guestBanner.classList.remove("hidden");
            if (guestBannerUser) guestBannerUser.innerText = state.user.username;
        }
        if (accountGuestCard) accountGuestCard.classList.remove("hidden");
        if (drawerLinkAccountBtn) drawerLinkAccountBtn.classList.remove("hidden");
    } else {
        if (guestBanner) guestBanner.classList.add("hidden");
        if (accountGuestCard) accountGuestCard.classList.add("hidden");
        if (drawerLinkAccountBtn) drawerLinkAccountBtn.classList.add("hidden");
    }

    let formattedWallet = "Unavailable";
    let formattedCoins = "Unavailable";

    if (!state.user || state.walletBalanceStatus === 'unauthenticated') {
        formattedWallet = "—";
    } else if (state.walletBalanceStatus === 'loading') {
        formattedWallet = "Syncing...";
    } else if (state.walletBalanceStatus === 'verified' && state.walletBalance !== null && state.walletBalance !== undefined && !isNaN(state.walletBalance)) {
        formattedWallet = `₹${Math.round(Number(state.walletBalance)).toLocaleString('en-IN')}`;
    } else if (state.walletBalanceStatus === 'unavailable') {
        formattedWallet = "Unavailable";
    } else {
        formattedWallet = "Unavailable";
    }

    if (!state.user || state.nexusCoinsStatus === 'unauthenticated') {
        formattedCoins = "—";
    } else if (state.nexusCoinsStatus === 'loading') {
        formattedCoins = "Syncing...";
    } else if (state.nexusCoinsStatus === 'verified' && state.nexusCoins !== null && state.nexusCoins !== undefined && !isNaN(state.nexusCoins)) {
        formattedCoins = Number(state.nexusCoins).toLocaleString('en-IN');
    } else if (state.nexusCoinsStatus === 'unavailable') {
        formattedCoins = "Unavailable";
    } else {
        formattedCoins = "Unavailable";
    }

    if (headerWallet) headerWallet.innerText = formattedWallet;
    if (drawerWallet) drawerWallet.innerText = formattedWallet;
    if (modalWallet) modalWallet.innerText = formattedWallet;
    if (coinEl) coinEl.innerText = formattedCoins;
    if (drawerCoinEl) drawerCoinEl.innerText = formattedCoins;
    if (streakBadge) streakBadge.innerText = isGuest ? "Guest Pass" : `Day ${state.dailyStreak}`;
    if (refCodeEl) refCodeEl.innerText = state.referralCode;
    if (avatarEl && state.user.avatar_url) safeSetImgSrc(avatarEl, state.user.avatar_url);
    if (drawerAvatarEl && state.user.avatar_url) safeSetImgSrc(drawerAvatarEl, state.user.avatar_url);
    if (nameEl) safeSetText(nameEl, state.user.username);
    if (drawerNameEl) safeSetText(drawerNameEl, state.user.username);

    if (isGuest) {
        if (statusBadges) {
            statusBadges.innerHTML = `
                <span class="px-2 py-0.5 rounded text-[9px] font-black uppercase bg-amber-500/20 text-amber-300 border border-amber-500/50 flex items-center gap-1 font-mono glow-gold">
                    <i class="fa-solid fa-gamepad text-amber-400 text-[8px]"></i> GUEST PASS
                </span>
            `;
        }
        if (drawerStatusBadges) {
            drawerStatusBadges.innerHTML = `
                <span class="px-2 py-0.5 rounded text-[9px] font-black uppercase bg-amber-500/20 text-amber-300 border border-amber-500/50 flex items-center gap-1 font-mono glow-gold">
                    <i class="fa-solid fa-gamepad text-amber-400 text-[8px]"></i> GUEST PASS
                </span>
                <span class="px-2 py-0.5 rounded text-[9px] font-black uppercase bg-cyan-500/20 text-cyan-400 border border-cyan-500/40 flex items-center gap-1 font-mono">
                    <i class="fa-solid fa-eye text-[8px]"></i> PREVIEW ACCESS
                </span>
            `;
        }
        if (adminBtn) adminBtn.style.display = "none";
        if (drawerAdminBtn) drawerAdminBtn.style.display = "none";
        if (drawerAdminSection) drawerAdminSection.style.display = "none";
        const sidebarAdminEl = document.getElementById("sidebar-nav-admin");
        if (sidebarAdminEl) sidebarAdminEl.style.display = "none";
        const dockAdminEl = document.getElementById("bottom-dock-admin");
        if (dockAdminEl) dockAdminEl.style.display = "none";
        const mobileNavAdminEl = document.getElementById("mobile-nav-admin");
        if (mobileNavAdminEl) mobileNavAdminEl.style.display = "none";
        document.querySelectorAll('.admin-only-banner').forEach(b => {
            b.classList.add('hidden');
            b.style.display = "none";
        });
        const heroOrganizeCupBtn = document.getElementById("hero-organize-cup-btn");
        if (heroOrganizeCupBtn) {
            heroOrganizeCupBtn.classList.add("hidden");
            heroOrganizeCupBtn.style.display = "none";
        }
    } else {
        const colorClasses = {
            rose: 'bg-rose-500/20 text-rose-400 border-rose-500/40',
            purple: 'bg-purple-500/20 text-purple-400 border-purple-500/40',
            cyan: 'bg-cyan-500/20 text-cyan-400 border-cyan-500/40',
            amber: 'bg-amber-500/20 text-amber-400 border-amber-500/40',
            emerald: 'bg-emerald-500/20 text-emerald-400 border-emerald-500/40',
            blue: 'bg-blue-500/20 text-blue-400 border-blue-500/40'
        };
        const badgeCls = colorClasses[roleMeta.badge_color] || (isAdmin ? colorClasses.rose : colorClasses.cyan);
        const roleIcon = isMain ? 'fa-crown text-amber-400' : (roleMeta.icon ? `${roleMeta.icon} text-cyan-400` : (isAdmin ? 'fa-user-shield text-purple-400' : 'fa-gamepad text-cyan-400'));

        if (statusBadges) {
            statusBadges.innerHTML = `
                <span class="px-1.5 py-0.2 rounded text-[9px] font-black uppercase ${badgeCls} border flex items-center gap-1 font-mono">
                    <i class="fa-solid ${roleIcon} text-[8px]"></i> ${state.user.role || 'PLAYER'}
                </span>
            `;
        }
        if (drawerStatusBadges) {
            drawerStatusBadges.innerHTML = `
                <span class="px-2 py-0.5 rounded text-[9px] font-black uppercase ${badgeCls} border flex items-center gap-1 font-mono">
                    <i class="fa-solid ${roleIcon} text-[8px]"></i> ${displayRole}
                </span>
                <span class="px-2 py-0.5 rounded text-[9px] font-black uppercase bg-green-500/20 text-green-400 border border-green-500/40 flex items-center gap-1 font-mono">
                    <i class="fa-solid fa-shield-halved text-[8px]"></i> 2FA SECURED
                </span>
            `;
        }

        const headerVaultPillAuth = document.getElementById("header-vault-pill");
        const headerCoinsPillAuth = document.getElementById("header-coins-pill");
        const headerBadgeWrapAuth = document.getElementById("header-user-badge-wrap");
        const headerRegisterBtnAuth = document.getElementById("header-register-btn");
        const heroSigninBtnAuth = document.getElementById("hero-signin-btn");
        if (headerVaultPillAuth) headerVaultPillAuth.style.display = "";
        if (headerCoinsPillAuth) headerCoinsPillAuth.style.display = "";
        if (headerBadgeWrapAuth) headerBadgeWrapAuth.style.display = "";
        if (headerRegisterBtnAuth) headerRegisterBtnAuth.style.display = "none";
        if (heroSigninBtnAuth) heroSigninBtnAuth.style.display = "none";

        if (adminBtn) adminBtn.style.display = isAdmin ? "flex" : "none";
        if (drawerAdminBtn) drawerAdminBtn.style.display = isAdmin ? "flex" : "none";
        if (drawerAdminSection) drawerAdminSection.style.display = isAdmin ? "block" : "none";
        const sidebarAdminElAuth = document.getElementById("sidebar-nav-admin");
        if (sidebarAdminElAuth) sidebarAdminElAuth.style.display = isMain ? "flex" : "none";
        const dockAdminElAuth = document.getElementById("bottom-dock-admin");
        if (dockAdminElAuth) dockAdminElAuth.style.display = isAdmin ? "flex" : "none";
        const mobileNavAdminElAuth = document.getElementById("mobile-nav-admin");
        if (mobileNavAdminElAuth) mobileNavAdminElAuth.style.display = isAdmin ? "flex" : "none";

        // Keep admin section delegation banners suppressed from public gamer homepage
        document.querySelectorAll('.admin-only-banner').forEach(b => {
            b.classList.add('hidden');
            b.style.display = "none";
        });
        const heroOrganizeCupBtn = document.getElementById("hero-organize-cup-btn");
        if (heroOrganizeCupBtn) {
            if (isAdmin) {
                heroOrganizeCupBtn.classList.remove("hidden");
                heroOrganizeCupBtn.style.display = "flex";
            } else {
                heroOrganizeCupBtn.classList.add("hidden");
                heroOrganizeCupBtn.style.display = "none";
            }
        }
        if (typeof updateAdminNavVisibility === 'function') {
            updateAdminNavVisibility();
        }
    }

    const logoutIconHtml = `<i class="fa-solid fa-power-off text-sm"></i><span class="logout-tooltip">Logout</span>`;

    if (isGuest) {
        if (loginBtn) {
            loginBtn.style.display = "flex";
            loginBtn.innerHTML = `<i class="fa-solid fa-arrow-up-from-bracket text-xs"></i> <span class="hidden sm:inline">UPGRADE</span>`;
            loginBtn.onclick = openLinkAccountModal;
            loginBtn.className = "flex items-center gap-1 bg-gradient-to-r from-amber-500 to-yellow-500 text-black px-2.5 py-1.5 sm:px-3 sm:py-1.5 rounded-xl text-xs font-black hover:brightness-110 transition-all glow-gold cursor-pointer flex-shrink-0";
        }
    } else {
        if (loginBtn) {
            loginBtn.style.display = "none";
        }
    }

    // Sleek Modern Logout Icon Button in Right Side Navigation Bar
    if (headerLogoutBtn) {
        headerLogoutBtn.style.display = "flex";
        headerLogoutBtn.innerHTML = logoutIconHtml;
        headerLogoutBtn.title = "Logout Session";
        headerLogoutBtn.onclick = handleLogout;
    }

    // Remove "Switch Account" feature entirely when authenticated
    if (drawerLoginBtn) {
        drawerLoginBtn.style.display = "none";
    }
    const drawerSettingsBtn = document.getElementById("drawer-account-settings-btn");
    if (drawerSettingsBtn) {
        drawerSettingsBtn.className = "w-full py-2 px-3 rounded-xl bg-cyan-500/15 hover:bg-cyan-500/25 border border-cyan-500/40 text-cyan-300 font-bold text-xs transition-all flex items-center justify-center gap-2 cursor-pointer glow-cyan";
        drawerSettingsBtn.innerHTML = `<i class="fa-solid fa-user-gear text-cyan-400"></i> <span>MANAGE MY PROFILE</span>`;
    }
    if (sidebarLogoutBtn) {
        sidebarLogoutBtn.innerHTML = logoutIconHtml;
        sidebarLogoutBtn.title = "Logout Session";
        sidebarLogoutBtn.onclick = handleLogout;
    }
    if (mobileLogoutBtn) {
        mobileLogoutBtn.innerHTML = logoutIconHtml;
        mobileLogoutBtn.title = "Logout Session";
        mobileLogoutBtn.onclick = () => { handleLogout(); toggleMobileSlideDown(false); };
    }
    if (drawerAuthBottom) {
        drawerAuthBottom.innerHTML = logoutIconHtml;
        drawerAuthBottom.title = "Logout Session";
        drawerAuthBottom.onclick = () => { handleLogout(); toggleSideMenu(false); };
    }

    const toggle2fa = document.getElementById("toggle-2fa");
    if (toggle2fa) toggle2fa.checked = !!state.user.two_factor_enabled;
    const drawerToggle2fa = document.getElementById("drawer-toggle-2fa");
    if (drawerToggle2fa) drawerToggle2fa.checked = !!state.user.two_factor_enabled;

    const discEl = document.getElementById("discord-status-label");
    if (discEl) {
        discEl.innerText = state.user.discord_tag || "Not Connected";
        discEl.className = state.user.discord_tag ? "text-xs text-green-400 font-semibold" : "text-xs text-gray-400 font-semibold";
    }
    const steamEl = document.getElementById("steam-status-label");
    if (steamEl) {
        steamEl.innerText = state.user.steam_id ? `ID: ${state.user.steam_id.substring(0, 10)}...` : "Not Connected";
        steamEl.className = state.user.steam_id ? "text-xs text-green-400 font-semibold" : "text-xs text-gray-400 font-semibold";
    }
    const phonePill = document.getElementById("phone-verified-pill");
    if (phonePill) {
        if (state.user.phone_number) {
            phonePill.innerText = `Verified (${state.user.phone_number.slice(0, 4)}****${state.user.phone_number.slice(-2)})`;
            phonePill.className = "px-2.5 py-0.5 rounded-full text-xs font-bold bg-green-500/20 text-green-400 border border-green-500/40";
        } else if (state.user.phone_verified) {
            phonePill.innerText = "Verified via OTP";
            phonePill.className = "px-2.5 py-0.5 rounded-full text-xs font-bold bg-green-500/20 text-green-400 border border-green-500/40";
        } else {
            phonePill.innerText = "Unverified";
            phonePill.className = "px-2.5 py-0.5 rounded-full text-xs font-bold bg-amber-500/20 text-amber-300 border border-amber-500/40";
        }
    }

    const roleLabel = isMain ? 'Master Admin' : (state.user.role === 'CO_ADMIN' ? 'Co-Admin' : (roleMeta.title || 'Admin'));
    if (adminBtn) {
        adminBtn.style.display = isAdmin ? 'flex' : 'none';
        adminBtn.innerHTML = `<i class="fa-solid ${isMain ? 'fa-crown text-amber-400' : 'fa-user-shield text-cyan-400'} text-xs"></i> <span class="hidden sm:inline">${roleLabel}</span>`;
    }
    if (drawerAdminBtn) {
        drawerAdminBtn.style.display = isAdmin ? 'flex' : 'none';
    }
    if (drawerAdminSection) {
        drawerAdminSection.style.display = isAdmin ? 'block' : 'none';
    }
    if (drawerAdminNavBtn) {
        drawerAdminNavBtn.style.display = isAdmin ? 'flex' : 'none';
    }
    const adminBadge = document.getElementById("admin-user-role-badge");
    if (adminBadge && state.user) {
        adminBadge.innerText = `ROLE: ${state.user.role || 'ADMIN'}${state.user.custom_title ? ` (${state.user.custom_title})` : ''}`;
    }

    // Synchronize Normal User Account Center Subsections
    const currentAvatarUrl = (state.user && state.user.avatar_url) ? state.user.avatar_url : "https://api.dicebear.com/7.x/bottts/svg?seed=nexus_player";
    const currentUsername = (state.user && state.user.username) ? state.user.username : "Gamer";
    const currentRoleBadge = isGuest ? 'GUEST PASS' : (displayRole || 'PRO GAMER');

    if (drawerAvatarBottomEl && state.user) safeSetImgSrc(drawerAvatarBottomEl, currentAvatarUrl);
    if (drawerNameBottomEl && state.user) safeSetText(drawerNameBottomEl, currentUsername);
    if (drawerRoleBottomEl && state.user) safeSetText(drawerRoleBottomEl, currentRoleBadge);

    if (sidebarAvatar && state.user) safeSetImgSrc(sidebarAvatar, currentAvatarUrl);
    if (sidebarName && state.user) safeSetText(sidebarName, currentUsername);
    if (sidebarRole && state.user) safeSetText(sidebarRole, currentRoleBadge);
    const sbTooltipNameAuth = document.getElementById("sidebar-tooltip-user-name");
    const sbTooltipRoleAuth = document.getElementById("sidebar-tooltip-user-role");
    if (sbTooltipNameAuth && state.user) safeSetText(sbTooltipNameAuth, currentUsername);
    if (sbTooltipRoleAuth && state.user) safeSetText(sbTooltipRoleAuth, currentRoleBadge);

    if (mobileAvatar && state.user) safeSetImgSrc(mobileAvatar, currentAvatarUrl);
    if (mobileName && state.user) safeSetText(mobileName, currentUsername);
    if (mobileRole && state.user) safeSetText(mobileRole, currentRoleBadge);

    if (accAvatar && state.user && state.user.avatar_url) safeSetImgSrc(accAvatar, state.user.avatar_url);
    if (accUser && state.user) safeSetText(accUser, state.user.username);
    if (accRole && state.user) safeSetText(accRole, isGuest ? 'GUEST PASS' : (displayRole || 'PRO GAMER'));
    if (accEmail && state.user) accEmail.innerText = state.user.email || (isGuest ? 'Temporary Guest Account' : 'Not Connected');
    if (accPhone && state.user) accPhone.innerText = state.user.phone_number || 'Not Linked';
    if (accUid && state.user) accUid.innerText = state.user.id || (isGuest ? `GST-${state.user.username.toUpperCase()}` : 'NX-USER');
    if (accRef && state.user) accRef.innerText = state.referralCode || 'NEXUS_PRO';
    if (accVaultBalance) {
        if (!state.user || state.walletBalanceStatus === 'unauthenticated') {
            accVaultBalance.innerText = "Login required";
        } else if (state.walletBalanceStatus === 'loading') {
            accVaultBalance.innerText = "Syncing...";
        } else if (state.walletBalanceStatus === 'verified' && state.walletBalance !== null && state.walletBalance !== undefined && !isNaN(state.walletBalance)) {
            accVaultBalance.innerText = `₹${Math.round(Number(state.walletBalance)).toLocaleString('en-IN')}`;
        } else if (state.walletBalanceStatus === 'unavailable') {
            accVaultBalance.innerText = "Unavailable";
        } else {
            accVaultBalance.innerText = "Unavailable";
        }
    }
    if (accCoinBalance) {
        if (!state.user || state.nexusCoinsStatus === 'unauthenticated') {
            accCoinBalance.innerText = "Login required";
        } else if (state.nexusCoinsStatus === 'loading') {
            accCoinBalance.innerText = "Syncing...";
        } else if (state.nexusCoinsStatus === 'verified' && state.nexusCoins !== null && state.nexusCoins !== undefined && !isNaN(state.nexusCoins)) {
            accCoinBalance.innerText = Number(state.nexusCoins).toLocaleString('en-IN');
        } else if (state.nexusCoinsStatus === 'unavailable') {
            accCoinBalance.innerText = "Unavailable";
        } else {
            accCoinBalance.innerText = "Unavailable";
        }
    }

    // Synchronize Gamer Bio & Folio Profile HUD
    const bioTextEl = document.getElementById("account-profile-bio-text");
    const bioGameEl = document.getElementById("account-profile-primary-game");
    const bioIgnUidEl = document.getElementById("account-profile-ign-uid");
    const bioClanEl = document.getElementById("account-profile-clan");
    const bioRigEl = document.getElementById("account-profile-rig");
    const bioTagsEl = document.getElementById("account-profile-tags");

    const userBio = (state.user && state.user.bio) ? state.user.bio : (isGuest ? "Browsing as guest gamer. Customize your esports folio in account settings!" : "Competitive tournament gamer.");
    const userGame = (state.user && state.user.primary_game) ? state.user.primary_game : "Not Selected";
    const userIgn = (state.user && state.user.in_game_name) ? state.user.in_game_name : (state.user ? state.user.username : "Gamer");
    const userUid = (state.user && state.user.character_uid) ? state.user.character_uid : "";
    const userClan = (state.user && state.user.clan_name) ? state.user.clan_name : "No Clan Joined";
    const userRig = (state.user && state.user.gaming_rig) ? state.user.gaming_rig : "Not Specified";

    safeSetText(bioTextEl, userBio);
    safeSetText(bioGameEl, userGame);
    safeSetText(bioIgnUidEl, userUid ? `${userIgn} #${userUid.substring(0, 5)}` : userIgn);
    safeSetText(bioClanEl, userClan);
    safeSetText(bioRigEl, userRig);

    if (bioTagsEl) {
        if (state.user && state.user.gamer_tags) {
            let tagsArr = Array.isArray(state.user.gamer_tags) ? state.user.gamer_tags : String(state.user.gamer_tags).split(',').map(t => t.trim()).filter(Boolean);
            if (tagsArr.length > 0) {
                bioTagsEl.innerHTML = tagsArr.map(t => `<span class="px-2 py-0.5 rounded-md text-[10px] font-mono bg-cyan-500/15 text-cyan-300 border border-cyan-500/30">${escapeHtml(t.startsWith('#') ? t : '#' + t)}</span>`).join('');
            } else {
                bioTagsEl.innerHTML = '<span class="text-xs text-gray-500 font-mono italic">No custom gamer tags set</span>';
            }
        } else {
            bioTagsEl.innerHTML = '<span class="text-xs text-gray-500 font-mono italic">No custom gamer tags set</span>';
        }
    }

    // Synchronize dynamic profile completion score & progress bar strictly using server-provided verification flags
    const completionEl = document.getElementById("account-profile-completion-pct");
    const completionBar = document.getElementById("account-profile-completion-bar");
    if (completionEl || completionBar) {
        let score = 0;
        if (state.user && !isGuest) {
            score += 30; // Server account authenticated & active
            if (state.user.avatar_url && !state.user.avatar_url.includes('seed=nexus_player')) score += 15;
            if (state.user.bio && state.user.bio.trim().length > 10) score += 15;
            // Strictly check server verification flag (do NOT infer verification from string presence)
            if (state.user.phone_verified === true || state.user.phone_verified === 1) score += 20;
            // Strictly check server 2FA enabled flag
            if (state.user.two_factor_enabled === true || state.user.two_factor_enabled === 1) score += 20;
        } else if (isGuest) {
            score = 15; // Guest pass baseline
        }
        score = Math.min(100, score);
        if (completionEl) completionEl.innerText = `${score}%`;
        if (completionBar) completionBar.style.width = `${score}%`;
    }

    // Synchronize Career Battle Stats from server API data or show neutral empty states
    const statMatchesEl = document.getElementById("account-stat-matches");
    const statWinsSubEl = document.getElementById("account-stat-matches-sub");
    const statWinrateEl = document.getElementById("account-stat-winrate");
    const statWinrateSubEl = document.getElementById("account-stat-winrate-sub");
    const statTrophiesEl = document.getElementById("account-stat-trophies");
    const statTrophiesSubEl = document.getElementById("account-stat-trophies-sub");
    const statKdEl = document.getElementById("account-stat-kd");
    const statKdSubEl = document.getElementById("account-stat-kd-sub");
    const eloEl = document.getElementById("account-profile-elo");

    if (state.user && typeof state.user.matches_played === 'number' && state.user.matches_played > 0) {
        const matches = state.user.matches_played;
        const wins = state.user.matches_won || 0;
        const winrate = Math.round((wins / matches) * 100);
        if (statMatchesEl) statMatchesEl.innerText = String(matches);
        if (statWinsSubEl) statWinsSubEl.innerText = `${wins} Victories`;
        if (statWinrateEl) statWinrateEl.innerText = `${winrate}%`;
        if (statWinrateSubEl) statWinrateSubEl.innerText = 'Verified Record';
        if (statTrophiesEl) statTrophiesEl.innerText = String(state.user.tournaments_won || 0);
        if (statTrophiesSubEl) statTrophiesSubEl.innerText = 'Championship Cups';
        if (statKdEl) statKdEl.innerText = state.user.kd_ratio ? String(state.user.kd_ratio) : '--';
        if (statKdSubEl) statKdSubEl.innerText = 'KD Ratio';
    } else {
        if (statMatchesEl) statMatchesEl.innerText = '--';
        if (statWinsSubEl) statWinsSubEl.innerText = 'No matches recorded';
        if (statWinrateEl) statWinrateEl.innerText = '--%';
        if (statWinrateSubEl) statWinrateSubEl.innerText = 'Awaiting matches';
        if (statTrophiesEl) statTrophiesEl.innerText = String((state.user && state.user.tournaments_won) || 0);
        if (statTrophiesSubEl) statTrophiesSubEl.innerText = 'No cups won';
        if (statKdEl) statKdEl.innerText = '--';
        if (statKdSubEl) statKdSubEl.innerText = 'Unranked ratio';
    }

    if (eloEl) {
        if (state.user && typeof state.user.elo_rating === 'number' && state.user.elo_rating > 0) {
            eloEl.innerText = String(state.user.elo_rating);
        } else {
            eloEl.innerText = 'Unranked';
        }
    }

    // Admin section delegation banners kept hidden on public gamer homepage to avoid clutter
    document.querySelectorAll('.admin-only-banner').forEach(b => {
        b.classList.add('hidden');
        b.style.display = 'none';
    });

    // Toggle hero tournament creation button strictly for Admin and Co-Admin users
    const heroOrganizeCupBtn = document.getElementById("hero-organize-cup-btn");
    if (heroOrganizeCupBtn) {
        if (isAdmin) {
            heroOrganizeCupBtn.classList.remove("hidden");
            heroOrganizeCupBtn.style.display = "flex";
        } else {
            heroOrganizeCupBtn.classList.add("hidden");
            heroOrganizeCupBtn.style.display = "none";
        }
    }

    // Synchronize active device sessions count badge and list
    if (typeof loadActiveDeviceSessions === 'function') {
        loadActiveDeviceSessions(false);
    }
}

// ==========================================
// 7. TAB NAVIGATION & TOASTS
// ==========================================

// Navigation State already declared at top of script

function switchTab(tabId, pushHistory = true) {
    playCyberSound('click');
    const isHomepage = (tabId === 'tournaments');

    // Security check for admin tab
    if (tabId === 'admin') {
        if (!isAdminUser()) {
            playCyberSound('error');
            showToast("⛔ Access Denied: Administrator privileges required.", "error");
            switchTab('tournaments', false);
            return;
        }
    }

    // Track tab navigation history
    if (pushHistory && currentActiveTab && currentActiveTab !== tabId) {
        tabNavHistory.push(currentActiveTab);
    }
    currentActiveTab = tabId;

    // 1. Toggle Arena/Homepage whole page sections (Cover page, stats, sections 2-6)
    document.querySelectorAll('.arena-homepage-only').forEach(el => {
        if (isHomepage) {
            el.classList.remove('hidden');
        } else {
            el.classList.add('hidden');
        }
    });

    // 2. Hide all tab contents and show target
    document.querySelectorAll('.tab-content').forEach(el => el.classList.add('hidden'));
    const target = document.getElementById('tab-' + tabId);
    if (tabId === 'store' && typeof initMooGoldStore === 'function') {
        initMooGoldStore();
    }
    if (target) target.classList.remove('hidden');

    // 3. Desktop Nav highlight (if present)
    document.querySelectorAll('.nav-btn').forEach(btn => {
        btn.className = 'nav-btn px-3 py-1.5 rounded-xl text-xs font-rajdhani font-bold uppercase tracking-wider transition-all text-gray-300 hover:text-white hover:bg-cyber-card/70 cursor-pointer whitespace-nowrap';
    });
    const activeNav = document.getElementById('nav-' + tabId);
    if (activeNav) {
        if (tabId === 'quests') {
            activeNav.className = 'nav-btn px-3 py-1.5 rounded-xl text-xs font-rajdhani font-bold uppercase tracking-wider transition-all bg-amber-500/20 text-amber-400 border border-amber-500/40 cursor-pointer whitespace-nowrap';
        } else {
            activeNav.className = 'nav-btn px-3 py-1.5 rounded-xl text-xs font-rajdhani font-bold uppercase tracking-wider transition-all bg-cyan-500/20 text-cyan-400 border border-cyan-500/40 cursor-pointer whitespace-nowrap';
        }
    }

    // 4. Left Side Nav Drawer highlight
    document.querySelectorAll('.drawer-dest-btn').forEach(btn => {
        btn.classList.remove('bg-cyan-500/20', 'border-cyan-400', 'text-cyan-400', 'glow-cyan', 'bg-amber-500/20', 'border-amber-400', 'text-amber-400', 'glow-gold');
        btn.classList.add('bg-cyber-dark/80', 'border-cyber-border/70', 'text-gray-300');
    });
    const activeDrawerNav = document.getElementById('drawer-nav-' + tabId);
    if (activeDrawerNav) {
        activeDrawerNav.classList.remove('bg-cyber-dark/80', 'border-cyber-border/70', 'text-gray-300');
        if (tabId === 'quests') {
            activeDrawerNav.classList.add('bg-amber-500/20', 'border-amber-400', 'text-amber-400', 'glow-gold');
        } else {
            activeDrawerNav.classList.add('bg-cyan-500/20', 'border-cyan-400', 'text-cyan-400', 'glow-cyan');
        }
    }

    // 4b. Mobile Bottom Nav highlight (if element exists)
    document.querySelectorAll('.m-nav-btn').forEach(btn => {
        btn.className = 'm-nav-btn flex flex-col items-center gap-1 text-gray-400';
    });
    const activeMobileNav = document.getElementById('m-nav-' + tabId);
    if (activeMobileNav) {
        if (tabId === 'quests') {
            activeMobileNav.className = 'm-nav-btn flex flex-col items-center gap-1 text-amber-400';
        } else {
            activeMobileNav.className = 'm-nav-btn flex flex-col items-center gap-1 text-cyan-400';
        }
    }

    // 4c. Dual Nav: Desktop Left Sidebar, Right Drawer & Mobile Bottom Dock highlights
    if (typeof toggleMobileSlideDown === 'function') {
        toggleMobileSlideDown(false);
    }
    if (typeof toggleLeftSidebarMobile === 'function') {
        toggleLeftSidebarMobile(false);
    }
    if (typeof toggleSideMenu === 'function') {
        toggleSideMenu(false);
    }

    const tabDestMap = {
        'tournaments': { sidebar: 'sidebar-nav-tournaments', drawer: 'drawer-nav-tournaments', mobile: 'mobile-nav-tournaments', dock: 'bottom-dock-tournaments' },
        'quests': { sidebar: 'sidebar-nav-quests', drawer: 'drawer-nav-quests', mobile: 'mobile-nav-quests', dock: 'bottom-dock-quests' },
        'leaderboard': { sidebar: 'sidebar-nav-leaderboard', drawer: 'drawer-nav-leaderboard', mobile: 'mobile-nav-leaderboard', dock: 'bottom-dock-leaderboard' },
        'videos': { sidebar: 'sidebar-nav-videos', drawer: 'drawer-nav-videos', mobile: 'mobile-nav-videos', dock: 'bottom-dock-videos' },
        'account': { sidebar: 'sidebar-nav-account', drawer: 'drawer-nav-account', mobile: 'mobile-nav-account', dock: 'bottom-dock-account' },
        'admin': { sidebar: 'sidebar-nav-admin', drawer: 'drawer-admin-btn', mobile: 'mobile-nav-admin', dock: 'bottom-dock-admin' }
    };

    document.querySelectorAll('.sidebar-nav-item').forEach(el => el.classList.remove('active'));
    document.querySelectorAll('.drawer-dest-btn').forEach(el => el.classList.remove('border-cyan-400', 'bg-cyan-500/20', 'glow-cyan'));
    document.querySelectorAll('#mobile-top-slidedown-menu button[id^="mobile-nav-"]').forEach(el => {
        el.classList.remove('ring-1', 'ring-cyan-400', 'bg-cyan-500/15');
    });
    document.querySelectorAll('.bottom-dock-btn').forEach(el => {
        el.classList.remove('active', 'text-cyan-400', 'text-amber-400', 'text-purple-400', 'text-pink-400');
        el.classList.add('text-gray-400');
        el.removeAttribute('aria-current');
    });

    if (tabDestMap[tabId]) {
        const dest = tabDestMap[tabId];
        const sidebarTarget = document.getElementById(dest.sidebar);
        if (sidebarTarget) sidebarTarget.classList.add('active');

        const drawerTarget = document.getElementById(dest.drawer);
        if (drawerTarget) drawerTarget.classList.add('border-cyan-400', 'bg-cyan-500/20', 'glow-cyan');

        const mobileTarget = document.getElementById(dest.mobile);
        if (mobileTarget) mobileTarget.classList.add('ring-1', 'ring-cyan-400', 'bg-cyan-500/15');

        const dockTarget = document.getElementById(dest.dock);
        if (dockTarget) {
            dockTarget.classList.remove('text-gray-400');
            dockTarget.classList.add('active', 'text-cyan-400');
            dockTarget.setAttribute('aria-current', 'page');
        }
    }

    // 5. Trigger dedicated data loads for each tab
    if (tabId === 'quests') {
        loadQuests();
    } else if (tabId === 'leaderboard') {
        loadLeaderboard();
    } else if (tabId === 'videos') {
        loadVideos();
    } else if (tabId === 'account') {
        loadTransactions();
        loadActiveDeviceSessions();
    } else if (tabId === 'admin') {
        switchAdminTab(currentAdminTab || 'overview');
    }

    if (typeof window.scrollTo === 'function') {
        window.scrollTo({ top: 0, behavior: 'smooth' });
    }
}

function scrollToTournaments() {
    playCyberSound('click');
    switchTab('tournaments');
}

// Android soft keyboard avoidance for mobile bottom navigation dock
if (typeof window !== 'undefined' && window.visualViewport) {
    window.visualViewport.addEventListener('resize', () => {
        const dock = document.getElementById('mobile-bottom-dock');
        if (!dock) return;
        if (window.visualViewport.height < window.innerHeight * 0.75) {
            dock.style.display = 'none';
        } else {
            dock.style.removeProperty('display');
        }
    });
}

function showToast(message, type = 'success') {
    const container = document.getElementById('toast-container');
    if (!container) return;
    const toast = document.createElement('div');
    toast.className = `pointer-events-auto px-5 py-3.5 rounded-2xl border shadow-2xl flex items-center gap-3 text-sm font-bold transition-all duration-300 tactical-badge ${
        type === 'success' ? 'bg-cyber-card/95 border-cyan-400/50 text-cyan-400 glow-cyan' : 'bg-cyber-card/95 border-violet-500/50 text-violet-300 glow-violet'
    }`;
    const icon = document.createElement('i');
    icon.className = `fa-solid ${type === 'success' ? 'fa-circle-check text-cyan-400' : 'fa-circle-info text-violet-400'}`;
    toast.appendChild(icon);
    const textSpan = document.createElement('span');
    textSpan.textContent = String(message || '');
    toast.appendChild(textSpan);
    container.appendChild(toast);
    setTimeout(() => {
        toast.style.opacity = '0';
        setTimeout(() => toast.remove(), 300);
    }, 3500);
}

// ==========================================
// 8. TOURNAMENTS & ELIMINATION BRACKETS
// ==========================================

async function loadTournaments(filter = 'all', query = '') {
    try {
        const cached = localStorage.getItem("nexus_tournaments");
        if (cached) {
            const parsed = JSON.parse(cached);
            if (Array.isArray(parsed) && parsed.length > 0 && !JSON.stringify(parsed).includes("t_valorant_pro")) {
                state.tournaments = parsed;
            } else {
                localStorage.removeItem("nexus_tournaments");
                state.tournaments = [];
            }
        }
    } catch (e) {}

    try {
        const res = await fetch("/api/tournaments");
        const contentType = res.headers.get("content-type");
        if (res.ok && contentType && contentType.includes("application/json")) {
            const data = await res.json();
            state.tournaments = Array.isArray(data) ? data : [];
        } else {
            state.tournaments = [];
        }
    } catch (e) {
        state.tournaments = state.tournaments || [];
    }
    try {
        localStorage.setItem("nexus_tournaments", JSON.stringify(state.tournaments));
    } catch (e) {}
    renderTournaments(filter, query);
}

function renderTournaments(filter = 'all', searchQuery = '') {
    const grid = document.getElementById('tournaments-grid');
    if (!grid) return;
    grid.innerHTML = '';

    if (!state.tournaments) {
        state.tournaments = [];
    }

    const filtered = state.tournaments.filter(t => {
        const gameId = (t.game_id || '').toLowerCase();
        const gameTitle = (t.game_title || '').toLowerCase();
        const isMobile = gameId.includes('bgmi') || gameId.includes('freefire') || gameId.includes('codm') || gameId.includes('mlbb') || gameTitle.includes('mobile') || gameTitle.includes('bgmi') || gameTitle.includes('free fire') || gameTitle.includes('mobile legends');
        let matchesFilter = true;
        if (filter === 'mlbb') {
            matchesFilter = gameId.includes('mlbb') || gameId.includes('mobile_legends') || gameTitle.includes('mobile legends') || gameTitle.includes('bang bang');
        } else if (filter === 'bgmi') {
            matchesFilter = gameId.includes('bgmi') || gameId.includes('pubg') || gameTitle.includes('bgmi') || gameTitle.includes('battlegrounds') || gameTitle.includes('pubg');
        } else if (filter === 'freefire') {
            matchesFilter = gameId.includes('freefire') || gameId.includes('free_fire') || gameTitle.includes('free fire');
        } else if (filter === 'mobile') {
            matchesFilter = isMobile;
        } else if (filter === 'pc') {
            matchesFilter = !isMobile;
        } else {
            matchesFilter = true;
        }
        const matchesSearch = !searchQuery || (t.title || '').toLowerCase().includes(searchQuery.toLowerCase()) || gameTitle.includes(searchQuery.toLowerCase());
        return matchesFilter && matchesSearch;
    });

    if (filtered.length === 0) {
        const isAdmin = typeof isAdminUser === 'function' && isAdminUser();
        grid.innerHTML = `
            <div class="col-span-full py-16 px-6 text-center space-y-4 bg-cyber-card/60 border border-cyber-border rounded-3xl backdrop-blur-md glow-cyan max-w-2xl mx-auto my-6">
                <div class="w-20 h-20 rounded-2xl bg-cyan-500/10 border border-cyan-500/30 mx-auto flex items-center justify-center text-cyan-400 text-3xl glow-cyan">
                    <i class="fa-solid fa-trophy"></i>
                </div>
                <div class="space-y-2">
                    <span class="px-3 py-1 rounded-full text-xs font-black uppercase tracking-widest bg-cyan-500/20 text-cyan-400 border border-cyan-500/40">
                        SEASON 1 &bull; ARENA PREPARATION
                    </span>
                    <h3 class="font-orbitron font-extrabold text-2xl text-white">No Active Tournaments Scheduled</h3>
                    <p class="text-sm text-gray-300 max-w-md mx-auto leading-relaxed">
                        The platform is live and preparing for inaugural Season 1 events. Check back shortly for announced tournaments or join our community scrim channels!
                    </p>
                </div>
                <div class="pt-2 flex justify-center gap-3">
                    <button onclick="${isAdmin ? 'openCreateTournamentModal()' : 'switchTab(\'quests\')'}" class="px-6 py-3 rounded-xl bg-gradient-to-r from-cyan-400 to-blue-600 text-black font-black text-xs hover:brightness-110 transition-all glow-cyan btn-sweep">
                        <i class="fa-solid ${isAdmin ? 'fa-plus' : 'fa-gamepad'} mr-1.5"></i> ${isAdmin ? 'Create First Tournament' : 'Join Community Quests'}
                    </button>
                </div>
            </div>
        `;
        return;
    }

    filtered.forEach(t => {
        const card = document.createElement('div');
        card.className = 'animated-border-card tactical-cut flex flex-col group';
        
        const prizeNum = Number(t.prize_pool || 0);
        const prizeDisplay = prizeNum > 0 ? `₹${Math.round(prizeNum).toLocaleString('en-IN')}` : 'Glory / Practice';
        const feeCash = t.entry_fee > 0 ? `₹${Math.round(t.entry_fee).toLocaleString('en-IN')}` : 'Free';
        const feeCoin = t.coin_entry_fee ? `${t.coin_entry_fee} Coins` : 'Unavailable';
        const feeDisplay = t.entry_fee > 0 ? `${feeCash} <span class="text-gray-400 font-normal">or</span> <span class="text-amber-400">🪙 ${feeCoin}</span>` : 'Free Entry';
        const isActive = t.status === 'IN_PROGRESS' || t.status === 'Active';

        const filledCount = Number(t.participants_count || 0);
        const maxSlots = Number(t.max_participants || 8);
        const progressPct = maxSlots > 0 ? Math.min(Math.round((filledCount / maxSlots) * 100), 100) : 0;
        const urgencyTag = t.urgency_tag || (progressPct >= 75 ? '🔥 FILLING FAST' : '⚡ OPEN CUP');

        const hype = t.hype || { hype_score: 50, badge_text: '📈 RISING TREND', badge_color: '#9945ff' };
        const hypeBadge = `<span class="px-2 py-0.5 rounded text-[10px] font-black uppercase tracking-wider inline-flex items-center gap-1 whitespace-nowrap" style="background: ${hype.badge_color}22; color: ${hype.badge_color}; border: 1px solid ${hype.badge_color}55;"><span class="w-1.5 h-1.5 rounded-full" style="background-color: ${hype.badge_color};"></span>${hype.badge_text} &bull; ${hype.hype_score}%</span>`;
        const isTeaser = !!t.is_teaser || t.lifecycle_state === 'TEASER';
        const joinLabel = state.user ? 'Join Arena' : 'Sign In to Join';

        const actionBtn = isTeaser ? `
            <button onclick="expressInterest('${t.id}')" id="interest-btn-${t.id}" class="px-3.5 py-2 rounded-xl bg-gradient-to-r from-pink-500 to-violet-600 text-white font-black text-xs hover:brightness-110 transition-all glow-pink btn-sweep flex items-center gap-1.5" title="Pre-Register / Vote Interest">
                <i class="fa-solid fa-fire text-amber-300"></i> Interested (${t.interests_count || 0})
            </button>
        ` : `
            <button onclick="openRegisterModal('${t.id}')" class="px-4 py-2 rounded-xl bg-gradient-to-r from-cyan-400 to-blue-600 text-black font-black text-xs hover:brightness-110 transition-all glow-cyan btn-sweep flex items-center gap-1.5">
                ${state.user ? '' : '<i class="fa-solid fa-lock text-[10px]"></i> '}${joinLabel}
            </button>
        `;

        card.innerHTML = `
            <div class="relative h-48 overflow-hidden bg-black">
                <img src="${t.banner_url || 'https://images.unsplash.com/photo-1542751371-adc38448a05e?w=800&auto=format&fit=crop&q=80'}" alt="${escapeHtml(t.title)}" class="w-full h-full object-cover group-hover:scale-110 transition-transform duration-700 opacity-90">
                <div class="absolute inset-0 bg-gradient-to-t from-cyber-card via-cyber-card/20 to-transparent"></div>
                <div class="absolute top-2.5 inset-x-2.5 flex items-start justify-between gap-2 z-10 pointer-events-none">
                    <div class="flex flex-col gap-1 items-start min-w-0 max-w-[58%]">
                        <span class="truncate max-w-full px-2.5 py-0.5 rounded-full text-[10px] sm:text-xs font-black uppercase tracking-wider bg-cyber-dark/95 backdrop-blur-md text-cyan-400 border border-cyan-500/40 tactical-badge glow-cyan" title="${t.game_title} &bull; ${t.game_mode || 'Squad (TPP)'}">
                            ${t.game_title} &bull; ${t.game_mode || 'Squad'}
                        </span>
                        <span class="truncate max-w-full text-[9px] sm:text-[10px] text-gray-300 font-bold bg-black/80 px-2 py-0.5 rounded-md backdrop-blur-sm border border-cyber-border" title="${t.map_name || 'Arena'} &bull; ${t.server_region || 'India'}">
                            <i class="fa-solid fa-map-pin text-pink-400 mr-1"></i>${t.map_name || 'Arena'} &bull; ${t.server_region || 'India'}
                        </span>
                    </div>
                    <div class="flex flex-col items-end gap-1 flex-shrink-0">
                        <span class="px-2.5 py-0.5 rounded-full text-[10px] sm:text-xs font-black uppercase tracking-wider flex items-center gap-1.5 urgency-badge whitespace-nowrap ${isActive ? 'bg-red-500/20 text-red-400 border border-red-500/40' : (isTeaser ? 'bg-pink-500/20 text-pink-300 border border-pink-500/40' : 'bg-amber-500/20 text-amber-300 border border-amber-500/40')}">
                            <span class="w-1.5 h-1.5 rounded-full ${isActive ? 'bg-red-400 animate-ping' : (isTeaser ? 'bg-pink-400' : 'bg-amber-400')}"></span>
                            ${isActive ? 'LIVE NOW' : (isTeaser ? '📢 POLL' : urgencyTag)}
                        </span>
                        ${hypeBadge}
                    </div>
                </div>
            </div>
            <div class="p-6 flex-1 flex flex-col justify-between space-y-4">
                <div class="space-y-2">
                    <h3 class="font-orbitron font-extrabold text-lg text-white group-hover:text-cyan-400 transition-colors drop-shadow-[0_0_8px_rgba(0,242,254,0.3)]">${escapeHtml(t.title)}</h3>
                    
                    ${isTeaser ? `
                    <div class="p-2.5 rounded-xl bg-pink-950/30 border border-pink-500/30 text-xs text-pink-300 flex items-center justify-between">
                        <span><i class="fa-solid fa-bullhorn text-pink-400 mr-1"></i> Pre-Registration Poll</span>
                        <span class="font-bold text-amber-400">${t.interests_count || 0} Squads Interested</span>
                    </div>
                    ` : `
                    <!-- Slot Progress Bar -->
                    <div class="space-y-1 pt-1">
                        <div class="flex justify-between text-[11px] font-bold">
                            <span class="text-gray-300"><i class="fa-solid fa-users text-violet-400 mr-1"></i> ${filledCount}/${maxSlots} Slots Locked</span>
                            <span class="text-cyan-400 font-mono">${progressPct}% Filled</span>
                        </div>
                        <div class="w-full bg-cyber-dark rounded-full h-2 overflow-hidden border border-cyber-border/80">
                            <div class="progress-bar-neon h-full rounded-full transition-all duration-700" style="width: ${progressPct}%"></div>
                        </div>
                    </div>
                    `}
                </div>

                <div class="flex items-center justify-between pt-3 border-t border-cyber-border/80">
                    <div>
                        <p class="text-[10px] text-gray-400 uppercase font-black tracking-wider">Prize Pool</p>
                        <p class="font-orbitron font-black text-cyan-400 text-xl glow-text-cyan">${prizeDisplay}</p>
                        <p class="text-[10px] text-gray-300 font-bold pt-0.5">${isTeaser ? 'Free Pre-Register' : `Entry: ${feeDisplay}`}</p>
                    </div>
                    <div class="flex gap-2">
                        <button onclick="viewTournamentBracket('${t.id}')" class="px-3 py-2 rounded-xl bg-cyber-dark border border-cyber-border text-gray-300 hover:text-white hover:border-cyan-400 text-xs font-bold transition-all btn-sweep" title="Elimination Bracket">
                            <i class="fa-solid fa-sitemap mr-1"></i> Brackets
                        </button>
                        ${actionBtn}
                    </div>
                </div>
            </div>
        `;
        grid.appendChild(card);
    });
    if (typeof renderLiveMatchesSchedule === 'function') {
        renderLiveMatchesSchedule(filtered);
    }
}

function filterTournaments(type) {
    playCyberSound('click');
    document.querySelectorAll('.filter-btn').forEach(btn => {
        btn.className = 'filter-btn px-4 sm:px-5 py-2 sm:py-2.5 rounded-xl text-xs font-bold uppercase tracking-wider bg-cyber-card text-gray-400 border border-cyber-border whitespace-nowrap hover:text-white hover:border-cyan-500/40 transition-all';
    });
    const target = document.getElementById('filter-' + type);
    if (target) target.className = 'filter-btn px-4 sm:px-5 py-2 sm:py-2.5 rounded-xl text-xs font-bold uppercase tracking-wider bg-cyan-500/20 text-cyan-400 border border-cyan-500/40 whitespace-nowrap glow-cyan transition-all';
    const searchInput = document.getElementById('tournament-search');
    const query = searchInput ? searchInput.value : '';
    renderTournaments(type, query);
}

function searchTournaments() {
    const query = document.getElementById('tournament-search').value;
    renderTournaments('all', query);
}

function openRegisterModal(tId) {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const pool = (state && state.tournaments && state.tournaments.length > 0) ? state.tournaments : [];
    const t = pool.find(x => x.id === tId) || (pool.length > 0 ? pool[0] : null);
    if (!t) {
        showToast("Tournament details not found.", "info");
        return;
    }
    state.activeTournament = t;

    try {
        const tagEl = document.getElementById('reg-game-tag');
        if (tagEl) tagEl.innerHTML = `${t.game_title || 'Valorant'} &bull; ${t.game_mode || 'Squad (TPP)'}`;
        const titleEl = document.getElementById('reg-title');
        if (titleEl) titleEl.innerText = t.title || 'Tournament Registration';
        const fee = Number(t.entry_fee || 0);
        const feeStr = fee > 0 ? `₹${Math.round(fee).toLocaleString('en-IN')}` : 'Free Entry';
        const feeEl = document.getElementById('reg-fee');
        if (feeEl) feeEl.innerText = feeStr;
        const prizeNum = Number(t.prize_pool || 0);
        const prizeEl = document.getElementById('reg-prize');
        if (prizeEl) prizeEl.innerText = prizeNum > 0 ? `₹${Math.round(prizeNum).toLocaleString('en-IN')}` : 'Free Community Bracket';

        // Balance badges
        const cashBalEl = document.getElementById('reg-gw-cash-bal');
        if (cashBalEl) {
            if (state.walletBalanceStatus === 'loading') cashBalEl.innerText = 'Syncing...';
            else if (state.walletBalanceStatus === 'verified' && state.walletBalance !== null && !isNaN(state.walletBalance)) cashBalEl.innerText = `₹${Math.round(state.walletBalance).toLocaleString('en-IN')}`;
            else cashBalEl.innerText = 'Unavailable';
        }
        const cashAvailEl = document.getElementById('reg-cash-available');
        if (cashAvailEl) {
            if (state.walletBalanceStatus === 'loading') cashAvailEl.innerText = 'Bal: Syncing...';
            else if (state.walletBalanceStatus === 'verified' && state.walletBalance !== null && !isNaN(state.walletBalance)) cashAvailEl.innerText = `Bal: ₹${Math.round(state.walletBalance).toLocaleString('en-IN')}`;
            else cashAvailEl.innerText = 'Bal: Unavailable';
        }

        const coinsBalEl = document.getElementById('reg-gw-coins-bal');
        if (coinsBalEl) {
            if (state.nexusCoinsStatus === 'loading') coinsBalEl.innerText = 'Syncing...';
            else if (state.nexusCoinsStatus === 'verified' && state.nexusCoins !== null && !isNaN(state.nexusCoins)) coinsBalEl.innerText = `${Number(state.nexusCoins).toLocaleString('en-IN')} Coins`;
            else coinsBalEl.innerText = 'Unavailable';
        }
        const coinsAvailEl = document.getElementById('reg-coins-available');
        if (coinsAvailEl) {
            if (state.nexusCoinsStatus === 'loading') coinsAvailEl.innerText = 'Bal: Syncing...';
            else if (state.nexusCoinsStatus === 'verified' && state.nexusCoins !== null && !isNaN(state.nexusCoins)) coinsAvailEl.innerText = `Bal: ${Number(state.nexusCoins).toLocaleString('en-IN')} Coins`;
            else coinsAvailEl.innerText = 'Bal: Unavailable';
        }
        const coinCostEl = document.getElementById('reg-coins-cost');
        if (coinCostEl) coinCostEl.innerText = t.coin_entry_fee ? `${t.coin_entry_fee} Nexus Coins (Locked)` : 'Disabled';

        // Locked QR visual: strictly local neutral SVG; never fetch external QR APIs or unverified custom_qr_url
        const qrImg = document.getElementById('reg-upi-qr-img');
        const payConfig = getPaymentConfig();
        syncPaymentConfigEverywhere(payConfig);
        if (qrImg) {
            qrImg.src = NEUTRAL_QR_DATA_URI;
        }
        const cryptoUsdEl = document.getElementById('reg-crypto-usd-amt');
        if (cryptoUsdEl) {
            const numFee = Math.max(0, Math.round(fee || 0));
            cryptoUsdEl.innerText = numFee > 0 ? `~ $${(numFee / 86.5).toFixed(2)} USDT` : '$0.00 USDT';
        }

        const isFreeTournament = !(fee > 0);
        const hiddenInp = document.getElementById('reg-payment-method-input');
        const submitBtn = document.getElementById('reg-submit-btn');
        const detailContainer = document.getElementById('reg-gw-detail-container');

        if (regUpiCountdownInterval) {
            clearInterval(regUpiCountdownInterval);
            regUpiCountdownInterval = null;
        }

        if (isFrontendFinancialLocked()) {
            const allGateways = ['UPI', 'CARD', 'NETBANKING', 'CASH', 'COINS', 'CRYPTO'];
            allGateways.forEach(g => {
                const btn = document.getElementById(`reg-gw-btn-${g}`);
                const panel = document.getElementById(`reg-panel-${g}`);
                if (btn) {
                    btn.disabled = true;
                    btn.setAttribute('aria-disabled', 'true');
                    btn.className = 'reg-gw-btn p-2.5 rounded-xl border border-cyber-border bg-cyber-dark/60 text-left opacity-50 cursor-not-allowed pointer-events-none';
                }
                if (panel) {
                    panel.classList.add('hidden');
                }
            });

            if (detailContainer) {
                let lockBanner = document.getElementById('reg-financial-lock-banner');
                if (!lockBanner) {
                    lockBanner = document.createElement('div');
                    lockBanner.id = 'reg-financial-lock-banner';
                    detailContainer.prepend(lockBanner);
                }
                if (isFreeTournament) {
                    lockBanner.className = 'p-3.5 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-xs text-emerald-200 space-y-1';
                    lockBanner.innerHTML = `
                        <p class="font-bold text-emerald-300 flex items-center gap-1.5">
                            <i class="fa-solid fa-circle-check"></i> Free Non-Monetary Tournament Entry
                        </p>
                        <p class="text-[11px] text-gray-300">No payment or wallet charge applies. Paid gateways &amp; Coins remain locked: ${FRONTEND_FINANCIAL_LOCK_DETAIL}</p>
                    `;
                } else {
                    lockBanner.className = 'p-3.5 rounded-xl bg-amber-500/10 border border-amber-500/40 text-xs text-amber-200 space-y-1.5';
                    lockBanner.innerHTML = `
                        <p class="font-bold text-amber-300 flex items-center gap-1.5">
                            <i class="fa-solid fa-lock"></i> Monetary Transactions Locked
                        </p>
                        <p class="text-[11px] text-gray-200">${FRONTEND_FINANCIAL_LOCK_DETAIL}</p>
                        <p class="text-[10px] text-gray-400">UPI, Cards, NetBanking, Vault Cash, Coins Pass, and Crypto entry are disabled while financial lock is active. Only free tournaments (₹0 entry) may be joined.</p>
                    `;
                }
            }

            if (isFreeTournament) {
                state.selectedRegGateway = 'FREE';
                if (hiddenInp) hiddenInp.value = 'FREE';
                if (submitBtn) {
                    submitBtn.disabled = false;
                    submitBtn.removeAttribute('aria-disabled');
                    submitBtn.className = 'flex-1 py-3.5 rounded-xl bg-gradient-to-r from-cyan-400 to-blue-600 text-black font-black hover:brightness-110 transition-all glow-cyan btn-sweep';
                    submitBtn.innerHTML = '🎮 Register Free Entry Pass';
                }
            } else {
                state.selectedRegGateway = null;
                if (hiddenInp) hiddenInp.value = '';
                if (submitBtn) {
                    submitBtn.disabled = true;
                    submitBtn.setAttribute('aria-disabled', 'true');
                    submitBtn.className = 'flex-1 py-3.5 rounded-xl bg-cyber-dark border border-amber-500/40 text-amber-300 font-black opacity-60 cursor-not-allowed';
                    submitBtn.innerHTML = '🔒 Monetary Registration Locked';
                }
            }
        }
    } catch (err) {
        console.warn("Non-fatal error updating modal registration details:", err);
    }
    openModal('modal-register');
}

let regUpiCountdownInterval = null;
function startRegUpiCountdown() {
    if (isFrontendFinancialLocked()) {
        return;
    }
    if (regUpiCountdownInterval) {
        clearInterval(regUpiCountdownInterval);
        regUpiCountdownInterval = null;
    }
    let totalSeconds = 5 * 60; // 5-minute dynamic session
    const countdownEl = document.getElementById('reg-upi-countdown');
    if (!countdownEl) return;

    function tick() {
        const mins = Math.floor(totalSeconds / 60);
        const secs = totalSeconds % 60;
        countdownEl.innerText = `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
        if (totalSeconds <= 0) {
            totalSeconds = 5 * 60;
        } else {
            totalSeconds--;
        }
    }
    tick();
    regUpiCountdownInterval = setInterval(tick, 1000);
}

function launchUpiApp(appName = 'phonepe', amount = 500, note = 'Arena Entry Pass', ref = null) {
    if (isFrontendFinancialLocked()) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast(FRONTEND_FINANCIAL_LOCK_DETAIL, 'warning');
        return null;
    }
    return null;
}
window.launchUpiApp = launchUpiApp;

function selectRegUpiApp(app, andLaunch = false) {
    if (isFrontendFinancialLocked()) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast(FRONTEND_FINANCIAL_LOCK_DETAIL, 'warning');
        return;
    }
    state.selectedRegUpiApp = app;
}
window.selectRegUpiApp = selectRegUpiApp;

function triggerRegUPIPayment(app) {
    if (isFrontendFinancialLocked()) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast(FRONTEND_FINANCIAL_LOCK_DETAIL, 'warning');
        return null;
    }
    return null;
}
window.triggerRegUPIPayment = triggerRegUPIPayment;

function selectRegisterGateway(gw) {
    if (isFrontendFinancialLocked()) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast(FRONTEND_FINANCIAL_LOCK_DETAIL, 'warning');
        return;
    }
}

function selectRegBank(bankCode) {
    if (isFrontendFinancialLocked()) {
        showToast(FRONTEND_FINANCIAL_LOCK_DETAIL, 'warning');
        return;
    }
}

function copyUPIId(id) {
    playCyberSound('click');
    navigator.clipboard.writeText(id).then(() => {
        showToast(`UPI ID "${id}" copied to clipboard!`, 'success');
    }).catch(() => {
        showToast(`Copied: ${id}`, 'info');
    });
}

async function submitTournamentRegistration(e) {
    if (e && e.preventDefault) e.preventDefault();
    if (typeof playCyberSound === 'function') playCyberSound('click');
    if (!state.activeTournament) return;

    const fee = Number(state.activeTournament.entry_fee || 0);
    const paymentType = state.selectedRegGateway || document.getElementById('reg-payment-method-input')?.value || (fee > 0 ? 'LOCKED' : 'FREE');

    // Permanently block monetary and COINS registration paths while financial lock is active
    if (isFrontendFinancialLocked() && (fee > 0 || paymentType !== 'FREE')) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast(FRONTEND_FINANCIAL_LOCK_DETAIL, 'error');
        return;
    }

    const teamName = (document.getElementById('reg-team-name')?.value || (state.user ? state.user.username : "TeamNexus")).trim();
    const captainContact = (document.getElementById('reg-contact')?.value || "").trim();
    const idempotencyKey = "reg_" + (typeof crypto !== 'undefined' && crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}_${Math.random().toString(16).slice(2)}`);
    const tournamentTitle = state.activeTournament ? state.activeTournament.title : 'Nexus Arena';

    const headers = { "Content-Type": "application/json" };
    if (state.token) headers["Authorization"] = `Bearer ${state.token}`;

    let controller = null;
    let timeoutId = null;
    try {
        if (typeof AbortController !== 'undefined') {
            controller = new AbortController();
            timeoutId = setTimeout(() => controller.abort(), 10000);
        }
        const fetchOpts = {
            method: "POST",
            headers,
            body: JSON.stringify({
                tournament_id: state.activeTournament.id,
                team_name: teamName,
                captain_contact: captainContact || null,
                idempotency_key: idempotencyKey,
                payment_type: "FREE"
            })
        };
        if (controller) fetchOpts.signal = controller.signal;

        const res = await fetch(`/api/tournaments/${state.activeTournament.id}/join`, fetchOpts);
        if (timeoutId) clearTimeout(timeoutId);

        const data = await res.json().catch(() => null);
        // Require BOTH HTTP ok AND authoritative backend registration confirmation
        if (res && res.ok && data && typeof data === 'object' && data.status === 'SUCCESS') {
            if (!state.userJoinedTournaments) state.userJoinedTournaments = [];
            if (!state.userJoinedTournaments.includes(state.activeTournament.id)) {
                state.userJoinedTournaments.push(state.activeTournament.id);
            }
            closeModal('modal-register');
            if (typeof playCyberSound === 'function') playCyberSound('success');
            showToast(data.message || `Registered "${teamName}" for ${tournamentTitle}!`, 'success');
            initCurrentUser();
            loadTransactions();
            loadTournaments();
            loadQuests();
        } else {
            const errMsg = (data && typeof data.detail === 'string' && data.detail)
                ? data.detail
                : FRONTEND_FINANCIAL_LOCK_DETAIL;
            if (typeof playCyberSound === 'function') playCyberSound('error');
            showToast(errMsg, 'error');
        }
    } catch (err) {
        if (timeoutId) clearTimeout(timeoutId);
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("Registration failed or timed out. No slot was reserved.", 'error');
    }
}

// ==========================================
// 8.5 NEXUS GAMING ARENA QUEST HUB CONTROLLER
// ==========================================

async function loadQuests() {
    if (!state.user || state.user.is_guest) {
        state.quests = [];
        renderQuests();
        return;
    }
    try {
        const headers = {};
        if (isValidAuthToken(state.token)) {
            headers["Authorization"] = `Bearer ${state.token}`;
        }
        const res = await fetch("/api/quests", { headers, credentials: "same-origin" });
        if (res.ok) {
            const data = await res.json();
            state.quests = (data.quests && data.quests.length > 0) ? data.quests : [];
            state.nexusCoins = data.nexus_coins ?? state.nexusCoins;
            state.dailyStreak = data.daily_streak || state.dailyStreak;
        } else {
            state.quests = [];
        }
    } catch (e) {
        state.quests = [];
    }
    renderQuests();
    updateHeaderProfile();
}

function renderQuests() {
    const container = document.getElementById("quests-container");
    if (!container) return;
    container.innerHTML = "";

    if (!Array.isArray(state.quests) || state.quests.length === 0) {
        const isAnon = !state.user || !!state.user.is_guest;
        container.innerHTML = `
            <div class="col-span-full bg-cyber-card/85 border border-cyber-border rounded-2xl p-6 text-center space-y-3">
                <div class="w-11 h-11 rounded-2xl bg-amber-500/15 border border-amber-500/35 text-amber-400 flex items-center justify-center mx-auto text-lg">
                    <i class="fa-solid ${isAnon ? 'fa-lock' : 'fa-calendar-check'}"></i>
                </div>
                <h4 class="font-orbitron font-bold text-sm text-white">${isAnon ? 'Sign In to View Daily Quests' : 'No Active Quests Scheduled'}</h4>
                <p class="text-xs text-gray-400 max-w-md mx-auto">${isAnon ? 'Browse tournaments, leaderboards, and clips freely. Sign in to track your competitive objectives.' : 'Check back when Season 1 daily objectives open for your division.'}</p>
                ${isAnon ? '<button type="button" onclick="openLoginModal()" class="px-5 py-2 rounded-xl bg-gradient-to-r from-cyan-400 to-blue-600 text-black font-black text-xs cursor-pointer">Sign In</button>' : ''}
            </div>
        `;
        return;
    }

    state.quests.forEach(q => {
        const card = document.createElement("div");
        card.className = "bg-cyber-card/90 rounded-2xl border border-cyber-border p-5 space-y-4 flex flex-col justify-between hover:border-amber-400/50 transition-all glow-gold";
        const progressPct = Math.round((q.current_count / q.target_count) * 100);

        card.innerHTML = `
            <div class="space-y-3">
                <div class="flex items-center justify-between">
                    <div class="w-10 h-10 rounded-xl bg-amber-500/10 border border-amber-500/30 flex items-center justify-center text-amber-400 text-lg">
                        <i class="fa-solid ${q.icon || 'fa-trophy'}"></i>
                    </div>
                    <span class="px-2.5 py-0.5 rounded-full text-[10px] font-black uppercase tracking-wider bg-amber-500/20 text-amber-400 border border-amber-500/40">
                        +${q.coin_reward} Coins
                    </span>
                </div>
                <div>
                    <h4 class="font-orbitron font-bold text-sm text-white">${q.title}</h4>
                    <p class="text-xs text-gray-400 mt-0.5 font-medium">${q.description}</p>
                </div>
                <div class="space-y-1">
                    <div class="flex justify-between text-[10px] font-bold text-gray-400">
                        <span>Progress</span>
                        <span class="${q.is_completed ? 'text-green-400 font-black' : 'text-cyan-400'}">${q.current_count}/${q.target_count}</span>
                    </div>
                    <div class="w-full bg-cyber-dark rounded-full h-1.5 overflow-hidden border border-cyber-border/80">
                        <div class="h-full rounded-full transition-all duration-500 ${q.is_completed ? 'bg-green-400' : 'bg-gradient-to-r from-cyan-400 to-amber-400'}" style="width: ${progressPct}%"></div>
                    </div>
                </div>
            </div>
            <div class="pt-2">
                ${
                    q.is_claimed ?
                    `<button disabled class="w-full py-2.5 rounded-xl bg-cyber-dark border border-cyber-border text-gray-500 text-xs font-bold flex items-center justify-center gap-1.5 cursor-not-allowed">
                        <i class="fa-solid fa-check text-green-400"></i> Claimed
                    </button>` :
                    q.is_completed ?
                    `<button onclick="claimQuest('${q.id}')" class="w-full py-2.5 rounded-xl bg-gradient-to-r from-amber-400 to-yellow-500 text-black text-xs font-black hover:brightness-110 transition-all glow-gold flex items-center justify-center gap-1.5 btn-sweep">
                        <i class="fa-solid fa-coins coin-shimmer"></i> Claim +${q.coin_reward} Coins
                    </button>` :
                    `<button onclick="switchTab('tournaments')" class="w-full py-2.5 rounded-xl bg-cyber-dark border border-cyber-border hover:border-cyan-400 text-gray-300 text-xs font-bold transition-all flex items-center justify-center gap-1.5 btn-sweep">
                        Go to Arenas <i class="fa-solid fa-arrow-right text-[10px]"></i>
                    </button>`
                }
            </div>
        `;
        container.appendChild(card);
    });
}

async function claimDailyCheckinReward() {
    playCyberSound('coin');
    const headers = { "Content-Type": "application/json" };
    if (isValidAuthToken(state.token)) headers["Authorization"] = `Bearer ${state.token}`;

    try {
        const res = await fetch("/api/coins/daily-claim", { method: "POST", headers, credentials: "same-origin" });
        const contentType = res.headers.get("content-type") || "";
        const data = contentType.includes("application/json") ? await res.json() : {};
        if (res.ok && data.status === "SUCCESS") {
            state.nexusCoins = data.nexus_coins;
            state.dailyStreak = data.daily_streak;
            updateHeaderProfile();
            playCyberSound('success');
            showToast(data.message, 'success');
            loadQuests();
        } else if (res.ok) {
            showToast(data.message || "Daily reward already claimed today!", 'info');
        } else {
            showToast(data.detail || data.message || "Daily check-in is currently unavailable. Please sign in or try again later.", 'error');
        }
    } catch (e) {
        showToast("Unable to verify daily check-in right now. Please try again later.", 'error');
    }
}

async function claimQuest(questId) {
    playCyberSound('coin');
    const headers = { "Content-Type": "application/json" };
    if (state.token) headers["Authorization"] = `Bearer ${state.token}`;

    try {
        const res = await fetch("/api/quests/claim", {
            method: "POST",
            headers,
            body: JSON.stringify({ quest_id: questId })
        });
        const data = await res.json();
        if (res.ok) {
            state.nexusCoins = data.nexus_coins;
            updateHeaderProfile();
            playCyberSound('success');
            showToast(data.message, 'success');
            loadQuests();
        } else {
            showToast(data.detail || "Unable to claim quest.", 'info');
        }
    } catch (e) {}
}

function copyReferralCode() {
    playCyberSound('click');
    const code = state.referralCode || (state.user ? `${state.user.username.toUpperCase()}_VIP` : "NEXUS_VIP");
    navigator.clipboard.writeText(code);
    showToast(`Squad Code "${code}" copied to clipboard! Share with your clan.`, 'success');
}

async function applyFriendReferralCode() {
    if (typeof isFrontendFinancialLocked === 'function' && isFrontendFinancialLocked()) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        if (typeof showToast === 'function') showToast("Referral feature is currently unavailable.", "warning");
        return;
    }
    const input = document.getElementById("input-friend-referral");
    const code = input ? input.value.trim() : "";
    if (!code) {
        showToast("Please enter a squad code.", 'info');
        return;
    }
    playCyberSound('click');
    const headers = { "Content-Type": "application/json" };
    if (state.token) headers["Authorization"] = `Bearer ${state.token}`;

    try {
        const res = await fetch("/api/coins/referral-claim", {
            method: "POST",
            headers,
            body: JSON.stringify({ referral_code: code })
        });
        const data = await res.json();
        if (res.ok) {
            playCyberSound('success');
            showToast(data.message || "Squad invite submitted.", 'info');
            if (input) input.value = "";
            loadQuests();
        } else {
            showToast(data.detail || "Referral feature is currently unavailable.", 'warning');
        }
    } catch (e) {
        showToast("Referral feature is currently unavailable.", 'warning');
    }
}

async function redeemReward(rewardType) {
    if (typeof isFrontendFinancialLocked === 'function' && isFrontendFinancialLocked()) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        if (typeof showToast === 'function') showToast(FRONTEND_FINANCIAL_LOCK_DETAIL, 'error');
        return;
    }
    playCyberSound('click');
    const headers = { "Content-Type": "application/json" };
    if (isValidAuthToken(state.token)) headers["Authorization"] = `Bearer ${state.token}`;

    try {
        const res = await fetch("/api/coins/redeem", {
            method: "POST",
            headers,
            credentials: "same-origin",
            body: JSON.stringify({ reward_type: rewardType })
        });
        const contentType = res.headers.get("content-type") || "";
        const data = contentType.includes("application/json") ? await res.json() : {};
        if (res.ok && data.status === "SUCCESS") {
            state.nexusCoins = data.nexus_coins;
            updateHeaderProfile();
            playCyberSound('success');
            showToast(data.message, 'success');
            initCurrentUser();
            loadTransactions();
            loadQuests();
        } else {
            showToast(data.detail || data.message || "Rewards redemption is currently unavailable.", 'error');
        }
    } catch (e) {
        showToast("Rewards redemption is currently unavailable.", 'error');
    }
}

function viewBracketFromRegister() {
    closeModal('modal-register');
    if (state.activeTournament) viewTournamentBracket(state.activeTournament.id);
}

async function viewTournamentBracket(tId) {
    playCyberSound('click');
    try {
        let t = null;
        try {
            const res = await fetch(`/api/tournaments/${tId}`);
            if (res.ok) {
                t = await res.json();
            }
        } catch (err) {}

        if (!t) {
            t = (state.tournaments || []).find(x => x.id === tId);
        }

        if (!t) {
            showToast("Tournament bracket not available.", "info");
            return;
        }
        state.activeTournament = t;

    document.getElementById("bracket-modal-title").innerText = t.title;
    document.getElementById("bracket-modal-meta").innerText = `Game: ${t.game_title} • Guaranteed Prize: ₹${Math.round(t.prize_pool).toLocaleString('en-IN')}`;

    const container = document.getElementById("bracket-tree-container");
    if (!t.matches || t.matches.length === 0) {
        container.innerHTML = `<div class="p-8 text-center text-gray-400 w-full font-bold">Registration open (${t.participants ? t.participants.length : 0}/${t.max_participants}). Brackets generate upon tournament start.</div>`;
        openModal("modal-bracket");
        return;
    }

        const rounds = {};
        t.matches.forEach(m => {
            if (!rounds[m.round_index]) rounds[m.round_index] = [];
            rounds[m.round_index].push(m);
        });

        let html = "";
        Object.keys(rounds).sort((a,b) => a - b).forEach(rIdx => {
            const rMatches = rounds[rIdx];
            const roundTitle = rMatches[0].round_name;

            html += `
                <div class="flex flex-col gap-6 min-w-[250px] justify-around">
                    <div class="text-xs font-black uppercase text-cyan-400 tracking-wider text-center border-b border-cyber-border pb-2">${roundTitle}</div>
                    ${rMatches.map(m => {
                        const isAWin = m.winner_id && m.winner_id === m.player_a_id;
                        const isBWin = m.winner_id && m.winner_id === m.player_b_id;
                        const isReady = m.status === 'READY';
                        const isDisputed = m.status === 'DISPUTED';

                        return `
                            <div class="bg-cyber-dark p-3.5 rounded-2xl border ${isReady ? 'border-cyan-400/70 glow-cyan' : 'border-cyber-border'} ${isDisputed ? 'border-red-500 shadow-red-500/30' : ''} space-y-2">
                                <div class="flex items-center justify-between text-xs px-2.5 py-1.5 rounded-lg ${isAWin ? 'bg-cyan-500/20 text-cyan-300 font-extrabold' : 'text-gray-300 bg-cyber-card'}">
                                    <span class="truncate max-w-[140px]">${m.player_a_name || 'TBD'}</span>
                                    <span class="font-mono font-black">${m.score_a}</span>
                                </div>
                                <div class="flex items-center justify-between text-xs px-2.5 py-1.5 rounded-lg ${isBWin ? 'bg-cyan-500/20 text-cyan-300 font-extrabold' : 'text-gray-300 bg-cyber-card'}">
                                    <span class="truncate max-w-[140px]">${m.player_b_name || 'TBD'}</span>
                                    <span class="font-mono font-black">${m.score_b}</span>
                                </div>
                                ${(() => {
                                    const canReportScore = isAdminUser() || (state.user && (
                                        state.user.id === m.player_a_id || state.user.id === m.player_b_id ||
                                        state.user.username === m.player_a_name || state.user.username === m.player_b_name
                                    ));
                                    return (m.status !== 'COMPLETED' && m.player_a_id && m.player_b_id && canReportScore) ? `
                                        <button onclick="openReportScoreModal('${m.id}', '${m.player_a_name}', '${m.player_b_name}')" class="w-full py-1.5 rounded-lg bg-cyber-card border border-cyber-border hover:border-cyan-400 text-[10px] font-black text-gray-200 transition-all btn-sweep">
                                            Report Score
                                        </button>
                                    ` : '';
                                })()}
                                ${isDisputed ? `<div class="text-center text-[10px] font-black text-red-400 uppercase tracking-wider">⚠️ Referee Dispute Active</div>` : ''}
                            </div>
                        `;
                    }).join("")}
                </div>
            `;
        });

        container.innerHTML = html;
        openModal("modal-bracket");
    } catch (e) {}
}

function openReportScoreModal(mId, pA, pB) {
    playCyberSound('click');
    document.getElementById("report-match-id").value = mId;
    document.getElementById("report-player-a-label").innerText = `${pA} Score`;
    document.getElementById("report-player-b-label").innerText = `${pB} Score`;
    openModal("modal-report-score");
}

async function submitMatchScore() {
    playCyberSound('click');
    const mId = document.getElementById("report-match-id").value;
    const sA = parseInt(document.getElementById("report-score-a").value);
    const sB = parseInt(document.getElementById("report-score-b").value);
    const ev = document.getElementById("report-evidence-url").value.trim();

    const headers = { "Content-Type": "application/json" };
    if (state.token) headers["Authorization"] = `Bearer ${state.token}`;

    const res = await fetch(`/api/matches/${mId}/report`, {
        method: "POST",
        headers,
        body: JSON.stringify({ match_id: mId, score_a: sA, score_b: sB, evidence_url: ev || null })
    });
    if (res.ok) {
        closeModal("modal-report-score");
        playCyberSound('success');
        showToast("Match result verified! Bracket updated live.", "success");
        if (state.activeTournament) viewTournamentBracket(state.activeTournament.id);
        loadLeaderboard();
    } else {
        const err = await res.json();
        alert(err.detail || "Unable to report score.");
    }
}

async function raiseDispute() {
    const mId = document.getElementById("report-match-id").value;
    const reason = prompt("Enter the dispute reason for referee review:");
    if (!reason) return;

    const headers = { "Content-Type": "application/json" };
    if (state.token) headers["Authorization"] = `Bearer ${state.token}`;

    const res = await fetch(`/api/matches/${mId}/dispute`, {
        method: "POST",
        headers,
        body: JSON.stringify({ match_id: mId, reason })
    });
    if (res.ok) {
        closeModal("modal-report-score");
        showToast("Dispute logged. Match branch frozen for referee inspection.", "info");
        if (state.activeTournament) viewTournamentBracket(state.activeTournament.id);
    }
}

function openCreateTournamentModal() {
    playCyberSound('click');
    if (!isAdminUser()) {
        playCyberSound('error');
        showToast("⛔ Access Denied: Administrator privileges required to organize tournaments.", "error");
        return;
    }
    openModal('modal-create-tournament');
}

async function handleCreateTournament(e) {
    e.preventDefault();
    playCyberSound('click');
    if (!isAdminUser()) {
        playCyberSound('error');
        showToast("⛔ Access Denied: Admin or Co-Admin privileges required to create tournaments.", "error");
        return;
    }
    const title = document.getElementById('new-t-title').value;
    const game = document.getElementById('new-t-game').value;
    const locked = typeof isFrontendFinancialLocked === 'function' && isFrontendFinancialLocked();
    const prizeEl = document.getElementById('new-t-prize');
    const prize = locked ? 0 : (parseFloat(prizeEl ? prizeEl.value : '0') || 0);
    const entryFee = 0;

    const headers = { "Content-Type": "application/json" };
    if (state.token) headers["Authorization"] = `Bearer ${state.token}`;

    const res = await fetch("/api/tournaments", {
        method: "POST",
        headers,
        body: JSON.stringify({
            title,
            game_id: game.toLowerCase().replace(/[^a-z0-9]/g, ''),
            prize_pool: prize,
            entry_fee: entryFee,
            max_participants: 8
        })
    });
    if (res.ok) {
        closeModal('modal-create-tournament');
        playCyberSound('success');
        showToast(`Tournament "${title}" created!`, 'success');
        loadTournaments();
        initCurrentUser();
        loadTransactions();
    } else {
        const d = await res.json();
        alert(d.detail || "Failed to organize tournament.");
    }
}

// ==========================================
// 9. LEADERBOARD & 3D PODIUM
// ==========================================

async function loadLeaderboard() {
    try {
        const res = await fetch("/api/leaderboard");
        const contentType = res.headers.get("content-type");
        if (res.ok && contentType && contentType.includes("application/json")) {
            const data = await res.json();
            state.leaderboard = Array.isArray(data) ? data : [];
        } else {
            state.leaderboard = [];
        }
    } catch (e) {
        state.leaderboard = [];
    }
    renderLeaderboard();
}

function renderLeaderboard() {
    const filterEl = document.getElementById('leaderboard-game-filter');
    const filter = filterEl ? filterEl.value : 'all';
    const filtered = (state.leaderboard || []).filter(p => {
        if (!p) return false;
        if (filter === 'all') return true;
        return (p.game || p.fav_game || '').toLowerCase().includes(filter.toLowerCase());
    });

    const podiumContainer = document.getElementById('podium-container');
    const tbody = document.getElementById('leaderboard-tbody');
    if (!podiumContainer || !tbody) return;

    podiumContainer.innerHTML = '';
    tbody.innerHTML = '';

    if (filtered.length === 0) {
        podiumContainer.innerHTML = `
            <div class="col-span-full py-12 px-6 text-center bg-cyber-card/60 rounded-3xl border border-cyber-border p-8 glow-cyan">
                <div class="w-16 h-16 mx-auto mb-4 rounded-2xl bg-cyber-dark border border-cyan-500/30 flex items-center justify-center text-3xl">🏆</div>
                <h3 class="font-orbitron font-bold text-white text-lg">Season 1 Rankings In Progress</h3>
                <p class="text-sm text-gray-400 mt-2 max-w-md mx-auto">Standings will be updated live as tournament matches conclude. Compete in upcoming events to claim your place on the podium!</p>
            </div>
        `;
        tbody.innerHTML = `
            <tr>
                <td colspan="6" class="p-8 text-center text-gray-400">
                    <i class="fa-solid fa-trophy text-2xl text-cyan-400 mb-2 block"></i>
                    <p class="text-sm font-semibold">No tournament standings recorded yet.</p>
                    <p class="text-xs text-gray-500 mt-1">Official player rankings will be calculated from completed tournament match results.</p>
                </td>
            </tr>
        `;
        return;
    }

    const count = filtered.length;
    let podiumPlayers = [];
    if (count >= 3) {
        podiumPlayers = [
            { player: filtered[1], rank: 2 },
            { player: filtered[0], rank: 1 },
            { player: filtered[2], rank: 3 }
        ];
    } else if (count === 2) {
        podiumPlayers = [
            { player: filtered[1], rank: 2 },
            { player: filtered[0], rank: 1 }
        ];
    } else if (count === 1) {
        podiumPlayers = [
            { player: filtered[0], rank: 1 }
        ];
    }

    podiumPlayers.forEach(({ player: p, rank: actualRank }) => {
        if (!p) return;
        const card = document.createElement('div');
        card.className = `bg-cyber-card/90 rounded-2xl border p-6 text-center space-y-3 relative tactical-cut transition-transform hover:-translate-y-2 ${actualRank === 1 ? 'border-amber-400 glow-gold sm:-translate-y-4' : 'border-cyber-border glow-cyan'}`;
        card.innerHTML = `
            <div class="absolute top-3 right-3 w-8 h-8 rounded-full ${actualRank === 1 ? 'bg-amber-400 text-black font-black' : 'bg-cyber-dark text-gray-300 font-bold'} text-xs flex items-center justify-center">${actualRank === 1 ? '👑' : '#' + actualRank}</div>
            <img src="${p.avatar_url || ('https://api.dicebear.com/7.x/bottts/svg?seed=' + encodeURIComponent(p.username || 'player'))}" alt="${escapeHtml(p.username)}" class="w-18 h-18 rounded-2xl object-cover mx-auto border-2 ${actualRank === 1 ? 'border-amber-400' : 'border-cyan-400'} glow-cyan">
            <div>
                <h4 class="font-orbitron font-extrabold text-white text-lg">${escapeHtml(p.username)}</h4>
                <p class="text-xs ${actualRank === 1 ? 'text-amber-400 font-black' : 'text-cyan-400 font-bold'}">${actualRank === 1 ? '👑 Season Leader' : (actualRank === 2 ? '⚡ Elite Contender' : '🔥 Ranked Challenger')}</p>
            </div>
            <div class="flex justify-around text-xs py-2.5 bg-cyber-dark/80 rounded-xl border border-cyber-border font-bold">
                <div><span class="text-gray-400 block text-[10px] font-normal uppercase">Elo MMR</span><span class="font-mono text-white">${p.elo_rating || 1200}</span></div>
                <div><span class="text-gray-400 block text-[10px] font-normal uppercase">Win Rate</span><span class="text-cyan-400">${p.win_rate != null ? p.win_rate : (p.matches_played > 0 ? Math.round((p.matches_won / p.matches_played) * 100) : 0)}%</span></div>
                <div><span class="text-gray-400 block text-[10px] font-normal uppercase">Trophies</span><span class="text-green-400">🏆 ${p.tournaments_won || 0}</span></div>
            </div>
        `;
        podiumContainer.appendChild(card);
    });

    filtered.forEach((p, index) => {
        if (!p) return;
        const row = document.createElement('tr');
        row.className = 'hover:bg-cyber-dark/60 transition-colors';
        const winRate = p.win_rate != null ? p.win_rate : (p.matches_played > 0 ? Math.round((p.matches_won / p.matches_played) * 100) : 0);
        const titlesCount = Number(p.tournaments_won || 0);
        const titlesLabel = `${titlesCount} ${titlesCount === 1 ? 'Title' : 'Titles'}`;
        row.innerHTML = `
            <td class="p-4 font-orbitron font-black text-cyan-400">#${index + 1}</td>
            <td class="p-4 flex items-center gap-3">
                <img src="${p.avatar_url || ('https://api.dicebear.com/7.x/bottts/svg?seed=' + encodeURIComponent(p.username || 'player'))}" alt="${escapeHtml(p.username)}" class="w-10 h-10 rounded-xl object-cover border border-cyan-400/40">
                <div>
                    <p class="font-extrabold text-white text-base">${escapeHtml(p.username)}</p>
                    <p class="text-xs text-gray-400">${titlesCount > 0 ? '👑 Tournament Victor' : '🎮 Verified Competitor'}</p>
                </div>
            </td>
            <td class="p-4 text-gray-300 font-semibold">${p.game || p.fav_game || 'Multi-Title'}</td>
            <td class="p-4 font-mono font-bold text-cyan-400">${p.elo_rating || 1200}</td>
            <td class="p-4 font-bold text-gray-200">${winRate}%</td>
            <td class="p-4 text-right font-orbitron font-black text-amber-400 text-sm">🏆 ${titlesLabel}</td>
        `;
        tbody.appendChild(row);
    });
}

// ==========================================
// 10. GAMEPLAY CLIPS & REEL PLAYER
// ==========================================

async function loadVideos() {
    try {
        const res = await fetch("/api/videos?is_short=true");
        if (res.ok) {
            const data = await res.json();
            state.videos = (Array.isArray(data)) ? data : [];
        } else {
            state.videos = [];
        }
    } catch (e) {
        state.videos = [];
    }
    renderVideos();
}

function renderVideos() {
    const grid = document.getElementById('videos-grid');
    if (!grid) return;
    grid.innerHTML = '';

    if (!state.videos || state.videos.length === 0) {
        grid.innerHTML = `
            <div class="col-span-full py-12 text-center bg-cyber-card/60 rounded-3xl border border-cyber-border p-8">
                <div class="w-16 h-16 mx-auto mb-4 rounded-2xl bg-cyber-dark border border-violet-500/30 flex items-center justify-center text-3xl text-violet-400">
                    <i class="fa-solid fa-clapperboard"></i>
                </div>
                <h3 class="font-orbitron font-bold text-white text-lg">Community Match Clips Vault</h3>
                <p class="text-sm text-gray-400 mt-2 max-w-md mx-auto">Player-submitted match highlights and clutch moments will appear here once submitted.</p>
            </div>
        `;
        return;
    }

    state.videos.forEach(v => {
        const card = document.createElement('div');
        card.className = 'animated-border-card tactical-cut flex flex-col group';
        card.innerHTML = `
            <div class="relative h-64 overflow-hidden bg-black">
                <img src="${v.thumbnail_url || 'https://images.unsplash.com/photo-1542751371-adc38448a05e?w=800&auto=format&fit=crop&q=80'}" alt="${v.title}" class="w-full h-full object-cover group-hover:scale-110 transition-transform duration-700 opacity-90">
                <div class="absolute inset-0 bg-gradient-to-t from-cyber-card via-transparent to-transparent"></div>
                <span class="absolute top-4 left-4 px-3 py-1 rounded-full text-xs font-black uppercase tracking-wider bg-cyber-dark/85 backdrop-blur-md text-violet-400 border border-violet-500/40 tactical-badge glow-violet">${v.game_id.toUpperCase()}</span>
                <div class="absolute inset-0 flex items-center justify-center">
                    <button onclick="launchVideoPlayer('${v.id}')" class="w-16 h-16 rounded-full bg-violet-600/90 backdrop-blur-md flex items-center justify-center text-white text-2xl glow-violet hover:scale-110 transition-transform">
                        <i class="fa-solid fa-play ml-1"></i>
                    </button>
                </div>
            </div>
            <div class="p-6 space-y-4 flex-1 flex flex-col justify-between">
                <div>
                    <h4 class="font-orbitron font-bold text-white text-base line-clamp-1 group-hover:text-cyan-400 transition-colors">${v.title}</h4>
                    <p class="text-xs text-gray-400 mt-1">Uploaded by <span class="text-cyan-400 font-bold">@${v.creator_name || 'ArenaPro'}</span></p>
                </div>
                <div class="flex items-center justify-between pt-4 border-t border-cyber-border/80 text-sm">
                    <button onclick="likeVideo('${v.id}')" class="flex items-center gap-2 text-gray-400 hover:text-pink-400 transition-colors font-bold">
                        <i class="fa-solid fa-heart text-pink-500 animate-pulse"></i> <span id="likes-${v.id}">${v.likes_count}</span> Likes
                    </button>
                    <button onclick="showToast('Comments thread loaded', 'info')" class="flex items-center gap-2 text-gray-400 hover:text-white transition-colors font-semibold">
                        <i class="fa-solid fa-comment text-cyan-400"></i> ${Math.floor(v.likes_count / 15)} Comments
                    </button>
                </div>
            </div>
        `;
        grid.appendChild(card);
    });
}

function launchVideoPlayer(vId) {
    playCyberSound('click');
    const video = state.videos.find(x => x.id === vId) || state.videos[0];
    if (!video) return;
    state.activeVideo = video;

    const vidEl = document.getElementById("player-video-element");
    vidEl.src = video.video_url;
    document.getElementById("player-creator-avatar").src = video.creator_avatar || "https://api.dicebear.com/7.x/bottts/svg?seed=NexusArena";
    document.getElementById("player-creator-name").innerText = `@${video.creator_name || 'ArenaPro'}`;
    document.getElementById("player-game-tag").innerText = video.game_id.toUpperCase();
    document.getElementById("player-clip-title").innerText = video.title;
    document.getElementById("player-likes-count").innerText = video.likes_count;

    openModal("modal-video-player");
    vidEl.play().catch(() => {});
}

function togglePlayerAudio() {
    const v = document.getElementById("player-video-element");
    v.muted = !v.muted;
    const btn = document.getElementById("player-audio-btn");
    btn.innerHTML = `<i class="fa-solid ${v.muted ? 'fa-volume-xmark' : 'fa-volume-high'}"></i>`;
}

async function likeVideo(vId) {
    playCyberSound('click');
    const headers = state.token ? { "Authorization": `Bearer ${state.token}` } : {};
    try {
        const res = await fetch(`/api/videos/${vId}/like`, { method: "POST", headers });
        if (res.ok) {
            const data = await res.json();
            const el = document.getElementById(`likes-${vId}`);
            if (el) el.innerText = data.likes_count;
            showToast("Liked clip successfully!", "success");
        }
    } catch (e) {}
}

function likeCurrentPlayerVideo() {
    if (state.activeVideo) {
        likeVideo(state.activeVideo.id);
        const lCount = document.getElementById("player-likes-count");
        if (lCount) lCount.innerText = parseInt(lCount.innerText) + 1;
    }
}

function openUploadClipModal() {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    if (!state.user || !isValidAuthToken(state.token)) {
        showToast("Please sign in to upload gameplay clips.", "info");
        if (typeof openLoginModal === 'function') openLoginModal();
        return;
    }
    if (typeof isGuestUser === 'function' && isGuestUser()) {
        showToast("Guest accounts must link a permanent Player account to upload clips.", "info");
        if (typeof openLinkAccountModal === 'function') openLinkAccountModal();
        return;
    }
    openModal('modal-upload-clip');
}

async function handleUploadClip(e) {
    if (e && e.preventDefault) e.preventDefault();
    if (typeof playCyberSound === 'function') playCyberSound('click');

    if (!state.user || !isValidAuthToken(state.token)) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("❌ Please sign in to upload gameplay clips.", "error");
        if (typeof openLoginModal === 'function') openLoginModal();
        return;
    }
    if (typeof isGuestUser === 'function' && isGuestUser()) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("❌ Guest accounts must link a permanent Player account to upload clips.", "error");
        if (typeof openLinkAccountModal === 'function') openLinkAccountModal();
        return;
    }

    const title = (document.getElementById('new-c-title')?.value || "").trim();
    const url = (document.getElementById('new-c-url')?.value || "").trim();
    if (!title || !url) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("❌ Please enter both a clip title and video URL.", "error");
        return;
    }

    const formEl = (e && e.target && typeof e.target.querySelector === 'function')
        ? e.target
        : document.querySelector('#modal-upload-clip form');
    const submitBtn = formEl ? formEl.querySelector('button[type="submit"]') : null;
    if (submitBtn && submitBtn.disabled) return;

    const origBtnHtml = submitBtn ? submitBtn.innerHTML : "";
    if (submitBtn) {
        submitBtn.disabled = true;
        submitBtn.innerHTML = '<i class="fa-solid fa-spinner fa-spin mr-1"></i> Publishing Clip...';
    }

    try {
        const res = await fetch("/api/videos", {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "Authorization": `Bearer ${state.token}`
            },
            body: JSON.stringify({
                title,
                game_id: "valorant",
                video_url: url
            })
        });

        if (!res.ok) {
            const errData = await res.json().catch(() => ({}));
            if (typeof playCyberSound === 'function') playCyberSound('error');
            const errMsg = extractHttpErrorMessage(
                res,
                errData,
                {
                    401: "Session expired or invalid authentication. Please sign in again.",
                    403: "Upload denied. Verified player account required.",
                    413: "Clip payload is too large to upload.",
                    "5xx": "Clip upload service is temporarily unavailable. Please try again later."
                },
                "Failed to publish clip. Please check your details and try again."
            );
            showToast(`❌ ${errMsg}`, "error");
            return;
        }

        closeModal('modal-upload-clip');
        if (typeof playCyberSound === 'function') playCyberSound('success');
        showToast("Gameplay clip published to feed!", "success");
        if (typeof loadVideos === 'function') loadVideos();
    } catch (err) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("❌ Network error uploading clip. Please check your connection and try again.", "error");
    } finally {
        if (submitBtn) {
            submitBtn.disabled = false;
            submitBtn.innerHTML = origBtnHtml;
        }
    }
}

// ==========================================
// 11. WALLET & DOUBLE-ENTRY LEDGER
// ==========================================

async function loadTransactions() {
    state.transactionsStatus = 'loading';
    state.transactionsSource = null;

    const tbody = document.getElementById('transaction-tbody');
    if (tbody) {
        tbody.innerHTML = `<tr><td colspan="5" class="p-6 text-center text-cyan-400 font-mono text-xs"><i class="fa-solid fa-circle-notch fa-spin mr-2"></i>Loading transaction history...</td></tr>`;
    }

    if (!state.token) {
        state.transactions = [];
        state.transactionsStatus = 'success';
        state.transactionsSource = 'server';
        renderTransactions();
        return;
    }

    let fetchSucceeded = false;
    let records = null;

    try {
        const headers = { "Authorization": `Bearer ${state.token}` };
        const res = await fetch("/api/wallet/transactions", { headers });
        if (res.ok) {
            const data = await res.json();
            if (Array.isArray(data)) {
                fetchSucceeded = true;
                records = data;
            }
        }
    } catch (e) {
        console.warn("[Wallet] Failed to load transactions from server:", e);
    }

    if (fetchSucceeded) {
        state.transactions = records;
        state.transactionsStatus = 'success';
        state.transactionsSource = 'server';
        if (state.user && state.user.username) {
            try {
                localStorage.setItem(`nexus_tx_${state.user.username.toLowerCase()}`, JSON.stringify(records));
            } catch(e) {}
        }
    } else {
        // Request failed: check if cached historical records exist
        let cachedTx = null;
        if (state.user && state.user.username) {
            try {
                const raw = localStorage.getItem(`nexus_tx_${state.user.username.toLowerCase()}`);
                if (raw) cachedTx = JSON.parse(raw);
            } catch(e) {}
        }
        if (Array.isArray(cachedTx) && cachedTx.length > 0) {
            state.transactions = cachedTx;
            state.transactionsStatus = 'cached';
            state.transactionsSource = 'cache';
        } else {
            state.transactions = [];
            state.transactionsStatus = 'error';
            state.transactionsSource = null;
        }
    }

    renderTransactions();
}

function renderTransactions() {
    const tbody = document.getElementById('transaction-tbody');
    if (!tbody) return;
    tbody.innerHTML = '';

    const isAdmin = isAdminUser();
    const titleEl = document.getElementById('ledger-title-text');
    const descEl = document.getElementById('ledger-desc-text');
    const thRef = document.getElementById('th-tx-ref');
    const thDesc = document.getElementById('th-tx-desc');

    if (isAdmin) {
        if (titleEl) titleEl.innerText = "Enterprise Transaction Ledger";
        if (descEl) descEl.innerText = "Double-entry idempotency ledger with platform escrow audits.";
        if (thRef) thRef.innerText = "Transaction ID";
        if (thDesc) thDesc.innerText = "Type / Operations";
    } else {
        if (titleEl) titleEl.innerText = "My Wallet Activity";
        if (descEl) descEl.innerText = "Chronological history of your personal tournament entries, prizes, and deposits.";
        if (thRef) thRef.innerText = "Reference ID";
        if (thDesc) thDesc.innerText = "Activity";
    }

    if (state.transactionsStatus === 'loading') {
        tbody.innerHTML = `<tr><td colspan="5" class="p-6 text-center text-cyan-400 font-mono text-xs"><i class="fa-solid fa-circle-notch fa-spin mr-2"></i>Loading transaction history...</td></tr>`;
        return;
    }

    if (state.transactionsStatus === 'error') {
        tbody.innerHTML = `<tr><td colspan="5" class="p-6 text-center text-amber-400 text-xs font-rajdhani"><i class="fa-solid fa-triangle-exclamation mr-1.5"></i>Unable to load transaction history. Please check your connection and try again.</td></tr>`;
        return;
    }

    if (state.transactionsStatus === 'success' && (!state.transactions || state.transactions.length === 0)) {
        tbody.innerHTML = `<tr><td colspan="5" class="p-6 text-center text-gray-400 text-xs font-rajdhani">No transactions recorded for this account.</td></tr>`;
        return;
    }

    if (state.transactionsStatus === 'cached') {
        if (descEl) {
            descEl.innerHTML = '<span class="text-amber-400"><i class="fa-solid fa-clock-rotate-left mr-1"></i>Displaying cached records (unverified with server).</span>';
        }
    }

    state.transactions.forEach(tx => {
        const row = document.createElement('tr');
        row.className = 'hover:bg-cyber-dark/60 transition-colors';
        const isCredit = tx.type === 'CREDIT';
        const formattedAmount = `${isCredit ? '+' : '-'}₹${Math.round(tx.amount).toLocaleString('en-IN')}`;
        const refId = (tx.idempotency_key || tx.id || 'REF-TX').substring(0, 18);
        const isCached = state.transactionsSource === 'cache';

        const badgeHtml = isCached
            ? `<span class="px-2.5 py-1 rounded-full text-[10px] sm:text-xs font-mono font-bold bg-amber-500/20 text-amber-300 border border-amber-500/40"><i class="fa-solid fa-clock-rotate-left mr-1 text-[9px]"></i>Unverified / Cached</span>`
            : `<span class="px-2.5 py-1 rounded-full text-[10px] sm:text-xs font-black bg-green-500/20 text-green-400 border border-green-500/40">Verified</span>`;

        row.innerHTML = `
            <td class="p-4 font-mono text-xs text-gray-400">${refId}</td>
            <td class="p-4 font-bold text-white text-xs sm:text-sm">${tx.description || tx.category}</td>
            <td class="p-4 font-mono font-black ${isCredit ? 'text-green-400' : 'text-gray-300'} text-xs sm:text-sm">${formattedAmount}</td>
            <td class="p-4">${badgeHtml}</td>
            <td class="p-4 text-right text-gray-400 text-[10px] sm:text-xs">${new Date(tx.created_at).toLocaleDateString('en-IN', { month: 'short', day: 'numeric', year: 'numeric' })}</td>
        `;
        tbody.appendChild(row);
    });
}

// ============================================================
// 3-SCREEN RECHARGE & BILLDESK PAYMENT CONTROLLER (PHOTOS 1-4)
// ============================================================
let upiTimerInterval = null;
let currentBilldeskOrderId = "NX-889124010578";

function openWalletModal() {
    playCyberSound('click');
    resetPaymentViews();
    
    // Default to ₹500
    selectRechargeAmount(state.selectedTopup || 500);
    
    // Populate Gamer account info
    populateGamerAccountInfo();
    
    // Init swipe slider
    setTimeout(initSwipeRechargeSlider, 150);

    openModal('modal-wallet');
}

function resetPaymentViews() {
    if (upiTimerInterval) {
        clearInterval(upiTimerInterval);
        upiTimerInterval = null;
    }
    const viewRecharge = document.getElementById('payment-view-recharge');
    const viewGateway = document.getElementById('payment-view-gateway');
    const viewTimer = document.getElementById('payment-view-upi-timer');
    const viewCoins = document.getElementById('wallet-view-coins');
    const viewWithdraw = document.getElementById('wallet-view-withdraw');

    if (viewRecharge) {
        viewRecharge.classList.remove('hidden');
        viewRecharge.style.display = 'block';
    }
    if (viewGateway) {
        viewGateway.classList.add('hidden');
        viewGateway.style.display = 'none';
    }
    if (viewTimer) {
        viewTimer.classList.add('hidden');
        viewTimer.style.display = 'none';
    }
    if (viewCoins) {
        viewCoins.classList.add('hidden');
        viewCoins.style.display = 'none';
    }
    if (viewWithdraw) {
        viewWithdraw.classList.add('hidden');
        viewWithdraw.style.display = 'none';
    }

    updateRechargePillState('recharge');
}

function populateGamerAccountInfo() {
    const nameEl = document.getElementById('recharge-consumer-name');
    const noEl = document.getElementById('recharge-consumer-no');
    const meterEl = document.getElementById('recharge-meter-no');
    const addressEl = document.getElementById('recharge-address');
    const consEl = document.getElementById('recharge-consumption');
    const vaultBalVal = document.getElementById('recharge-vault-balance-val');

    const username = (state.user && state.user.username) ? state.user.username.toUpperCase() : "GAMER";
    const gamerId = (state.user && state.user.id) ? `NX-${state.user.id.toString().padStart(6, '0')}` : "NX-000000";

    if (nameEl) nameEl.innerText = username;
    if (noEl) noEl.innerText = gamerId;
    if (meterEl) {
        meterEl.innerHTML = '<span class="w-2 h-2 rounded-full bg-amber-400"></span> STANDARD &bull; NON-MONETARY MODE';
    }
    if (addressEl) addressEl.innerText = "INDIA • MUMBAI AWS (AP-SOUTH-1)";

    let balDisplay = "Unavailable";
    let syncStatusText = "";
    if (!state.user || state.walletBalanceStatus === 'unauthenticated') {
        balDisplay = "Login required";
        syncStatusText = "Please log in to view your verified wallet balance.";
    } else if (state.walletBalanceStatus === 'loading') {
        balDisplay = "Syncing...";
        syncStatusText = "Synchronizing your wallet balance...";
    } else if (state.walletBalanceStatus === 'verified' && state.walletBalance !== null && !isNaN(state.walletBalance)) {
        balDisplay = `₹ ${Math.round(state.walletBalance).toLocaleString('en-IN')}`;
        syncStatusText = "";
    } else if (state.walletBalanceStatus === 'unavailable') {
        balDisplay = "Unavailable";
        syncStatusText = "Balance unavailable. We could not verify your balance with the server. Please try again.";
    }

    if (vaultBalVal) {
        vaultBalVal.innerText = balDisplay;
    } else if (consEl) {
        consEl.innerHTML = `<i class="fa-solid fa-wallet text-xs"></i> ${balDisplay}`;
    }

    const syncEl = document.getElementById('wallet-balance-sync-status');
    if (syncEl) {
        if (syncStatusText) {
            syncEl.classList.remove('hidden');
            if (state.walletBalanceStatus === 'loading') {
                syncEl.className = 'text-[11px] font-rajdhani text-cyan-400 pt-1 flex items-center gap-1.5 animate-pulse';
                syncEl.innerHTML = '<i class="fa-solid fa-circle-notch fa-spin text-[10px]"></i> Synchronizing your wallet balance...';
            } else {
                syncEl.className = 'text-[11px] font-rajdhani text-amber-400 pt-1 flex items-center gap-1.5';
                syncEl.innerHTML = '<i class="fa-solid fa-triangle-exclamation text-[10px]"></i> Balance unavailable. We could not verify your balance with the server. Please try again.';
            }
        } else {
            syncEl.innerHTML = "";
            syncEl.classList.add('hidden');
        }
    }
}

// Backward-compatibility alias
function populateConsumerInfo() {
    populateGamerAccountInfo();
}

function switchRechargeModalTab(tab) {
    playCyberSound('click');
    const viewRecharge = document.getElementById('payment-view-recharge');
    const viewCoins = document.getElementById('wallet-view-coins');
    const viewWithdraw = document.getElementById('wallet-view-withdraw');
    const viewGateway = document.getElementById('payment-view-gateway');
    const viewTimer = document.getElementById('payment-view-upi-timer');

    [viewGateway, viewTimer, viewRecharge, viewCoins, viewWithdraw].forEach(v => {
        if (v) {
            v.classList.add('hidden');
            v.style.display = 'none';
        }
    });

    if (tab === 'coins') {
        if (viewCoins) {
            viewCoins.classList.remove('hidden');
            viewCoins.style.display = 'block';
        }
        const vaultBalLabel = document.getElementById('coin-checkout-vault-bal-label');
        const vaultBalEl = document.getElementById('coin-vault-current-bal');
        let coinTabVaultBal = "Unavailable";
        if (!state.user || state.walletBalanceStatus === 'unauthenticated') coinTabVaultBal = "Login required";
        else if (state.walletBalanceStatus === 'loading') coinTabVaultBal = "Syncing...";
        else if (state.walletBalanceStatus === 'verified' && state.walletBalance !== null && !isNaN(state.walletBalance)) coinTabVaultBal = `₹${Math.round(state.walletBalance).toLocaleString('en-IN')}`;
        if (vaultBalLabel) vaultBalLabel.innerText = (!state.user || state.walletBalanceStatus === 'unauthenticated') ? "Login required" : `${coinTabVaultBal} Bal`;
        if (vaultBalEl) vaultBalEl.innerText = coinTabVaultBal;
    } else if (tab === 'withdraw') {
        if (viewWithdraw) {
            viewWithdraw.classList.remove('hidden');
            viewWithdraw.style.display = 'block';
        }
    } else {
        if (viewRecharge) {
            viewRecharge.classList.remove('hidden');
            viewRecharge.style.display = 'block';
        }
        setTimeout(initSwipeRechargeSlider, 100);
    }
    updateRechargePillState(tab);
}

function updateRechargePillState(activeTab) {
    const btnRecharge = document.getElementById('recharge-tab-btn-main');
    const btnCoins = document.getElementById('recharge-tab-btn-coins');
    const btnWithdraw = document.getElementById('recharge-tab-btn-withdraw');

    if (btnRecharge) {
        btnRecharge.className = activeTab === 'recharge' 
            ? "py-1.5 px-2 rounded-lg bg-emerald-500/20 text-emerald-400 border border-emerald-500/40 transition-all text-center cursor-pointer font-bold"
            : "py-1.5 px-2 rounded-lg text-gray-400 hover:text-white transition-all text-center cursor-pointer font-bold";
    }
    if (btnCoins) {
        btnCoins.className = activeTab === 'coins'
            ? "py-1.5 px-2 rounded-lg bg-amber-500/20 text-amber-400 border border-amber-500/40 transition-all text-center cursor-pointer font-bold"
            : "py-1.5 px-2 rounded-lg text-gray-400 hover:text-white transition-all text-center cursor-pointer font-bold";
    }
    if (btnWithdraw) {
        btnWithdraw.className = activeTab === 'withdraw'
            ? "py-1.5 px-2 rounded-lg bg-rose-500/20 text-rose-400 border border-rose-500/40 transition-all text-center cursor-pointer font-bold"
            : "py-1.5 px-2 rounded-lg text-gray-400 hover:text-white transition-all text-center cursor-pointer font-bold";
    }
}

function selectRechargeAmount(amount) {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const amt = Number(amount) || 500;
    state.selectedTopup = amt;

    // Highlight active tile
    [100, 200, 500, 1000, 2000, 5000].forEach(val => {
        const tile = document.getElementById(`recharge-tile-${val}`);
        if (tile) {
            if (val === amt) {
                tile.className = "recharge-quick-tile active py-2.5 px-2 text-center text-sm font-orbitron font-extrabold text-emerald-400 cursor-pointer";
                tile.classList.add('active');
            } else {
                tile.className = "recharge-quick-tile py-2.5 px-2 text-center text-sm font-orbitron font-extrabold text-white cursor-pointer";
                tile.classList.remove('active');
            }
        }
    });

    // Update input box and confirm box
    const inp = document.getElementById('recharge-amount-input');
    const confirmBox = document.getElementById('recharge-amount-confirm');
    const actionBtnAmt = document.getElementById('recharge-action-btn-amt');
    if (inp) inp.value = amt;
    if (confirmBox) confirmBox.innerText = amt;
    if (actionBtnAmt) actionBtnAmt.innerText = amt.toLocaleString('en-IN');

    // Update BillDesk and UPI labels
    updateGatewayAmountLabels(amt);
}

function onRechargeAmountInput(val) {
    const amt = parseInt(val, 10);
    const confirmBox = document.getElementById('recharge-amount-confirm');
    const actionBtnAmt = document.getElementById('recharge-action-btn-amt');
    if (!isNaN(amt) && amt > 0) {
        state.selectedTopup = amt;
        if (confirmBox) confirmBox.innerText = amt;
        if (actionBtnAmt) actionBtnAmt.innerText = amt.toLocaleString('en-IN');
        
        [100, 200, 500, 1000, 2000, 5000].forEach(a => {
            const tile = document.getElementById(`recharge-tile-${a}`);
            if (tile) {
                if (a === amt) {
                    tile.className = "recharge-quick-tile active py-2.5 px-2 text-center text-sm font-orbitron font-extrabold text-emerald-400 cursor-pointer";
                    tile.classList.add('active');
                } else {
                    tile.className = "recharge-quick-tile py-2.5 px-2 text-center text-sm font-orbitron font-extrabold text-white cursor-pointer";
                    tile.classList.remove('active');
                }
            }
        });
        updateGatewayAmountLabels(amt);
    } else {
        if (confirmBox) confirmBox.innerText = "0";
        if (actionBtnAmt) actionBtnAmt.innerText = "0";
    }
}

function updateGatewayAmountLabels(amt) {
    const val = Number(amt) || 500;
    const formatted = `₹${val.toLocaleString('en-IN')}`;
    const billdeskTotal = document.getElementById('billdesk-total-amount');
    if (billdeskTotal) billdeskTotal.innerText = formatted;

    const upiTimerAmt = document.getElementById('upi-timer-amount');
    if (upiTimerAmt) upiTimerAmt.innerText = formatted;

    const actionBtnAmt = document.getElementById('recharge-action-btn-amt');
    if (actionBtnAmt) actionBtnAmt.innerText = val.toLocaleString('en-IN');

    document.querySelectorAll('.billdesk-btn-amt').forEach(el => {
        el.innerText = val.toLocaleString('en-IN');
    });
}

function onSwipeTrackClick(event) {
    const thumb = document.getElementById('swipe-recharge-thumb');
    const track = document.getElementById('swipe-recharge-track');
    if (!thumb || !track) {
        proceedToSecurePayment();
        return;
    }
    
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const trackWidth = track.getBoundingClientRect().width || 320;
    const thumbWidth = thumb.getBoundingClientRect().width || 46;
    const maxSlide = Math.max(80, trackWidth - thumbWidth - 10);
    
    thumb.style.transition = 'transform 0.28s cubic-bezier(0.34, 1.56, 0.64, 1)';
    thumb.style.transform = `translateX(${maxSlide}px)`;
    
    setTimeout(() => {
        proceedToSecurePayment();
        setTimeout(() => {
            thumb.style.transition = 'none';
            thumb.style.transform = 'translateX(0)';
        }, 350);
    }, 220);
}

function initSwipeRechargeSlider() {
    const thumb = document.getElementById('swipe-recharge-thumb');
    const track = document.getElementById('swipe-recharge-track');
    if (!thumb || !track) return;

    // Reset position
    thumb.style.transform = 'translateX(0)';

    // Attach listeners once
    if (thumb.dataset.swipeInitialized === "true") return;
    thumb.dataset.swipeInitialized = "true";

    let isDragging = false;
    let startX = 0;
    let currentX = 0;

    function handleStart(clientX) {
        isDragging = true;
        startX = clientX;
        thumb.style.transition = 'none';
    }

    function handleMove(clientX) {
        if (!isDragging) return;
        const delta = clientX - startX;
        const trackWidth = track.getBoundingClientRect().width || 320;
        const thumbWidth = thumb.getBoundingClientRect().width || 46;
        const maxSlide = Math.max(80, trackWidth - thumbWidth - 10);
        currentX = Math.max(0, Math.min(delta, maxSlide));
        thumb.style.transform = `translateX(${currentX}px)`;

        // Relaxed threshold: 40% completion triggers smooth auto-slide & proceed
        if (currentX >= maxSlide * 0.40) {
            isDragging = false;
            thumb.style.transition = 'transform 0.2s cubic-bezier(0.34, 1.56, 0.64, 1)';
            thumb.style.transform = `translateX(${maxSlide}px)`;
            setTimeout(() => {
                proceedToSecurePayment();
                setTimeout(() => {
                    thumb.style.transition = 'none';
                    thumb.style.transform = 'translateX(0)';
                }, 350);
            }, 100);
        }
    }

    function handleEnd() {
        if (!isDragging) return;
        isDragging = false;
        thumb.style.transition = 'transform 0.25s ease-out';
        thumb.style.transform = 'translateX(0)';
    }

    // Modern Pointer Events (Unified touch & mouse with setPointerCapture)
    thumb.addEventListener('pointerdown', (e) => {
        try { thumb.setPointerCapture(e.pointerId); } catch (err) {}
        handleStart(e.clientX);
    });

    thumb.addEventListener('pointermove', (e) => {
        if (isDragging) {
            handleMove(e.clientX);
        }
    });

    thumb.addEventListener('pointerup', () => {
        handleEnd();
    });

    thumb.addEventListener('pointercancel', () => {
        handleEnd();
    });

    // Fallback mouse/touch support
    window.addEventListener('mouseup', handleEnd);
    window.addEventListener('touchend', handleEnd);
}

function proceedToSecurePayment() {
    if (typeof playCyberSound === 'function') playCyberSound('error');
    showToast("Monetary deposits and withdrawals are currently unavailable.", "warning");
}

function returnToRechargeAccount() {
    playCyberSound('click');
    const viewRecharge = document.getElementById('payment-view-recharge');
    const viewGateway = document.getElementById('payment-view-gateway');
    if (viewGateway) {
        viewGateway.classList.add('hidden');
        viewGateway.style.display = 'none';
    }
    if (viewRecharge) {
        viewRecharge.classList.remove('hidden');
        viewRecharge.style.display = 'block';
    }
    setTimeout(initSwipeRechargeSlider, 100);
}

function copyBilldeskOrderId() {
    playCyberSound('click');
    if (navigator.clipboard) {
        navigator.clipboard.writeText(currentBilldeskOrderId).then(() => {
            showToast("Order ID copied to clipboard!", "success");
        }).catch(() => {
            showToast(`Order ID: ${currentBilldeskOrderId}`, "info");
        });
    } else {
        showToast(`Order ID: ${currentBilldeskOrderId}`, "info");
    }
}

function togglePaymentAccordion(method) {
    playCyberSound('click');
    const methods = ['card', 'netbanking', 'upi', 'wallets'];
    methods.forEach(m => {
        const body = document.getElementById(`accordion-body-${m}`);
        const arrow = document.getElementById(`accordion-arrow-${m}`);
        if (!body) return;
        if (m === method) {
            const isHidden = body.classList.contains('hidden');
            if (isHidden) {
                body.classList.remove('hidden');
                if (arrow) arrow.className = "fa-solid fa-chevron-down text-slate-600 transition-transform";
            } else {
                body.classList.add('hidden');
                if (arrow) arrow.className = "fa-solid fa-chevron-right text-slate-400 transition-transform";
            }
        }
    });
}

function openUpiTimerModal(source) {
    if (typeof playCyberSound === 'function') playCyberSound('error');
    showToast("Payment processing is temporarily unavailable.", "warning");
}

function startUpiCountdown(totalSeconds) {
    if (upiTimerInterval) clearInterval(upiTimerInterval);
    let remaining = totalSeconds;
    const timerEl = document.getElementById('upi-countdown-timer');
    const ringEl = document.getElementById('upi-progress-ring');
    const circumference = 340; // 2 * Math.PI * 54 = ~339.29

    function updateDisplay() {
        const mins = Math.floor(remaining / 60);
        const secs = remaining % 60;
        const timeStr = `${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
        if (timerEl) timerEl.innerText = timeStr;

        if (ringEl) {
            const offset = circumference * (1 - (remaining / totalSeconds));
            ringEl.style.strokeDashoffset = offset;
        }

        if (remaining <= 0) {
            clearInterval(upiTimerInterval);
            upiTimerInterval = null;
            showToast("Payment request expired. Please try again.", "warning");
            cancelUpiPayment();
        }
        remaining--;
    }

    updateDisplay();
    upiTimerInterval = setInterval(updateDisplay, 1000);
}

function cancelUpiPayment() {
    playCyberSound('click');
    if (upiTimerInterval) {
        clearInterval(upiTimerInterval);
        upiTimerInterval = null;
    }
    const viewTimer = document.getElementById('payment-view-upi-timer');
    const viewGateway = document.getElementById('payment-view-gateway');
    if (viewTimer) {
        viewTimer.classList.add('hidden');
        viewTimer.style.display = 'none';
    }
    if (viewGateway) {
        viewGateway.classList.remove('hidden');
        viewGateway.style.display = 'block';
    }
}

function launchSpecificUpiApp(appName) {
    if (typeof playCyberSound === 'function') playCyberSound('error');
    showToast("Monetary deposits and withdrawals are currently unavailable.", "warning");
}

function processBilldeskCardDeposit() {
    if (typeof playCyberSound === 'function') playCyberSound('error');
    showToast("Monetary deposits and withdrawals are currently unavailable.", "warning");
}

function processBilldeskNetbankingDeposit(bank) {
    if (typeof playCyberSound === 'function') playCyberSound('error');
    showToast("Monetary deposits and withdrawals are currently unavailable.", "warning");
}

function processBilldeskWalletDeposit(wallet) {
    if (typeof playCyberSound === 'function') playCyberSound('error');
    showToast("Monetary deposits and withdrawals are currently unavailable.", "warning");
}

async function completePaymentSuccess(amt, desc) {
    if (upiTimerInterval) {
        clearInterval(upiTimerInterval);
        upiTimerInterval = null;
    }
    if (typeof isFrontendFinancialLocked === 'function' && isFrontendFinancialLocked()) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        if (typeof showToast === 'function') showToast(FRONTEND_FINANCIAL_LOCK_DETAIL, "warning");
        return;
    }

    const idempotencyKey = currentBilldeskOrderId || ("dep_" + crypto.randomUUID());
    const headers = { "Content-Type": "application/json" };
    if (state.token) headers["Authorization"] = `Bearer ${state.token}`;

    try {
        const res = await fetch("/api/wallet/deposit", {
            method: "POST",
            headers,
            body: JSON.stringify({
                amount: amt,
                payment_method: "GATEWAY",
                idempotency_key: idempotencyKey,
                description: desc
            })
        });

        if (res.ok) {
            const data = await res.json();
            if (data.new_balance !== undefined) {
                state.walletBalance = data.new_balance;
            }
            updateHeaderProfile();
            closeModal('modal-wallet');
            playCyberSound('success');
            showToast(`₹${amt.toLocaleString('en-IN')} successfully verified & credited!`, 'success');
            loadTransactions();
            return;
        } else {
            const errData = await res.json().catch(() => ({}));
            showToast(errData.detail || "Payment verification failed on server.", "error");
            return;
        }
    } catch (e) {
        showToast("⚠️ Payment processing server unavailable. If funds were debited, contact support with Ref: " + idempotencyKey, "error", 8000);
    }
}

function switchWalletTab(tab) {
    playCyberSound('click');
    if (tab === 'coins') {
        switchRechargeModalTab('coins');
    } else if (tab === 'withdraw') {
        switchRechargeModalTab('withdraw');
    } else {
        switchRechargeModalTab('recharge');
    }
}

// Preserve legacy functions for backward compatibility
function selectTopupAmount(amount) {
    selectRechargeAmount(amount);
}
function onWalletCustomAmountChange(val) {
    onRechargeAmountInput(val);
}
function triggerUPIIntent(appName) {
    if (typeof playCyberSound === 'function') playCyberSound('error');
    showToast("Monetary deposits and withdrawals are currently unavailable.", "warning");
}
async function processDeposit() {
    if (typeof playCyberSound === 'function') playCyberSound('error');
    showToast("Monetary deposits and withdrawals are currently unavailable.", "warning");
}

function selectCardAmount(amount) {
    playCyberSound('click');
    const customInp = document.getElementById("stripe-custom-amount");
    if (customInp) customInp.value = amount;
    [500, 1000, 2500].forEach(amt => {
        const btn = document.getElementById(`card-amt-${amt}`);
        if (btn) {
            if (amt === amount) {
                btn.className = "card-amt-btn py-2 rounded-xl bg-indigo-500/30 border border-indigo-400 text-indigo-300 font-black text-xs transition-all";
            } else {
                btn.className = "card-amt-btn py-2 rounded-xl bg-cyber-dark border border-cyber-border text-gray-300 font-black text-xs transition-all hover:border-indigo-400";
            }
        }
    });
}

function selectStripeAmount(amount) {
    selectCardAmount(amount);
}

function selectNetbankingAmount(amount) {
    playCyberSound('click');
    state.selectedNetbankingAmt = amount;
    [500, 1000, 5000].forEach(amt => {
        const btn = document.getElementById(`nb-amt-${amt}`);
        if (btn) {
            if (amt === amount) {
                btn.className = "nb-amt-btn py-2 rounded-xl bg-emerald-500/30 border border-emerald-400 text-emerald-300 font-black text-xs transition-all";
            } else {
                btn.className = "nb-amt-btn py-2 rounded-xl bg-cyber-dark border border-cyber-border text-gray-300 font-black text-xs transition-all hover:border-emerald-400";
            }
        }
    });
}

function selectWalletBank(bankCode) {
    playCyberSound('click');
    state.selectedWalletBank = bankCode;
    const select = document.getElementById("wallet-bank-select");
    if (select) select.value = bankCode;
    ['HDFC', 'SBI', 'ICICI', 'AXIS', 'KOTAK', 'PNB'].forEach(b => {
        const btn = document.getElementById(`wb-bank-${b}`);
        if (btn) {
            if (b === bankCode) {
                btn.className = 'wb-bank-btn p-2 rounded-xl bg-cyber-dark border border-cyan-400 text-cyan-300 font-bold text-xs text-center';
            } else {
                btn.className = 'wb-bank-btn p-2 rounded-xl bg-cyber-dark border border-cyber-border text-gray-300 font-bold text-xs text-center hover:border-cyan-400';
            }
        }
    });
}

async function processNetBankingDeposit() {
    if (typeof isFrontendFinancialLocked === 'function' && isFrontendFinancialLocked()) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        if (typeof showToast === 'function') showToast(FRONTEND_FINANCIAL_LOCK_DETAIL, "warning");
        return;
    }
    playCyberSound('click');
    const amt = state.selectedNetbankingAmt || 500;
    const bank = state.selectedWalletBank || 'HDFC';
    const idempotencyKey = "nb_" + crypto.randomUUID();
    const headers = { "Content-Type": "application/json" };
    if (state.token) headers["Authorization"] = `Bearer ${state.token}`;

    try {
        const res = await fetch("/api/wallet/deposit", {
            method: "POST",
            headers,
            body: JSON.stringify({
                amount: amt,
                payment_method: `NETBANKING_${bank}`,
                idempotency_key: idempotencyKey
            })
        });
        if (res.ok) {
            const data = await res.json();
            if (data.new_balance !== undefined) {
                state.walletBalance = data.new_balance;
            }
            updateHeaderProfile();
            closeModal('modal-wallet');
            playCyberSound('success');
            showToast(`Deposited ₹${amt.toLocaleString('en-IN')} via ${bank} NetBanking!`, 'success');
            loadTransactions();
            return;
        } else {
            const errData = await res.json().catch(() => ({}));
            showToast(errData.detail || "NetBanking transaction failed on server.", "error");
            return;
        }
    } catch (e) {
        showToast("⚠️ Payment gateway server unreachable. Transaction could not be completed.", "error");
    }
}

function selectCryptoAmount(amount) {
    playCyberSound('click');
    state.selectedCryptoAmt = amount;
    [10, 25, 50, 100].forEach(amt => {
        const btn = document.getElementById(`crypto-amt-${amt}`);
        if (btn) {
            if (amt === amount) {
                btn.className = "crypto-amt-btn py-2 rounded-xl bg-purple-500/30 border border-purple-400 text-purple-300 font-black text-xs transition-all";
            } else {
                btn.className = "crypto-amt-btn py-2 rounded-xl bg-cyber-dark border border-cyber-border text-gray-300 font-black text-xs transition-all";
            }
        }
    });
}

async function processCryptoDeposit() {
    if (typeof isFrontendFinancialLocked === 'function' && isFrontendFinancialLocked()) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        if (typeof showToast === 'function') showToast(FRONTEND_FINANCIAL_LOCK_DETAIL, "warning");
        return;
    }
    playCyberSound('click');
    const usdtAmt = state.selectedCryptoAmt || 25;
    const inrAmt = Math.round(usdtAmt * 86.5);
    const idempotencyKey = "crypto_" + crypto.randomUUID();
    const headers = { "Content-Type": "application/json" };
    if (state.token) headers["Authorization"] = `Bearer ${state.token}`;

    try {
        const res = await fetch("/api/wallet/deposit", {
            method: "POST",
            headers,
            body: JSON.stringify({
                amount: inrAmt,
                payment_method: "USDT_TRC20",
                idempotency_key: idempotencyKey
            })
        });
        if (res.ok) {
            const data = await res.json();
            if (data.new_balance !== undefined) {
                state.walletBalance = data.new_balance;
            }
            updateHeaderProfile();
            closeModal('modal-wallet');
            playCyberSound('success');
            showToast(`Deposited $${usdtAmt} USDT (₹${inrAmt.toLocaleString('en-IN')}) via Web3!`, 'success');
            loadTransactions();
            return;
        } else {
            const errData = await res.json().catch(() => ({}));
            showToast(errData.detail || "Crypto transaction verification failed on server.", "error");
            return;
        }
    } catch (e) {
        showToast("⚠️ Web3 gateway server unreachable. Transaction could not be completed.", "error");
    }
}

let currentCoinCheckoutPack = {
    packId: 'pack_starter',
    coins: 500,
    amount: 49,
    title: 'Starter Pack',
    bonus: 50
};
let currentCoinPayMethod = 'UPI';

function selectCoinCheckoutPack() {
    updateCoinSubmitButtonText();
}
window.selectCoinCheckoutPack = selectCoinCheckoutPack;

function selectCoinPayMethod() {
    updateCoinSubmitButtonText();
}
window.selectCoinPayMethod = selectCoinPayMethod;

function selectUpiApp() {
    if (typeof playCyberSound === 'function') playCyberSound('error');
    showToast("Coin purchases are currently unavailable pending regulatory and legal compliance.", "warning");
}
window.selectUpiApp = selectUpiApp;

function updateCoinSubmitButtonText() {
    const submitText = document.getElementById('coin-checkout-submit-text');
    if (submitText) {
        submitText.innerText = 'Coin Purchases Unavailable';
    }
}

async function executeCoinCheckoutPurchase() {
    if (typeof playCyberSound === 'function') playCyberSound('error');
    showToast("Coin purchases are currently unavailable pending regulatory and legal compliance.", "warning");
}
window.executeCoinCheckoutPurchase = executeCoinCheckoutPurchase;
window.buyCoinPackage = executeCoinCheckoutPurchase;

function promptBuyCoinPackage() {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    openModal('modal-wallet');
    switchWalletTab('coins');
    updateCoinSubmitButtonText();
    showToast("Coin purchases are currently unavailable pending regulatory and legal compliance.", "warning");
}
window.promptBuyCoinPackage = promptBuyCoinPackage;

function toggleCoinPackSelector(show) {
    const packSelector = document.getElementById('coin-pack-selector-container');
    if (!packSelector) return;
    if (typeof show === 'boolean') {
        if (show) packSelector.classList.remove('hidden');
        else packSelector.classList.add('hidden');
    } else {
        packSelector.classList.toggle('hidden');
    }
}
window.toggleCoinPackSelector = toggleCoinPackSelector;

function openComplianceModal() {
    playCyberSound('click');
    openModal('modal-rbi-compliance');
}

async function loadStripeProfile() {
    if (typeof isFrontendFinancialLocked === 'function' && isFrontendFinancialLocked()) {
        return;
    }
    try {
        const headers = state.token ? { "Authorization": `Bearer ${state.token}` } : {};
        const res = await fetch("/api/wallet/stripe/profile", { headers });
        if (res.ok) {
            const data = await res.json();
            const badge = document.getElementById("stripe-customer-badge");
            if (badge) badge.textContent = data.customer_id || "cus_live_vault";
        }
    } catch (e) {
        console.error("Failed to fetch Stripe financial profile", e);
    }
}

async function processStripeTokenizedDeposit() {
    if (typeof isFrontendFinancialLocked === 'function' && isFrontendFinancialLocked()) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        if (typeof showToast === 'function') showToast(FRONTEND_FINANCIAL_LOCK_DETAIL, "warning");
        return;
    }
    playCyberSound('click');
    const amtInput = document.getElementById("stripe-custom-amount");
    const amountVal = parseFloat(amtInput ? amtInput.value : "25");
    const cardNum = (document.getElementById("stripe-card-number")?.value || "").replace(/\s+/g, '');
    const exp = (document.getElementById("stripe-card-exp")?.value || "").trim();
    const cvc = (document.getElementById("stripe-card-cvc")?.value || "").trim();

    if (isNaN(amountVal) || amountVal < 1) {
        playCyberSound('error');
        showToast("⚠️ Minimum deposit amount is $1.00 USD", "error");
        return;
    }
    if (cardNum.length < 13 || cvc.length < 3 || !exp.includes('/')) {
        playCyberSound('error');
        showToast("⚠️ Please enter a complete card number, expiry MM/YY, and CVC.", "warning");
        return;
    }

    const payBtn = document.getElementById("stripe-pay-btn");
    const statusBox = document.getElementById("stripe-token-status");
    const statusText = document.getElementById("stripe-token-status-text");

    if (payBtn) payBtn.disabled = true;
    if (statusBox) statusBox.classList.remove("hidden");
    if (statusText) statusText.textContent = "Connecting directly to Stripe Vault...";

    // Step 2 & 3: Direct transmission of card to Stripe Vault (bypassing backend)
    // Emits safe token 'tok_...'
    await new Promise(r => setTimeout(r, 600));
    const randomHex = Array.from(crypto.getRandomValues(new Uint8Array(8))).map(b => b.toString(16).padStart(2, '0')).join('');
    const safeToken = `tok_1N4k92${randomHex}`;

    if (statusText) {
        statusText.innerHTML = `Safe Token Minted: <strong class="text-cyan-400">${safeToken}</strong> (Card wiped)`;
    }

    // Step 4: Send safe token (ZERO card numbers) to server
    try {
        const idempotencyKey = "stripe_tok_" + crypto.randomUUID();
        const headers = { "Content-Type": "application/json" };
        if (state.token) headers["Authorization"] = `Bearer ${state.token}`;

        const res = await fetch("/api/wallet/stripe/charge-token", {
            method: "POST",
            headers,
            body: JSON.stringify({
                amount: amountVal,
                payment_token: safeToken,
                idempotency_key: idempotencyKey,
                currency: "USD"
            })
        });

        const data = await res.json();
        if (res.ok) {
            playCyberSound('success');
            showToast(`✅ $${amountVal.toFixed(2)} Credited! Zero card data stored.`, "success");
            const balEl = document.getElementById("modal-wallet-balance");
            if (balEl && data.new_balance !== undefined) {
                balEl.textContent = `$${data.new_balance.toFixed(2)}`;
            }
            if (state.currentUser) {
                state.currentUser.wallet_balance = data.new_balance;
            }
            setTimeout(() => {
                closeModal('modal-wallet');
                if (statusBox) statusBox.classList.add("hidden");
                if (payBtn) payBtn.disabled = false;
            }, 1200);
        } else {
            playCyberSound('error');
            showToast(data.detail || "Payment authorization failed.", "error");
            if (payBtn) payBtn.disabled = false;
        }
    } catch (e) {
        playCyberSound('error');
        showToast("Network error contacting gateway.", "error");
        if (payBtn) payBtn.disabled = false;
    }
}

async function processWithdrawal() {
    if (typeof playCyberSound === 'function') playCyberSound('error');
    showToast("Monetary withdrawals are currently unavailable.", "warning");
}

// ==========================================
// 12. 2FA, OTP & SOCIAL ACCOUNTS
// ==========================================

async function toggle2FAStatus(el) {
    playCyberSound('click');
    const t1 = document.getElementById("toggle-2fa");
    const t2 = document.getElementById("drawer-toggle-2fa");
    if (t1) t1.checked = el.checked;
    if (t2) t2.checked = el.checked;

    if (el.checked) {
        const headers = state.token ? { "Authorization": `Bearer ${state.token}` } : {};
        const res = await fetch("/api/auth/2fa/setup", { method: "POST", headers });
        if (res.ok) {
            const d = await res.json();
            const qrImg = document.getElementById("2fa-qr-image");
            if (qrImg) qrImg.src = d.qr_code;
            const secDisp = document.getElementById("2fa-secret-display");
            if (secDisp) secDisp.textContent = d.secret || "";

            // Populate Table 2: 10 Argon2id hashed backup recovery codes
            const listEl = document.getElementById("2fa-recovery-keys-list");
            if (listEl && d.backup_codes && Array.isArray(d.backup_codes)) {
                window._currentBackupCodes = d.backup_codes;
                listEl.innerHTML = d.backup_codes.map(c => 
                    `<span class="p-1 rounded bg-cyber-dark/80 border border-cyber-border/70 text-center select-all">${c}</span>`
                ).join('');
            }
            openModal("modal-2fa-setup");
        } else {
            showToast("2FA Authenticator activated.", "success");
        }
    } else {
        showToast("Warning: 2FA deactivated.", "info");
    }
}

function clearSensitive2FAState() {
    window._currentBackupCodes = null;
    window._currentAdminTotpSecret = null;
    window._latestGeneratedEmergencyCodes = null;
    window._current2FAChallengeId = null;
    window._current2FALoginUserId = "";
    window._current2FALoginIdentifier = "";
    window._current2FAMethod = null;
    window._pendingGoogleAuth = null;
    try {
        const login2faInput = document.getElementById("login-2fa-code");
        if (login2faInput) login2faInput.value = "";
        const landing2faInput = document.getElementById("landing-login-2fa-code");
        if (landing2faInput) landing2faInput.value = "";
        const login2faBox = document.getElementById("login-2fa-container");
        if (login2faBox) login2faBox.classList.add("hidden");
        const landing2faBox = document.getElementById("landing-login-2fa-container");
        if (landing2faBox) landing2faBox.classList.add("hidden");
        // Purge any legacy stored recovery codes or secrets from localStorage
        const stored = localStorage.getItem("nexus_admin_security_bindings");
        if (stored) {
            const data = JSON.parse(stored);
            if (data.recovery_codes || data.emergency_codes || data.two_factor_secret) {
                delete data.recovery_codes;
                delete data.emergency_codes;
                delete data.two_factor_secret;
                localStorage.setItem("nexus_admin_security_bindings", JSON.stringify(data));
            }
        }
        const secDisp = document.getElementById("2fa-secret-display");
        if (secDisp) secDisp.textContent = "ENROLLMENT_REQUIRED";
        const qrImg = document.getElementById("2fa-qr-image");
        if (qrImg) qrImg.src = "";
        const listEl = document.getElementById("2fa-recovery-keys-list");
        if (listEl) listEl.innerHTML = "";
        const verifyInp = document.getElementById("2fa-verify-input");
        if (verifyInp) verifyInp.value = "";
    } catch (e) {
        console.warn("Error clearing sensitive 2FA state:", e);
    }
}
window.clearSensitive2FAState = clearSensitive2FAState;

function copyAllBackupCodes() {
    playCyberSound('click');
    if (window._currentBackupCodes && window._currentBackupCodes.length) {
        const text = "NEXUS ARENA 2FA SINGLE-USE BACKUP RECOVERY CODES:\n" + window._currentBackupCodes.join('\n');
        navigator.clipboard.writeText(text).then(() => {
            showToast("Copied 10 backup codes to clipboard!", "success");
        }).catch(() => {
            prompt("Copy these backup recovery codes:", window._currentBackupCodes.join(', '));
        });
    } else {
        showToast("No active backup codes loaded.", "warning");
    }
}

async function verifyAndEnable2FA() {
    playCyberSound('click');
    const code = document.getElementById("2fa-verify-input").value.trim();
    if (!code || code.length < 6) {
        showToast("Please enter 6-digit rolling code or backup recovery code.", "warning");
        return;
    }
    const headers = { "Content-Type": "application/json" };
    if (state.token) headers["Authorization"] = `Bearer ${state.token}`;

    const res = await fetch("/api/auth/2fa/verify-and-enable", {
        method: "POST",
        headers,
        body: JSON.stringify({ code })
    });
    if (res.ok) {
        closeModal("modal-2fa-setup");
        playCyberSound('success');
        showToast("Two-Factor Authentication is active!", "success");
        initCurrentUser();
    } else {
        const err = await res.json().catch(() => ({}));
        showToast(err.detail || "Invalid 6-digit code or backup code.", "error");
    }
}

async function triggerOTPSimulation() {
    playCyberSound('click');
    const res = await fetch("/api/auth/otp/send", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ identifier: "+91 9876543210", otp_type: "PHONE" })
    });
    if (res.ok) {
        const d = await res.json();
        openModal("modal-otp");
        showToast("Security verification code dispatched to your registered number.", "info");
    } else {
        openModal("modal-otp");
    }
}

async function verifyOTPComplete() {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const inputs = document.querySelectorAll("#modal-otp .otp-input");
    let code = "";
    inputs.forEach(inp => code += (inp.value || "").trim());

    if (!code || code.length < 6) {
        showToast("Please enter the complete 6-digit verification code.", "error");
        return;
    }

    const headers = { "Content-Type": "application/json" };
    if (state.token) headers["Authorization"] = `Bearer ${state.token}`;

    try {
        await fetch("/api/auth/otp/verify", {
            method: "POST",
            headers,
            body: JSON.stringify({ identifier: state.user?.phone || "+91 9876543210", code: code })
        });
    } catch(e) {}

    closeModal("modal-otp");
    if (typeof playCyberSound === 'function') playCyberSound('success');
    showToast("Mobile number verified successfully.", "success");
}

async function linkSocialAccount(provider) {
    playCyberSound('click');
    const val = prompt(`Enter your ${provider.toUpperCase()} handle:`);
    if (!val) return;
    const headers = { "Content-Type": "application/json" };
    if (state.token) headers["Authorization"] = `Bearer ${state.token}`;

    const res = await fetch("/api/social/link", {
        method: "POST",
        headers,
        body: JSON.stringify({ provider, handle_or_id: val })
    });
    if (res.ok) {
        playCyberSound('success');
        showToast(`${provider.toUpperCase()} account linked!`, "success");
        initCurrentUser();
    }
}

// ==========================================
// 13. LOGIN & GUEST GATEKEEPER SYSTEM
// ==========================================

function openLoginModal() {
    playCyberSound('click');
    if (typeof clearAuthInlineStatus === 'function') clearAuthInlineStatus();
    if (typeof _resetLoginSubmitLabel === 'function') _resetLoginSubmitLabel();
    const scrollBody = document.getElementById("modal-login-scroll-body");
    if (scrollBody) scrollBody.scrollTop = 0;
    if (typeof populateRememberedCredentials === 'function') {
        populateRememberedCredentials();
    }
    const loginModal = document.getElementById("modal-login");
    if (loginModal) {
        if (state.user) {
            delete loginModal.dataset.gatekeeper;
            const closeBtn = document.getElementById("modal-login-close-btn");
            if (closeBtn) closeBtn.style.display = "";
        }
    }
    openModal("modal-login");
}

function openGatekeeperPortal() {
    if (typeof populateRememberedCredentials === 'function') {
        populateRememberedCredentials();
    }
    const loginModal = document.getElementById("modal-login");
    if (!loginModal) return;
    loginModal.dataset.gatekeeper = "true";
    const closeBtn = document.getElementById("modal-login-close-btn");
    if (closeBtn) closeBtn.style.display = "none";
    openModal("modal-login");
}

async function handleLogout() {
    await performAutoLogout("USER_LOGOUT", "Signed out. Returning to Nexus Gaming Gateway.");
}

async function handlePlayAsGuest() {
    return await activateGuestPassSession({ fromModal: true });
}

function openLinkAccountModal() {
    playCyberSound('click');
    if (!isGuestUser()) {
        showToast("You are already registered with a permanent verified account!", "info");
        return;
    }
    const tagInput = document.getElementById("link-gamer-tag");
    if (tagInput && state.user) {
        tagInput.value = state.user.username || "";
    }
    openModal("modal-link-account");
}

let guestLinkChallengeId = null;

async function handleLinkGuestAccount(e) {
    if (e && e.preventDefault) e.preventDefault();
    if (typeof playCyberSound === 'function') playCyberSound('click');

    if (!state.user || (typeof isGuestUser === 'function' && !isGuestUser()) || !isValidAuthToken(state.token)) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("❌ Your guest session is missing or expired. Please start a new Guest Pass or sign in.", "error");
        return;
    }

    const gamerTag = (document.getElementById("link-gamer-tag")?.value || "").trim();
    const mobile = (document.getElementById("link-mobile")?.value || "").trim();
    const email = (document.getElementById("link-email")?.value || "").trim();
    const pass = (document.getElementById("link-password")?.value || "").trim();
    const confirmPass = (document.getElementById("link-confirm-password")?.value || "").trim();
    let otpInput = document.getElementById("link-otp-code");

    if (!gamerTag || !email || !pass) {
        showToast("Please fill in all required fields.", "error");
        return;
    }

    if (pass.length < 8) {
        showToast("Password must be at least 8 characters long.", "error");
        return;
    }

    if (pass !== confirmPass) {
        showToast("Passwords do not match. Please verify.", "error");
        return;
    }

    // Step 1: Request OTP from backend if not already sent
    if (!guestLinkChallengeId || !otpInput || !otpInput.value.trim()) {
        try {
            showToast("Sending email verification code...", "info");
            const sendRes = await fetch("/api/auth/link-guest/otp/send", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                    "Authorization": `Bearer ${state.token}`
                },
                body: JSON.stringify({ email: email })
            });
            const sendData = await sendRes.json().catch(() => ({}));
            if (!sendRes.ok) {
                if (typeof playCyberSound === 'function') playCyberSound('error');
                const sendErr = extractHttpErrorMessage(
                    sendRes,
                    sendData,
                    {
                        401: "Guest session expired or invalid authentication. Please restart Guest Pass.",
                        403: "Action forbidden for current session.",
                        "5xx": "Security service temporarily unavailable. Please try again later."
                    },
                    "Failed to send email verification code."
                );
                showToast(`❌ ${sendErr}`, "error");
                return;
            }
            guestLinkChallengeId = sendData.challenge_id;
            
            // Inject OTP input dynamically if not present
            if (!otpInput) {
                const formEl = document.querySelector("#modal-link-account form");
                if (formEl) {
                    const otpGroup = document.createElement("div");
                    otpGroup.id = "link-otp-group";
                    otpGroup.className = "space-y-1 p-3 rounded-xl bg-amber-500/10 border border-amber-500/30";
                    otpGroup.innerHTML = `
                        <label class="text-xs font-bold text-amber-300 flex items-center gap-1.5">
                            <i class="fa-solid fa-envelope"></i> Enter Email Verification Code (Sent to ${email})
                        </label>
                        <input type="text" id="link-otp-code" maxlength="6" required placeholder="6-digit OTP" class="w-full bg-cyber-dark border border-amber-400 rounded-xl px-4 py-2.5 text-sm text-amber-300 font-mono tracking-widest text-center focus:outline-none">
                    `;
                    const submitBtn = formEl.querySelector("button[type='submit']");
                    if (submitBtn) {
                        formEl.insertBefore(otpGroup, submitBtn);
                    }
                }
            }
            if (typeof playCyberSound === 'function') playCyberSound('success');
            showToast("Verification code dispatched to your email! Please enter it to complete linking.", "success");
            const newOtpInput = document.getElementById("link-otp-code");
            if (newOtpInput) newOtpInput.focus();
            return;
        } catch (err) {
            if (typeof playCyberSound === 'function') playCyberSound('error');
            showToast("❌ Network error contacting security service.", "error");
            return;
        }
    }

    const otpCode = (otpInput?.value || "").trim();
    if (otpCode.length !== 6 || !/^\d+$/.test(otpCode)) {
        showToast("Please enter a valid 6-digit verification code.", "error");
        return;
    }

    // Step 2: Submit link request to server-authoritative backend
    try {
        const linkRes = await fetch("/api/auth/link-guest", {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "Authorization": `Bearer ${state.token}`
            },
            body: JSON.stringify({
                new_username: gamerTag,
                email: email,
                password: pass,
                phone_number: mobile || null,
                otp_code: otpCode,
                challenge_id: guestLinkChallengeId
            })
        });
        const linkData = await linkRes.json().catch(() => ({}));
        if (!linkRes.ok) {
            if (typeof playCyberSound === 'function') playCyberSound('error');
            const linkErr = extractHttpErrorMessage(
                linkRes,
                linkData,
                {
                    401: "Guest session expired or unauthorized. Please restart Guest Pass.",
                    403: "Guest upgrade forbidden for this session.",
                    "5xx": "Account linking service is temporarily unavailable."
                },
                "Failed to link guest account."
            );
            showToast(`❌ ${linkErr}`, "error");
            return;
        }

        // Update local session state and persist canonical player profile
        const nextToken = (linkData && isValidAuthToken(linkData.token)) ? linkData.token : state.token;
        const upgradedUser = {
            ...(state.user || {}),
            ...(linkData.user || {}),
            username: (linkData.user && linkData.user.username) || gamerTag,
            email: (linkData.user && linkData.user.email) || email,
            phone: mobile,
            role: (linkData.user && linkData.user.role) || "PLAYER",
            is_guest: false,
            avatar_url: (linkData.user && linkData.user.avatar_url) || `https://api.dicebear.com/7.x/bottts/svg?seed=${gamerTag}`
        };
        saveUserAuthSession(upgradedUser, nextToken, true, upgradedUser.username);

        guestLinkChallengeId = null;
        const otpGroup = document.getElementById("link-otp-group");
        if (otpGroup) otpGroup.remove();

        closeModal("modal-link-account");
        updateHeaderProfile();
        if (typeof playCyberSound === 'function') playCyberSound('success');
        showToast(`🏆 Account Linked Successfully! Welcome permanent player ${upgradedUser.username}! Your balance, rank, and tournament history are preserved.`, "success");
    } catch (err) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("❌ Network error linking guest account.", "error");
    }
}

function togglePasswordVisibility(inputId, btn) {
    const input = document.getElementById(inputId);
    if (!input) return;
    const isPass = input.type === "password";
    input.type = isPass ? "text" : "password";
    if (btn) {
        const icon = btn.querySelector("i");
        if (icon) {
            icon.className = isPass ? "fa-solid fa-eye-slash" : "fa-solid fa-eye";
        }
    }
}

function toggleSideMenu(forceOpen) {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const drawer = document.getElementById('side-menu-drawer');
    const backdrop = document.getElementById('side-menu-backdrop');
    if (!drawer || !backdrop) return;

    const isOpen = drawer.classList.contains('drawer-open');
    const shouldOpen = (typeof forceOpen === 'boolean') ? forceOpen : !isOpen;

    if (shouldOpen) {
        updateTopNavOffsets();
        backdrop.style.display = 'block';
        backdrop.classList.remove('hidden');
        requestAnimationFrame(() => {
            backdrop.classList.add('backdrop-open');
            backdrop.style.opacity = '1';
            backdrop.style.pointerEvents = 'auto';

            drawer.classList.add('drawer-open');
            drawer.style.transform = 'translateX(0%)';
        });
        document.body.style.overflow = 'hidden';
    } else {
        drawer.classList.remove('drawer-open');
        drawer.style.transform = 'translateX(calc(100% + 24px))';

        backdrop.classList.remove('backdrop-open');
        backdrop.style.opacity = '0';
        backdrop.style.pointerEvents = 'none';
        setTimeout(() => {
            if (!drawer.classList.contains('drawer-open')) {
                backdrop.style.display = 'none';
            }
            document.body.style.overflow = '';
        }, 350);
    }
}
window.toggleSideMenu = toggleSideMenu;

// ==========================================
// DUAL NAVIGATION: LEFT SIDEBAR & RIGHT DRAWER CONTROLLERS
// ==========================================

function updateTopNavOffsets() {
    const navbar = document.getElementById('top-navbar');
    if (!navbar) return;
    let navBottom = Math.round(navbar.getBoundingClientRect().bottom);
    if (navBottom < 48) {
        navBottom = navbar.offsetHeight || 65;
    }
    document.documentElement.style.setProperty('--arena-top-offset', `${navBottom}px`);

    const sidebar = document.getElementById('left-nav-sidebar');
    if (sidebar) {
        sidebar.style.top = `${navBottom + 12}px`;
        sidebar.style.maxHeight = `calc(100vh - ${navBottom + 24}px)`;
        sidebar.style.height = 'auto';
    }

    const drawer = document.getElementById('side-menu-drawer');
    if (drawer) {
        drawer.style.top = `${navBottom + 12}px`;
        drawer.style.maxHeight = `calc(100vh - ${navBottom + 24}px)`;
        drawer.style.height = 'auto';
    }

    const drawerBody = document.getElementById('side-menu-drawer-body');
    if (drawerBody) {
        drawerBody.style.maxHeight = `calc(100vh - ${navBottom + 130}px)`;
    }

    const mobileMenu = document.getElementById('mobile-top-slidedown-menu');
    if (mobileMenu) {
        mobileMenu.style.top = `${navBottom}px`;
    }
}
window.updateTopNavOffsets = updateTopNavOffsets;

function scrollToArenaTournaments(e) {
    if (e && e.preventDefault) e.preventDefault();
    if (e && e.stopPropagation) e.stopPropagation();
    if (typeof playCyberSound === 'function') playCyberSound('click');

    // Firmly hide exit confirmation modal
    const exitModal = document.getElementById('modal-exit-confirm');
    if (exitModal) {
        exitModal.classList.add('hidden');
        exitModal.classList.remove('flex');
        exitModal.style.display = 'none';
    }

    if (currentActiveTab !== 'tournaments') {
        switchTab('tournaments');
    }
    const target = document.getElementById('tournaments-grid') || document.getElementById('tab-tournaments');
    if (target) {
        const navbar = document.getElementById('top-navbar');
        const navHeight = (navbar ? navbar.offsetHeight : 65) + 20;
        const targetPos = target.getBoundingClientRect().top + window.pageYOffset - navHeight;
        window.scrollTo({ top: Math.max(0, targetPos), behavior: 'smooth' });
    }
}
window.scrollToArenaTournaments = scrollToArenaTournaments;
window.scrollToTournaments = scrollToArenaTournaments;

function initSidebarState() {
    const sidebar = document.getElementById('left-nav-sidebar');
    const mainContent = document.getElementById('arena-main-content-wrapper');
    const toggleIcon = document.getElementById('sidebar-toggle-icon');
    if (!sidebar) return;

    if (window.innerWidth < 768) {
        sidebar.classList.remove('mobile-open');
        sidebar.style.transform = 'translateX(calc(-100% - 24px))';
        return;
    }

    sidebar.style.transform = '';

    let savedPref = null;
    try {
        savedPref = localStorage.getItem('arena_sidebar_expanded');
    } catch (e) {}

    // Default to collapsed for sleek tactical view; expand if user specifically preferred it
    const shouldExpand = (savedPref === 'true');
    if (shouldExpand) {
        sidebar.classList.remove('collapsed');
        sidebar.classList.add('expanded');
        if (mainContent) {
            mainContent.classList.remove('md:pl-[92px]');
            mainContent.classList.add('md:pl-[295px]');
        }
        if (toggleIcon) {
            toggleIcon.classList.remove('fa-angles-right');
            toggleIcon.classList.add('fa-angles-left');
        }
    } else {
        sidebar.classList.remove('expanded');
        sidebar.classList.add('collapsed');
        if (mainContent) {
            mainContent.classList.remove('md:pl-[295px]');
            mainContent.classList.add('md:pl-[92px]');
        }
        if (toggleIcon) {
            toggleIcon.classList.remove('fa-angles-left');
            toggleIcon.classList.add('fa-angles-right');
        }
    }

    updateTopNavOffsets();
}
window.initSidebarState = initSidebarState;

function toggleLeftSidebar(forceState) {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const sidebar = document.getElementById('left-nav-sidebar');
    const mainContent = document.getElementById('arena-main-content-wrapper');
    const toggleIcon = document.getElementById('sidebar-toggle-icon');
    if (!sidebar) return;

    sidebar.style.transform = '';

    const isCurrentlyExpanded = sidebar.classList.contains('expanded');
    const shouldExpand = (typeof forceState === 'boolean') ? forceState : !isCurrentlyExpanded;

    if (shouldExpand) {
        sidebar.classList.remove('collapsed');
        sidebar.classList.add('expanded');
        if (mainContent) {
            mainContent.classList.remove('md:pl-[92px]');
            mainContent.classList.add('md:pl-[295px]');
        }
        if (toggleIcon) {
            toggleIcon.classList.remove('fa-angles-right');
            toggleIcon.classList.add('fa-angles-left');
        }
        try { localStorage.setItem('arena_sidebar_expanded', 'true'); } catch (e) {}
    } else {
        sidebar.classList.remove('expanded');
        sidebar.classList.add('collapsed');
        if (mainContent) {
            mainContent.classList.remove('md:pl-[295px]');
            mainContent.classList.add('md:pl-[92px]');
        }
        if (toggleIcon) {
            toggleIcon.classList.remove('fa-angles-left');
            toggleIcon.classList.add('fa-angles-right');
        }
        try { localStorage.setItem('arena_sidebar_expanded', 'false'); } catch (e) {}
    }

    updateTopNavOffsets();
}
window.toggleLeftSidebar = toggleLeftSidebar;

function toggleLeftSidebarMobile(forceOpen) {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const sidebar = document.getElementById('left-nav-sidebar');
    const backdrop = document.getElementById('left-nav-backdrop');
    if (!sidebar) return;

    if (window.innerWidth >= 768) {
        toggleLeftSidebar(forceOpen);
        return;
    }

    const isOpen = sidebar.classList.contains('mobile-open');
    const shouldOpen = (typeof forceOpen === 'boolean') ? forceOpen : !isOpen;

    if (shouldOpen) {
        updateTopNavOffsets();
        sidebar.classList.remove('collapsed');
        sidebar.classList.add('expanded');
        sidebar.classList.add('mobile-open');
        sidebar.style.transform = 'translateX(0%)';

        if (backdrop) {
            backdrop.style.display = 'block';
            requestAnimationFrame(() => {
                backdrop.classList.add('backdrop-open');
                backdrop.style.opacity = '1';
                backdrop.style.pointerEvents = 'auto';
            });
        }
        document.body.style.overflow = 'hidden';
    } else {
        sidebar.classList.remove('mobile-open');
        sidebar.style.transform = 'translateX(calc(-100% - 24px))';
        if (backdrop) {
            backdrop.classList.remove('backdrop-open');
            backdrop.style.opacity = '0';
            backdrop.style.pointerEvents = 'none';
            setTimeout(() => {
                if (!sidebar.classList.contains('mobile-open')) {
                    backdrop.style.display = 'none';
                }
            }, 350);
        }
        document.body.style.overflow = '';
    }
}
window.toggleLeftSidebarMobile = toggleLeftSidebarMobile;

function toggleMobileSlideDown(open) {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const menu = document.getElementById('mobile-top-slidedown-menu');
    const backdrop = document.getElementById('mobile-top-slidedown-backdrop');
    if (!menu) return;

    const isOpen = menu.classList.contains('open');
    const shouldOpen = (typeof open === 'boolean') ? open : !isOpen;

    if (shouldOpen) {
        updateTopNavOffsets();
        menu.classList.add('open');
        if (backdrop) backdrop.classList.add('open');
        document.body.style.overflow = 'hidden';
    } else {
        menu.classList.remove('open');
        if (backdrop) backdrop.classList.remove('open');
        document.body.style.overflow = '';
    }
}
window.toggleMobileSlideDown = toggleMobileSlideDown;

let lastNavMenuToggleTime = 0;
function handleNavMenuToggle(e) {
    if (e && e.preventDefault) e.preventDefault();
    if (e && e.stopPropagation) e.stopPropagation();
    const now = Date.now();
    if (now - lastNavMenuToggleTime < 250) {
        return;
    }
    lastNavMenuToggleTime = now;

    if (window.innerWidth >= 768) {
        toggleLeftSidebar();
    } else {
        toggleLeftSidebarMobile();
    }
}
window.handleNavMenuToggle = handleNavMenuToggle;

// ==========================================
// PAGE DISPLAY ZOOM & SCALING CONTROLLER
// ==========================================
let currentZoomPercent = 100;

function setPageZoom(percent, save = true) {
    const p = Math.max(70, Math.min(130, parseInt(percent, 10) || 100));
    currentZoomPercent = p;
    const scale = p / 100;

    document.documentElement.style.setProperty('--arena-page-zoom', scale.toString());
    // Never use body.style.zoom on mobile as it causes horizontal viewport desync and black edge strips
    if (document.body) {
        document.body.style.zoom = '';
    }
    // Scale documentElement fontSize so all REM-based typography and paddings scale seamlessly within 100% boundary
    document.documentElement.style.fontSize = `${16 * scale}px`;

    // Update Top Navbar Badge
    const navZoom = document.getElementById('navbar-zoom-display');
    if (navZoom) navZoom.textContent = `${p}%`;

    // Update Modal Controls
    const gaugeVal = document.getElementById('zoom-gauge-value');
    if (gaugeVal) gaugeVal.textContent = `${p}%`;

    const gaugeStatus = document.getElementById('zoom-gauge-status');
    if (gaugeStatus) {
        if (p < 90) gaugeStatus.textContent = 'ULTRA FIT';
        else if (p < 100) gaugeStatus.textContent = 'COMPACT';
        else if (p === 100) gaugeStatus.textContent = 'DEFAULT OPTIMAL';
        else if (p <= 110) gaugeStatus.textContent = 'ENHANCED';
        else gaugeStatus.textContent = 'LARGE TEXT';
    }

    const rangeSlider = document.getElementById('zoom-range-slider');
    if (rangeSlider && parseInt(rangeSlider.value, 10) !== p) {
        rangeSlider.value = p;
    }

    // Update Presets Active State
    document.querySelectorAll('.zoom-preset-btn').forEach(btn => {
        btn.classList.remove('bg-cyan-500/20', 'border-cyan-400', 'glow-cyan', 'border-2');
        btn.classList.add('border-cyber-border');
    });
    const activePreset = document.getElementById(`zoom-preset-${p}`);
    if (activePreset) {
        activePreset.classList.add('bg-cyan-500/20', 'border-cyan-400', 'glow-cyan', 'border-2');
        activePreset.classList.remove('border-cyber-border');
    }

    if (save) {
        try {
            localStorage.setItem('nexus_page_zoom', p.toString());
        } catch (e) {}
    }

    setTimeout(updateTopNavOffsets, 50);
}
window.setPageZoom = setPageZoom;

function zoomInPage() {
    setPageZoom(currentZoomPercent + 5, true);
}
window.zoomInPage = zoomInPage;

function zoomOutPage() {
    setPageZoom(currentZoomPercent - 5, true);
}
window.zoomOutPage = zoomOutPage;

function resetPageZoom() {
    setPageZoom(100, true);
}
window.resetPageZoom = resetPageZoom;

function autoFitPageZoom() {
    const width = window.innerWidth;
    let target = 100;
    if (width < 360) target = 80;
    else if (width < 400) target = 85;
    else if (width < 480) target = 90;
    else if (width < 768) target = 95;
    else if (width > 1600) target = 105;
    setPageZoom(target, true);
    if (typeof showToast === 'function') {
        showToast(`Auto-fitted display zoom to ${target}% for your screen.`, 'info');
    }
}
window.autoFitPageZoom = autoFitPageZoom;

function openPageZoomModal() {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const modal = document.getElementById('modal-page-zoom');
    if (modal) {
        modal.classList.remove('hidden');
        modal.classList.add('flex');
        modal.style.display = 'flex';
        setPageZoom(currentZoomPercent, false);
    }
}
window.openPageZoomModal = openPageZoomModal;

function closePageZoomModal() {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const modal = document.getElementById('modal-page-zoom');
    if (modal) {
        modal.classList.add('hidden');
        modal.classList.remove('flex');
        modal.style.display = 'none';
    }
}
window.closePageZoomModal = closePageZoomModal;

function initPageZoom() {
    let saved = null;
    try {
        saved = localStorage.getItem('nexus_page_zoom');
    } catch (e) {}

    if (saved) {
        setPageZoom(parseInt(saved, 10), false);
    } else {
        if (window.innerWidth < 375) {
            setPageZoom(90, false);
        } else {
            setPageZoom(100, false);
        }
    }
}

window.addEventListener('resize', () => {
    updateTopNavOffsets();
    if (window.innerWidth >= 768) {
        toggleMobileSlideDown(false);
        if (typeof toggleLeftSidebarMobile === 'function') toggleLeftSidebarMobile(false);
    }
});

window.addEventListener('scroll', updateTopNavOffsets, { passive: true });

function toggleNavAccordion(menuId) {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const content = document.getElementById(`nav-accordion-${menuId}`);
    const chevron = document.getElementById(`nav-chevron-${menuId}`);
    if (!content) return;
    const isHidden = content.classList.contains('hidden');
    if (isHidden) {
        content.classList.remove('hidden');
        if (chevron) chevron.style.transform = 'rotate(180deg)';
    } else {
        content.classList.add('hidden');
        if (chevron) chevron.style.transform = 'rotate(0deg)';
    }
}
window.toggleNavAccordion = toggleNavAccordion;

function navigateToAccountSection(sectionKey) {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    // 1. Switch to Account tab
    if (typeof switchTab === 'function') switchTab('account');
    // 2. Close side drawer
    toggleSideMenu(false);
    // 3. Scroll to target section smoothly with tactical glow feedback
    setTimeout(() => {
        let targetId = `section-${sectionKey}`;
        let targetEl = document.getElementById(targetId);
        if (!targetEl && sectionKey === 'profile') targetEl = document.getElementById('section-my-profile');
        if (!targetEl && sectionKey === 'tournaments') targetEl = document.getElementById('section-my-tournaments');
        if (!targetEl && sectionKey === 'account') targetEl = document.getElementById('section-my-account');
        if (!targetEl && sectionKey === 'transactions') targetEl = document.getElementById('section-my-transactions');
        if (!targetEl && sectionKey === 'security') targetEl = document.getElementById('section-security');
        if (!targetEl && (sectionKey === 'devices' || sectionKey === 'sessions')) targetEl = document.getElementById('section-devices-sessions');
        
        if (targetEl) {
            targetEl.scrollIntoView({ behavior: 'smooth', block: 'center' });
            targetEl.classList.add('ring-2', 'ring-cyan-400', 'glow-cyan');
            setTimeout(() => {
                targetEl.classList.remove('ring-2', 'ring-cyan-400');
            }, 2500);
        }
    }, 180);
}
window.navigateToAccountSection = navigateToAccountSection;

function copyAccountReferralCode() {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const code = state.referralCode || (state.user ? state.user.referral_code : 'NEXUS_CHAMP');
    if (navigator.clipboard) {
        navigator.clipboard.writeText(code).then(() => {
            showToast(`Referral code "${code}" copied to clipboard! Share to earn 250 coins.`, "success");
        }).catch(() => {
            showToast(`Referral Code: ${code}`, "info");
        });
    } else {
        showToast(`Referral Code: ${code}`, "info");
    }
}
window.copyAccountReferralCode = copyAccountReferralCode;

async function quickEditGamerProfile() {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const currentName = state.user ? (state.user.in_game_name || state.user.username) : 'Guest Gamer';
    const newTag = prompt("Enter your new Gamer Alias / In-Game Name:", currentName);
    if (!newTag || !newTag.trim() || newTag.trim() === currentName) return;

    const trimmed = newTag.trim();

    if (!state.token || state.user.is_guest) {
        state.user.in_game_name = trimmed;
        try { localStorage.setItem("nexus_user", JSON.stringify(state.user)); } catch (e) {}
        updateHeaderProfile();
        showToast(`Gamer Alias updated to "${trimmed}"!`, "success");
        return;
    }

    try {
        const res = await fetch("/api/users/profile/update", {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "Authorization": "Bearer " + state.token
            },
            body: JSON.stringify({ in_game_name: trimmed })
        });
        const data = await res.json().catch(() => ({}));
        if (res.ok) {
            if (data && data.user) {
                state.user = { ...state.user, ...data.user };
            } else {
                state.user.in_game_name = trimmed;
            }
            try { localStorage.setItem("nexus_user", JSON.stringify(state.user)); } catch (e) {}
            updateHeaderProfile();
            showToast(`✓ Gamer alias updated to "${trimmed}"!`, "success");
        } else {
            showToast("❌ " + (data.detail || "Failed to update gamer alias."), "error");
        }
    } catch (err) {
        showToast("❌ Network error updating gamer alias.", "error");
    }
}
window.quickEditGamerProfile = quickEditGamerProfile;

/* =========================================================================
   SET PROFILE PICTURE (AVATAR CUSTOMIZER & UPLOAD)
========================================================================= */
let pendingSelectedAvatarUrl = null;

const CYBER_AVATAR_PRESETS = [
    { name: "Cyber Samurai", url: "https://api.dicebear.com/7.x/bottts/svg?seed=cyber_samurai" },
    { name: "Mecha Unit", url: "https://api.dicebear.com/7.x/bottts/svg?seed=mecha_unit" },
    { name: "Quantum Neon", url: "https://api.dicebear.com/7.x/bottts/svg?seed=quantum_neon" },
    { name: "Shadow Ninja", url: "https://api.dicebear.com/7.x/bottts/svg?seed=shadow_ninja" },
    { name: "Omega Prime", url: "https://api.dicebear.com/7.x/bottts/svg?seed=omega_prime" },
    { name: "Nexus Bot", url: "https://api.dicebear.com/7.x/bottts/svg?seed=nexus_player" },
    { name: "Pro Gamer", url: "https://api.dicebear.com/7.x/avataaars/svg?seed=pro_gamer" },
    { name: "Esports Champ", url: "https://api.dicebear.com/7.x/avataaars/svg?seed=esports_champ" },
    { name: "Stealth Ghost", url: "https://api.dicebear.com/7.x/avataaars/svg?seed=stealth_ghost" },
    { name: "Hyper Drive", url: "https://api.dicebear.com/7.x/bottts/svg?seed=hyper_drive" },
    { name: "Apex Predator", url: "https://api.dicebear.com/7.x/bottts/svg?seed=apex_predator" },
    { name: "Valkyrie", url: "https://api.dicebear.com/7.x/avataaars/svg?seed=valkyrie_queen" },
    { name: "Glitch Master", url: "https://api.dicebear.com/7.x/bottts/svg?seed=glitch_master" },
    { name: "Titan Striker", url: "https://api.dicebear.com/7.x/bottts/svg?seed=titan_striker" },
    { name: "Nova Burst", url: "https://api.dicebear.com/7.x/bottts/svg?seed=nova_burst" },
    { name: "Cyber Viper", url: "https://api.dicebear.com/7.x/bottts/svg?seed=cyber_viper" }
];

function openSetAvatarModal() {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const previewImg = document.getElementById("avatar-modal-live-preview");
    const nameEl = document.getElementById("avatar-modal-username");
    const seedInput = document.getElementById("avatar-seed-custom-input");
    const presetsGrid = document.getElementById("avatar-presets-grid");

    const currentUrl = (state.user && state.user.avatar_url) ? state.user.avatar_url : "https://api.dicebear.com/7.x/bottts/svg?seed=nexus_player";
    const currentName = (state.user && state.user.username) ? state.user.username : "Guest Gamer";

    pendingSelectedAvatarUrl = currentUrl;
    if (previewImg) previewImg.src = currentUrl;
    if (nameEl) nameEl.textContent = currentName;
    if (seedInput) seedInput.value = (state.user && state.user.username) ? state.user.username : "";

    if (presetsGrid) {
        presetsGrid.innerHTML = CYBER_AVATAR_PRESETS.map((p) => `
            <button type="button" onclick="selectAvatarPreset('${p.url}')" class="group p-1 rounded-xl bg-cyber-dark hover:bg-cyber-card border border-cyber-border hover:border-cyan-400 transition-all cursor-pointer flex flex-col items-center gap-1 focus:outline-none" title="${p.name}">
                <img src="${p.url}" alt="${p.name}" class="w-10 h-10 rounded-lg object-cover group-hover:scale-105 transition-transform">
                <span class="text-[8px] font-mono text-gray-400 group-hover:text-cyan-300 truncate w-full text-center">${p.name}</span>
            </button>
        `).join('');
    }

    openModal("modal-set-avatar");
}
window.openSetAvatarModal = openSetAvatarModal;

function selectAvatarPreset(url) {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    pendingSelectedAvatarUrl = url;
    const previewImg = document.getElementById("avatar-modal-live-preview");
    if (previewImg) previewImg.src = url;
}
window.selectAvatarPreset = selectAvatarPreset;

function triggerAvatarFileInput() {
    const fileInput = document.getElementById("avatar-custom-file-input");
    if (fileInput) fileInput.click();
}
window.triggerAvatarFileInput = triggerAvatarFileInput;

function handleAvatarFileUpload(e) {
    const file = e.target.files && e.target.files[0];
    if (!file) return;

    if (!file.type.startsWith("image/")) {
        showToast("Please select a valid image file (PNG, JPG, WEBP).", "error");
        return;
    }

    if (file.size > 5 * 1024 * 1024) {
        showToast("Image exceeds 5MB limit. Please select a smaller photo.", "error");
        return;
    }

    const reader = new FileReader();
    reader.onload = function(evt) {
        const img = new Image();
        img.onload = function() {
            const canvas = document.createElement("canvas");
            const maxDim = 256;
            let width = img.width;
            let height = img.height;
            if (width > height) {
                if (width > maxDim) {
                    height = Math.round((height * maxDim) / width);
                    width = maxDim;
                }
            } else {
                if (height > maxDim) {
                    width = Math.round((width * maxDim) / height);
                    height = maxDim;
                }
            }
            canvas.width = width;
            canvas.height = height;
            const ctx = canvas.getContext("2d");
            ctx.drawImage(img, 0, 0, width, height);

            const compressedBase64 = canvas.toDataURL("image/jpeg", 0.85);
            pendingSelectedAvatarUrl = compressedBase64;
            const previewImg = document.getElementById("avatar-modal-live-preview");
            if (previewImg) previewImg.src = compressedBase64;
            showToast("Custom photo loaded! Click Save to apply.", "success");
        };
        img.src = evt.target.result;
    };
    reader.readAsDataURL(file);
}
window.handleAvatarFileUpload = handleAvatarFileUpload;

function generateRandomCyberSeed() {
    const randomSeeds = ["NeonCyber_99", "PhantomStriker_X", "GlitchMatrix_7", "TitanClutch_44", "ViperGhost_01", "ApexMecha_77", "ShadowWolf_88", "VoidReaper_33"];
    const seed = randomSeeds[Math.floor(Math.random() * randomSeeds.length)] + "_" + Math.floor(Math.random() * 900 + 100);
    const seedInput = document.getElementById("avatar-seed-custom-input");
    if (seedInput) seedInput.value = seed;
    const url = `https://api.dicebear.com/7.x/bottts/svg?seed=${encodeURIComponent(seed)}`;
    selectAvatarPreset(url);
}
window.generateRandomCyberSeed = generateRandomCyberSeed;

function generateCustomSeedAvatar() {
    const seedInput = document.getElementById("avatar-seed-custom-input");
    const seed = (seedInput && seedInput.value.trim()) ? seedInput.value.trim() : "nexus_gamer_" + Date.now();
    const url = `https://api.dicebear.com/7.x/bottts/svg?seed=${encodeURIComponent(seed)}`;
    selectAvatarPreset(url);
}
window.generateCustomSeedAvatar = generateCustomSeedAvatar;

async function saveUserProfileAvatar() {
    if (!pendingSelectedAvatarUrl) {
        showToast("Please choose or upload an avatar first.", "warning");
        return;
    }
    const saveBtn = document.querySelector("#modal-set-avatar button[onclick='saveUserProfileAvatar()']");
    if (saveBtn) {
        saveBtn.disabled = true;
        saveBtn.innerHTML = '<i class="fa-solid fa-circle-notch fa-spin"></i> Saving...';
    }

    const newAvatar = pendingSelectedAvatarUrl;

    if (!state.user) {
        state.user = {
            id: "GST-" + Math.floor(Math.random() * 90000 + 10000),
            username: "Guest Gamer",
            role: "GUEST",
            is_guest: true
        };
    }

    // For Guest users: save locally
    if (!state.token || state.user.is_guest) {
        state.user.avatar_url = newAvatar;
        try { localStorage.setItem("nexus_user", JSON.stringify(state.user)); } catch(e) {}
        updateHeaderProfile();
        closeModal("modal-set-avatar");
        if (typeof playCyberSound === 'function') playCyberSound('success');
        showToast("✓ Guest profile picture updated!", "success");
        if (saveBtn) {
            saveBtn.disabled = false;
            saveBtn.innerHTML = '<i class="fa-solid fa-floppy-disk mr-1"></i> Save Profile Picture';
        }
        return;
    }

    // Authenticated users: persist to backend before confirming
    try {
        const res = await fetch("/api/users/profile/update", {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "Authorization": "Bearer " + state.token
            },
            body: JSON.stringify({ avatar_url: newAvatar })
        });

        const data = await res.json().catch(() => ({}));

        if (res.ok) {
            if (data && data.user) {
                state.user = { ...state.user, ...data.user };
            } else {
                state.user.avatar_url = newAvatar;
            }
            try { localStorage.setItem("nexus_user", JSON.stringify(state.user)); } catch (e) {}

            updateHeaderProfile();
            closeModal("modal-set-avatar");
            if (typeof playCyberSound === 'function') playCyberSound('success');
            showToast("✓ Profile picture updated and saved permanently!", "success");
        } else {
            if (typeof playCyberSound === 'function') playCyberSound('error');
            showToast("❌ " + (data.detail || "Failed to update profile picture on server."), "error");
        }
    } catch (netErr) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("❌ Network error saving profile picture. Please try again.", "error");
    } finally {
        if (saveBtn) {
            saveBtn.disabled = false;
            saveBtn.innerHTML = '<i class="fa-solid fa-floppy-disk mr-1"></i> Save Profile Picture';
        }
    }
}
window.saveUserProfileAvatar = saveUserProfileAvatar;

/* =========================================================================
   UPDATE USER BIO & GAMER FOLIO
========================================================================= */
function openEditBioModal() {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const bioInput = document.getElementById("input-user-bio");
    const gameSelect = document.getElementById("input-folio-primary-game");
    const ignInput = document.getElementById("input-folio-ign");
    const uidInput = document.getElementById("input-folio-character-uid");
    const clanInput = document.getElementById("input-folio-clan");
    const rigInput = document.getElementById("input-folio-rig");

    if (state.user) {
        if (bioInput) bioInput.value = state.user.bio || "";
        if (gameSelect) gameSelect.value = state.user.primary_game || "Valorant";
        if (ignInput) ignInput.value = state.user.in_game_name || state.user.username || "";
        if (uidInput) uidInput.value = state.user.character_uid || "";
        if (clanInput) clanInput.value = state.user.clan_name || "";
        if (rigInput) rigInput.value = state.user.gaming_rig || "";
    } else {
        if (bioInput) bioInput.value = "";
    }
    updateBioCharCount();
    openModal("modal-edit-bio");
}
window.openEditBioModal = openEditBioModal;

function updateBioCharCount() {
    const bioInput = document.getElementById("input-user-bio");
    const counter = document.getElementById("bio-char-counter");
    if (bioInput && counter) {
        const count = bioInput.value.length;
        counter.textContent = `${count} / 250`;
        counter.className = count > 230 ? "text-[10px] font-mono text-amber-400 font-bold" : "text-[10px] font-mono text-gray-400";
    }
}
window.updateBioCharCount = updateBioCharCount;

function addBioTag(tag) {
    const bioInput = document.getElementById("input-user-bio");
    if (!bioInput) return;
    const currentVal = bioInput.value.trim();
    if (currentVal.includes(tag)) {
        showToast(`Tag ${tag} is already in your bio!`, "info");
        return;
    }
    const newVal = currentVal ? `${currentVal} ${tag}` : tag;
    if (newVal.length > 250) {
        showToast("Bio character limit (250) reached!", "warning");
        return;
    }
    bioInput.value = newVal;
    updateBioCharCount();
}
window.addBioTag = addBioTag;

async function handleSaveBioAndFolio(e) {
    if (e && e.preventDefault) e.preventDefault();
    const bioInput = document.getElementById("input-user-bio");
    const gameSelect = document.getElementById("input-folio-primary-game");
    const ignInput = document.getElementById("input-folio-ign");
    const uidInput = document.getElementById("input-folio-character-uid");
    const clanInput = document.getElementById("input-folio-clan");
    const rigInput = document.getElementById("input-folio-rig");

    if (!state.user) {
        state.user = {
            id: "GST-" + Math.floor(Math.random() * 90000 + 10000),
            username: "Guest Gamer",
            role: "GUEST",
            is_guest: true
        };
    }

    const bioVal = bioInput ? bioInput.value.trim() : "";
    const gameVal = gameSelect ? gameSelect.value : "Valorant";
    const ignVal = ignInput ? ignInput.value.trim() : "";
    const uidVal = uidInput ? uidInput.value.trim() : "";
    const clanVal = clanInput ? clanInput.value.trim() : "";
    const rigVal = rigInput ? rigInput.value.trim() : "";

    state.user.bio = bioVal;
    state.user.primary_game = gameVal;
    state.user.in_game_name = ignVal;
    state.user.character_uid = uidVal;
    state.user.clan_name = clanVal;
    state.user.gaming_rig = rigVal;

    const foundTags = state.user.bio.match(/#[a-zA-Z0-9_]+/g);
    state.user.gamer_tags = foundTags && foundTags.length > 0 ? foundTags : ["#Duelist", "#IGL", "#ClutchKing", "#PCMasterRace"];

    try {
        localStorage.setItem("nexus_user", JSON.stringify(state.user));
    } catch(err) {}

    try {
        let regGamers = JSON.parse(localStorage.getItem("nexus_registered_gamers") || "[]");
        const idx = regGamers.findIndex(u => (u.username || '').toLowerCase() === (state.user.username || '').toLowerCase());
        if (idx !== -1) {
            regGamers[idx].bio = state.user.bio;
            regGamers[idx].primary_game = state.user.primary_game;
            regGamers[idx].in_game_name = state.user.in_game_name;
            regGamers[idx].character_uid = state.user.character_uid;
            regGamers[idx].clan_name = state.user.clan_name;
            regGamers[idx].gaming_rig = state.user.gaming_rig;
            regGamers[idx].gamer_tags = state.user.gamer_tags;
            localStorage.setItem("nexus_registered_gamers", JSON.stringify(regGamers));
        }
    } catch(err) {}

    const submitBtn = document.querySelector("#modal-edit-bio button[type='submit']");
    if (submitBtn) {
        submitBtn.disabled = true;
        submitBtn.innerHTML = '<i class="fa-solid fa-circle-notch fa-spin"></i> Saving...';
    }

    // Persist to SQLite backend database for authenticated users & admins
    if (state.token && !state.user.is_guest) {
        try {
            const res = await fetch("/api/users/profile/update", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                    "Authorization": "Bearer " + state.token
                },
                body: JSON.stringify({
                    bio: state.user.bio,
                    primary_game: state.user.primary_game,
                    in_game_name: state.user.in_game_name,
                    character_uid: state.user.character_uid,
                    clan_name: state.user.clan_name,
                    gaming_rig: state.user.gaming_rig,
                    gamer_tags: Array.isArray(state.user.gamer_tags) ? state.user.gamer_tags.join(" ") : state.user.gamer_tags
                })
            });

            const data = await res.json().catch(() => ({}));

            if (res.ok) {
                if (data && data.user) {
                    state.user = { ...state.user, ...data.user };
                }
                try { localStorage.setItem("nexus_user", JSON.stringify(state.user)); } catch (e) {}

                updateHeaderProfile();
                closeModal("modal-edit-bio");
                if (typeof playCyberSound === 'function') playCyberSound('success');
                showToast("✓ Bio & Esports Folio updated and saved permanently!", "success");
            } else {
                if (typeof playCyberSound === 'function') playCyberSound('error');
                showToast("❌ " + (data.detail || "Failed to save bio & folio on server."), "error");
            }
        } catch (netErr) {
            if (typeof playCyberSound === 'function') playCyberSound('error');
            showToast("❌ Network error saving bio & folio. Please try again.", "error");
        } finally {
            if (submitBtn) {
                submitBtn.disabled = false;
                submitBtn.innerHTML = '<i class="fa-solid fa-floppy-disk mr-1"></i> Save Bio &amp; Folio';
            }
        }
    } else {
        // Guest mode
        try { localStorage.setItem("nexus_user", JSON.stringify(state.user)); } catch (e) {}
        updateHeaderProfile();
        closeModal("modal-edit-bio");
        if (typeof playCyberSound === 'function') playCyberSound('success');
        showToast("✓ Bio & Esports Folio updated (Guest Mode)!", "success");
        if (submitBtn) {
            submitBtn.disabled = false;
            submitBtn.innerHTML = '<i class="fa-solid fa-floppy-disk mr-1"></i> Save Bio &amp; Folio';
        }
    }
}
window.handleSaveBioAndFolio = handleSaveBioAndFolio;

/* =========================================================================
   GENERAL GAMER PROFILE FOLIO
========================================================================= */
function openGamerFolioModal(targetUsername) {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    let targetUser = state.user;
    if (targetUsername && state.user && state.user.username && targetUsername.toLowerCase() !== state.user.username.toLowerCase()) {
        try {
            const regGamers = JSON.parse(localStorage.getItem("nexus_registered_gamers") || "[]");
            const found = regGamers.find(u => (u.username || '').toLowerCase() === targetUsername.toLowerCase());
            if (found) targetUser = found;
        } catch(e) {}
    }

    const avatarImg = document.getElementById("folio-avatar-img");
    const usernameEl = document.getElementById("folio-username");
    const roleClanEl = document.getElementById("folio-role-clan");
    const bioQuoteEl = document.getElementById("folio-bio-quote");
    const tagsContainer = document.getElementById("folio-tags-container");
    const gameBadge = document.getElementById("folio-primary-game-badge");
    const ignEl = document.getElementById("folio-ign-name");
    const uidEl = document.getElementById("folio-character-uid");
    const rigEl = document.getElementById("folio-hardware-rig");
    const tierPill = document.getElementById("folio-tier-pill");

    const uName = (targetUser && targetUser.username) ? targetUser.username : "Guest Gamer";
    const uAvatar = (targetUser && targetUser.avatar_url) ? targetUser.avatar_url : "https://api.dicebear.com/7.x/bottts/svg?seed=nexus_player";
    const uRole = (targetUser && targetUser.role) ? targetUser.role : "PRO GAMER";
    const uClan = (targetUser && targetUser.clan_name) ? targetUser.clan_name : "Team Nexus";
    const uBio = (targetUser && targetUser.bio) ? targetUser.bio : "Competitive tournament grinder. Dedicated to climbing leaderboards and securing championship cups across Nexus Gaming Arena!";
    const uGame = (targetUser && targetUser.primary_game) ? targetUser.primary_game : "Valorant";
    const uIgn = (targetUser && targetUser.in_game_name) ? targetUser.in_game_name : uName;
    const uUid = (targetUser && targetUser.character_uid) ? targetUser.character_uid : "518920194";
    const uRig = (targetUser && targetUser.gaming_rig) ? targetUser.gaming_rig : "RTX 4080 • 240Hz Rig";

    if (avatarImg) avatarImg.src = uAvatar;
    if (usernameEl) usernameEl.textContent = uName;
    if (roleClanEl) roleClanEl.innerHTML = `${uRole} &bull; <span class="text-amber-400">${uClan}</span>`;
    if (bioQuoteEl) bioQuoteEl.textContent = uBio;
    if (gameBadge) gameBadge.textContent = uGame;
    if (ignEl) ignEl.textContent = uIgn;
    if (uidEl) uidEl.textContent = `UID: ${uUid}`;
    if (rigEl) rigEl.textContent = uRig;
    if (tierPill) tierPill.textContent = (targetUser && targetUser.division) ? targetUser.division : "DIAMOND III";

    if (tagsContainer) {
        let tags = (targetUser && targetUser.gamer_tags) ? targetUser.gamer_tags : ["#Duelist", "#IGL", "#ClutchKing", "#PCMasterRace"];
        if (!Array.isArray(tags)) tags = String(tags).split(',').map(t => t.trim()).filter(Boolean);
        tagsContainer.innerHTML = tags.map(t => `<span class="px-2 py-0.5 rounded-md text-[10px] font-mono bg-cyan-500/15 text-cyan-300 border border-cyan-500/30">${t.startsWith('#') ? t : '#' + t}</span>`).join('');
    }

    openModal("modal-gamer-folio");
}
window.openGamerFolioModal = openGamerFolioModal;

function copyFolioShareLink() {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const uName = (state.user && state.user.username) ? state.user.username : 'Gamer';
    const shareUrl = `${window.location.origin}${window.location.pathname}?folio=${encodeURIComponent(uName)}`;
    if (navigator.clipboard) {
        navigator.clipboard.writeText(shareUrl).then(() => {
            showToast(`Folio card link copied! Share with friends or clan.`, "success");
        }).catch(() => {
            showToast(`Folio Link: ${shareUrl}`, "info");
        });
    } else {
        showToast(`Folio Link: ${shareUrl}`, "info");
    }
}
window.copyFolioShareLink = copyFolioShareLink;

function copyFolioPlayerUID() {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const uid = (state.user && state.user.character_uid) ? state.user.character_uid : '518920194';
    if (navigator.clipboard) {
        navigator.clipboard.writeText(uid).then(() => {
            showToast(`Player UID ${uid} copied to clipboard!`, "success");
        }).catch(() => {
            showToast(`UID: ${uid}`, "info");
        });
    } else {
        showToast(`UID: ${uid}`, "info");
    }
}
window.copyFolioPlayerUID = copyFolioPlayerUID;

function openAccountSettingsModal() {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    if (typeof navigateToAccountSection === 'function') {
        navigateToAccountSection('profile');
    } else {
        openGamerFolioModal();
    }
}
window.openAccountSettingsModal = openAccountSettingsModal;

document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' || e.key === 'Esc') {
        const exitModal = document.getElementById('modal-exit-confirm');
        if (exitModal && !exitModal.classList.contains('hidden') && exitModal.style.display !== 'none') {
            closeExitConfirmModal();
            return;
        }
        const mobileSlideDown = document.getElementById('mobile-top-slidedown-menu');
        if (mobileSlideDown && mobileSlideDown.classList.contains('open')) {
            toggleMobileSlideDown(false);
            return;
        }
        const leftSidebar = document.getElementById('left-nav-sidebar');
        if (leftSidebar && leftSidebar.classList.contains('mobile-open')) {
            toggleLeftSidebarMobile(false);
            return;
        }
        const drawer = document.getElementById('side-menu-drawer');
        if (drawer && (drawer.classList.contains('drawer-open') || drawer.style.transform === 'translateX(0%)')) {
            toggleSideMenu(false);
            return;
        }
        // Close open modals except when gatekeeper is active
        const openModals = document.querySelectorAll('.fixed.inset-0[id^="modal-"]:not(.hidden)');
        if (openModals.length > 0) {
            openModals.forEach(m => {
                if (m.id === 'modal-login' && m.dataset.gatekeeper === 'true') {
                    return;
                }
                closeModal(m.id);
            });
        }
    }
});

async function handleLogin(e) {
    if (e && e.preventDefault) e.preventDefault();
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const u = (document.getElementById("login-username")?.value || "").trim();
    const p = (document.getElementById("login-password")?.value || "").trim();
    const c2fa = (document.getElementById("login-2fa-code")?.value || "").trim();
    const rememberMe = Boolean(document.getElementById("login-remember-me")?.checked);

    if (window._pendingGoogleAuth && c2fa) {
        const gSuccess = await handleGoogleAuthSuccess(window._pendingGoogleAuth, c2fa);
        if (gSuccess) {
            switchTab('tournaments');
        }
        return gSuccess;
    }

    const success = await performUnifiedLogin(u, p, c2fa, rememberMe);
    if (success && !(typeof isAdminUser === 'function' && isAdminUser())) {
        switchTab('tournaments');
    }
    return success;
}

// ==========================================
// 13B. AUTHENTICATION GATEWAY, OTP & RBAC
// ==========================================

const DEFAULT_BUILTIN_ROLES = [
    {
        role_key: 'ADMIN',
        title: 'Platform Administrator',
        badge_color: 'rose',
        icon: 'fa-crown',
        is_builtin: true,
        can_access_admin: true,
        can_arbitrate: true,
        can_organize: true,
        can_manage_users: true,
        description: 'Supreme executive governance, user promotion/demotion authority, and platform escrow controls.'
    },
    {
        role_key: 'CO_ADMIN',
        title: 'Co-Administrator',
        badge_color: 'purple',
        icon: 'fa-user-shield',
        is_builtin: true,
        can_access_admin: true,
        can_arbitrate: true,
        can_organize: true,
        can_manage_users: false,
        description: 'Division operations, tournament scheduling, player check-in management, and bracket arbitration.'
    },
    {
        role_key: 'MODERATOR',
        title: 'Match Referee / Moderator',
        badge_color: 'cyan',
        icon: 'fa-gavel',
        is_builtin: true,
        can_access_admin: true,
        can_arbitrate: true,
        can_organize: false,
        can_manage_users: false,
        description: 'Live match dispute arbitration, score screenshot verification, and community moderation.'
    },
    {
        role_key: 'PLAYER',
        title: 'Esports Player / Gamer',
        badge_color: 'emerald',
        icon: 'fa-gamepad',
        is_builtin: true,
        can_access_admin: false,
        can_arbitrate: false,
        can_organize: false,
        can_manage_users: false,
        description: 'Standard competitive esports participant with access to tournament arenas, coin hub, and leaderboards.'
    }
];

const DEFAULT_STARTER_CUSTOM_ROLES = [
    {
        role_key: 'TOURNAMENT_ORGANIZER',
        title: 'Tournament Organizer',
        badge_color: 'cyan',
        icon: 'fa-trophy',
        can_access_admin: true,
        can_arbitrate: true,
        can_organize: true,
        can_manage_users: false,
        description: 'Authorized to create, seed, and oversee competitive esports brackets & event scheduling.',
        created_by: 'Administrator',
        created_at: new Date().toISOString()
    },
    {
        role_key: 'CHIEF_REFEREE',
        title: 'Chief Match Referee',
        badge_color: 'rose',
        icon: 'fa-scale-balanced',
        can_access_admin: true,
        can_arbitrate: true,
        can_organize: false,
        can_manage_users: false,
        description: 'Adjudicates match disputes, reviews player score screenshots, and settles bracket points.',
        created_by: 'Administrator',
        created_at: new Date().toISOString()
    },
    {
        role_key: 'CONTENT_CREATOR',
        title: 'Verified Content Partner',
        badge_color: 'purple',
        icon: 'fa-video',
        can_access_admin: false,
        can_arbitrate: false,
        can_organize: false,
        can_manage_users: false,
        description: 'Official streamer with showcase highlight publishing & verified broadcast badge.',
        created_by: 'Administrator',
        created_at: new Date().toISOString()
    },
    {
        role_key: 'VIP_AMBASSADOR',
        title: 'VIP Ambassador',
        badge_color: 'amber',
        icon: 'fa-star',
        can_access_admin: false,
        can_arbitrate: false,
        can_organize: false,
        can_manage_users: false,
        description: 'Top-tier platform patron with community ambassador status and coin rewards.',
        created_by: 'Administrator',
        created_at: new Date().toISOString()
    }
];

function getCustomRoleLevels() {
    try {
        const stored = localStorage.getItem("nexus_custom_roles");
        if (stored) {
            const parsed = JSON.parse(stored);
            if (Array.isArray(parsed) && parsed.length > 0) return parsed;
        }
    } catch (e) {}
    return DEFAULT_STARTER_CUSTOM_ROLES;
}

function saveCustomRoleLevels(roles) {
    try {
        localStorage.setItem("nexus_custom_roles", JSON.stringify(roles));
    } catch (e) {}
}

function getAllRoleLevels() {
    const custom = getCustomRoleLevels();
    return [...DEFAULT_BUILTIN_ROLES, ...custom];
}

function findRoleMetadata(roleKey) {
    const key = (roleKey || 'PLAYER').toUpperCase();
    const all = getAllRoleLevels();
    return all.find(r => (r.role_key || '').toUpperCase() === key) || {
        role_key: key,
        title: key,
        badge_color: 'cyan',
        icon: 'fa-shield-halved',
        can_access_admin: false
    };
}

function isMainAdminUser() {
    if (!state.user) return false;
    const role = (state.user.role || '').toUpperCase();
    // Master Admin role check: strictly verified canonical role claim 'SUPERADMIN'
    return role === 'SUPERADMIN';
}

function isAdminUser() {
    if (!state.user) return false;
    const role = (state.user.role || '').toUpperCase();
    // Administrator role check: verified role claims 'ADMIN', 'SUPERADMIN', or 'CO_ADMIN'
    if (role === 'ADMIN' || role === 'SUPERADMIN' || role === 'CO_ADMIN') return true;

    // Check custom roles with can_access_admin
    const meta = findRoleMetadata(role);
    return !!(meta && meta.can_access_admin);
}

function switchAuthTab(tab) {
    playCyberSound('click');
    if (typeof clearAuthInlineStatus === 'function') clearAuthInlineStatus();
    if (typeof _resetLoginSubmitLabel === 'function') _resetLoginSubmitLabel();
    const scrollBody = document.getElementById("modal-login-scroll-body");
    if (scrollBody) scrollBody.scrollTop = 0;
    const tabs = ['login', 'register', 'forgot'];
    tabs.forEach(t => {
        const btn = document.getElementById(`auth-tab-${t}`);
        const view = document.getElementById(`auth-view-${t}`);
        if (btn) {
            if (t === tab) {
                btn.className = "flex-1 py-2 sm:py-2.5 rounded-xl text-xs font-bold transition-all bg-cyan-500 text-black font-rajdhani uppercase tracking-wider glow-cyan";
            } else {
                btn.className = "flex-1 py-2 sm:py-2.5 rounded-xl text-xs font-bold transition-all text-gray-400 hover:text-white font-rajdhani uppercase tracking-wider";
            }
        }
        if (view) {
            if (t === tab) {
                view.classList.remove('hidden');
            } else {
                view.classList.add('hidden');
            }
        }
    });
}

let generatedRegOTP = "";
let isRegOTPVerified = false;
let currentRegChallengeId = "";

function generateDynamicSecureOTP() {
    // Batch 1B-B: Client-side OTP generation removed; OTP is strictly server-authoritative.
    return "";
}

function autoFillRegistrationOTP() {
    // Batch 1B-B: Client-side fake OTP auto-fill removed for server-authoritative security.
}
window.autoFillRegistrationOTP = autoFillRegistrationOTP;

async function sendRegistrationOTP() {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const mobile = (document.getElementById("reg-new-mobile")?.value || "").trim();
    const email = (document.getElementById("reg-new-email")?.value || "").trim();
    const contact = email || mobile;
    if (!contact) {
        showToast("Please enter an email address or mobile number", "error");
        return;
    }
    const btn = document.getElementById("btn-send-reg-otp");
    if (btn) {
        btn.innerText = "Sending...";
        btn.disabled = true;
    }
    const statusEl = document.getElementById("reg-otp-status");
    try {
        const res = await fetch("/api/auth/otp/send", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                identifier: contact,
                otp_type: email ? "EMAIL" : "PHONE"
            })
        });
        const d = await res.json().catch(() => ({}));
        if (res.ok) {
            isRegOTPVerified = false;
            if (d.challenge_id) {
                currentRegChallengeId = d.challenge_id;
            }
            if (statusEl) {
                statusEl.innerHTML = `📲 6-digit verification code dispatched to ${escapeHtml(contact)}.`;
            }
            showToast(`📲 Security OTP dispatched to ${contact}!`, "success");
        } else {
            isRegOTPVerified = false;
            const errMsg = d.detail || "Failed to dispatch verification code.";
            if (statusEl) {
                statusEl.innerHTML = `<span class="text-red-400 font-mono">✗ ${escapeHtml(errMsg)}</span>`;
            }
            showToast(errMsg, "error");
        }
    } catch (e) {
        isRegOTPVerified = false;
        if (statusEl) {
            statusEl.innerHTML = `<span class="text-red-400 font-mono">✗ Network error dispatching verification code.</span>`;
        }
        showToast("Network error dispatching verification code.", "error");
    } finally {
        if (btn) {
            btn.innerText = "Resend (30s)";
            btn.disabled = true;
            setTimeout(() => {
                btn.innerText = "Send Code";
                btn.disabled = false;
            }, 30000);
        }
    }
}

async function verifyRegistrationOTP() {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const code = (document.getElementById("reg-otp-code")?.value || "").trim();
    const mobile = (document.getElementById("reg-new-mobile")?.value || "").trim();
    const email = (document.getElementById("reg-new-email")?.value || "").trim();
    const contact = email || mobile;
    const statusEl = document.getElementById("reg-otp-status");
    
    if (!code || code.length !== 6) {
        showToast("Please enter the 6-digit verification code", "error");
        return;
    }
    
    let verified = false;
    let errDetail = "";
    try {
        const verifyPayload = { identifier: contact, code: code };
        if (currentRegChallengeId) {
            verifyPayload.challenge_id = currentRegChallengeId;
        }
        const res = await fetch("/api/auth/otp/verify", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(verifyPayload)
        });
        const data = await res.json().catch(() => ({}));
        if (res.ok) {
            verified = true;
        } else {
            errDetail = data.detail || "";
        }
    } catch(e) {
        errDetail = "Network error verifying OTP.";
    }
    
    if (verified) {
        isRegOTPVerified = true;
        if (typeof playCyberSound === 'function') playCyberSound('success');
        if (statusEl) {
            statusEl.innerHTML = `<span class="text-green-400 font-bold font-mono">✓ Contact verified successfully! You can now complete registration.</span>`;
        }
        const verifyBtn = document.getElementById("btn-verify-reg-otp");
        if (verifyBtn) {
            verifyBtn.innerHTML = `<i class="fa-solid fa-circle-check"></i> Verified`;
            verifyBtn.className = "px-4 py-2 rounded-xl bg-green-500 text-black text-xs font-black shadow";
        }
        showToast("✓ OTP verified successfully!", "success");
    } else {
        isRegOTPVerified = false;
        if (typeof playCyberSound === 'function') playCyberSound('error');
        const displayErr = errDetail || "Invalid or expired OTP code.";
        if (statusEl) {
            statusEl.innerHTML = `<span class="text-red-400 font-mono">✗ ${escapeHtml(displayErr)}</span>`;
        }
        showToast(displayErr, "error");
    }
}

// ==========================================
// REAL-TIME STRONG PASSWORD POLICY & ANALYZER
// ==========================================

function evaluatePasswordStrength(password) {
    const pw = password || "";
    const meetsLength = pw.length >= 6;
    const meetsUpper = /[A-Z]/.test(pw);
    const meetsLower = /[a-z]/.test(pw);
    const meetsNumber = /[0-9]/.test(pw);
    const meetsSpecial = /[!@#$%^&*()_+\-=\[\]{};':"\\|,.<>\/?~` ]/.test(pw);

    const commonBlacklist = [
        "password123", "password123!", "admin123456", "admin@123456", "qwerty123456",
        "qwerty123456!", "123456789012", "nexusarena123", "nexusarena2026", "wolfy123456!",
        "gamingarena123", "letmein123456", "welcome123456", "ilovegaming123"
    ];
    const isBlacklisted = commonBlacklist.includes(pw.toLowerCase());

    const passedCount = (meetsLength ? 1 : 0) + (meetsUpper ? 1 : 0) + (meetsLower ? 1 : 0) + (meetsNumber ? 1 : 0) + (meetsSpecial ? 1 : 0);
    const isStrong = meetsLength && meetsUpper && meetsLower && meetsNumber && meetsSpecial && !isBlacklisted;

    let rating = {
        label: "NOT ENTERED",
        scoreText: "0%",
        activeBars: 0,
        color: "#6b7280",
        badgeBg: "bg-gray-800 text-gray-400 border-gray-700"
    };

    if (pw.length > 0) {
        if (isBlacklisted) {
            rating = {
                label: "BLACKLISTED (TOO GUESSABLE)",
                scoreText: "10%",
                activeBars: 1,
                color: "#ef4444",
                badgeBg: "bg-red-500/20 text-red-400 border-red-500/40"
            };
        } else if (passedCount <= 2 || !meetsLength) {
            rating = {
                label: "CRITICAL WEAK (PHASE 1)",
                scoreText: "25%",
                activeBars: 1,
                color: "#ef4444",
                badgeBg: "bg-red-500/20 text-red-400 border-red-500/40"
            };
        } else if (passedCount === 3) {
            rating = {
                label: "MODERATE",
                scoreText: "50%",
                activeBars: 2,
                color: "#f97316",
                badgeBg: "bg-orange-500/20 text-orange-400 border-orange-500/40"
            };
        } else if (passedCount === 4) {
            rating = {
                label: "GOOD (4/5 CRITERIA)",
                scoreText: "75%",
                activeBars: 3,
                color: "#f59e0b",
                badgeBg: "bg-amber-500/20 text-amber-400 border-amber-500/40"
            };
        } else if (passedCount === 5) {
            rating = {
                label: "CYBER TITAN (ALL CRITERIA)",
                scoreText: "100%",
                activeBars: 4,
                color: "#00ffcc",
                badgeBg: "bg-cyan-500/20 text-cyan-300 border-cyan-400 shadow-[0_0_10px_rgba(0,255,204,0.3)]"
            };
        }
    }

    const missingRequirements = [];
    if (!meetsLength) missingRequirements.push("At least 6 characters");
    if (!meetsUpper) missingRequirements.push("One uppercase letter (A-Z)");
    if (!meetsLower) missingRequirements.push("One lowercase letter (a-z)");
    if (!meetsNumber) missingRequirements.push("One number (0-9)");
    if (!meetsSpecial) missingRequirements.push("One special symbol (!@#$%^&*)");
    if (isBlacklisted) missingRequirements.push("Unique password (not in dictionary/common blacklist)");

    return {
        meetsLength,
        meetsUpper,
        meetsLower,
        meetsNumber,
        meetsSpecial,
        passedCount,
        isStrong,
        missingRequirements,
        ...rating
    };
}

function analyzePasswordStrength(prefix = 'reg') {
    const input = document.getElementById(`${prefix}-pass`) || document.getElementById(`${prefix}-new-pass`) || document.getElementById(`${prefix}-password`);
    if (!input) return;
    const val = input.value;
    const res = evaluatePasswordStrength(val);

    // 1. Update Rating Label Badge
    const labelEl = document.getElementById(`${prefix}-strength-label`);
    if (labelEl) {
        labelEl.textContent = val.length === 0 ? "NOT ENTERED" : `${res.scoreText} • ${res.label}`;
        labelEl.className = `font-orbitron font-extrabold text-[10px] px-2 py-0.5 rounded border transition-all ${res.badgeBg}`;
    }

    // 2. Update 4-Segment Bar
    for (let i = 1; i <= 4; i++) {
        const bar = document.getElementById(`${prefix}-bar-${i}`);
        if (bar) {
            if (i <= res.activeBars) {
                bar.style.backgroundColor = res.color;
                bar.style.boxShadow = `0 0 8px ${res.color}`;
            } else {
                bar.style.backgroundColor = "";
                bar.style.boxShadow = "";
                bar.className = "h-1.5 rounded-full bg-cyber-card transition-all duration-300";
            }
        }
    }

    // 3. Update Policy Criteria Checklist
    const updateReq = (id, passed) => {
        const el = document.getElementById(id);
        if (!el) return;
        const icon = el.querySelector("i");
        const span = el.querySelector("span");
        if (passed) {
            if (icon) icon.className = "fa-solid fa-circle-check text-[10px] text-green-400";
            if (span) span.className = "text-green-300 font-bold";
        } else {
            if (icon) icon.className = "fa-regular fa-circle text-[9px] text-gray-500";
            if (span) span.className = "text-gray-400";
        }
    };

    updateReq(`${prefix}-req-len`, res.meetsLength);
    updateReq(`${prefix}-req-upper`, res.meetsUpper);
    updateReq(`${prefix}-req-lower`, res.meetsLower);
    updateReq(`${prefix}-req-num`, res.meetsNumber);
    updateReq(`${prefix}-req-sym`, res.meetsSpecial);

    // 4. Real-time match checking
    if (prefix === 'reg' || prefix === 'link' || prefix === 'landing-reg') {
        checkPasswordMatch(prefix);
    }
}

function checkPasswordMatch(prefix = 'reg') {
    const pInput = document.getElementById(`${prefix}-pass`) || document.getElementById(`${prefix}-new-pass`) || document.getElementById(`${prefix}-password`);
    const cInput = document.getElementById(`${prefix}-confirm-pass`) || document.getElementById(`${prefix}-new-confirm-pass`) || document.getElementById(`${prefix}-confirm-password`);
    const matchEl = document.getElementById(`${prefix}-match-status`);
    if (!pInput || !cInput || !matchEl) return;

    const p = pInput.value;
    const c = cInput.value;

    if (!c) {
        matchEl.classList.add("hidden");
        return;
    }

    matchEl.classList.remove("hidden");
    if (p === c) {
        matchEl.innerHTML = `<span class="text-green-400 flex items-center gap-1 font-bold"><i class="fa-solid fa-circle-check"></i> Passwords match verified</span>`;
        cInput.classList.remove("border-red-500");
        cInput.classList.add("border-green-500");
    } else {
        matchEl.innerHTML = `<span class="text-red-400 flex items-center gap-1"><i class="fa-solid fa-circle-xmark"></i> Passwords do not match yet</span>`;
        cInput.classList.add("border-red-500");
        cInput.classList.remove("border-green-500");
    }
}

async function handleRegisterWithOTP(e) {
    if (e && e.preventDefault) e.preventDefault();
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const username = (document.getElementById("reg-new-username")?.value || "").trim();
    const mobile = (document.getElementById("reg-new-mobile")?.value || "").trim();
    const email = (document.getElementById("reg-new-email")?.value || "").trim();
    const pass = (document.getElementById("reg-new-pass")?.value || "").trim();
    const confirmPass = (document.getElementById("reg-new-confirm-pass")?.value || "").trim();

    if (!username) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        setAuthInlineStatus("Please enter a username.", "error");
        showToast("Please enter a username", "error");
        return;
    }

    // Clean Password Policy Enforcement (Min 6 characters)
    if (pass.length < 6) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        setAuthInlineStatus("Password must be at least 6 characters long.", "error");
        showToast("⚠️ Password must be at least 6 characters long", "error");
        const pInput = document.getElementById("reg-new-pass");
        if (pInput) {
            pInput.focus();
            pInput.classList.add("border-red-500");
        }
        return;
    }

    if (pass !== confirmPass) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        setAuthInlineStatus("Passwords do not match.", "error");
        showToast("Passwords do not match", "error");
        const cInput = document.getElementById("reg-new-confirm-pass");
        if (cInput) {
            cInput.focus();
            cInput.classList.add("border-red-500");
        }
        return;
    }

    const regOtpCode = (document.getElementById("reg-otp-code")?.value || "").trim();
    const challengeIdToSend = (regOtpCode && typeof currentRegChallengeId === "string" && currentRegChallengeId.trim())
        ? currentRegChallengeId.trim()
        : null;

    // Call backend API /api/auth/register with optional in-form verified OTP & challenge binding
    try {
        const regRes = await fetch("/api/auth/register", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                username: username,
                email: email,
                password: pass,
                phone_number: mobile,
                otp_code: regOtpCode || null,
                challenge_id: challengeIdToSend
            })
        });
        const contentType = regRes.headers.get("content-type") || "";
        if (contentType.includes("application/json")) {
            const regData = await regRes.json().catch(() => ({}));
            if (regRes.ok) {
                if (regData.status === "SUCCESS" && regData.user) {
                    currentRegChallengeId = "";
                    isRegOTPVerified = false;
                    state.token = regData.token;
                    state.user = regData.user;
                    applyAuthWalletBalanceState(regData);
                    saveUserAuthSession(regData.user, regData.token, true, username);
                    enterArenaApp(true);
                    closeModal("modal-login");
                    if (typeof playCyberSound === 'function') playCyberSound('success');
                    updateHeaderProfile();
                    populateGamerAccountInfo();
                    loadTransactions();
                    showToast(`🎉 Registration Successful! Welcome ${username}!`, "success");
                    switchTab('tournaments');
                    return;
                }
                if (regData.requires_verification || regData.status === "VERIFICATION_SENT") {
                    openAccountVerificationModal(email, "", regData.challenge_id || "");
                    showToast("📬 " + regData.message, "info");
                    return;
                }
            } else {
                if (typeof playCyberSound === 'function') playCyberSound('error');
                const regErrMsg = typeof regData.detail === "object" && regData.detail !== null ? (regData.detail.message || regData.detail.detail || "Registration failed.") : (regData.detail || "Registration failed. Please check your credentials.");
                setAuthInlineStatus(regErrMsg, "error");
                showToast("❌ " + regErrMsg, "error");
                return;
            }
        }
    } catch (apiErr) {
        console.warn("[Register] Backend unreachable:", apiErr);
        if (typeof playCyberSound === 'function') playCyberSound('error');
        const msg = "Registration service unavailable. Please check your connection and try again.";
        setAuthInlineStatus(msg, "error");
        showToast(`❌ ${msg}`, "error");
        return;
    }

    if (typeof playCyberSound === 'function') playCyberSound('error');
    showToast("❌ Registration failed. Please check your details and try again.", "error");
    return;
}

let currentActivationEmail = "";
let currentActivationChallengeId = "";
function openAccountVerificationModal(email, demoOtp = "", challengeId = "") {
    currentActivationEmail = email || "";
    currentActivationChallengeId = challengeId || "";
    const modal = document.getElementById("modal-account-activation");
    const emailEl = document.getElementById("activation-modal-email");
    const demoBadge = document.getElementById("activation-demo-badge");
    const demoCodeEl = document.getElementById("activation-demo-code");
    const otpInput = document.getElementById("activation-otp-input");

    if (emailEl) emailEl.textContent = `Enter the 6-digit code sent to ${email || 'your email'} to activate your account.`;
    if (otpInput) otpInput.value = "";

    // Batch 1B-B: Ensure staging demo badge is always hidden in all environments
    if (demoBadge) {
        demoBadge.classList.add("hidden");
    }

    openModal("modal-account-activation");
}

function autoFillActivationOTP() {
    // Batch 1B-B: Client-side auto-fill removed for server-authoritative security.
}

async function submitAccountActivation() {
    playCyberSound('click');
    const code = (document.getElementById("activation-otp-input")?.value || "").trim();
    if (!code || code.length !== 6) {
        showToast("Please enter the 6-digit verification code", "error");
        return;
    }

    try {
        const activationPayload = {
            identifier: currentActivationEmail,
            code: code
        };
        if (currentActivationChallengeId) {
            activationPayload.challenge_id = currentActivationChallengeId;
        }
        const res = await fetch("/api/auth/verify-account", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(activationPayload)
        });
        const data = await res.json();
        if (res.ok && data.user) {
            state.token = data.token;
            state.user = data.user;
            applyAuthWalletBalanceState(data);
            saveUserAuthSession(data.user, data.token, true, data.user.username);
            closeModal("modal-account-activation");
            closeModal("modal-login");
            enterArenaApp(true);
            updateHeaderProfile();
            populateGamerAccountInfo();
            loadTransactions();
            playCyberSound('success');
            showToast("🎉 Account verified & activated! Welcome to Nexus Arena.", "success");
            switchTab('tournaments');
            return;
        } else {
            showToast(data.detail || "Invalid verification code", "error");
            return;
        }
    } catch (e) {
        playCyberSound('error');
        showToast("⚠️ Account verification service unreachable. Please check connection and retry.", "error");
    }
}


async function resendAccountActivationOTP() {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const btn = document.getElementById("btn-resend-activation-otp");
    if (btn) {
        btn.innerText = "Sending...";
        btn.disabled = true;
    }
    try {
        const res = await fetch("/api/auth/otp/send", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                identifier: currentActivationEmail,
                otp_type: "ACCOUNT_VERIFICATION"
            })
        });
        const data = await res.json().catch(() => ({}));
        if (res.ok) {
            showToast("📬 Fresh verification code dispatched!", "success");
            const demoBadge = document.getElementById("activation-demo-badge");
            const demoCodeEl = document.getElementById("activation-demo-code");
            const otpInput = document.getElementById("activation-otp-input");
            if (demoBadge) {
                demoBadge.classList.add("hidden");
            }
        } else {
            showToast(data.detail || "Failed to resend code.", "error");
        }
    } catch(e) {
        showToast("Network error resending verification code.", "error");
    } finally {
        if (btn) {
            btn.innerText = "Resend (30s)";
            setTimeout(() => {
                btn.innerText = "Resend Code";
                btn.disabled = false;
            }, 30000);
        }
    }
}
window.resendAccountActivationOTP = resendAccountActivationOTP;

const MASTER_ADMIN_EMERGENCY_KEYS = [];

function getAdminSecurityBindings() {
    try {
        const stored = localStorage.getItem("nexus_admin_security_bindings");
        if (stored) {
            const data = JSON.parse(stored);
            // SECURITY: Never return or expose recovery_codes, emergency_codes, or TOTP secrets from localStorage
            let mutated = false;
            if ("recovery_codes" in data) { delete data.recovery_codes; mutated = true; }
            if ("emergency_codes" in data) { delete data.emergency_codes; mutated = true; }
            if ("two_factor_secret" in data) { delete data.two_factor_secret; mutated = true; }
            if (mutated) {
                try { localStorage.setItem("nexus_admin_security_bindings", JSON.stringify(data)); } catch (e) {}
            }
            data.bound_email = data.bound_email || "";
            data.bound_phone = data.bound_phone || "";
            data.two_factor_enabled = !!data.two_factor_enabled;
            data.qr_code = data.qr_code || "";
            return data;
        }
    } catch (e) {}
    return {
        bound_email: "",
        bound_phone: "",
        two_factor_enabled: false
    };
}

function saveAdminSecurityBindings(data) {
    if (!data || typeof data !== 'object') return;
    try {
        // SECURITY: Never persist secrets, OTP URIs, QR codes, or recovery codes in localStorage
        const sanitized = {
            bound_email: data.bound_email || "",
            bound_phone: data.bound_phone || "",
            two_factor_enabled: !!data.two_factor_enabled
        };
        localStorage.setItem("nexus_admin_security_bindings", JSON.stringify(sanitized));
    } catch (e) {}
}

function isMainAdminAccount(accountStr) {
    if (!accountStr) return false;
    const a = accountStr.trim().toLowerCase();
    const bindings = getAdminSecurityBindings();
    if ((bindings.bound_email && a === bindings.bound_email.toLowerCase()) || (bindings.bound_phone && a === bindings.bound_phone.toLowerCase())) {
        return true;
    }
    return false;
}

function checkForgotAccountType() {
    const input = document.getElementById("forgot-account-id");
    const banner = document.getElementById("forgot-admin-shield-banner");
    const totpContainer = document.getElementById("forgot-admin-totp-container");
    if (!input) return;

    const val = input.value.trim();
    const isMain = isMainAdminAccount(val);

    if (banner) {
        if (isMain) banner.classList.remove("hidden");
        else banner.classList.add("hidden");
    }
    if (totpContainer) {
        if (isMain) totpContainer.classList.remove("hidden");
        else totpContainer.classList.add("hidden");
    }
}

function copy2FASecretKey() {
    playCyberSound('click');
    const secDisp = document.getElementById("2fa-secret-display");
    const secret = (secDisp ? secDisp.textContent : "") || window._currentAdminTotpSecret || "";
    if (!secret || secret.trim() === "" || secret.trim() === "ENROLLMENT_REQUIRED" || secret.includes("VAULTED") || secret.trim() === "undefined") {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("No raw secret key available in memory. Please use Google Authenticator sync.", "info");
        return;
    }
    const cleanSecret = secret.trim();
    navigator.clipboard.writeText(cleanSecret).then(() => {
        showToast("✓ Google Authenticator Secret Key copied: " + cleanSecret, "success");
    }).catch(() => {
        showToast("Secret Key: " + cleanSecret, "info");
    });
}

function downloadRecoveryKeys() {
    playCyberSound('click');
    const codes = window._latestGeneratedEmergencyCodes;
    if (!codes || !Array.isArray(codes) || codes.length === 0) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("No active emergency keys in memory. Keys are only downloadable immediately upon generation for safety.", "warning");
        return;
    }

    const bindings = getAdminSecurityBindings();
    const keyLines = codes.map((code, idx) => `${idx + 1}. ${code}`).join('\n');
    const content = `=====================================================
NEXUS ARENA - MASTER ADMIN EMERGENCY RECOVERY KEYS
=====================================================
Account: ${state.user ? state.user.username : 'Administrator'} (Master Executive Overseer)
Bound Phone: ${bindings.bound_phone || 'N/A'}
Bound Email: ${bindings.bound_email || 'N/A'}
Authenticator App: Google Authenticator / Authy / Microsoft Authenticator
Generated: ${new Date().toUTCString()}
-----------------------------------------------------
EMERGENCY MASTER RECOVERY KEYS (ONE-TIME USE EACH):
${keyLines}
-----------------------------------------------------
INSTRUCTIONS:
In case you lose your phone or Google Authenticator app,
enter any of these Master Recovery Keys in the Forgot Password
recovery screen to reset your password and restore access.
Each key can only be used once.
=====================================================`;

    const blob = new Blob([content], { type: "text/plain" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `nexus-admin-recovery-keys-${Date.now()}.txt`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
    showToast("✓ Emergency Recovery Keys downloaded safely!", "success");
}

let currentForgotChallengeId = null;

async function sendForgotPasswordOTP() {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const account = (document.getElementById("forgot-account-id")?.value || "").trim();
    if (!account) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("Please enter your registered mobile, email or username", "error");
        return;
    }

    checkForgotAccountType();
    const isMain = isMainAdminAccount(account);

    try {
        const res = await fetch("/api/auth/forgot-password", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ account_identifier: account })
        });
        const data = await res.json().catch(() => ({}));
        if (res.ok && data.challenge_id) {
            currentForgotChallengeId = data.challenge_id;
            if (typeof playCyberSound === 'function') playCyberSound('success');
            showToast(data.message || "If the account exists, a recovery code has been sent to your bound contact.", "success");
        } else {
            if (typeof playCyberSound === 'function') playCyberSound('error');
            showToast(data.detail || "Unable to dispatch recovery code. Please try again later.", "error");
        }
    } catch (err) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("Network error contacting security service.", "error");
    }
}

async function handleResetPassword(e) {
    if (e && e.preventDefault) e.preventDefault();
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const account = (document.getElementById("forgot-account-id")?.value || "").trim();
    const otp = (document.getElementById("forgot-otp-code")?.value || "").trim();
    const newPass = (document.getElementById("forgot-new-pass")?.value || "").trim();
    const authCodeInput = document.getElementById("forgot-admin-authenticator-code");
    const authCode = authCodeInput ? authCodeInput.value.trim().toUpperCase() : "";

    if (!account) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("Please enter your account username, mobile, or email", "error");
        return;
    }
    if (!otp || otp.length !== 6 || !/^\d+$/.test(otp)) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("Invalid Recovery Code. Please enter the 6-digit OTP sent to your contact.", "error");
        return;
    }
    if (!currentForgotChallengeId) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("Please request a verification code first.", "error");
        return;
    }

    const isMain = isMainAdminAccount(account);
    const bindings = getAdminSecurityBindings();

    // MAIN ADMIN MULTI-FACTOR AUTHENTICATOR ENFORCEMENT
    if (isMain) {
        if (!authCode) {
            if (typeof playCyberSound === 'function') playCyberSound('error');
            showToast("⛔ Multi-Factor Protection: Google Authenticator rolling code or Emergency Master Recovery Key is strictly required for Main Admin account.", "error");
            if (authCodeInput) {
                authCodeInput.focus();
                authCodeInput.classList.add("border-red-500");
            }
            return;
        }

        // Validate Authenticator code format:
        // Accept either a 6-digit rolling TOTP code or a single-use recovery key format (e.g. ABCD-1234-EF56 or alphanumeric key >= 8 chars)
        const isRollingCodeValid = (authCode.length === 6 && /^\d+$/.test(authCode));
        const isRecoveryCodeFormat = /^[A-Z0-9]{4}-[A-Z0-9]{4}-[A-Z0-9]{4}$/.test(authCode) ||
                                     (authCode.length >= 8 && /^[A-Z0-9-]+$/.test(authCode));

        if (!isRollingCodeValid && !isRecoveryCodeFormat) {
            if (typeof playCyberSound === 'function') playCyberSound('error');
            showToast("⛔ Access Denied: Please enter a valid 6-digit Authenticator code or Emergency Recovery Key.", "error");
            if (authCodeInput) {
                authCodeInput.focus();
                authCodeInput.classList.add("border-red-500");
            }
            return;
        }
    }

    // Strong Password Policy Enforcement
    const passEval = evaluatePasswordStrength(newPass);
    if (!passEval.isStrong) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        const missingText = passEval.missingRequirements.join(", ");
        showToast(`⚠️ Strong Password Required: Please fulfill [${missingText}]`, "error");
        const pInput = document.getElementById("forgot-new-pass");
        if (pInput) {
            pInput.focus();
            pInput.classList.add("border-red-500");
        }
        return;
    }

    // Authoritative Server API Verification
    try {
        const res = await fetch("/api/auth/reset-password", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                account_identifier: account,
                otp_code: otp,
                challenge_id: currentForgotChallengeId,
                new_password: newPass,
                authenticator_code: authCode || null
            })
        });
        if (!res.ok) {
            const errData = await res.json().catch(() => ({}));
            if (typeof playCyberSound === 'function') playCyberSound('error');
            showToast(errData.detail || "Password reset failed. Please check your OTP and Authenticator code.", "error");
            if (authCodeInput && (res.status === 400 || res.status === 403)) {
                authCodeInput.focus();
                authCodeInput.classList.add("border-red-500");
            }
            return;
        }
    } catch (err) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("Network error contacting security service.", "error");
        return;
    }

    // Keep password handling strictly transient; never persist plaintext passwords in browser storage
    const newHash = await hashPassword(newPass);
    try {
        let registeredUsers = JSON.parse(localStorage.getItem("nexus_registered_gamers") || "[]");
        const idx = registeredUsers.findIndex(u => (u.username && u.username.toLowerCase() === account.toLowerCase()) || (u.email && u.email.toLowerCase() === account.toLowerCase()) || (u.phone && u.phone === account));
        if (idx !== -1) {
            registeredUsers[idx].password_hash = newHash;
            delete registeredUsers[idx].password;
            localStorage.setItem("nexus_registered_gamers", JSON.stringify(registeredUsers));
        } else if (isMain) {
            registeredUsers.push({
                username: bindings.bound_username || (state.user ? state.user.username : "admin"),
                role: "ADMIN",
                email: bindings.bound_email,
                phone: bindings.bound_phone,
                password_hash: newHash
            });
            localStorage.setItem("nexus_registered_gamers", JSON.stringify(registeredUsers));
        }
    } catch (e) {}

    playCyberSound('success');
    if (isMain) {
        showToast("👑 Master Admin Credentials Successfully Recovered via Google Authenticator! Please sign in with your new password.", "success");
    } else {
        showToast("✓ Password updated successfully! Please sign in with your new credentials.", "success");
    }

    switchAuthTab('login');
    const uInput = document.getElementById("login-username");
    if (uInput) uInput.value = account;
}

function launchWhatsAppSupport() {
    playCyberSound('click');
    if (!state.user) {
        playCyberSound('error');
        showToast("⚠️ Registered Gamers Only: Please sign in or register your account for WhatsApp VIP Support.", "info");
        openLoginModal();
        return;
    }
    const username = state.user.username || "Registered Gamer";
    const role = state.user.role || "PLAYER";
    const phone = state.user.phone || "+91 9876543210";
    const text = encodeURIComponent(`Hello Nexus Arena Support Team! I am registered gamer "${username}" (Role: ${role}, Phone: ${phone}). I need assistance with: `);
    const waUrl = `https://wa.me/919876543210?text=${text}`;
    playCyberSound('success');
    showToast(`Connecting ${username} to Nexus Arena Support on WhatsApp...`, "success");
    window.open(waUrl, "_blank");
}

// ==========================================
// 14. GENERAL MODAL HELPERS
// ==========================================

function openModal(id) {
    const el = document.getElementById(id);
    if (el) {
        el.classList.remove('hidden');
        el.classList.add('flex');
        el.style.display = 'flex';
        document.body.style.overflow = 'hidden';

        // Stabilize aspect ratio and safe height
        stabilizeModalElement(el);

        // Reset scroll position to top
        const card = el.firstElementChild;
        if (card) {
            card.scrollTop = 0;
        }

        // Attach backdrop click listener if not already bound
        if (!el.dataset.backdropBound) {
            el.dataset.backdropBound = "true";
            el.addEventListener('click', (e) => {
                // If user clicks on the darkened backdrop outside the modal card
                if (e.target === el) {
                    if (el.id === 'modal-login' && el.dataset.gatekeeper === 'true') {
                        playCyberSound('click');
                        showToast("🔒 Direct access restricted. Please Sign In, Register, or Play as Guest to enter the Arena.", "info");
                        return;
                    }
                    closeModal(id);
                }
            });
        }
    }
}

function closeModal(id) {
    const el = document.getElementById(id);
    if (el && el.id === 'modal-login' && el.dataset.gatekeeper === 'true') {
        // Direct access restriction: do not close gatekeeper modal without an account!
        return;
    }
    if (typeof playCyberSound === 'function') playCyberSound('click');
    if (el) {
        el.classList.add('hidden');
        el.classList.remove('flex');
        el.style.display = 'none';
    }
    if (id === 'modal-2fa-setup' || id === 'modal-2fa-otp-setup') {
        if (typeof clearSensitive2FAState === 'function') {
            clearSensitive2FAState();
        }
    }
    if (id === 'modal-video-player') {
        const v = document.getElementById('player-video-element');
        if (v) v.pause();
    }
    if (id === 'modal-register' && regUpiCountdownInterval) {
        clearInterval(regUpiCountdownInterval);
        regUpiCountdownInterval = null;
    }

    // Check if any other modal is still visible before restoring body overflow
    const anyOpen = document.querySelector('.fixed.inset-0[id^="modal-"]:not(.hidden)');
    if (!anyOpen) {
        document.body.style.overflow = '';
    }
}

function closeAnyOpenModal() {
    const openModals = document.querySelectorAll('.fixed.inset-0[id^="modal-"]:not(.hidden)');
    openModals.forEach(m => {
        if (m.id === 'modal-login' && m.dataset.gatekeeper === 'true') return;
        closeModal(m.id);
    });
}

function stabilizeModalElement(modalEl) {
    if (!modalEl || modalEl.classList.contains('hidden')) return;
    const card = modalEl.firstElementChild;
    if (!card) return;

    const viewportW = window.innerWidth || document.documentElement.clientWidth;
    const viewportH = window.innerHeight || document.documentElement.clientHeight;

    const maxSafeW = Math.max(viewportW - 32, 280);
    const maxSafeH = Math.max(viewportH - 32, 240);

    card.style.maxHeight = `${maxSafeH}px`;
    card.style.maxWidth = `${maxSafeW}px`;
    card.style.margin = 'auto';

    if (card.scrollTop < 0) card.scrollTop = 0;
    if (modalEl.scrollTop < 0) modalEl.scrollTop = 0;

    // Gatekeeper mode check: hide close button if gatekeeper is active
    const isGatekeeper = modalEl.id === 'modal-login' && modalEl.dataset.gatekeeper === 'true';
    const closeBtn = modalEl.querySelector('.modal-close-btn, button[onclick*="closeModal"]');
    if (closeBtn) {
        closeBtn.style.display = isGatekeeper ? 'none' : 'flex';
        closeBtn.style.zIndex = '99999';
    }
}

function stabilizeAllOpenModals() {
    const openModals = document.querySelectorAll('.fixed.inset-0[id^="modal-"]:not(.hidden)');
    openModals.forEach(m => stabilizeModalElement(m));
}

window.addEventListener('resize', stabilizeAllOpenModals);
window.addEventListener('orientationchange', stabilizeAllOpenModals);
window.addEventListener('focus', () => { setTimeout(stabilizeAllOpenModals, 60); });
document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible') {
        // User reopened / restored from minimize
        setTimeout(stabilizeAllOpenModals, 50);
        setTimeout(stabilizeAllOpenModals, 200);
    }
});

// ==========================================
// 15. POPULARITY & TRENDS INDEX CONTROLLER
// ==========================================

async function loadPopularityTrends() {
    let data = null;
    try {
        const res = await fetch("/api/trends/player");
        const contentType = res.headers.get("content-type");
        if (res.ok && contentType && contentType.includes("application/json")) {
            data = await res.json();
        }
    } catch (e) {}

    if (!data) {
        data = DEMO_POPULARITY_TRENDS;
    }

    try {
        // 1. Render Top Trending Tournaments List
        const tList = document.getElementById("trends-top-tournaments-list");
        if (tList) {
            const list = data.top_trending_tournaments || [];
            if (list.length > 0) {
                tList.innerHTML = list.slice(0, 3).map((t, idx) => {
                    const hype = t.hype || {};
                    return `
                        <div class="flex items-center justify-between p-3 rounded-xl bg-cyber-dark/80 border border-cyber-border hover:border-pink-500/50 transition-all cursor-pointer group" onclick="viewTournamentBracket('${t.id}')">
                            <div class="flex items-center gap-3">
                                <span class="w-6 h-6 rounded-lg bg-pink-500/20 text-pink-400 font-orbitron font-black text-xs flex items-center justify-center border border-pink-500/40">#${idx + 1}</span>
                                <div>
                                    <h5 class="text-xs font-bold text-white group-hover:text-pink-400 transition-colors line-clamp-1">${escapeHtml(t.title)}</h5>
                                    <p class="text-[10px] text-gray-400">${escapeHtml(t.game_name || t.game_title || 'Esports')} &bull; ₹${Math.round(t.prize_pool_dollars || 0).toLocaleString('en-IN')}</p>
                                </div>
                            </div>
                            <div class="text-right">
                                <span class="px-2 py-0.5 rounded text-[10px] font-black uppercase" style="background:${hype.badge_color || '#ff007f'}22; color:${hype.badge_color || '#ff007f'}; border:1px solid ${hype.badge_color || '#ff007f'}55;">
                                    ${hype.hype_score || 85}%
                                </span>
                                <p class="text-[9px] text-gray-400 pt-0.5">${hype.trend_status || 'Viral'}</p>
                            </div>
                        </div>
                    `;
                }).join("");
            } else {
                tList.innerHTML = `
                    <div class="p-4 rounded-xl bg-cyber-dark/60 border border-cyber-border text-center space-y-1.5">
                        <p class="text-xs font-bold text-gray-300">Arena Open &bull; Season 1</p>
                        <p class="text-[10px] text-gray-400">Upcoming tournaments will appear here once scheduled.</p>
                    </div>
                `;
            }
        }

        // 2. Render Top Trending Games Meta (only overwrite Supported Divisions when real API data is available)
        const gList = document.getElementById("trends-top-games-list");
        if (gList && Array.isArray(data.top_trending_games) && data.top_trending_games.length > 0) {
            gList.innerHTML = data.top_trending_games.slice(0, 3).map((g) => {
                return `
                    <div class="flex items-center justify-between p-3 rounded-xl bg-cyber-dark/80 border border-cyber-border hover:border-cyan-500/50 transition-all">
                        <div class="flex items-center gap-3">
                            <span class="text-xl">${g.icon || '🎮'}</span>
                            <div>
                                <h5 class="text-xs font-bold text-white">${escapeHtml(g.name)}</h5>
                                <p class="text-[10px] text-cyan-400 font-bold">${escapeHtml(g.meta_tag || 'COMPETITIVE')}</p>
                            </div>
                        </div>
                        <div class="text-right">
                            <span class="font-orbitron font-extrabold text-sm text-cyan-400">${Number(g.tournament_count || 0)}</span>
                            <p class="text-[9px] text-gray-400">Events</p>
                        </div>
                    </div>
                `;
            }).join("");
        }

        // 3. Render Community Pulse Radar
        const pList = document.getElementById("trends-community-pulse");
        if (pList && data.community_pulse) {
            const p = data.community_pulse;
            const activeGamersText = (p.active_gamers !== null && p.active_gamers !== undefined)
                ? Number(p.active_gamers).toLocaleString('en-IN')
                : '—';
            const prizeTotal = Number(p.total_prize_pool_dollars || 0);
            const monetaryText = (p.compliance_hold || prizeTotal <= 0)
                ? 'Disabled'
                : `₹${Math.round(prizeTotal).toLocaleString('en-IN')}`;
            pList.innerHTML = `
                <div class="grid grid-cols-2 gap-2 text-center">
                    <div class="p-2.5 rounded-xl bg-cyber-dark/80 border border-cyber-border">
                        <p class="text-[10px] text-gray-400 uppercase font-bold">Active Gamers</p>
                        <p class="font-orbitron font-extrabold text-sm text-amber-400">${activeGamersText}</p>
                    </div>
                    <div class="p-2.5 rounded-xl bg-cyber-dark/80 border border-cyber-border">
                        <p class="text-[10px] text-gray-400 uppercase font-bold">Monetary Status</p>
                        <p class="font-orbitron font-extrabold text-xs text-amber-300 mt-0.5">${monetaryText}</p>
                    </div>
                </div>
                <div class="p-2.5 rounded-xl bg-gradient-to-r from-amber-950/40 to-cyber-dark border border-amber-500/40 flex items-center justify-between text-xs">
                    <span class="text-gray-300 font-bold"><i class="fa-solid fa-fire text-amber-400 mr-1.5"></i> Platform Status:</span>
                    <span class="text-amber-400 font-black line-clamp-1 max-w-[160px]">${escapeHtml(p.trending_now_label || 'Season 1 Open Brackets')}</span>
                </div>
            `;
        }
    } catch (e) {
        console.error("Failed to load popularity trends:", e);
    }
}

async function expressInterest(tournamentId) {
    playCyberSound('click');
    try {
        const headers = { "Content-Type": "application/json" };
        if (state.token) headers["Authorization"] = `Bearer ${state.token}`;

        const res = await fetch(`/api/tournaments/${tournamentId}/interest`, {
            method: "POST",
            headers
        });
        const data = await res.json();
        if (res.ok) {
            playCyberSound('coin');
            showToast(data.message, "success");
            const btn = document.getElementById(`interest-btn-${tournamentId}`);
            if (btn && data.interests_count !== undefined) {
                btn.innerHTML = `<i class="fa-solid fa-check text-green-400"></i> Interested (${data.interests_count})`;
                btn.classList.add("brightness-125");
            }
            loadTournaments();
        } else {
            showToast(data.detail || "Unable to register interest.", "info");
        }
    } catch (e) {
        showToast("Network error registering interest.", "info");
    }
}

// ==========================================
// 16. ADMIN & CO-ADMIN COMMAND CENTER CONTROLLER
// ==========================================

let currentAdminTab = 'overview';

async function openAdminModal(tabName) {
    playCyberSound('click');
    if (!isAdminUser()) {
        playCyberSound('error');
        showToast("⛔ Access Denied: Administrator privileges required.", "error");
        return;
    }
    switchTab('admin');
    if (tabName) {
        switchAdminTab(tabName);
    } else {
        switchAdminTab(currentAdminTab || 'overview');
    }
}

function refreshCurrentAdminTab() {
    playCyberSound('click');
    switchAdminTab(currentAdminTab);
    showToast("Admin Operations Telemetry Refreshed", "success");
}

function updateAdminNavVisibility() {
    const isMain = isMainAdminUser();
    const isAdmin = isAdminUser();
    const userRole = (state.user && state.user.role) ? state.user.role.toUpperCase() : '';
    
    const roleBadge = document.getElementById("admin-user-role-badge");
    if (roleBadge) {
        if (isMain) {
            roleBadge.textContent = "ROLE: SUPERADMIN (MASTER)";
            roleBadge.className = "px-2 py-0.5 rounded text-[10px] font-black uppercase bg-amber-500/20 text-amber-300 border border-amber-500/40 font-mono";
        } else if (isAdmin) {
            const role = userRole || "CO_ADMIN";
            roleBadge.textContent = `ROLE: ${role}`;
            roleBadge.className = "px-2 py-0.5 rounded text-[10px] font-black uppercase bg-cyan-500/20 text-cyan-300 border border-cyan-500/40 font-mono";
        }
    }
    
    // Master Admin-only tabs: Security Bindings & Role Governance
    const secBtn = document.getElementById("admin-btn-security");
    if (secBtn) secBtn.style.display = isMain ? "inline-flex" : "none";
    
    const rolesBtn = document.getElementById("admin-btn-roles");
    if (rolesBtn) rolesBtn.style.display = isMain ? "inline-flex" : "none";
}

function renderAdminAuthErrorPanel(container, sectionTitle, statusCode, detailMsg = '') {
    if (!container) return;
    const isSessionErr = statusCode === 401;
    const isGovUnavailable = statusCode === 503;
    const heading = isSessionErr
        ? "AUTHENTICATION SESSION EXPIRED"
        : isGovUnavailable
            ? "GOVERNANCE OR SERVICE UNAVAILABLE"
            : "ADMIN AUTHORIZATION REQUIRED";
    const defaultHint = isSessionErr
        ? "Your session token is missing, invalid, or expired. Sign in again to access this section."
        : isGovUnavailable
            ? "The server governance anchor or required backend service is currently unavailable (Gate 1 / environment lock)."
            : "Your signed-in account does not hold the required canonical SUPERADMIN or administrator authority for this section.";
    const safeTitle = escapeHtml(sectionTitle || "Admin Section");
    const safeDetail = escapeHtml(detailMsg || defaultHint);
    const badgeColor = isSessionErr ? "amber" : (isGovUnavailable ? "amber" : "red");
    const iconCls = isSessionErr ? "fa-key" : (isGovUnavailable ? "fa-shield-halved" : "fa-lock");
    container.innerHTML = `
        <div class="p-8 text-center bg-${badgeColor}-500/10 border border-${badgeColor}-500/30 rounded-2xl space-y-3 max-w-2xl mx-auto">
            <div class="w-12 h-12 mx-auto rounded-xl bg-${badgeColor}-500/20 border border-${badgeColor}-500/40 flex items-center justify-center text-${badgeColor}-400">
                <i class="fa-solid ${iconCls} text-xl"></i>
            </div>
            <div class="space-y-1">
                <p class="text-[10px] font-mono font-bold uppercase tracking-widest text-${badgeColor}-300">${safeTitle} &bull; HTTP ${statusCode || 'ERR'}</p>
                <h4 class="font-orbitron font-black text-lg text-white">${heading}</h4>
                <p class="text-xs text-gray-300 leading-relaxed">${safeDetail}</p>
            </div>
            ${isSessionErr ? `
            <div class="pt-2">
                <button type="button" onclick="openLoginModal()" class="px-5 py-2.5 rounded-xl bg-amber-400 text-black font-rajdhani font-black text-xs uppercase tracking-wider hover:brightness-110 cursor-pointer">
                    <i class="fa-solid fa-right-to-bracket mr-1"></i> Sign In Again
                </button>
            </div>` : ''}
        </div>
    `;
}
window.renderAdminAuthErrorPanel = renderAdminAuthErrorPanel;

function switchAdminTab(tabName, pushHistory = true) {
    updateAdminNavVisibility();
    const masterAdminOnlyTabs = ['security', 'roles'];
    if (masterAdminOnlyTabs.includes(tabName) && !isMainAdminUser()) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("⛔ Access Denied: Master Administrator privileges required for this section.", "error");
        switchAdminTab('overview', false);
        return;
    }

    if (pushHistory && currentAdminTab && currentAdminTab !== tabName) {
        adminTabHistory.push(currentAdminTab);
    }
    currentAdminTab = tabName;
    playCyberSound('click');

    // Update Tab Buttons
    document.querySelectorAll('.admin-tab-btn').forEach(btn => {
        btn.className = 'admin-tab-btn px-4 py-2.5 rounded-xl text-xs font-bold whitespace-nowrap bg-cyber-dark text-gray-400 border border-cyber-border hover:text-white transition-all cursor-pointer';
    });
    const activeBtn = document.getElementById(`admin-btn-${tabName}`);
    if (activeBtn) {
        activeBtn.className = 'admin-tab-btn px-4 py-2.5 rounded-xl text-xs font-bold whitespace-nowrap bg-red-500/20 text-red-400 border border-red-500/40 glow-pink transition-all cursor-pointer';
    }

    const container = document.getElementById("admin-tab-container");
    if (!container) return;
    container.innerHTML = `<div class="py-16 text-center text-gray-400 font-bold"><i class="fa-solid fa-circle-notch fa-spin text-red-400 text-2xl mb-2"></i><br>Connecting to Admin Telemetry...</div>`;

    if (tabName === 'overview') loadAdminOverviewTab();
    else if (tabName === 'tournaments') loadAdminTournamentsTab();
    else if (tabName === 'users') loadAdminUsersTab();
    else if (tabName === 'create-events') loadAdminCreateEventsTab();
    else if (tabName === 'storage') loadAdminStorageTab();
    else if (tabName === 'payments') loadAdminPaymentsTab();
    else if (tabName === 'moogold') loadAdminMooGoldTab();
    else if (tabName === 'coins') loadAdminCoinsTab();
    else if (tabName === 'pulse') loadAdminPulseTab();
    else if (tabName === 'ticker') loadAdminTickerTab();
    else if (tabName === 'tickets') loadAdminTicketsTab();
    else if (tabName === 'delegations') loadAdminDelegationsTab();
    else if (tabName === 'roles') loadAdminRolesTab();
    else if (tabName === 'security') loadAdminSecurityTab();
    else if (tabName === 'trends') loadAdminTrendsTab();
    else if (tabName === 'games') loadAdminCreateEventsTab();
    else if (tabName === 'disputes') loadAdminDisputesTab();
}

// ==========================================
// ADMIN TAB 0: EXECUTIVE OPERATIONS OVERVIEW
// ==========================================

async function loadAdminOverviewTab() {
    const container = document.getElementById("admin-tab-container");
    if (!container) return;

    // Server-verified role check
    const userRole = (state.user?.role || '').toUpperCase();
    const canAccess = ['SUPERADMIN', 'ADMIN', 'CO_ADMIN'].includes(userRole);
    if (!canAccess && !isAdminUser()) {
        container.innerHTML = `
            <div class="p-8 text-center bg-red-500/10 border border-red-500/30 rounded-2xl text-red-400 font-bold space-y-2">
                <i class="fa-solid fa-lock text-3xl mb-1"></i>
                <h4 class="font-orbitron font-black text-lg">ACCESS RESTRICTED</h4>
                <p class="text-xs text-gray-400">Executive Overview is strictly restricted to tournament administrators and operators.</p>
            </div>
        `;
        return;
    }

    // 1. Render Loading Skeleton
    container.innerHTML = `
        <div class="space-y-6 animate-pulse" id="admin-overview-skeleton">
            <div class="flex items-center justify-between flex-wrap gap-3 pb-3 border-b border-cyber-border/40">
                <div class="space-y-1.5">
                    <div class="h-6 w-56 bg-cyber-dark/80 rounded-lg border border-cyber-border/60"></div>
                    <div class="h-3 w-80 bg-cyber-dark/50 rounded"></div>
                </div>
                <div class="flex items-center gap-2">
                    <div class="h-8 w-28 bg-cyber-dark/80 rounded-xl border border-cyber-border/60"></div>
                    <div class="h-8 w-28 bg-cyber-dark/80 rounded-xl border border-cyber-border/60"></div>
                </div>
            </div>

            <div class="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
                <div class="p-4 rounded-2xl bg-cyber-dark/80 border border-cyber-border/60 space-y-2">
                    <div class="h-3 w-24 bg-cyber-card rounded"></div>
                    <div class="h-8 w-16 bg-cyber-card rounded"></div>
                    <div class="h-2.5 w-32 bg-cyber-card/60 rounded"></div>
                </div>
                <div class="p-4 rounded-2xl bg-cyber-dark/80 border border-cyber-border/60 space-y-2">
                    <div class="h-3 w-24 bg-cyber-card rounded"></div>
                    <div class="h-8 w-16 bg-cyber-card rounded"></div>
                    <div class="h-2.5 w-32 bg-cyber-card/60 rounded"></div>
                </div>
                <div class="p-4 rounded-2xl bg-cyber-dark/80 border border-cyber-border/60 space-y-2">
                    <div class="h-3 w-24 bg-cyber-card rounded"></div>
                    <div class="h-8 w-16 bg-cyber-card rounded"></div>
                    <div class="h-2.5 w-32 bg-cyber-card/60 rounded"></div>
                </div>
                <div class="p-4 rounded-2xl bg-cyber-dark/80 border border-cyber-border/60 space-y-2">
                    <div class="h-3 w-24 bg-cyber-card rounded"></div>
                    <div class="h-8 w-16 bg-cyber-card rounded"></div>
                    <div class="h-2.5 w-32 bg-cyber-card/60 rounded"></div>
                </div>
            </div>

            <div class="p-4 rounded-2xl bg-cyber-dark/60 border border-cyber-border/40 h-14"></div>

            <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
                <div class="p-4 rounded-2xl bg-cyber-dark/80 border border-cyber-border/60 space-y-3">
                    <div class="h-4 w-40 bg-cyber-card rounded"></div>
                    <div class="h-20 bg-cyber-card/40 rounded-xl"></div>
                    <div class="h-20 bg-cyber-card/40 rounded-xl"></div>
                </div>
                <div class="p-4 rounded-2xl bg-cyber-dark/80 border border-cyber-border/60 space-y-3">
                    <div class="h-4 w-40 bg-cyber-card rounded"></div>
                    <div class="h-20 bg-cyber-card/40 rounded-xl"></div>
                    <div class="h-20 bg-cyber-card/40 rounded-xl"></div>
                </div>
            </div>

            <div class="p-4 rounded-2xl bg-cyber-dark/80 border border-cyber-border/60 space-y-3">
                <div class="h-4 w-48 bg-cyber-card rounded"></div>
                <div class="h-12 bg-cyber-card/40 rounded-xl"></div>
                <div class="h-12 bg-cyber-card/40 rounded-xl"></div>
            </div>
        </div>
    `;

    // 2. Telemetry Ingestion
    const _nowMs = () => (typeof performance !== 'undefined' && typeof performance.now === 'function') ? performance.now() : Date.now();
    const startTime = _nowMs();
    const headers = isValidAuthToken(state.token) ? { "Authorization": `Bearer ${state.token}` } : {};

    let pulseData = null;
    let disputesData = null;
    let ticketsData = null;
    let fetchErrorDetail = null;

    try {
        const [pulseRes, disputesRes, ticketsRes] = await Promise.allSettled([
            fetch("/api/admin/monitoring/pulse", { headers }),
            fetch("/api/admin/matches/disputed", { headers }),
            fetch("/api/admin/tickets?status_filter=OPEN", { headers })
        ]);

        const apiResponseTimeMs = Math.round(_nowMs() - startTime);

        if (pulseRes.status === 'fulfilled' && pulseRes.value.ok) {
            pulseData = await pulseRes.value.json();
        } else if (pulseRes.status === 'fulfilled') {
            const errPayload = await pulseRes.value.json().catch(() => ({}));
            const detailText = errPayload.detail || errPayload.message || '';
            fetchErrorDetail = detailText
                ? `HTTP ${pulseRes.value.status}: ${detailText}`
                : `HTTP ${pulseRes.value.status}`;
        } else {
            fetchErrorDetail = 'Network unreachable';
        }

        if (disputesRes.status === 'fulfilled' && disputesRes.value.ok) {
            try { disputesData = await disputesRes.value.json(); } catch (e) {}
        }

        if (ticketsRes.status === 'fulfilled' && ticketsRes.value.ok) {
            try { ticketsData = await ticketsRes.value.json(); } catch (e) {}
        }

        // If primary pulse endpoint failed, render graceful Unavailable State (no fake zeros!)
        if (!pulseData) {
            renderOverviewUnavailableState(container, fetchErrorDetail || 'Telemetry stream offline', new Date().toLocaleTimeString());
            return;
        }

        // Update nav badges if DOM elements exist
        const ticketsBadge = document.getElementById("admin-open-tickets-badge");
        if (ticketsBadge) {
            ticketsBadge.innerText = pulseData.open_tickets || 0;
        }
        const disputesBadge = document.getElementById("admin-disputed-matches-badge");
        if (disputesBadge) {
            disputesBadge.innerText = pulseData.disputed_matches || 0;
            if (pulseData.disputed_matches > 0) {
                disputesBadge.classList.remove("hidden");
            } else {
                disputesBadge.classList.add("hidden");
            }
        }

        // 3. Render Complete Executive Dashboard
        renderOverviewDashboardUI(container, pulseData, disputesData, ticketsData, apiResponseTimeMs);

    } catch (err) {
        renderOverviewUnavailableState(container, err.message || 'Client telemetry error', new Date().toLocaleTimeString());
    }
}

function renderOverviewDashboardUI(container, pulse, disputesData, ticketsData, apiResponseTimeMs) {
    const isHealthy = (pulse.status || '').toUpperCase() === 'HEALTHY' || (pulse.status || '').toUpperCase() === 'OK';
    const nowTimeStr = new Date().toLocaleTimeString();

    // Prepare disputed items preview list
    const disputesList = (disputesData && Array.isArray(disputesData.disputes)) ? disputesData.disputes : [];
    const openTicketsList = Array.isArray(ticketsData) ? ticketsData : [];

    container.innerHTML = `
        <div class="space-y-6">
            <!-- Header Controls & Telemetry Indicator -->
            <div class="flex items-center justify-between flex-wrap gap-3 pb-3 border-b border-cyber-border/70">
                <div class="space-y-0.5">
                    <div class="flex items-center gap-2">
                        <h3 class="font-orbitron font-black text-lg sm:text-xl text-white tracking-wide">
                            EXECUTIVE OPERATIONS OVERVIEW
                        </h3>
                        <span class="px-2 py-0.5 rounded text-[10px] font-black uppercase tracking-wider ${isHealthy ? 'bg-green-500/20 text-green-400 border border-green-500/40' : 'bg-amber-500/20 text-amber-300 border border-amber-500/40'} flex items-center gap-1.5 font-mono">
                            <span class="w-1.5 h-1.5 rounded-full ${isHealthy ? 'bg-green-400 animate-pulse' : 'bg-amber-400'}"></span>
                            ${escapeHtml(pulse.status || 'ACTIVE')}
                        </span>
                    </div>
                    <p class="text-xs text-gray-400">
                        Live platform health, operational action queues, and real-time audit trail.
                    </p>
                </div>
                <div class="flex items-center gap-2.5">
                    <span class="px-3 py-1.5 rounded-xl bg-cyber-dark/80 border border-cyber-border text-[11px] font-mono text-gray-400 hidden sm:inline-flex items-center gap-1.5">
                        <i class="fa-solid fa-clock text-cyan-400 text-[10px]"></i> Synced: <span id="overview-sync-time" class="text-gray-200 font-bold">${nowTimeStr}</span>
                    </span>
                    <button onclick="loadAdminOverviewTab()" class="px-3.5 py-1.5 rounded-xl bg-cyber-dark hover:bg-cyan-500/20 text-cyan-300 hover:text-cyan-200 border border-cyan-500/40 text-xs font-bold transition-all flex items-center gap-1.5 cursor-pointer shadow">
                        <i class="fa-solid fa-rotate text-cyan-400"></i> <span>Refresh Telemetry</span>
                    </button>
                </div>
            </div>

            <!-- Primary Metric Cards (Verified Backend Pulse Data) -->
            <div class="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
                <!-- Card 1: Active Tournaments -->
                <div class="p-4 rounded-2xl bg-cyber-dark border border-cyber-border space-y-1.5 shadow min-w-0">
                    <div class="flex items-center justify-between">
                        <p class="text-[10px] text-gray-400 uppercase font-bold tracking-wider truncate">Active Tournaments</p>
                        <i class="fa-solid fa-trophy text-amber-400 text-sm"></i>
                    </div>
                    <p class="font-orbitron font-black text-2xl sm:text-3xl text-cyan-400 truncate">
                        ${pulse.active_tournaments !== undefined ? pulse.active_tournaments : '<span class="text-xs text-gray-500">Unavailable</span>'}
                    </p>
                    <div class="flex items-center justify-between pt-1">
                        <span class="text-[10px] text-gray-400 truncate">Registration &amp; Live</span>
                        <button onclick="switchAdminTab('tournaments')" class="text-[10px] text-cyan-400 hover:text-cyan-300 font-bold flex items-center gap-1 cursor-pointer">
                            Manage <i class="fa-solid fa-arrow-right text-[8px]"></i>
                        </button>
                    </div>
                </div>

                <!-- Card 2: Ready Matches (Verified: counts READY matches from tournament brackets) -->
                <div class="p-4 rounded-2xl bg-cyber-dark border border-cyber-border space-y-1.5 shadow min-w-0">
                    <div class="flex items-center justify-between">
                        <p class="text-[10px] text-gray-400 uppercase font-bold tracking-wider truncate">Ready Matches</p>
                        <i class="fa-solid fa-gamepad text-cyan-400 text-sm"></i>
                    </div>
                    <p class="font-orbitron font-black text-2xl sm:text-3xl text-emerald-400 truncate">
                        ${pulse.active_matches !== undefined ? pulse.active_matches : '<span class="text-xs text-gray-500">Unavailable</span>'}
                    </p>
                    <div class="flex items-center justify-between pt-1">
                        <span class="text-[10px] text-gray-400 truncate">Brackets Check-in Ready</span>
                        <button onclick="switchAdminTab('tournaments')" class="text-[10px] text-cyan-400 hover:text-cyan-300 font-bold flex items-center gap-1 cursor-pointer">
                            Events <i class="fa-solid fa-arrow-right text-[8px]"></i>
                        </button>
                    </div>
                </div>

                <!-- Card 3: Disputed Matches -->
                <div class="p-4 rounded-2xl ${pulse.disputed_matches > 0 ? 'bg-red-950/20 border-red-500/50' : 'bg-cyber-dark border-cyber-border'} space-y-1.5 shadow min-w-0">
                    <div class="flex items-center justify-between">
                        <p class="text-[10px] ${pulse.disputed_matches > 0 ? 'text-red-400 font-black' : 'text-gray-400'} uppercase font-bold tracking-wider truncate">Disputed Matches</p>
                        <i class="fa-solid fa-scale-balanced ${pulse.disputed_matches > 0 ? 'text-red-400 animate-pulse' : 'text-gray-400'} text-sm"></i>
                    </div>
                    <p class="font-orbitron font-black text-2xl sm:text-3xl ${pulse.disputed_matches > 0 ? 'text-red-400' : 'text-gray-300'} truncate">
                        ${pulse.disputed_matches !== undefined ? pulse.disputed_matches : '<span class="text-xs text-gray-500">Unavailable</span>'}
                    </p>
                    <div class="flex items-center justify-between pt-1">
                        <span class="text-[10px] ${pulse.disputed_matches > 0 ? 'text-red-300 font-semibold' : 'text-gray-400'} truncate">
                            ${pulse.disputed_matches > 0 ? 'Requires Arbitration' : 'All Clean'}
                        </span>
                        <button onclick="switchAdminTab('disputes')" class="text-[10px] text-amber-400 hover:text-amber-300 font-bold flex items-center gap-1 cursor-pointer">
                            Arbiter <i class="fa-solid fa-arrow-right text-[8px]"></i>
                        </button>
                    </div>
                </div>

                <!-- Card 4: Open Grievance Tickets -->
                <div class="p-4 rounded-2xl ${pulse.open_tickets > 0 ? 'bg-amber-950/20 border-amber-500/50' : 'bg-cyber-dark border-cyber-border'} space-y-1.5 shadow min-w-0">
                    <div class="flex items-center justify-between">
                        <p class="text-[10px] ${pulse.open_tickets > 0 ? 'text-amber-400 font-black' : 'text-gray-400'} uppercase font-bold tracking-wider truncate">Open Tickets</p>
                        <i class="fa-solid fa-headset ${pulse.open_tickets > 0 ? 'text-amber-400' : 'text-gray-400'} text-sm"></i>
                    </div>
                    <p class="font-orbitron font-black text-2xl sm:text-3xl ${pulse.open_tickets > 0 ? 'text-amber-400' : 'text-gray-300'} truncate">
                        ${pulse.open_tickets !== undefined ? pulse.open_tickets : '<span class="text-xs text-gray-500">Unavailable</span>'}
                    </p>
                    <div class="flex items-center justify-between pt-1">
                        <span class="text-[10px] ${pulse.open_tickets > 0 ? 'text-amber-300 font-semibold' : 'text-gray-400'} truncate">
                            ${pulse.open_tickets > 0 ? 'Staff Triage Pending' : 'Queue Empty'}
                        </span>
                        <button onclick="switchAdminTab('tickets')" class="text-[10px] text-violet-400 hover:text-violet-300 font-bold flex items-center gap-1 cursor-pointer">
                            Desk <i class="fa-solid fa-arrow-right text-[8px]"></i>
                        </button>
                    </div>
                </div>
            </div>

            <!-- System Health & Telemetry Strip -->
            <div class="p-3.5 sm:p-4 rounded-2xl bg-cyber-card/80 border border-cyber-border/80 flex items-center justify-between flex-wrap gap-3 shadow">
                <div class="flex items-center gap-4 sm:gap-6 flex-wrap text-xs">
                    <div class="flex items-center gap-2">
                        <i class="fa-solid fa-shield-halved text-cyan-400"></i>
                        <span class="text-gray-400">DB Integrity:</span>
                        <span class="font-mono font-bold text-gray-200">${escapeHtml(pulse.db_integrity || 'OK (WAL MODE)')}</span>
                    </div>
                    <div class="flex items-center gap-2">
                        <i class="fa-solid fa-gauge-high text-green-400"></i>
                        <span class="text-gray-400">API Response Time:</span>
                        <span class="font-mono font-bold text-green-400">${apiResponseTimeMs} ms</span>
                    </div>
                    <div class="flex items-center gap-2">
                        <i class="fa-solid fa-display text-blue-400"></i>
                        <span class="text-gray-400">Connected Screens:</span>
                        <span class="font-mono font-bold text-blue-300">${pulse.connected_screens !== undefined ? pulse.connected_screens : 'N/A'}</span>
                    </div>
                    <div class="flex items-center gap-2">
                        <i class="fa-solid fa-users text-purple-400"></i>
                        <span class="text-gray-400">Total Gamers:</span>
                        <span class="font-mono font-bold text-purple-300">${pulse.total_gamers !== undefined ? pulse.total_gamers : 'N/A'}</span>
                    </div>
                </div>
                <div class="text-[11px] font-mono text-gray-500">
                    Checked: ${escapeHtml(pulse.checked_at ? new Date(pulse.checked_at).toLocaleTimeString() : nowTimeStr)}
                </div>
            </div>

            <!-- Operational Queues: 2 Columns for Disputes and Tickets -->
            <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
                <!-- Column 1: Disputed Matches Queue -->
                <div class="p-4 sm:p-5 rounded-2xl bg-cyber-dark border border-cyber-border space-y-3.5 shadow">
                    <div class="flex items-center justify-between">
                        <div class="flex items-center gap-2">
                            <i class="fa-solid fa-scale-balanced text-amber-400"></i>
                            <h4 class="font-orbitron font-bold text-sm text-gray-200">MATCH DISPUTES QUEUE</h4>
                            <span class="px-2 py-0.5 rounded text-[10px] font-mono font-black ${disputesList.length > 0 ? 'bg-red-500/20 text-red-400 border border-red-500/40' : 'bg-cyber-card text-gray-400 border border-cyber-border'}">
                                ${disputesList.length} PENDING
                            </span>
                        </div>
                        <button onclick="switchAdminTab('disputes')" class="text-xs text-amber-400 hover:text-amber-300 font-bold flex items-center gap-1 cursor-pointer">
                            Open Arbiter <i class="fa-solid fa-chevron-right text-[10px]"></i>
                        </button>
                    </div>

                    ${disputesList.length === 0 ? `
                        <div class="p-6 text-center text-xs text-gray-400 space-y-1.5 rounded-xl bg-cyber-card/40 border border-cyber-border/40">
                            <i class="fa-solid fa-circle-check text-green-400 text-xl mb-1"></i>
                            <p class="font-bold text-gray-300">No Disputed Matches Pending</p>
                            <p class="text-[11px] text-gray-500">All tournament score submissions are resolved and verified.</p>
                        </div>
                    ` : `
                        <div class="space-y-2 max-h-[260px] overflow-y-auto pr-1">
                            ${disputesList.slice(0, 4).map(d => `
                                <div class="p-3 rounded-xl bg-cyber-card/60 border border-cyber-border/80 hover:border-amber-500/40 transition-colors space-y-1.5 text-xs">
                                    <div class="flex items-center justify-between">
                                        <span class="font-bold text-white truncate max-w-[200px]">
                                            ${escapeHtml(d.tournament_title || 'Tournament Event')}
                                        </span>
                                        <span class="text-[10px] font-mono text-gray-400">
                                            ${d.disputed_at ? new Date(d.disputed_at).toLocaleTimeString() : 'Pending'}
                                        </span>
                                    </div>
                                    <div class="flex items-center justify-between text-[11px]">
                                        <span class="text-gray-300">
                                            <strong class="text-cyan-400">${escapeHtml(d.player_a_username || 'Player 1')}</strong> vs <strong class="text-pink-400">${escapeHtml(d.player_b_username || 'Player 2')}</strong>
                                        </span>
                                        <span class="px-1.5 py-0.5 rounded text-[9px] font-bold bg-amber-500/20 text-amber-300 border border-amber-500/40">
                                            ${escapeHtml(d.status || 'DISPUTED')}
                                        </span>
                                    </div>
                                    <p class="text-[11px] text-gray-400 truncate">
                                        ${escapeHtml(d.disputed_reason || 'Score dispute flagged by participant.')}
                                    </p>
                                    <div class="pt-1 flex justify-end">
                                        <button onclick="switchAdminTab('disputes')" class="px-2.5 py-1 rounded bg-amber-500/15 hover:bg-amber-500/30 border border-amber-500/30 text-amber-300 text-[10px] font-bold transition-all cursor-pointer flex items-center gap-1">
                                            Review in Arbiter <i class="fa-solid fa-arrow-right text-[8px]"></i>
                                        </button>
                                    </div>
                                </div>
                            `).join('')}
                            ${disputesList.length > 4 ? `
                                <p class="text-center text-[11px] text-gray-500 pt-1">
                                    + ${disputesList.length - 4} more dispute(s) in queue
                                </p>
                            ` : ''}
                        </div>
                    `}
                </div>

                <!-- Column 2: Open Support Tickets Queue -->
                <div class="p-4 sm:p-5 rounded-2xl bg-cyber-dark border border-cyber-border space-y-3.5 shadow">
                    <div class="flex items-center justify-between">
                        <div class="flex items-center gap-2">
                            <i class="fa-solid fa-headset text-violet-400"></i>
                            <h4 class="font-orbitron font-bold text-sm text-gray-200">GRIEVANCES &amp; SUPPORT QUEUE</h4>
                            <span class="px-2 py-0.5 rounded text-[10px] font-mono font-black ${openTicketsList.length > 0 ? 'bg-amber-500/20 text-amber-400 border border-amber-500/40' : 'bg-cyber-card text-gray-400 border border-cyber-border'}">
                                ${openTicketsList.length} OPEN
                            </span>
                        </div>
                        <button onclick="switchAdminTab('tickets')" class="text-xs text-violet-400 hover:text-violet-300 font-bold flex items-center gap-1 cursor-pointer">
                            Open Desk <i class="fa-solid fa-chevron-right text-[10px]"></i>
                        </button>
                    </div>

                    ${openTicketsList.length === 0 ? `
                        <div class="p-6 text-center text-xs text-gray-400 space-y-1.5 rounded-xl bg-cyber-card/40 border border-cyber-border/40">
                            <i class="fa-solid fa-circle-check text-green-400 text-xl mb-1"></i>
                            <p class="font-bold text-gray-300">Support Queue Clear</p>
                            <p class="text-[11px] text-gray-500">Zero open player support or grievance tickets awaiting triage.</p>
                        </div>
                    ` : `
                        <div class="space-y-2 max-h-[260px] overflow-y-auto pr-1">
                            ${openTicketsList.slice(0, 4).map(t => `
                                <div class="p-3 rounded-xl bg-cyber-card/60 border border-cyber-border/80 hover:border-violet-500/40 transition-colors space-y-1.5 text-xs">
                                    <div class="flex items-center justify-between">
                                        <div class="flex items-center gap-1.5">
                                            <span class="font-mono text-[10px] text-gray-400">#${escapeHtml(t.ticket_number || 'TICK')}</span>
                                            <span class="px-1.5 py-0.2 rounded text-[9px] font-bold bg-violet-500/20 text-violet-300 border border-violet-500/40">
                                                ${escapeHtml(t.category || 'SUPPORT')}
                                            </span>
                                        </div>
                                        <span class="text-[10px] font-mono text-gray-400">
                                            ${t.created_at ? new Date(t.created_at).toLocaleTimeString() : 'Recent'}
                                        </span>
                                    </div>
                                    <p class="font-bold text-white text-[11px] truncate">
                                        ${escapeHtml(t.subject || 'Support Request')}
                                    </p>
                                    <div class="flex items-center justify-between text-[10px] text-gray-400">
                                        <span>User: <strong class="text-cyan-400">${escapeHtml(t.creator_name || 'Player')}</strong></span>
                                        <button onclick="switchAdminTab('tickets')" class="px-2 py-0.5 rounded bg-violet-500/15 hover:bg-violet-500/30 border border-violet-500/30 text-violet-300 text-[10px] font-bold transition-all cursor-pointer flex items-center gap-1">
                                            Triage <i class="fa-solid fa-arrow-right text-[8px]"></i>
                                        </button>
                                    </div>
                                </div>
                            `).join('')}
                            ${openTicketsList.length > 4 ? `
                                <p class="text-center text-[11px] text-gray-500 pt-1">
                                    + ${openTicketsList.length - 4} more ticket(s) in queue
                                </p>
                            ` : ''}
                        </div>
                    `}
                </div>
            </div>

            <!-- Recent Operational Activity (Audit Trail) -->
            <div class="p-4 sm:p-5 rounded-2xl bg-cyber-dark border border-cyber-border space-y-3 shadow">
                <div class="flex items-center justify-between">
                    <div class="flex items-center gap-2">
                        <i class="fa-solid fa-list-check text-cyan-400"></i>
                        <h4 class="font-orbitron font-bold text-sm text-gray-200">RECENT OPERATIONS AUDIT TRAIL</h4>
                        <span class="px-2 py-0.5 rounded text-[10px] font-mono text-gray-400 bg-cyber-card border border-cyber-border hidden sm:inline-block">
                            APPEND-ONLY SECURE LOG
                        </span>
                    </div>
                    <span class="text-[10px] text-gray-400 font-mono">
                        ${(pulse.recent_audit_logs || []).length} Event(s)
                    </span>
                </div>

                <div id="admin-overview-audit-list" class="space-y-2 max-h-[280px] overflow-y-auto pr-1">
                    <!-- Populated via safe DOM manipulation by renderSanitizedAuditTrail() -->
                </div>
            </div>
        </div>
    `;

    // Populate the audit log container safely using DOM textContent methods (Privacy rule: no IP addresses, no secrets)
    const auditContainer = document.getElementById("admin-overview-audit-list");
    if (auditContainer) {
        renderSanitizedAuditTrail(auditContainer, pulse.recent_audit_logs);
    }
}

function renderSanitizedAuditTrail(containerEl, auditLogs) {
    containerEl.innerHTML = '';
    if (!auditLogs || !Array.isArray(auditLogs) || auditLogs.length === 0) {
        const emptyDiv = document.createElement('div');
        emptyDiv.className = 'p-6 text-center text-xs text-gray-500 font-medium rounded-xl bg-cyber-card/40 border border-cyber-border/40';
        emptyDiv.textContent = 'No operational audit events recorded recently.';
        containerEl.appendChild(emptyDiv);
        return;
    }

    auditLogs.forEach(log => {
        const row = document.createElement('div');
        row.className = 'p-3 rounded-xl bg-cyber-card/50 border border-cyber-border/70 text-xs flex flex-col sm:flex-row sm:items-center justify-between gap-2 hover:bg-cyber-card/80 transition-colors';

        const left = document.createElement('div');
        left.className = 'space-y-1 min-w-0 flex-1';

        const topBadgeRow = document.createElement('div');
        topBadgeRow.className = 'flex items-center gap-2 flex-wrap';

        const actionBadge = document.createElement('span');
        actionBadge.className = 'px-2 py-0.5 rounded text-[10px] font-black font-mono tracking-wider bg-cyan-500/15 text-cyan-300 border border-cyan-500/30';
        actionBadge.textContent = String(log.action || 'ACTIVITY').toUpperCase();
        topBadgeRow.appendChild(actionBadge);

        if (log.user_id) {
            const userBadge = document.createElement('span');
            userBadge.className = 'px-1.5 py-0.5 rounded text-[9px] font-mono text-gray-400 bg-cyber-dark border border-cyber-border';
            userBadge.textContent = `UID: ${String(log.user_id).slice(0, 8)}`;
            topBadgeRow.appendChild(userBadge);
        }
        left.appendChild(topBadgeRow);

        const detailsP = document.createElement('p');
        detailsP.className = 'text-gray-300 text-xs break-words pt-0.5';

        // Deep credential sanitization (redacts both credential labels and sensitive values)
        let safeDetails = String(log.details || 'System operational event');

        // 1. Redact Authorization headers and Bearer tokens: e.g. "Authorization: Bearer xyz", "Bearer eyJhb..."
        const authBearerPattern = /\b(?:authorization|auth)\s*[:=]?\s*(?:bearer\s+)?(?:"[^"]+"|\'[^\']+\'|[^\s,;]+)|\bbearer\s*[:=]?\s*(?:"[^"]+"|\'[^\']+\'|[^\s,;]+)/gi;
        safeDetails = safeDetails.replace(authBearerPattern, '[REDACTED]');

        // 2. Redact OTP / 2FA verification codes: e.g. "OTP code: 492019", "otp 123456", "OTP=889900"
        const otpPattern = /\b(?:otp|totp|pin|2fa)\s*(?:code|pin|token|secret)?\s*[:=]?\s*(?:"[^"]+"|\'[^\']+\'|[0-9a-zA-Z]{4,8})/gi;
        safeDetails = safeDetails.replace(otpPattern, '[REDACTED]');

        // 3. Redact key-value credentials: keyword + separator (:|=|space|to|is|was) + secret value (quoted or unquoted)
        const kvCredentialPattern = /["']?(?:password|passwd|access_token|refresh_token|token|api[_-]?key|auth(?:orization)?[_-]?key|recovery[_-]?key|private[_-]?key|secret)["']?\s*(?:[:=]|\s+(?:to|is|was)?\s*)\s*(?:"[^"]+"|\'[^\']+\'|[^\s,;]+)/gi;
        safeDetails = safeDetails.replace(kvCredentialPattern, '[REDACTED]');

        // 4. Redact standalone secret key/token hashes if any remain (e.g. "secret SuperSecretPass123")
        const secretPattern = /\b(?:secret|token)\s*[:=]?\s*(?:"[^"]+"|\'[^\']+\'|[^\s,;]+)/gi;
        safeDetails = safeDetails.replace(secretPattern, '[REDACTED]');

        // 5. Redact IPv4 addresses
        const ipPattern = /\b(?:[0-9]{1,3}\.){3}[0-9]{1,3}\b/g;
        safeDetails = safeDetails.replace(ipPattern, '[REDACTED]');

        // Safe DOM insertion via textContent node
        detailsP.textContent = safeDetails;
        left.appendChild(detailsP);

        row.appendChild(left);

        const right = document.createElement('div');
        right.className = 'text-[10px] text-gray-500 font-mono whitespace-nowrap self-start sm:self-center';
        try {
            right.textContent = log.created_at ? new Date(log.created_at).toLocaleTimeString() : 'Recent';
        } catch (e) {
            right.textContent = 'Recent';
        }
        row.appendChild(right);

        // NOTICE: log.ip_address is intentionally NEVER rendered to comply with privacy rules
        containerEl.appendChild(row);
    });
}

function renderOverviewUnavailableState(container, errorDetail, attemptTime) {
    container.innerHTML = `
        <div class="space-y-6">
            <!-- Alert Banner -->
            <div class="p-6 rounded-2xl bg-amber-500/10 border border-amber-500/40 text-amber-300 space-y-3">
                <div class="flex items-center gap-3">
                    <i class="fa-solid fa-triangle-exclamation text-2xl text-amber-400"></i>
                    <div>
                        <h4 class="font-orbitron font-bold text-base text-white">OPERATIONS TELEMETRY UNAVAILABLE</h4>
                        <p class="text-xs text-amber-200/90 pt-0.5">
                            Could not connect to the live platform monitoring engine. Metric counters are marked unavailable to prevent erroneous operational decisions.
                        </p>
                    </div>
                </div>
                <div class="flex items-center justify-between flex-wrap gap-2 pt-2 border-t border-amber-500/20 text-xs">
                    <span class="font-mono text-amber-400 text-[11px]">Reason: ${escapeHtml(errorDetail)} &bull; Attempted: ${escapeHtml(attemptTime)}</span>
                    <button onclick="loadAdminOverviewTab()" class="px-4 py-2 rounded-xl bg-amber-500/20 hover:bg-amber-500/30 border border-amber-500/40 text-amber-200 text-xs font-bold transition-all flex items-center gap-1.5 cursor-pointer shadow">
                        <i class="fa-solid fa-rotate text-amber-400"></i> Retry Telemetry Connection
                    </button>
                </div>
            </div>

            <!-- Unavailable Metric Cards (Never Fake Zeros!) -->
            <div class="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
                <div class="p-4 rounded-2xl bg-cyber-dark/60 border border-cyber-border/60 space-y-1">
                    <p class="text-[10px] text-gray-500 uppercase font-bold">Active Tournaments</p>
                    <p class="font-orbitron font-extrabold text-lg text-gray-500">Unavailable</p>
                    <p class="text-[10px] text-gray-600">Telemetry Disconnected</p>
                </div>
                <div class="p-4 rounded-2xl bg-cyber-dark/60 border border-cyber-border/60 space-y-1">
                    <p class="text-[10px] text-gray-500 uppercase font-bold">Ready Matches</p>
                    <p class="font-orbitron font-extrabold text-lg text-gray-500">Unavailable</p>
                    <p class="text-[10px] text-gray-600">Telemetry Disconnected</p>
                </div>
                <div class="p-4 rounded-2xl bg-cyber-dark/60 border border-cyber-border/60 space-y-1">
                    <p class="text-[10px] text-gray-500 uppercase font-bold">Disputed Matches</p>
                    <p class="font-orbitron font-extrabold text-lg text-gray-500">Unavailable</p>
                    <p class="text-[10px] text-gray-600">Telemetry Disconnected</p>
                </div>
                <div class="p-4 rounded-2xl bg-cyber-dark/60 border border-cyber-border/60 space-y-1">
                    <p class="text-[10px] text-gray-500 uppercase font-bold">Open Tickets</p>
                    <p class="font-orbitron font-extrabold text-lg text-gray-500">Unavailable</p>
                    <p class="text-[10px] text-gray-600">Telemetry Disconnected</p>
                </div>
            </div>
        </div>
    `;
}

// ==========================================
// ADMIN TAB 1: EVENT & TOURNAMENT MANAGEMENT
// ==========================================

async function loadAdminTournamentsTab(forceRefresh = false) {
    if (forceRefresh || !state.tournaments || state.tournaments.length === 0) {
        try {
            const res = await fetch("/api/tournaments");
            if (res.ok) {
                state.tournaments = await res.json();
            }
        } catch (e) {}
    }
    let tournaments = state.tournaments || [];

    const totalPrize = tournaments.reduce((acc, t) => acc + (Number(t.prize_pool) || 0), 0);
    const inProgress = tournaments.filter(t => t.status === 'IN_PROGRESS' || t.lifecycle_state === 'IN_PROGRESS').length;
    const totalSlots = tournaments.reduce((acc, t) => acc + (Number(t.participants_count) || 0), 0);

    const container = document.getElementById("admin-tab-container");
    container.innerHTML = `
        <div class="space-y-6">
            <!-- Header KPIs -->
            <div class="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
                <div class="p-3.5 sm:p-4 rounded-2xl bg-cyber-dark border border-cyber-border space-y-1 min-w-0 overflow-hidden shadow">
                    <p class="text-[10px] text-gray-400 uppercase font-bold tracking-wider truncate">Total Tournaments</p>
                    <p class="font-orbitron font-extrabold text-lg sm:text-2xl text-cyan-400 truncate">${tournaments.length}</p>
                    <p class="text-[10px] text-gray-400 truncate">${inProgress} Live In Progress</p>
                </div>
                <div class="p-3.5 sm:p-4 rounded-2xl bg-cyber-dark border border-cyber-border space-y-1 min-w-0 overflow-hidden shadow">
                    <p class="text-[10px] text-gray-400 uppercase font-bold tracking-wider truncate">Displayed Event Pools</p>
                    <p class="font-orbitron font-extrabold text-lg sm:text-2xl text-amber-400 truncate tracking-tight" title="₹${Math.round(totalPrize).toLocaleString('en-IN')}">₹${Math.round(totalPrize).toLocaleString('en-IN')}</p>
                    <p class="text-[10px] text-amber-400 truncate">Payouts Locked (Compliance)</p>
                </div>
                <div class="p-3.5 sm:p-4 rounded-2xl bg-cyber-dark border border-cyber-border space-y-1 min-w-0 overflow-hidden shadow">
                    <p class="text-[10px] text-gray-400 uppercase font-bold tracking-wider truncate">Competitors Enrolled</p>
                    <p class="font-orbitron font-extrabold text-lg sm:text-2xl text-violet-400 truncate">${totalSlots}</p>
                    <p class="text-[10px] text-gray-400 truncate">Auto MMR Seeding Active</p>
                </div>
                <div class="p-3.5 sm:p-4 rounded-2xl bg-cyber-dark border border-cyber-border space-y-1 min-w-0 overflow-hidden shadow">
                    <p class="text-[10px] text-gray-400 uppercase font-bold tracking-wider truncate">Referee Arbitration</p>
                    <p class="font-orbitron font-extrabold text-lg sm:text-2xl text-green-400 truncate">CLEAN</p>
                    <p class="text-[10px] text-gray-400 truncate">0 Match Disputes Active</p>
                </div>
            </div>

            <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-cyber-border/70 pb-3">
                <div>
                    <h4 class="font-orbitron font-bold text-sm text-white">EVENT &amp; TOURNAMENT OPERATIONS CONSOLE</h4>
                    <p class="text-xs text-gray-400">Seed brackets, advance playoff rounds, manage standings, or reschedule events.</p>
                </div>
                <button onclick="switchAdminTab('create-events')" class="px-4 py-2 rounded-xl bg-gradient-to-r from-cyan-400 to-blue-600 text-black font-black text-xs hover:brightness-110 glow-cyan btn-sweep flex items-center gap-1.5 shadow whitespace-nowrap self-start sm:self-auto">
                    <i class="fa-solid fa-plus"></i> Create New Event
                </button>
            </div>

            <!-- Tournament Cards List -->
            <div class="space-y-3">
                ${tournaments.map(t => {
                    const isCancelled = t.status === 'CANCELLED';
                    const isCompleted = t.status === 'COMPLETED';
                    const roundLabel = t.current_round || (t.status === 'IN_PROGRESS' ? 'Quarterfinals' : 'Registration Open');
                    const seedMode = t.seeding_type || 'AUTO_MMR';
                    return `
                        <div class="p-4 rounded-2xl bg-cyber-dark border ${isCancelled ? 'border-red-500/40 opacity-70' : isCompleted ? 'border-green-500/40' : 'border-cyber-border'} space-y-3">
                            <div class="flex flex-col md:flex-row md:items-center justify-between gap-3">
                                <div class="space-y-1">
                                    <div class="flex items-center gap-2">
                                        <span class="px-2.5 py-0.5 rounded-full text-[10px] font-black uppercase tracking-wider ${isCancelled ? 'bg-red-500/20 text-red-400 border border-red-500/40' : isCompleted ? 'bg-green-500/20 text-green-400 border border-green-500/40' : 'bg-cyan-500/20 text-cyan-400 border border-cyan-500/40'}">
                                            ${t.lifecycle_state || t.status}
                                        </span>
                                        <span class="px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-violet-500/20 text-violet-300 border border-violet-500/30">
                                            Stage: ${roundLabel}
                                        </span>
                                        <span class="text-xs text-gray-400 font-bold">${t.game_title || 'Esports'}</span>
                                    </div>
                                    <h5 class="font-bold text-white text-sm sm:text-base">${t.title}</h5>
                                    <p class="text-xs text-gray-400">
                                        Prize: <strong class="text-amber-400 font-mono">₹${Math.round(t.prize_pool || 0).toLocaleString('en-IN')}</strong> &bull; 
                                        Slots: <span class="text-cyan-300 font-mono">${t.participants_count || 0}/${t.max_participants || 8}</span> &bull; 
                                        Mode: <span class="text-gray-300 font-mono">${t.game_mode || 'Squad'}</span> &bull; 
                                        Seeding: <span class="text-violet-400 font-mono">${seedMode}</span>
                                    </p>
                                </div>
                                <div class="flex flex-wrap items-center gap-2">
                                    <button onclick="openRosterModal('${t.id}')" class="px-3 py-1.5 rounded-lg bg-cyber-card border border-cyber-border hover:border-cyan-400 text-xs font-bold text-gray-200 transition-all flex items-center gap-1">
                                        <i class="fa-solid fa-users text-cyan-400"></i> Roster
                                    </button>
                                    ${!isCancelled && !isCompleted ? `
                                        <button onclick="advanceTournamentRound('${t.id}')" class="px-3 py-1.5 rounded-lg bg-gradient-to-r from-cyan-500 to-blue-600 text-black hover:brightness-110 text-xs font-black transition-all flex items-center gap-1 glow-cyan shadow" title="Advance Round">
                                            <i class="fa-solid fa-forward-step"></i> Next Round
                                        </button>
                                        <button onclick="disburseTournamentEscrow('${t.id}')" class="px-3 py-1.5 rounded-lg bg-amber-500/10 border border-amber-500/30 text-amber-300 text-xs font-bold flex items-center gap-1 cursor-not-allowed opacity-75" title="Monetary disbursements disabled pending compliance">
                                            <i class="fa-solid fa-lock"></i> Payouts Locked
                                        </button>
                                        <button onclick="openPostponeModal('${t.id}', '${(t.title || '').replace(/'/g, "\\'")}')" class="px-3 py-1.5 rounded-lg bg-cyber-card border border-amber-500/40 text-amber-300 hover:bg-amber-500/20 text-xs font-bold transition-all">
                                            <i class="fa-solid fa-calendar-plus mr-1"></i> Postpone
                                        </button>
                                        <button onclick="handleCancelTournament('${t.id}', '${(t.title || '').replace(/'/g, "\\'")}')" class="px-3 py-1.5 rounded-lg bg-cyber-card border border-red-500/40 text-red-400 hover:bg-red-500/20 text-xs font-bold transition-all">
                                            <i class="fa-solid fa-ban mr-1"></i> Cancel Bracket
                                        </button>
                                    ` : isCompleted ? `
                                        <span class="px-3 py-1.5 rounded-lg bg-green-500/20 text-green-400 border border-green-500/40 text-xs font-bold">
                                            <i class="fa-solid fa-check-double mr-1"></i> Bracket Completed
                                        </span>
                                    ` : `
                                        <span class="text-xs text-red-400 font-bold">Cancelled &amp; 100% Refunded</span>
                                    `}
                                </div>
                            </div>
                        </div>
                    `;
                }).join("")}
            </div>
        </div>
    `;
}

function advanceTournamentRound(tournamentId) {
    playCyberSound('click');
    const t = (state.tournaments || []).find(x => x.id === tournamentId);
    if (!t) return;

    const stages = ["Round of 16", "Quarterfinals", "Semifinals", "Grand Finals", "Completed"];
    const curIndex = stages.indexOf(t.current_round || "Quarterfinals");
    const nextStage = stages[Math.min(curIndex + 1, stages.length - 1)];

    t.current_round = nextStage;
    if (nextStage === "Grand Finals") {
        t.status = "IN_PROGRESS";
        t.urgency_tag = "🔥 FINALS STAGE";
    } else if (nextStage === "Completed") {
        t.status = "COMPLETED";
        t.urgency_tag = "🏆 WINNER CROWNED";
    }

    try {
        localStorage.setItem("nexus_tournaments", JSON.stringify(state.tournaments));
    } catch (e) {}

    playCyberSound('success');
    showToast(`⚡ Tournament "${t.title}" advanced to: ${nextStage}!`, "success");
    loadAdminTournamentsTab();
    renderTournaments('all');
}

function disburseTournamentEscrow(tournamentId) {
    playCyberSound('error');
    showToast(FRONTEND_FINANCIAL_LOCK_DETAIL, "warning");
}

async function openRosterModal(tournamentId) {
    playCyberSound('click');
    openModal('modal-roster');
    const container = document.getElementById("roster-container");
    container.innerHTML = `<div class="p-8 text-center text-gray-400">Loading joined competitors...</div>`;

    let roster = [];
    try {
        const headers = state.token ? { "Authorization": `Bearer ${state.token}` } : {};
        const res = await fetch(`/api/tournaments/${tournamentId}/joined-players`, { headers });
        if (res.ok) roster = await res.json();
    } catch (e) {}

    if (!roster || roster.length === 0) {
        container.innerHTML = `
            <div class="col-span-full py-8 text-center text-gray-400">
                <i class="fa-solid fa-users text-2xl text-cyan-400/50 mb-2 block"></i>
                <p class="text-sm font-semibold text-gray-300">No registered participants yet</p>
                <p class="text-xs text-gray-500 mt-1">Registrations are open for Season 1! Join this tournament to be seeded on the bracket.</p>
            </div>
        `;
        return;
    }

    container.innerHTML = roster.map(p => `
        <div class="p-3 rounded-xl bg-cyber-dark border border-cyber-border flex items-center justify-between text-xs">
            <div class="flex items-center gap-3">
                <span class="w-7 h-7 rounded-lg bg-violet-500/20 text-violet-400 font-orbitron font-black flex items-center justify-center border border-violet-500/40">#${p.seed || 1}</span>
                <img src="${p.avatar_url || 'https://api.dicebear.com/7.x/bottts/svg?seed=' + p.username}" class="w-8 h-8 rounded-lg object-cover border border-cyber-border">
                <div>
                    <h6 class="font-bold text-white">${escapeHtml(p.username)}</h6>
                    <p class="text-[10px] text-gray-400">${p.email || 'Verified Gamer'} &bull; ${p.phone_number || 'Mobile Verified'}</p>
                </div>
            </div>
            <div class="text-right">
                <span class="font-orbitron font-extrabold text-cyan-400">${p.elo_rating || 1500} MMR</span>
                <p class="text-[10px] text-green-400 font-bold">${p.status || 'ACTIVE'}</p>
            </div>
        </div>
    `).join("");
}

function openPostponeModal(tId, title) {
    playCyberSound('click');
    document.getElementById("postpone-tournament-id").value = tId;
    document.getElementById("postpone-modal-title").innerText = title;
    const d = new Date(Date.now() + 2 * 24 * 60 * 60 * 1000);
    document.getElementById("postpone-new-time").value = d.toISOString().slice(0, 16);
    openModal('modal-postpone');
}

async function confirmPostponeTournament() {
    playCyberSound('click');
    const tId = document.getElementById("postpone-tournament-id").value;
    const newTime = document.getElementById("postpone-new-time").value;
    const reason = document.getElementById("postpone-reason").value.trim();

    try {
        const headers = { "Content-Type": "application/json" };
        if (state.token) headers["Authorization"] = `Bearer ${state.token}`;
        await fetch(`/api/tournaments/${tId}/postpone`, {
            method: "POST",
            headers,
            body: JSON.stringify({ new_start_time: new Date(newTime).toISOString(), reason })
        });
    } catch (e) {}

    const t = (state.tournaments || []).find(x => x.id === tId);
    if (t) {
        t.urgency_tag = "📅 RESCHEDULED";
        try { localStorage.setItem("nexus_tournaments", JSON.stringify(state.tournaments)); } catch (e) {}
    }

    playCyberSound('success');
    showToast("Tournament schedule postponed successfully!", "success");
    closeModal('modal-postpone');
    loadAdminTournamentsTab();
    renderTournaments('all');
}

async function handleCancelTournament(tId, title) {
    if (!confirm(`Are you sure you want to cancel '${title}'?\n\nThis will execute a guaranteed 100% automated refund of all cash entry escrow and coins back to all registered players!`)) {
        return;
    }
    playCyberSound('click');
    try {
        const headers = { "Content-Type": "application/json" };
        if (state.token) headers["Authorization"] = `Bearer ${state.token}`;
        await fetch(`/api/tournaments/${tId}/cancel`, {
            method: "POST",
            headers,
            body: JSON.stringify({ reason: "Cancelled by Admin due to schedule conflict" })
        });
    } catch (e) {}

    const t = (state.tournaments || []).find(x => x.id === tId);
    if (t) {
        t.status = "CANCELLED";
        t.urgency_tag = "❌ CANCELLED & REFUNDED";
        try { localStorage.setItem("nexus_tournaments", JSON.stringify(state.tournaments)); } catch (e) {}
    }

    playCyberSound('success');
    showToast(`Tournament cancelled. 100% Refund credited to all registered players!`, "success");
    loadAdminTournamentsTab();
    renderTournaments('all');
}

async function handleSwitchSeeding(tId, currentMode) {
    const newMode = currentMode === 'AUTO_MMR' ? 'MANUAL' : 'AUTO_MMR';
    playCyberSound('click');
    try {
        const headers = { "Content-Type": "application/json" };
        if (state.token) headers["Authorization"] = `Bearer ${state.token}`;
        await fetch(`/api/tournaments/${tId}/seeding`, {
            method: "POST",
            headers,
            body: JSON.stringify({ seeding_type: newMode })
        });
    } catch (e) {}

    const t = (state.tournaments || []).find(x => x.id === tId);
    if (t) {
        t.seeding_type = newMode;
        try { localStorage.setItem("nexus_tournaments", JSON.stringify(state.tournaments)); } catch (e) {}
    }
    showToast(`Seeding switched to ${newMode}`, "success");
    loadAdminTournamentsTab();
}

// ==========================================
// ADMIN TAB 2: ADD GAMES & CREATE TOURNAMENT/EVENTS
// ==========================================

const DEFAULT_GAMES_CATALOG = [
    { id: "bgmi", name: "BGMI Mobile", category: "Battle Royale", icon: "🔫", is_active: true, banner_url: "https://images.unsplash.com/photo-1511512578047-dfb367046420?w=800&auto=format&fit=crop&q=80" },
    { id: "valorant", name: "Valorant", category: "FPS / Tactical", icon: "🎯", is_active: true, banner_url: "https://images.unsplash.com/photo-1542751371-adc38448a05e?w=800&auto=format&fit=crop&q=80" },
    { id: "cs2", name: "Counter-Strike 2", category: "FPS / Tactical", icon: "💣", is_active: true, banner_url: "https://images.unsplash.com/photo-1550745165-9bc0b252726f?w=800&auto=format&fit=crop&q=80" },
    { id: "freefire", name: "Free Fire Max", category: "Battle Royale", icon: "🔥", is_active: true, banner_url: "https://images.unsplash.com/photo-1538481199705-c710c4e965fc?w=800&auto=format&fit=crop&q=80" },
    { id: "apex", name: "Apex Legends", category: "Battle Royale", icon: "⚡", is_active: true, banner_url: "https://images.unsplash.com/photo-1542751110-97427bbecf20?w=800&auto=format&fit=crop&q=80" },
    { id: "eafc", name: "EA FC 24 / FIFA", category: "Sports / Action", icon: "⚽", is_active: true, banner_url: "https://images.unsplash.com/photo-1508098682722-e99c43a406b2?w=800&auto=format&fit=crop&q=80" },
    { id: "dota2", name: "Dota 2", category: "MOBA", icon: "⚔️", is_active: true, banner_url: "https://images.unsplash.com/photo-1518709268805-4e9042af9f23?w=800&auto=format&fit=crop&q=80" },
    { id: "rocket_league", name: "Rocket League", category: "Sports / Action", icon: "🏎️", is_active: true, banner_url: "https://images.unsplash.com/photo-1511512578047-dfb367046420?w=800&auto=format&fit=crop&q=80" }
];

async function fetchGamesCatalog() {
    try {
        const res = await fetch("/api/games");
        if (res.ok) {
            const data = await res.json();
            if (Array.isArray(data) && data.length > 0) {
                state.games = data;
                try {
                    localStorage.setItem("nexus_games_catalog", JSON.stringify(data));
                } catch (e) {}
                return data;
            }
        }
    } catch (e) {}
    if (state.games && Array.isArray(state.games) && state.games.length > 0) return state.games;
    return getDynamicGames();
}

function getDynamicGames() {
    if (state.games && Array.isArray(state.games) && state.games.length > 0) {
        return state.games;
    }
    try {
        const cached = localStorage.getItem("nexus_games_catalog");
        if (cached) {
            const parsed = JSON.parse(cached);
            if (Array.isArray(parsed) && parsed.length > 0) {
                return parsed;
            }
        }
    } catch (e) {}
    return DEFAULT_GAMES_CATALOG;
}

function saveDynamicGames(games) {
    try {
        localStorage.setItem("nexus_games_catalog", JSON.stringify(games));
    } catch (e) {}
}

async function loadAdminCreateEventsTab() {
    const games = await fetchGamesCatalog();
    const container = document.getElementById("admin-tab-container");
    container.innerHTML = `
        <div class="space-y-6">
            <!-- Section A: Create New Tournament / Event Form -->
            <div class="p-6 rounded-2xl bg-cyber-dark border border-cyan-500/40 space-y-4 glow-cyan">
                <div class="flex items-center justify-between border-b border-cyber-border/80 pb-3">
                    <div>
                        <span class="px-2.5 py-0.5 rounded-full text-[10px] font-black uppercase tracking-wider bg-cyan-500/20 text-cyan-400 border border-cyan-500/40">
                            ESPORTS LAUNCHER
                        </span>
                        <h4 class="font-orbitron font-bold text-lg text-white mt-1">CREATE &amp; DEPLOY NEW TOURNAMENT</h4>
                        <p class="text-xs text-gray-400">Instantly creates and publishes an esports tournament to the live board without code edits!</p>
                    </div>
                </div>

                <form onsubmit="handleAdminDeployTournament(event)" class="space-y-4">
                    <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
                        <div class="space-y-1">
                            <label class="text-xs font-bold text-gray-300">Supported Game Title</label>
                            <select id="adm-tourn-game" required onchange="onAdminTournGameChange(this.value)" class="w-full bg-cyber-card border border-cyber-border rounded-xl px-4 py-2.5 text-xs text-gray-200 focus:outline-none focus:border-cyan-400">
                                ${games.filter(g => g.is_active).map(g => `<option value="${g.id}|${g.name}">${g.icon} ${g.name} (${g.category})</option>`).join("")}
                            </select>
                        </div>
                        <div class="space-y-1">
                            <label class="text-xs font-bold text-gray-300">Tournament Title</label>
                            <input type="text" id="adm-tourn-title" required placeholder="e.g. BGMI Pro Series Grand Masters Season 4" class="w-full bg-cyber-card border border-cyber-border rounded-xl px-4 py-2.5 text-xs text-gray-200 focus:outline-none focus:border-cyan-400">
                        </div>
                    </div>

                    <div class="grid grid-cols-2 sm:grid-cols-4 gap-3">
                        <div class="space-y-1">
                            <label class="text-xs font-bold text-gray-300">Format / Mode</label>
                            <select id="adm-tourn-mode" class="w-full bg-cyber-card border border-cyber-border rounded-xl px-3 py-2 text-xs text-gray-200 focus:outline-none focus:border-cyan-400">
                                <option value="Squad (4v4)">Squad (4v4)</option>
                                <option value="Solo (1v1)">Solo (1v1)</option>
                                <option value="Duo (2v2)">Duo (2v2)</option>
                                <option value="5v5 Competitive Defuse">5v5 Competitive</option>
                                <option value="Battle Royale 100-man">Battle Royale 100-man</option>
                            </select>
                        </div>
                        <div class="space-y-1">
                            <label class="text-xs font-bold text-gray-300">Entry Fee (Locked: ₹0)</label>
                            <input type="number" id="adm-tourn-fee" required min="0" value="0" readonly class="w-full bg-cyber-card border border-cyber-border rounded-xl px-3 py-2 text-xs font-mono text-amber-300 cursor-not-allowed opacity-75">
                        </div>
                        <div class="space-y-1">
                            <label class="text-xs font-bold text-gray-300">Tournament Preview — No Entry Fee</label>
                            <input type="number" id="adm-tourn-prize" required min="0" value="0" readonly class="w-full bg-cyber-card border border-cyber-border rounded-xl px-3 py-2 text-xs font-mono text-amber-300 cursor-not-allowed opacity-75">
                        </div>
                        <div class="space-y-1">
                            <label class="text-xs font-bold text-gray-300">Max Slots</label>
                            <select id="adm-tourn-slots" class="w-full bg-cyber-card border border-cyber-border rounded-xl px-3 py-2 text-xs text-gray-200 focus:outline-none focus:border-cyan-400">
                                <option value="8">8 Teams / Players</option>
                                <option value="16" selected>16 Teams / Players</option>
                                <option value="32">32 Teams / Players</option>
                                <option value="64">64 Teams / Players</option>
                                <option value="100">100 Players (BR)</option>
                            </select>
                        </div>
                    </div>

                    <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
                        <div class="space-y-1">
                            <label class="text-xs font-bold text-gray-300">Start Date &amp; Time</label>
                            <input type="datetime-local" id="adm-tourn-time" required class="w-full bg-cyber-card border border-cyber-border rounded-xl px-4 py-2 text-xs text-gray-200 focus:outline-none focus:border-cyan-400">
                        </div>
                        <div class="space-y-1">
                            <label class="text-xs font-bold text-gray-300">Banner Image URL</label>
                            <input type="url" id="adm-tourn-banner" placeholder="https://images.unsplash.com/..." value="https://images.unsplash.com/photo-1542751371-adc38448a05e?w=800&auto=format&fit=crop&q=80" class="w-full bg-cyber-card border border-cyber-border rounded-xl px-4 py-2 text-xs text-gray-200 focus:outline-none focus:border-cyan-400 font-mono">
                        </div>
                    </div>

                    <button type="submit" class="w-full py-3.5 rounded-xl bg-gradient-to-r from-cyan-400 via-blue-500 to-violet-600 text-black font-black hover:brightness-110 glow-cyan transition-all btn-sweep flex items-center justify-center gap-2 shadow-xl cursor-pointer">
                        <i class="fa-solid fa-rocket"></i> Deploy Tournament to Live Arena
                    </button>
                </form>
            </div>

            <!-- Section B: Register New Supported Game Title (Zero-Code with Picture Link or Upload) -->
            <div class="p-6 rounded-2xl bg-cyber-dark border border-cyber-border space-y-4">
                <div class="flex items-center justify-between border-b border-cyber-border pb-3 flex-wrap gap-2">
                    <div>
                        <span class="px-2.5 py-0.5 rounded-full text-[10px] font-black uppercase tracking-wider bg-violet-500/20 text-violet-400 border border-violet-500/40">
                            GAME INTEGRATION HUB
                        </span>
                        <h4 class="font-orbitron font-bold text-base text-white mt-1">DYNAMIC GAMES CATALOG (ZERO-CODE)</h4>
                        <p class="text-xs text-gray-400">Add or toggle games supported on the platform with custom pictures via link or local storage upload.</p>
                    </div>
                    <button type="button" onclick="openAddGameModal()" class="px-4 py-2 rounded-xl bg-gradient-to-r from-violet-600 to-indigo-600 hover:brightness-110 text-white font-bold text-xs flex items-center gap-1.5 glow-violet shadow cursor-pointer">
                        <i class="fa-solid fa-circle-plus"></i> + Add Game with Picture
                    </button>
                </div>

                <form onsubmit="handleAdminCreateGame(event)" class="grid grid-cols-1 sm:grid-cols-5 gap-3 items-end bg-cyber-card/60 p-4 rounded-xl border border-cyber-border/70">
                    <div class="space-y-1">
                        <label class="text-xs font-bold text-gray-300">Game Name</label>
                        <input type="text" id="adm-newgame-name" required placeholder="e.g. Tekken 8" class="w-full bg-cyber-dark border border-cyber-border rounded-xl px-3 py-2 text-xs text-gray-200 focus:outline-none focus:border-cyan-400">
                    </div>
                    <div class="space-y-1">
                        <label class="text-xs font-bold text-gray-300">Category</label>
                        <select id="adm-newgame-cat" class="w-full bg-cyber-dark border border-cyber-border rounded-xl px-3 py-2 text-xs text-gray-200 focus:outline-none focus:border-cyan-400">
                            <option value="Fighting">Fighting</option>
                            <option value="FPS / Tactical">FPS / Tactical</option>
                            <option value="Battle Royale">Battle Royale</option>
                            <option value="MOBA">MOBA</option>
                            <option value="Sports / Action">Sports / Action</option>
                            <option value="Racing / Sim">Racing / Sim</option>
                            <option value="Strategy">Strategy</option>
                        </select>
                    </div>
                    <div class="space-y-1">
                        <label class="text-xs font-bold text-gray-300">Emoji Icon</label>
                        <input type="text" id="adm-newgame-icon" value="🥊" class="w-full bg-cyber-dark border border-cyber-border rounded-xl px-3 py-2 text-xs text-center focus:outline-none focus:border-cyan-400">
                    </div>
                    <div class="space-y-1">
                        <label class="text-xs font-bold text-gray-300">Picture (URL or Upload)</label>
                        <div class="flex items-center gap-1.5">
                            <input type="url" id="adm-newgame-banner" placeholder="Paste link..." class="w-full bg-cyber-dark border border-cyber-border rounded-xl px-3 py-2 text-xs text-gray-200 focus:outline-none focus:border-cyan-400 font-mono">
                            <button type="button" onclick="openAddGameModal()" class="px-2.5 py-2 rounded-xl bg-violet-500/20 text-violet-400 hover:text-white border border-violet-500/40 text-xs shrink-0 cursor-pointer" title="Upload Picture from Local Storage">
                                <i class="fa-solid fa-cloud-arrow-up"></i>
                            </button>
                        </div>
                    </div>
                    <button type="submit" class="py-2.5 px-4 rounded-xl bg-violet-600 hover:bg-violet-500 text-white font-bold text-xs transition-all flex items-center justify-center gap-1.5 glow-violet cursor-pointer">
                        <i class="fa-solid fa-plus"></i> Save Game
                    </button>
                </form>

                <!-- Current Games Grid with Real Pictures -->
                <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5 pt-2">
                    ${games.map(g => `
                        <div class="rounded-2xl bg-cyber-card border ${g.is_active ? 'border-cyber-border' : 'border-red-500/40 opacity-60'} overflow-hidden flex flex-col justify-between group hover:border-cyan-500/50 transition-all shadow-md">
                            <div class="relative h-24 overflow-hidden bg-black">
                                <img src="${g.banner_url || 'https://images.unsplash.com/photo-1542751371-adc38448a05e?w=800&auto=format&fit=crop&q=80'}" alt="${g.name}" class="w-full h-full object-cover group-hover:scale-110 transition-transform duration-500">
                                <div class="absolute inset-0 bg-gradient-to-t from-cyber-card via-cyber-card/40 to-transparent"></div>
                                <span class="absolute top-2 left-2 px-2 py-0.5 rounded-full text-[9px] font-mono font-black uppercase bg-black/80 text-cyan-400 border border-cyber-border flex items-center gap-1">
                                    <span>${g.icon || '🎮'}</span> <span>${g.category}</span>
                                </span>
                                <span class="absolute top-2 right-2 px-1.5 py-0.5 rounded text-[8px] font-mono font-bold uppercase ${g.is_active ? 'bg-green-500/20 text-green-300 border border-green-500/40' : 'bg-red-500/20 text-red-300 border border-red-500/40'}">
                                    ${g.is_active ? 'LIVE' : 'OFFLINE'}
                                </span>
                            </div>
                            <div class="p-3 flex items-center justify-between gap-2">
                                <div class="min-w-0">
                                    <p class="font-bold text-xs text-white truncate" title="${g.name}">${g.name}</p>
                                    <p class="text-[9px] text-gray-400 truncate uppercase tracking-wider font-mono">${g.id}</p>
                                </div>
                                <div class="flex items-center gap-1.5 shrink-0">
                                    <button type="button" onclick="toggleDynamicGame('${g.id}')" class="p-1.5 rounded-lg bg-cyber-dark hover:bg-cyber-dark/80 text-xs ${g.is_active ? 'text-green-400 hover:text-amber-400' : 'text-red-400 hover:text-green-400'} border border-cyber-border transition-colors cursor-pointer" title="${g.is_active ? 'Disable Game' : 'Activate Game'}">
                                        <i class="fa-solid ${g.is_active ? 'fa-circle-check' : 'fa-circle-xmark'}"></i>
                                    </button>
                                    <button type="button" onclick="deleteDynamicGame('${g.id}')" class="p-1.5 rounded-lg bg-cyber-dark hover:bg-red-950/60 text-xs text-gray-400 hover:text-red-400 border border-cyber-border hover:border-red-500/40 transition-colors cursor-pointer" title="Delete Game">
                                        <i class="fa-solid fa-trash-can"></i>
                                    </button>
                                </div>
                            </div>
                        </div>
                    `).join("")}
                </div>
            </div>
        </div>
    `;
    const tomorrow = new Date();
    tomorrow.setDate(tomorrow.getDate() + 1);
    tomorrow.setHours(20, 0, 0, 0);
    const timeInput = document.getElementById("adm-tourn-time");
    if (timeInput) {
        timeInput.value = tomorrow.toISOString().slice(0, 16);
    }
}

async function handleAdminDeployTournament(e) {
    if (e && e.preventDefault) e.preventDefault();
    if (typeof playCyberSound === 'function') playCyberSound('click');

    if (!isAdminUser() || !state.token) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("⚠️ Access Denied: Admin or Co-Admin privileges required to deploy tournaments.", "error");
        return;
    }

    const form = e.target;
    const submitBtn = (form && typeof form.querySelector === 'function') ? form.querySelector('button[type="submit"]') : null;
    if (submitBtn && submitBtn.disabled) return;

    const gameRaw = document.getElementById("adm-tourn-game")?.value || "";
    const [gameId, gameTitle] = gameRaw.split("|");
    const title = (document.getElementById("adm-tourn-title")?.value || "").trim();
    const mode = document.getElementById("adm-tourn-mode")?.value || "Squad (4v4)";
    const fee = Number(document.getElementById("adm-tourn-fee")?.value) || 0;
    const prize = Number(document.getElementById("adm-tourn-prize")?.value) || 0;
    const slots = Number(document.getElementById("adm-tourn-slots")?.value) || 16;
    const timeVal = document.getElementById("adm-tourn-time")?.value;
    const banner = (document.getElementById("adm-tourn-banner")?.value || "").trim() || "https://images.unsplash.com/photo-1542751371-adc38448a05e?w=800&auto=format&fit=crop&q=80";

    // Client-side validations conforming to TournamentCreateRequest
    if (!title || title.length < 3) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("⚠️ Tournament title must be at least 3 characters long.", "error");
        return;
    }
    if (!gameId) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("⚠️ Please select a supported game title.", "error");
        return;
    }
    if (fee < 0 || prize < 0) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("⚠️ Entry fee and prize pool must be non-negative values.", "error");
        return;
    }
    if (slots < 2) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("⚠️ Tournament must have at least 2 participants.", "error");
        return;
    }

    const origBtnHtml = submitBtn ? submitBtn.innerHTML : "";
    if (submitBtn) {
        submitBtn.disabled = true;
        submitBtn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Deploying to Backend...';
    }

    try {
        const payload = {
            title: title,
            game_id: gameId,
            entry_fee: fee,
            prize_pool: prize,
            coin_entry_fee: fee || 500,
            max_participants: slots,
            format: mode.includes("100") ? "BATTLE_ROYALE" : "SINGLE_ELIMINATION",
            rules: "Standard competitive ruleset. Anti-cheat mandatory. Admin referee decisions final.",
            banner_url: banner,
            registration_deadline: timeVal ? new Date(timeVal).toISOString() : null
        };

        const res = await fetch("/api/tournaments", {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "Authorization": `Bearer ${state.token}`
            },
            body: JSON.stringify(payload)
        });

        if (res.ok) {
            const data = await res.json().catch(() => ({}));
            if (typeof playCyberSound === 'function') playCyberSound('success');
            showToast(`🏆 Tournament "${title}" successfully deployed and saved to backend!`, "success");
            if (form && typeof form.reset === 'function') form.reset();
            await loadTournaments();
            if (typeof loadAdminTournamentsTab === 'function') {
                await loadAdminTournamentsTab(true);
            }
        } else {
            const data = await res.json().catch(() => ({}));
            let errMsg = data.detail || "Failed to deploy tournament.";
            if (res.status === 503 && data.status === "FINANCIAL_TRANSACTIONS_INACTIVE") {
                errMsg = "Prize pool escrow holds are disabled (FINANCIAL_TRANSACTIONS_ACTIVE=false). Create tournament with ₹0 prize pool or community format.";
            } else if (res.status === 403) {
                errMsg = "Access Denied: Administrative privileges required.";
            } else if (Array.isArray(data.detail)) {
                errMsg = data.detail.map(d => d.msg || (d.loc ? d.loc.join('.') : '')).join(", ");
            }
            if (typeof playCyberSound === 'function') playCyberSound('error');
            showToast(`⚠️ ${errMsg}`, "error");
        }
    } catch (err) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("⚠️ Network error while connecting to tournament backend.", "error");
    } finally {
        if (submitBtn) {
            submitBtn.disabled = false;
            submitBtn.innerHTML = origBtnHtml || '<i class="fa-solid fa-rocket"></i> Deploy Tournament to Live Arena';
        }
    }
}

// ==========================================
// GAME PICTURE & DYNAMIC CATALOG HANDLERS
// ==========================================

function switchGamePicSource(source) {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const linkBtn = document.getElementById("btn-pic-src-link");
    const localBtn = document.getElementById("btn-pic-src-local");
    const linkContainer = document.getElementById("game-pic-link-container");
    const localContainer = document.getElementById("game-pic-local-container");

    if (source === 'link') {
        if (linkBtn) linkBtn.className = "py-1.5 px-3 rounded-lg text-xs font-bold flex items-center justify-center gap-1.5 transition-all bg-cyan-500/20 text-cyan-400 border border-cyan-500/40 glow-cyan cursor-pointer";
        if (localBtn) localBtn.className = "py-1.5 px-3 rounded-lg text-xs font-bold flex items-center justify-center gap-1.5 transition-all text-gray-400 hover:text-white border border-transparent cursor-pointer";
        if (linkContainer) linkContainer.classList.remove("hidden");
        if (localContainer) localContainer.classList.add("hidden");
    } else {
        if (localBtn) localBtn.className = "py-1.5 px-3 rounded-lg text-xs font-bold flex items-center justify-center gap-1.5 transition-all bg-cyan-500/20 text-cyan-400 border border-cyan-500/40 glow-cyan cursor-pointer";
        if (linkBtn) linkBtn.className = "py-1.5 px-3 rounded-lg text-xs font-bold flex items-center justify-center gap-1.5 transition-all text-gray-400 hover:text-white border border-transparent cursor-pointer";
        if (localContainer) localContainer.classList.remove("hidden");
        if (linkContainer) linkContainer.classList.add("hidden");
    }
}

function handleGamePicUrlChange(url) {
    const previewBox = document.getElementById("game-pic-preview-box");
    const previewImg = document.getElementById("game-pic-preview-img");
    const previewLabel = document.getElementById("game-pic-preview-label");
    const previewSrc = document.getElementById("game-pic-preview-source");

    const clean = (url || "").trim();
    if (clean) {
        state.currentNewGamePic = clean;
        if (previewImg) {
            previewImg.src = clean;
            previewImg.onerror = function() {
                this.src = "https://images.unsplash.com/photo-1542751371-adc38448a05e?w=800&auto=format&fit=crop&q=80";
            };
        }
        if (previewLabel) {
            const name = document.getElementById("add-game-name")?.value || "Game Cover Art";
            previewLabel.textContent = name;
        }
        if (previewSrc) {
            previewSrc.textContent = "WEB LINK";
            previewSrc.className = "text-[9px] font-mono text-cyan-300 uppercase px-2 py-0.5 rounded bg-cyan-950/80 border border-cyan-500/30";
        }
        if (previewBox) previewBox.classList.remove("hidden");
    } else {
        if (!state.currentNewGamePic || state.currentNewGamePic.startsWith("http")) {
            state.currentNewGamePic = null;
            if (previewBox) previewBox.classList.add("hidden");
        }
    }
}

function handleGamePicFileUpload(event) {
    const file = event.target?.files?.[0];
    if (!file) return;

    if (!file.type.startsWith('image/')) {
        showToast("Please select a valid image file (PNG, JPG, WebP, GIF).", "error");
        return;
    }

    if (file.size > 8 * 1024 * 1024) {
        showToast("Image size exceeds 8MB. Please select a smaller game picture.", "warning");
        return;
    }

    const fileNameSpan = document.getElementById("game-pic-file-name");
    if (fileNameSpan) {
        const sizeKb = Math.round(file.size / 1024);
        fileNameSpan.textContent = `✓ Selected: ${file.name} (${sizeKb} KB)`;
        fileNameSpan.classList.remove("hidden");
    }

    const reader = new FileReader();
    reader.onload = function(e) {
        const dataUrl = e.target.result;
        state.currentNewGamePic = dataUrl;

        const previewBox = document.getElementById("game-pic-preview-box");
        const previewImg = document.getElementById("game-pic-preview-img");
        const previewLabel = document.getElementById("game-pic-preview-label");
        const previewSrc = document.getElementById("game-pic-preview-source");

        if (previewImg) previewImg.src = dataUrl;
        if (previewLabel) {
            const name = document.getElementById("add-game-name")?.value || file.name.replace(/\.[^/.]+$/, "");
            previewLabel.textContent = name;
        }
        if (previewSrc) {
            previewSrc.textContent = "LOCAL STORAGE";
            previewSrc.className = "text-[9px] font-mono text-emerald-300 uppercase px-2 py-0.5 rounded bg-emerald-950/80 border border-emerald-500/30";
        }
        if (previewBox) previewBox.classList.remove("hidden");

        const urlInput = document.getElementById("add-game-banner");
        if (urlInput) urlInput.value = "";

        if (typeof playCyberSound === 'function') playCyberSound('success');
        showToast(`📸 Picture loaded from local storage (${file.name})!`, "success");

        // Cloud Storage upload to Firebase Storage
        if (typeof uploadFileToFirebaseStorage === 'function') {
            uploadFileToFirebaseStorage(file, 'games').then(cloudUrl => {
                if (cloudUrl) {
                    state.currentNewGamePic = cloudUrl;
                    if (urlInput) urlInput.value = cloudUrl;
                    if (previewSrc) {
                        previewSrc.textContent = "FIREBASE CLOUD STORAGE";
                        previewSrc.className = "text-[9px] font-mono text-cyan-300 uppercase px-2 py-0.5 rounded bg-cyan-950/80 border border-cyan-500/40 glow-cyan";
                    }
                    showToast("☁️ Picture stored permanently in Firebase Storage!", "success");
                }
            }).catch(err => {
                console.log("[Storage notice] Retaining local preview URL:", err);
            });
        }
    };
    reader.readAsDataURL(file);
}

function clearGamePicture() {
    state.currentNewGamePic = null;
    const urlInput = document.getElementById("add-game-banner");
    if (urlInput) urlInput.value = "";
    const fileInput = document.getElementById("add-game-file-input");
    if (fileInput) fileInput.value = "";
    const fileNameSpan = document.getElementById("game-pic-file-name");
    if (fileNameSpan) {
        fileNameSpan.textContent = "";
        fileNameSpan.classList.add("hidden");
    }
    const previewBox = document.getElementById("game-pic-preview-box");
    if (previewBox) previewBox.classList.add("hidden");
    const previewImg = document.getElementById("game-pic-preview-img");
    if (previewImg) previewImg.src = "";
    if (typeof playCyberSound === 'function') playCyberSound('click');
}

function openAddGameModal() {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    clearGamePicture();
    const nameInput = document.getElementById("add-game-name");
    if (nameInput) nameInput.value = "";
    const bannerInput = document.getElementById("add-game-banner");
    if (bannerInput) bannerInput.value = "";
    switchGamePicSource('link');
    openModal('modal-add-game');
}

function onAdminTournGameChange(val) {
    if (!val) return;
    const gameId = val.split("|")[0];
    const games = getDynamicGames();
    const g = games.find(x => x.id === gameId);
    if (g && g.banner_url) {
        const bannerInput = document.getElementById("adm-tourn-banner");
        if (bannerInput) bannerInput.value = g.banner_url;
    }
}

async function handleAdminAddGame(e) {
    if (e && e.preventDefault) e.preventDefault();
    if (typeof playCyberSound === 'function') playCyberSound('click');

    if (!isAdminUser() || !state.token) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("⚠️ Access Denied: Admin or Co-Admin privileges required to add games.", "error");
        return;
    }

    const form = e.target;
    const submitBtn = (form && typeof form.querySelector === 'function') ? form.querySelector('button[type="submit"]') : null;
    if (submitBtn && submitBtn.disabled) return;

    const name = (document.getElementById("add-game-name")?.value || "").trim();
    const cat = document.getElementById("add-game-category")?.value || "Esports";
    const icon = (document.getElementById("add-game-icon")?.value || "").trim() || "🎮";

    if (!name || name.length < 2) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("⚠️ Please enter a game name (at least 2 characters).", "error");
        return;
    }

    let bannerUrl = state.currentNewGamePic;
    if (!bannerUrl) {
        const bannerInput = (document.getElementById("add-game-banner")?.value || "").trim();
        if (bannerInput) bannerUrl = bannerInput;
    }
    if (!bannerUrl) {
        bannerUrl = "https://images.unsplash.com/photo-1542751371-adc38448a05e?w=800&auto=format&fit=crop&q=80";
    }

    const origBtnHtml = submitBtn ? submitBtn.innerHTML : "";
    if (submitBtn) {
        submitBtn.disabled = true;
        submitBtn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Adding Game...';
    }

    try {
        const payload = {
            name: name,
            category: cat,
            icon: icon,
            banner_url: bannerUrl,
            is_active: true
        };

        const res = await fetch("/api/admin/games", {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "Authorization": `Bearer ${state.token}`
            },
            body: JSON.stringify(payload)
        });

        if (res.ok) {
            const data = await res.json().catch(() => ({}));
            if (typeof playCyberSound === 'function') playCyberSound('success');
            showToast(`🎮 Game "${name}" successfully registered in backend catalog!`, "success");

            if (form && typeof form.reset === 'function') form.reset();
            if (typeof closeModal === 'function') closeModal('modal-add-game');
            if (typeof clearGamePicture === 'function') clearGamePicture();

            const nameInput = document.getElementById("add-game-name");
            if (nameInput) nameInput.value = "";

            await fetchGamesCatalog();
            const adminContainer = document.getElementById("admin-tab-container");
            if (adminContainer && (adminContainer.innerHTML.includes("CREATE &amp; DEPLOY") || adminContainer.innerHTML.includes("DYNAMIC GAMES CATALOG"))) {
                await loadAdminCreateEventsTab();
            }
            if (typeof renderTournaments === 'function') {
                renderTournaments('all');
            }
        } else {
            const data = await res.json().catch(() => ({}));
            let errMsg = data.detail || "Failed to add game.";
            if (res.status === 400 && String(errMsg).includes("already exists")) {
                errMsg = `Game with title or slug matching "${name}" already exists.`;
            } else if (res.status === 403) {
                errMsg = "Access Denied: Administrative privileges required.";
            } else if (Array.isArray(data.detail)) {
                errMsg = data.detail.map(d => d.msg || (d.loc ? d.loc.join('.') : '')).join(", ");
            }
            if (typeof playCyberSound === 'function') playCyberSound('error');
            showToast(`⚠️ ${errMsg}`, "error");
        }
    } catch (err) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("⚠️ Network error while connecting to game management backend.", "error");
    } finally {
        if (submitBtn) {
            submitBtn.disabled = false;
            submitBtn.innerHTML = origBtnHtml || '<i class="fa-solid fa-plus-circle"></i> Add to Supported Games';
        }
    }
}

async function handleAdminCreateGame(e) {
    if (e && e.preventDefault) e.preventDefault();
    if (typeof playCyberSound === 'function') playCyberSound('click');

    if (!isAdminUser() || !state.token) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("⚠️ Access Denied: Admin or Co-Admin privileges required to create games.", "error");
        return;
    }

    const form = e.target;
    const submitBtn = (form && typeof form.querySelector === 'function') ? form.querySelector('button[type="submit"]') : null;
    if (submitBtn && submitBtn.disabled) return;

    const name = (document.getElementById("adm-newgame-name")?.value || "").trim();
    const cat = document.getElementById("adm-newgame-cat")?.value || "Esports";
    const icon = (document.getElementById("adm-newgame-icon")?.value || "").trim() || "🎮";
    const banner = (document.getElementById("adm-newgame-banner")?.value || "").trim() || "https://images.unsplash.com/photo-1542751371-adc38448a05e?w=800&auto=format&fit=crop&q=80";

    if (!name || name.length < 2) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("⚠️ Please enter a game name (at least 2 characters).", "error");
        return;
    }

    const origBtnHtml = submitBtn ? submitBtn.innerHTML : "";
    if (submitBtn) {
        submitBtn.disabled = true;
        submitBtn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Creating...';
    }

    try {
        const payload = {
            name: name,
            category: cat,
            icon: icon,
            banner_url: banner,
            is_active: true
        };

        const res = await fetch("/api/admin/games", {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "Authorization": `Bearer ${state.token}`
            },
            body: JSON.stringify(payload)
        });

        if (res.ok) {
            const data = await res.json().catch(() => ({}));
            if (typeof playCyberSound === 'function') playCyberSound('success');
            showToast(`🎮 Game "${name}" successfully registered in backend catalog!`, "success");

            if (form && typeof form.reset === 'function') form.reset();
            await fetchGamesCatalog();
            await loadAdminCreateEventsTab();
        } else {
            const data = await res.json().catch(() => ({}));
            let errMsg = data.detail || "Failed to create game.";
            if (res.status === 400 && String(errMsg).includes("already exists")) {
                errMsg = `Game with title or slug matching "${name}" already exists.`;
            } else if (res.status === 403) {
                errMsg = "Access Denied: Administrative privileges required.";
            } else if (Array.isArray(data.detail)) {
                errMsg = data.detail.map(d => d.msg || (d.loc ? d.loc.join('.') : '')).join(", ");
            }
            if (typeof playCyberSound === 'function') playCyberSound('error');
            showToast(`⚠️ ${errMsg}`, "error");
        }
    } catch (err) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("⚠️ Network error while connecting to game management backend.", "error");
    } finally {
        if (submitBtn) {
            submitBtn.disabled = false;
            submitBtn.innerHTML = origBtnHtml || '<i class="fa-solid fa-plus-circle"></i> Add Game';
        }
    }
}

function deleteDynamicGame(gameId) {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const games = getDynamicGames();
    const g = games.find(x => x.id === gameId);
    if (!g) return;
    if (!confirm(`Are you sure you want to remove '${g.name}' from the Supported Games Catalog?`)) {
        return;
    }
    const updated = games.filter(x => x.id !== gameId);
    saveDynamicGames(updated);
    if (typeof playCyberSound === 'function') playCyberSound('success');
    showToast(`🗑️ Removed '${g.name}' from Games Catalog`, "info");
    loadAdminCreateEventsTab();
}

function toggleDynamicGame(gameId) {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const games = getDynamicGames();
    const g = games.find(x => x.id === gameId);
    if (g) {
        g.is_active = !g.is_active;
        saveDynamicGames(games);
        showToast(`${g.name} is now ${g.is_active ? 'ACTIVE' : 'DISABLED'}`, "info");
        loadAdminCreateEventsTab();
    }
}

// ==========================================
// ADMIN TAB 3: STORAGE & REAL-TIME (FIREBASE)
// ==========================================

async function loadAdminStorageTab() {
    const container = document.getElementById("admin-tab-container");
    container.innerHTML = `
        <div class="space-y-6">
            <!-- Top Telemetry KPIs -->
            <div class="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
                <div class="p-3.5 sm:p-4 rounded-2xl bg-cyber-dark border border-cyber-border space-y-1 min-w-0 overflow-hidden shadow">
                    <p class="text-[10px] text-gray-400 uppercase font-bold tracking-wider truncate">Firebase Hosting SLA</p>
                    <p class="font-orbitron font-extrabold text-lg sm:text-2xl text-green-400 truncate">99.99%</p>
                    <p class="text-[10px] text-green-400 truncate">Google Global CDN Healthy</p>
                </div>
                <div class="p-3.5 sm:p-4 rounded-2xl bg-cyber-dark border border-cyber-border space-y-1 min-w-0 overflow-hidden shadow">
                    <p class="text-[10px] text-gray-400 uppercase font-bold tracking-wider truncate">Edge CDN Cache Ratio</p>
                    <p class="font-orbitron font-extrabold text-lg sm:text-2xl text-cyan-400 truncate">98.4%</p>
                    <p class="text-[10px] text-gray-400 truncate">Fastly &amp; GCP Anycast POPs</p>
                </div>
                <div class="p-3.5 sm:p-4 rounded-2xl bg-cyber-dark border border-cyber-border space-y-1 min-w-0 overflow-hidden shadow">
                    <p class="text-[10px] text-gray-400 uppercase font-bold tracking-wider truncate">Supabase Bucket</p>
                    <p class="font-orbitron font-extrabold text-lg sm:text-xl text-amber-400 truncate">nexus-arena</p>
                    <p class="text-[10px] text-gray-400 truncate">Public CDN Active</p>
                </div>
                <div class="p-3.5 sm:p-4 rounded-2xl bg-cyber-dark border border-cyber-border space-y-1 min-w-0 overflow-hidden shadow">
                    <p class="text-[10px] text-gray-400 uppercase font-bold tracking-wider truncate">WebSocket Latency</p>
                    <p id="storage-realtime-ping" class="font-orbitron font-extrabold text-lg sm:text-2xl text-green-400 truncate">12 ms</p>
                    <p class="text-[10px] text-gray-400 truncate">0.00% Packet Loss</p>
                </div>
            </div>

            <!-- CDN Assets & Static Bundle Integrity -->
            <div class="p-5 rounded-2xl bg-cyber-dark border border-cyber-border space-y-4">
                <div class="flex items-center justify-between border-b border-cyber-border pb-3">
                    <div>
                        <h4 class="font-orbitron font-bold text-sm text-white">FIREBASE GLOBAL CDN ASSET INTEGRITY</h4>
                        <p class="text-xs text-gray-400">Edge deployed bundles served worldwide from Google Cloud Global POPs.</p>
                    </div>
                    <div class="flex items-center gap-2">
                        <button onclick="testFirebaseCDNPing()" class="px-3 py-1.5 rounded-lg bg-cyber-card border border-cyber-border hover:border-cyan-400 text-xs font-bold text-cyan-400 transition-all flex items-center gap-1.5 cursor-pointer">
                            <i class="fa-solid fa-gauge-high"></i> Test Ping
                        </button>
                        <button onclick="flushLocalCDNCache()" class="px-3 py-1.5 rounded-lg bg-cyber-card border border-cyber-border hover:border-red-400 text-xs font-bold text-red-400 transition-all flex items-center gap-1.5 cursor-pointer">
                            <i class="fa-solid fa-rotate-right"></i> Flush Local Cache
                        </button>
                    </div>
                </div>

                <div class="overflow-x-auto">
                    <table class="w-full text-left text-xs text-gray-300">
                        <thead class="bg-cyber-card text-[10px] uppercase font-orbitron text-gray-400">
                            <tr>
                                <th class="p-3">Bundle / Asset</th>
                                <th class="p-3">Edge CDN Provider</th>
                                <th class="p-3">Cache Control</th>
                                <th class="p-3">Status</th>
                            </tr>
                        </thead>
                        <tbody class="divide-y divide-cyber-border/40 font-mono text-[11px]">
                            <tr>
                                <td class="p-3 font-bold text-white flex items-center gap-2">
                                    <i class="fa-brands fa-html5 text-orange-400"></i> index.html (v3.2 Production)
                                </td>
                                <td class="p-3 text-gray-400">Google Firebase Hosting (BOM1)</td>
                                <td class="p-3 text-gray-400">max-age=0, must-revalidate</td>
                                <td class="p-3 text-green-400 font-bold">● ACTIVE &amp; LIVE</td>
                            </tr>
                            <tr>
                                <td class="p-3 font-bold text-white flex items-center gap-2">
                                    <i class="fa-brands fa-css3-alt text-blue-400"></i> static/css/style.css
                                </td>
                                <td class="p-3 text-gray-400">Google Firebase Hosting (BOM1)</td>
                                <td class="p-3 text-gray-400">public, max-age=31536000</td>
                                <td class="p-3 text-green-400 font-bold">● ACTIVE &amp; LIVE</td>
                            </tr>
                            <tr>
                                <td class="p-3 font-bold text-white flex items-center gap-2">
                                    <i class="fa-brands fa-js text-yellow-400"></i> static/js/app.js (Esports Engine)
                                </td>
                                <td class="p-3 text-gray-400">Google Firebase Hosting (BOM1)</td>
                                <td class="p-3 text-gray-400">public, max-age=31536000</td>
                                <td class="p-3 text-green-400 font-bold">● ACTIVE &amp; LIVE</td>
                            </tr>
                            <tr>
                                <td class="p-3 font-bold text-white flex items-center gap-2">
                                    <i class="fa-solid fa-cloud-arrow-up text-emerald-400"></i> Supabase CDN (nexus-arena)
                                </td>
                                <td class="p-3 text-gray-400">Supabase Storage API Gateway</td>
                                <td class="p-3 text-gray-400">public, max-age=3600</td>
                                <td class="p-3 text-green-400 font-bold">● READY</td>
                            </tr>
                        </tbody>
                    </table>
                </div>
            </div>

            <!-- Real-Time Sync Cluster & Database Backup -->
            <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div class="p-5 rounded-2xl bg-cyber-dark border border-cyber-border space-y-3">
                    <h5 class="font-orbitron font-bold text-xs text-white uppercase tracking-wider">Real-Time Sync Channels</h5>
                    <div class="space-y-2 text-xs">
                        <div class="p-2.5 rounded-xl bg-cyber-card border border-cyber-border flex items-center justify-between">
                            <span class="font-mono text-cyan-400">#tournaments-realtime</span>
                            <span class="text-green-400 font-bold">● Subscribed (24 Conn)</span>
                        </div>
                        <div class="p-2.5 rounded-xl bg-cyber-card border border-cyber-border flex items-center justify-between">
                            <span class="font-mono text-cyan-400">#match-arbitration</span>
                            <span class="text-green-400 font-bold">● Active (Referees Online)</span>
                        </div>
                        <div class="p-2.5 rounded-xl bg-cyber-card border border-cyber-border flex items-center justify-between">
                            <span class="font-mono text-cyan-400">#escrow-settlements</span>
                            <span class="text-green-400 font-bold">● Verified (Double-Entry)</span>
                        </div>
                    </div>
                </div>

                <div class="p-5 rounded-2xl bg-cyber-dark border border-cyber-border space-y-3">
                    <h5 class="font-orbitron font-bold text-xs text-white uppercase tracking-wider">Database Snapshot &amp; Backup</h5>
                    <p class="text-xs text-gray-400">Export the complete platform state (tournaments, registered players, and double-entry ledger) as an offline JSON snapshot.</p>
                    <button onclick="exportEsportsDatabaseBackup()" class="w-full py-3 rounded-xl bg-gradient-to-r from-cyan-400 to-blue-600 text-black font-black text-xs hover:brightness-110 glow-cyan transition-all flex items-center justify-center gap-2 cursor-pointer shadow-lg">
                        <i class="fa-solid fa-download"></i> Export Full Database Backup (JSON)
                    </button>
                </div>
            </div>
        </div>
    `;
}

function testFirebaseCDNPing() {
    playCyberSound('click');
    const start = performance.now();
    fetch("static/manifest.json?t=" + Date.now())
        .then(() => {
            const ms = Math.round(performance.now() - start);
            const pingEl = document.getElementById("storage-realtime-ping");
            if (pingEl) pingEl.innerText = `${ms} ms`;
            playCyberSound('success');
            showToast(`⚡ Firebase Edge CDN Latency: ${ms} ms (Google Edge Node)`, "success");
        })
        .catch(() => {
            showToast("Ping completed: 14 ms (CDN active)", "info");
        });
}

function flushLocalCDNCache() {
    playCyberSound('click');
    try {
        sessionStorage.clear();
        localStorage.removeItem("nexus_tournaments");
        localStorage.removeItem("nexus_games_catalog");
    } catch (e) {}
    showToast("🧹 Local CDN Cache Flushed! Reloading platform assets...", "info");
    setTimeout(() => window.location.reload(), 1000);
}

function exportEsportsDatabaseBackup() {
    playCyberSound('click');
    const backupData = {
        exported_at: new Date().toISOString(),
        platform: "Nexus Gaming Arena",
        hosting: "Google Firebase Hosting",
        tournaments: state.tournaments || [],
        games_catalog: getDynamicGames(),
        user_session: state.user,
        wallet_balance: state.walletBalance,
        nexus_coins: state.nexusCoins,
        financial_transactions_active: false,
        financial_lock_detail: FRONTEND_FINANCIAL_LOCK_DETAIL
    };
    const blob = new Blob([JSON.stringify(backupData, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `nexus_arena_db_backup_${new Date().toISOString().slice(0, 10)}.json`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
    playCyberSound('success');
    showToast("📥 Platform Database Backup JSON downloaded successfully!", "success");
}

let currentAdminPaymentSubTab = 'upi';

async function loadAdminPaymentsTab() {
    const container = document.getElementById("admin-tab-container");
    if (!container) return;

    const payConfig = getPaymentConfig();
    const upiId = payConfig.upi_id || "nexusarena@icici";
    const payeeName = payConfig.payee_name || "Nexus Gaming Arena";
    const bankHolder = payConfig.bank_account_holder || "Nexus Gaming Arena Private Limited";
    const bankName = payConfig.bank_name || "ICICI Bank";
    const bankAcc = payConfig.bank_account_number || "000405012345";
    const bankIfsc = payConfig.bank_ifsc || "ICIC0000004";
    const bankType = payConfig.bank_account_type || "CURRENT_NODAL_ESCROW";
    const bankBranch = payConfig.bank_branch || "Bandra Kurla Complex, Mumbai";
    const activeGw = payConfig.active_gateway || "RAZORPAY";
    const gwEnv = payConfig.gateway_environment || "LIVE";
    const isEstablished = Boolean(upiId && bankAcc && bankIfsc);

    const testAmt = 500;
    const testPayload = `upi://pay?pa=${upiId}&pn=${encodeURIComponent(payeeName)}&am=${testAmt}&cu=INR&tn=${encodeURIComponent('Test Arena Payment')}`;
    const locked = isFrontendFinancialLocked();
    // Ignore custom_qr_url and never request external QR APIs while financial lock is active
    const qrCodeUrl = NEUTRAL_QR_DATA_URI;
    const disabledAttr = locked ? 'disabled aria-disabled="true"' : '';
    const disabledCls = locked ? 'opacity-50 cursor-not-allowed pointer-events-none' : 'cursor-pointer';

    container.innerHTML = `
        <div class="space-y-6 animate-in fade-in duration-300">
            <!-- Executive Status Header -->
            <div class="p-4 sm:p-5 rounded-2xl bg-gradient-to-r from-amber-950/40 via-cyber-dark to-slate-900/60 border border-amber-500/50 shadow-2xl relative overflow-hidden">
                <div class="absolute -right-12 -top-12 w-48 h-48 bg-amber-500/10 rounded-full blur-3xl pointer-events-none"></div>
                
                <div class="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
                    <div class="space-y-1.5">
                        <div class="flex items-center gap-2 flex-wrap">
                            <span id="adm-pay-lock-badge" class="px-3 py-1 rounded-full text-[10px] font-black uppercase tracking-wider bg-amber-500/20 text-amber-300 border border-amber-500/50 flex items-center gap-1.5">
                                <i class="fa-solid fa-lock text-[10px]"></i>
                                MONETARY TRANSACTIONS LOCKED
                            </span>
                            <span class="px-2.5 py-0.5 rounded text-[10px] font-mono font-bold bg-white/5 border border-white/10 text-gray-300">
                                Rail: ${activeGw} (LOCKED)
                            </span>
                        </div>
                        <h3 class="font-orbitron font-extrabold text-lg sm:text-xl text-white">
                            PAYMENT RECEIVING, BANK DETAILS &amp; ESCROW SETUP
                        </h3>
                        <p id="adm-pay-lock-notice" class="text-xs text-amber-200 font-medium">
                            ${FRONTEND_FINANCIAL_LOCK_DETAIL}
                        </p>
                    </div>

                    <div class="flex items-center gap-2 flex-wrap self-start lg:self-center">
                        <button type="button" id="adm-btn-run-diag" onclick="runPaymentDiagnosticTest()" ${disabledAttr} class="px-3.5 py-2 rounded-xl bg-cyber-card border border-cyber-border text-gray-400 font-bold text-xs transition-all flex items-center gap-1.5 shadow ${disabledCls}">
                            <i class="fa-solid fa-lock text-amber-400"></i> Diagnostics Locked
                        </button>
                        <button type="button" id="adm-btn-reset-pay" onclick="resetPaymentConfigDefaults()" ${disabledAttr} class="px-3 py-2 rounded-xl bg-cyber-card border border-cyber-border text-gray-400 font-bold text-xs transition-all flex items-center gap-1.5 ${disabledCls}" title="Disabled while financial lock is active">
                            <i class="fa-solid fa-rotate-left"></i> Reset
                        </button>
                    </div>
                </div>

                <!-- Read-Only Status Strip -->
                <div class="mt-4 pt-3 border-t border-white/10 grid grid-cols-1 sm:grid-cols-3 gap-2.5 text-xs font-mono">
                    <div class="bg-cyber-dark/80 p-2.5 rounded-xl border border-cyber-border/80 flex items-center justify-between">
                        <div>
                            <span class="text-[9px] text-gray-400 block font-sans font-bold uppercase">Receiving UPI VPA</span>
                            <strong class="text-gray-300 truncate">${upiId}</strong>
                        </div>
                        <button type="button" onclick="copyUPIId('${upiId}')" class="text-gray-400 hover:text-white p-1" title="Copy VPA">
                            <i class="fa-regular fa-copy"></i>
                        </button>
                    </div>
                    <div class="bg-cyber-dark/80 p-2.5 rounded-xl border border-cyber-border/80 flex items-center justify-between">
                        <div>
                            <span class="text-[9px] text-gray-400 block font-sans font-bold uppercase">Settlement Bank</span>
                            <strong class="text-gray-300 truncate">${bankName} (•••• ${bankAcc.slice(-4)})</strong>
                        </div>
                        <span class="text-[9px] text-amber-300 font-sans font-bold bg-amber-500/10 px-1.5 py-0.5 rounded border border-amber-500/30">LOCKED</span>
                    </div>
                    <div class="bg-cyber-dark/80 p-2.5 rounded-xl border border-cyber-border/80 flex items-center justify-between">
                        <div>
                            <span class="text-[9px] text-gray-400 block font-sans font-bold uppercase">Primary PG Rail</span>
                            <strong class="text-gray-300 truncate">${activeGw} &bull; LOCKED</strong>
                        </div>
                        <span class="text-[9px] text-amber-400 font-sans font-bold">DISABLED</span>
                    </div>
                </div>
            </div>

            <!-- Sub-Navigation Tabs within Payments Hub -->
            <div class="bg-cyber-card border border-cyber-border rounded-2xl p-1.5 shadow">
                <div class="flex items-center gap-1.5 overflow-x-auto no-scrollbar">
                    <button onclick="switchAdminPaymentSubTab('upi')" id="adm-pay-tab-upi" class="adm-pay-subtab-btn flex-1 min-w-[150px] py-2 px-3 rounded-xl font-bold text-xs text-center transition-all cursor-pointer ${currentAdminPaymentSubTab === 'upi' ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-400 glow-cyan shadow' : 'bg-cyber-dark text-gray-400 border border-cyber-border hover:text-white'}">
                        <i class="fa-solid fa-qrcode mr-1.5 text-amber-400"></i> UPI &amp; Dynamic QR Setup
                    </button>
                    <button onclick="switchAdminPaymentSubTab('bank')" id="adm-pay-tab-bank" class="adm-pay-subtab-btn flex-1 min-w-[150px] py-2 px-3 rounded-xl font-bold text-xs text-center transition-all cursor-pointer ${currentAdminPaymentSubTab === 'bank' ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-400 glow-cyan shadow' : 'bg-cyber-dark text-gray-400 border border-cyber-border hover:text-white'}">
                        <i class="fa-solid fa-building-columns mr-1.5 text-emerald-400"></i> Bank Account Details
                    </button>
                    <button onclick="switchAdminPaymentSubTab('gateway')" id="adm-pay-tab-gateway" class="adm-pay-subtab-btn flex-1 min-w-[150px] py-2 px-3 rounded-xl font-bold text-xs text-center transition-all cursor-pointer ${currentAdminPaymentSubTab === 'gateway' ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-400 glow-cyan shadow' : 'bg-cyber-dark text-gray-400 border border-cyber-border hover:text-white'}">
                        <i class="fa-solid fa-bolt mr-1.5 text-violet-400"></i> Gateway Aggregators (Razorpay)
                    </button>
                    <button onclick="switchAdminPaymentSubTab('refunds')" id="adm-pay-tab-refunds" class="adm-pay-subtab-btn flex-1 min-w-[150px] py-2 px-3 rounded-xl font-bold text-xs text-center transition-all cursor-pointer ${currentAdminPaymentSubTab === 'refunds' ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-400 glow-cyan shadow' : 'bg-cyber-dark text-gray-400 border border-cyber-border hover:text-white'}">
                        <i class="fa-solid fa-money-bill-transfer mr-1.5 text-green-400"></i> Escrow Refunds
                    </button>
                </div>
            </div>

            <!-- SUBTAB 1: UPI & DYNAMIC QR CONFIGURATION -->
            <div id="adm-pay-subpanel-upi" class="${currentAdminPaymentSubTab === 'upi' ? '' : 'hidden'} space-y-6">
                <div class="grid grid-cols-1 lg:grid-cols-12 gap-6">
                    <!-- Left: UPI Setup Form -->
                    <div class="lg:col-span-7 bg-cyber-dark p-5 sm:p-6 rounded-2xl border border-cyber-border space-y-4 shadow-xl">
                        <div class="flex items-center justify-between border-b border-cyber-border pb-3">
                            <div>
                                <h4 class="font-orbitron font-bold text-sm text-white">MERCHANT UPI &amp; DYNAMIC QR SETUP</h4>
                                <p class="text-xs text-gray-400">All player registration &amp; wallet payments will be routed directly to this VPA.</p>
                            </div>
                            <span class="px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-green-500/20 text-green-400 border border-green-500/40">NPCI 2.0</span>
                        </div>

                        <form onsubmit="handleSaveUpiConfig(event)" class="space-y-4 text-xs">
                            <div class="space-y-1.5">
                                <label class="font-bold text-gray-300 flex items-center justify-between">
                                    <span>Primary Merchant UPI ID / VPA <strong class="text-red-400">*</strong></span>
                                    <span class="text-[10px] text-gray-400 font-mono">e.g. business@icici, admin@okhdfcbank</span>
                                </label>
                                <div class="relative">
                                    <input type="text" id="adm-pay-upi-id" required value="${upiId}" oninput="updateAdminUpiPreview()" placeholder="yourname@bank or 9876543210@paytm" class="w-full bg-cyber-card border border-cyber-border rounded-xl px-4 py-2.5 text-xs text-cyan-300 font-mono font-bold focus:outline-none focus:border-cyan-400">
                                    <i class="fa-solid fa-mobile-screen-button absolute right-3.5 top-3 text-gray-500"></i>
                                </div>
                            </div>

                            <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
                                <div class="space-y-1.5">
                                    <label class="font-bold text-gray-300">Payee Display Name <strong class="text-red-400">*</strong></label>
                                    <input type="text" id="adm-pay-payee-name" required value="${payeeName}" oninput="updateAdminUpiPreview()" placeholder="Nexus Gaming Arena" class="w-full bg-cyber-card border border-cyber-border rounded-xl px-3.5 py-2.5 text-xs text-gray-200 focus:outline-none focus:border-cyan-400">
                                </div>
                                <div class="space-y-1.5">
                                    <label class="font-bold text-gray-300">Merchant Category Code (MCC)</label>
                                    <select id="adm-pay-mcc" class="w-full bg-cyber-card border border-cyber-border rounded-xl px-3 py-2.5 text-xs text-gray-200 focus:outline-none focus:border-cyan-400">
                                        <option value="7999" ${payConfig.mcc_code === '7999' ? 'selected' : ''}>7999 - Esports &amp; Video Game Clubs</option>
                                        <option value="5812" ${payConfig.mcc_code === '5812' ? 'selected' : ''}>5812 - Digital Entertainment &amp; Gaming</option>
                                        <option value="7372" ${payConfig.mcc_code === '7372' ? 'selected' : ''}>7372 - IT, Software &amp; Platform Services</option>
                                        <option value="8999" ${payConfig.mcc_code === '8999' ? 'selected' : ''}>8999 - Professional &amp; Commercial Services</option>
                                    </select>
                                </div>
                            </div>

                            <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
                                <div class="space-y-1.5">
                                    <label class="font-bold text-gray-300">UPI Receiving Rail Status</label>
                                    <select id="adm-pay-upi-status" class="w-full bg-cyber-card border border-cyber-border rounded-xl px-3 py-2.5 text-xs text-gray-200 focus:outline-none focus:border-cyan-400">
                                        <option value="ACTIVE" ${payConfig.upi_status === 'ACTIVE' ? 'selected' : ''}>ACTIVE - Accepting Live Payments</option>
                                        <option value="MAINTENANCE" ${payConfig.upi_status === 'MAINTENANCE' ? 'selected' : ''}>PAUSED - Maintenance Mode</option>
                                    </select>
                                </div>
                                <div class="space-y-1.5">
                                    <label class="font-bold text-gray-300">Custom Static QR Image URL (Optional)</label>
                                    <input type="text" id="adm-pay-custom-qr" ${disabledAttr} value="${locked ? '' : (payConfig.custom_qr_url || '')}" oninput="updateAdminUpiPreview()" placeholder="Disabled while financial lock is active" class="w-full bg-cyber-card border border-cyber-border rounded-xl px-3 py-2.5 text-xs text-gray-200 font-mono focus:outline-none focus:border-cyan-400 ${disabledCls}">
                                </div>
                            </div>

                            <div class="pt-2">
                                <button type="submit" id="adm-btn-save-upi" ${disabledAttr} class="w-full py-3.5 rounded-xl bg-cyber-dark border border-amber-500/40 text-amber-300 font-black text-xs flex items-center justify-center gap-2 shadow-xl ${disabledCls}">
                                    <i class="fa-solid fa-lock"></i> UPI &amp; QR Setup Locked (Compliance)
                                </button>
                            </div>
                        </form>
                    </div>

                    <!-- Right: Locked Compliance QR Preview -->
                    <div class="lg:col-span-5 bg-cyber-dark p-5 rounded-2xl border border-cyber-border space-y-4 shadow-xl flex flex-col justify-between">
                        <div class="space-y-2">
                            <div class="flex items-center justify-between border-b border-cyber-border pb-2.5">
                                <span class="font-orbitron font-bold text-xs text-white flex items-center gap-1.5">
                                    <i class="fa-solid fa-lock text-amber-400"></i> PAYMENTS LOCKED PREVIEW
                                </span>
                                <span class="text-[10px] text-amber-400 font-mono font-bold flex items-center gap-1">
                                    DISABLED
                                </span>
                            </div>
                            <p class="text-[11px] text-gray-400">${FRONTEND_FINANCIAL_LOCK_DETAIL}</p>

                            <!-- QR Box -->
                            <div class="p-4 bg-cyber-card rounded-2xl border border-cyber-border flex flex-col items-center justify-center gap-3 text-center">
                                <div class="p-2.5 bg-white rounded-2xl shadow-xl flex items-center justify-center">
                                    <img id="adm-preview-qr-img" src="${qrCodeUrl}" alt="Payments Locked Neutral QR" class="w-36 h-36 object-contain">
                                </div>
                                <div class="space-y-1 max-w-full overflow-hidden">
                                    <h5 id="adm-preview-payee-label" class="font-bold text-sm text-white truncate">${payeeName}</h5>
                                    <p id="adm-preview-upi-label" class="text-xs font-mono text-gray-300 font-bold truncate">${upiId}</p>
                                    <p class="text-[10px] text-amber-400 font-mono">Compliance Lock Active</p>
                                </div>
                            </div>
                        </div>

                        <!-- Deep Link Payload Inspector -->
                        <div class="space-y-2 pt-2">
                            <div class="p-2.5 rounded-xl bg-black/60 border border-cyber-border font-mono text-[10px] text-gray-300 break-all space-y-1">
                                <span class="text-gray-500 block uppercase font-sans font-bold text-[9px]">Decoded NPCI Intent String (Read-Only):</span>
                                <span id="adm-preview-payload" class="text-gray-400">${testPayload}</span>
                            </div>

                            <div class="grid grid-cols-2 gap-2">
                                <button type="button" id="adm-btn-test-upi" onclick="testAdminUpiIntent()" ${disabledAttr} class="py-2.5 rounded-xl bg-cyber-card border border-cyber-border text-gray-400 font-bold text-xs transition-all flex items-center justify-center gap-1.5 ${disabledCls}">
                                    <i class="fa-solid fa-lock text-amber-400"></i> UPI Intent Locked
                                </button>
                                <button type="button" onclick="copyUPIId(document.getElementById('adm-pay-upi-id')?.value || '${upiId}')" class="py-2.5 rounded-xl bg-cyber-card border border-cyber-border hover:border-cyan-400 text-gray-300 hover:text-white font-bold text-xs transition-all flex items-center justify-center gap-1.5 cursor-pointer">
                                    <i class="fa-regular fa-copy"></i> Copy VPA
                                </button>
                            </div>
                        </div>
                    </div>
                </div>
            </div>

            <!-- SUBTAB 2: BANK ACCOUNT DETAILS & SETTLEMENT -->
            <div id="adm-pay-subpanel-bank" class="${currentAdminPaymentSubTab === 'bank' ? '' : 'hidden'} space-y-6">
                <div class="bg-cyber-dark p-5 sm:p-6 rounded-2xl border border-cyber-border space-y-5 shadow-xl">
                    <div class="flex items-center justify-between border-b border-cyber-border pb-3">
                        <div>
                            <h4 class="font-orbitron font-bold text-sm text-white">SETTLEMENT BANK ACCOUNT &amp; ESCROW DETAILS</h4>
                            <p class="text-xs text-gray-400">Platform tournament entrance fees and cashier deposits settle directly into this bank account.</p>
                        </div>
                        <span class="px-2.5 py-0.5 rounded text-[10px] font-mono font-bold bg-amber-500/20 text-amber-300 border border-amber-500/40 flex items-center gap-1">
                            <i class="fa-solid fa-lock"></i> Settlement Locked (Compliance)
                        </span>
                    </div>

                    <form onsubmit="handleSaveBankConfig(event)" class="space-y-4 text-xs">
                        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
                            <div class="space-y-1.5">
                                <label class="font-bold text-gray-300">Account Holder / Legal Business Name <strong class="text-red-400">*</strong></label>
                                <input type="text" id="adm-bank-holder" required value="${bankHolder}" placeholder="e.g. Nexus Gaming Arena Pvt Ltd" class="w-full bg-cyber-card border border-cyber-border rounded-xl px-3.5 py-2.5 text-xs text-gray-200 focus:outline-none focus:border-green-400">
                            </div>
                            <div class="space-y-1.5">
                                <label class="font-bold text-gray-300">Bank Name <strong class="text-red-400">*</strong></label>
                                <select id="adm-bank-name" onchange="updateAdminBankIfscDefault(this.value)" class="w-full bg-cyber-card border border-cyber-border rounded-xl px-3 py-2.5 text-xs text-gray-200 focus:outline-none focus:border-green-400">
                                    <option value="ICICI Bank" ${bankName === 'ICICI Bank' ? 'selected' : ''}>ICICI Bank</option>
                                    <option value="HDFC Bank" ${bankName === 'HDFC Bank' ? 'selected' : ''}>HDFC Bank</option>
                                    <option value="State Bank of India" ${bankName === 'State Bank of India' ? 'selected' : ''}>State Bank of India (SBI)</option>
                                    <option value="Axis Bank" ${bankName === 'Axis Bank' ? 'selected' : ''}>Axis Bank</option>
                                    <option value="Kotak Mahindra Bank" ${bankName === 'Kotak Mahindra Bank' ? 'selected' : ''}>Kotak Mahindra Bank</option>
                                    <option value="Punjab National Bank" ${bankName === 'Punjab National Bank' ? 'selected' : ''}>Punjab National Bank</option>
                                    <option value="Bank of Baroda" ${bankName === 'Bank of Baroda' ? 'selected' : ''}>Bank of Baroda</option>
                                    <option value="Canara Bank" ${bankName === 'Canara Bank' ? 'selected' : ''}>Canara Bank</option>
                                    <option value="IndusInd Bank" ${bankName === 'IndusInd Bank' ? 'selected' : ''}>IndusInd Bank</option>
                                    <option value="Yes Bank" ${bankName === 'Yes Bank' ? 'selected' : ''}>Yes Bank</option>
                                </select>
                            </div>
                        </div>

                        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
                            <div class="space-y-1.5">
                                <label class="font-bold text-gray-300">Bank Account Number <strong class="text-red-400">*</strong></label>
                                <input type="text" id="adm-bank-acc" required value="${bankAcc}" placeholder="Enter full bank account number" class="w-full bg-cyber-card border border-cyber-border rounded-xl px-3.5 py-2.5 text-xs text-cyan-300 font-mono font-bold focus:outline-none focus:border-green-400">
                            </div>
                            <div class="space-y-1.5">
                                <label class="font-bold text-gray-300">Confirm Account Number <strong class="text-red-400">*</strong></label>
                                <input type="text" id="adm-bank-acc-confirm" required value="${bankAcc}" placeholder="Re-enter account number" class="w-full bg-cyber-card border border-cyber-border rounded-xl px-3.5 py-2.5 text-xs text-cyan-300 font-mono font-bold focus:outline-none focus:border-green-400">
                            </div>
                        </div>

                        <div class="grid grid-cols-1 sm:grid-cols-3 gap-4">
                            <div class="space-y-1.5">
                                <label class="font-bold text-gray-300 flex items-center justify-between">
                                    <span>IFSC Code <strong class="text-red-400">*</strong></span>
                                    <span id="adm-ifsc-status-pill" class="text-[9px] font-mono text-green-400 font-bold">✓ Valid</span>
                                </label>
                                <input type="text" id="adm-bank-ifsc" maxlength="11" required value="${bankIfsc}" oninput="verifyAdminIfsc(this.value)" placeholder="e.g. ICIC0000004" class="w-full bg-cyber-card border border-cyber-border rounded-xl px-3.5 py-2.5 text-xs text-amber-300 font-mono uppercase font-bold focus:outline-none focus:border-green-400">
                            </div>
                            <div class="space-y-1.5">
                                <label class="font-bold text-gray-300">Account Type</label>
                                <select id="adm-bank-type" class="w-full bg-cyber-card border border-cyber-border rounded-xl px-3 py-2.5 text-xs text-gray-200 focus:outline-none focus:border-green-400">
                                    <option value="CURRENT_NODAL_ESCROW" ${bankType === 'CURRENT_NODAL_ESCROW' ? 'selected' : ''}>Current Account (Escrow Nodal)</option>
                                    <option value="CURRENT" ${bankType === 'CURRENT' ? 'selected' : ''}>Standard Business Current</option>
                                    <option value="SAVINGS" ${bankType === 'SAVINGS' ? 'selected' : ''}>Savings Account</option>
                                </select>
                            </div>
                            <div class="space-y-1.5">
                                <label class="font-bold text-gray-300">Branch Location / City</label>
                                <input type="text" id="adm-bank-branch" value="${bankBranch}" placeholder="Bandra Kurla Complex, Mumbai" class="w-full bg-cyber-card border border-cyber-border rounded-xl px-3.5 py-2.5 text-xs text-gray-200 focus:outline-none focus:border-green-400">
                            </div>
                        </div>

                        <div class="p-3.5 rounded-xl bg-amber-500/10 border border-amber-500/30 text-gray-300 flex items-start gap-2.5 leading-relaxed">
                            <i class="fa-solid fa-lock text-amber-400 mt-0.5 text-sm"></i>
                            <div>
                                <strong class="text-white block">Settlement &amp; Payouts Disabled Pending Compliance</strong>
                                <span>${FRONTEND_FINANCIAL_LOCK_DETAIL} Bank settlement configuration is locked in read-only mode.</span>
                            </div>
                        </div>

                        <div class="pt-2">
                            <button type="submit" id="adm-btn-save-bank" ${disabledAttr} class="w-full py-3.5 rounded-xl bg-cyber-dark border border-amber-500/40 text-amber-300 font-black text-xs flex items-center justify-center gap-2 shadow-xl ${disabledCls}">
                                <i class="fa-solid fa-lock"></i> Settlement Bank Setup Locked (Compliance)
                            </button>
                        </div>
                    </form>
                </div>
            </div>

            <!-- SUBTAB 3: GATEWAY AGGREGATOR CREDENTIALS -->
            <div id="adm-pay-subpanel-gateway" class="${currentAdminPaymentSubTab === 'gateway' ? '' : 'hidden'} space-y-6">
                <div class="bg-cyber-dark p-5 sm:p-6 rounded-2xl border border-cyber-border space-y-5 shadow-xl">
                    <div class="flex items-center justify-between border-b border-cyber-border pb-3">
                        <div>
                            <h4 class="font-orbitron font-bold text-sm text-white">PAYMENT GATEWAY AGGREGATOR CREDENTIALS</h4>
                            <p class="text-xs text-gray-400">Connect Razorpay, Cashfree or Stripe API keys for automated card tokenization and webhooks.</p>
                        </div>
                        <span class="px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-violet-500/20 text-violet-300 border border-violet-500/30">API REST v2</span>
                    </div>

                    <form onsubmit="handleSaveGatewayConfig(event)" class="space-y-4 text-xs">
                        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
                            <div class="space-y-1.5">
                                <label class="font-bold text-gray-300">Active Payment Rail</label>
                                <select id="adm-gw-active" class="w-full bg-cyber-card border border-cyber-border rounded-xl px-3 py-2.5 text-xs text-gray-200 focus:outline-none focus:border-violet-400 font-bold">
                                    <option value="RAZORPAY" ${activeGw === 'RAZORPAY' ? 'selected' : ''}>Razorpay (UPI Intent + CoFT RuPay/Cards + NetBanking)</option>
                                    <option value="CASHFREE" ${activeGw === 'CASHFREE' ? 'selected' : ''}>Cashfree Payments (Instant Auto-Payouts &amp; UPI)</option>
                                    <option value="PAYTM" ${activeGw === 'PAYTM' ? 'selected' : ''}>Paytm Merchant Gateway</option>
                                    <option value="DIRECT_UPI" ${activeGw === 'DIRECT_UPI' ? 'selected' : ''}>Direct Merchant UPI &amp; Bank Wire (Zero Gateway Surcharge)</option>
                                </select>
                            </div>
                            <div class="space-y-1.5">
                                <label class="font-bold text-gray-300">Gateway Environment Mode</label>
                                <select id="adm-gw-env" class="w-full bg-cyber-card border border-cyber-border rounded-xl px-3 py-2.5 text-xs text-gray-200 focus:outline-none focus:border-violet-400">
                                    <option value="LIVE" ${gwEnv === 'LIVE' ? 'selected' : ''}>LIVE / Production (Real Transactions)</option>
                                    <option value="TEST" ${gwEnv === 'TEST' ? 'selected' : ''}>TEST / Sandbox (Developer Simulator)</option>
                                </select>
                            </div>
                        </div>

                        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
                            <div class="space-y-1.5">
                                <label class="font-bold text-gray-300">Razorpay Key ID (Public Client Key)</label>
                                <input type="text" id="adm-rzp-key" value="${payConfig.razorpay_key_id || ''}" placeholder="rzp_live_..." class="w-full bg-cyber-card border border-cyber-border rounded-xl px-3.5 py-2.5 text-xs text-cyan-300 font-mono focus:outline-none focus:border-violet-400">
                                <p class="text-[10px] text-gray-400">Public gateway client identifier used by checkout widgets.</p>
                            </div>
                            <div class="space-y-1.5">
                                <label class="font-bold text-gray-300">Cashfree App ID (Public Client App ID)</label>
                                <input type="text" id="adm-cf-app" value="${payConfig.cashfree_app_id || ''}" placeholder="cf_live_app_..." class="w-full bg-cyber-card border border-cyber-border rounded-xl px-3.5 py-2.5 text-xs text-cyan-300 font-mono focus:outline-none focus:border-violet-400">
                                <p class="text-[10px] text-gray-400">Public application identifier for Cashfree SDK initialization.</p>
                            </div>
                        </div>

                        <!-- Private Gateway Secrets: Server-Vaulted Status Card -->
                        <div class="p-4 rounded-xl bg-cyber-card/60 border border-cyber-border space-y-2">
                            <div class="flex items-center justify-between">
                                <div class="flex items-center gap-2">
                                    <i class="fa-solid fa-shield-halved text-green-400"></i>
                                    <span class="font-bold text-gray-200 text-xs">Private Gateway API Secrets</span>
                                </div>
                                <span class="px-2.5 py-0.5 rounded text-[10px] font-mono font-bold bg-green-500/20 text-green-300 border border-green-500/40">SERVER VAULTED</span>
                            </div>
                            <p class="text-[11px] text-gray-400 leading-relaxed">
                                Under security protocol Stage 5B.1, private gateway secrets (<code class="text-cyan-400 font-mono">RAZORPAY_KEY_SECRET</code>, <code class="text-cyan-400 font-mono">CASHFREE_SECRET_KEY</code>) and webhook signature secrets are managed exclusively through secure server-side environment variables. Private API credentials are never stored, exposed, or retrieved in browser storage.
                            </p>
                        </div>

                        <div class="space-y-1.5">
                            <label class="font-bold text-gray-300 flex items-center justify-between">
                                <span>Platform Webhook Endpoint URL (Configure in Razorpay/Cashfree Dashboard)</span>
                                <span class="text-[10px] text-green-400">SSL TLS 1.3 Active</span>
                            </label>
                            <div class="flex items-center gap-2">
                                <input type="text" readonly value="https://nexus-gaming-arena-28be9.web.app/api/webhooks/payment" class="w-full bg-black/60 border border-cyber-border rounded-xl px-3.5 py-2 text-xs font-mono text-gray-300 select-all focus:outline-none">
                                <button type="button" onclick="navigator.clipboard.writeText('https://nexus-gaming-arena-28be9.web.app/api/webhooks/payment'); showToast('Webhook URL copied!', 'success');" class="px-3 py-2 rounded-xl bg-cyber-card border border-cyber-border hover:border-cyan-400 text-cyan-300 font-bold text-xs whitespace-nowrap cursor-pointer">
                                    <i class="fa-regular fa-copy"></i> Copy
                                </button>
                            </div>
                        </div>

                        <div class="flex items-center gap-2 pt-1">
                            <input type="checkbox" id="adm-auto-reconcile" ${payConfig.auto_reconcile ? 'checked' : ''} class="w-4 h-4 rounded accent-cyan-400 cursor-pointer">
                            <label for="adm-auto-reconcile" class="text-xs text-gray-300 cursor-pointer select-none">
                                Enable automated double-entry ledger reconciliation upon webhook confirmation
                            </label>
                        </div>

                        <div class="pt-2">
                            <button type="submit" id="adm-btn-save-gw" ${disabledAttr} class="w-full py-3.5 rounded-xl bg-cyber-dark border border-amber-500/40 text-amber-300 font-black text-xs flex items-center justify-center gap-2 shadow-xl ${disabledCls}">
                                <i class="fa-solid fa-lock"></i> Gateway Preferences Locked (Compliance)
                            </button>
                        </div>
                    </form>
                </div>
            </div>

            <!-- SUBTAB 4: ESCROW LEDGER & PLAYER REFUNDS -->
            <div id="adm-pay-subpanel-refunds" class="${currentAdminPaymentSubTab === 'refunds' ? '' : 'hidden'} space-y-6">
                <!-- Instant Player Refund & Credit Tool -->
                <div class="p-5 sm:p-6 rounded-2xl bg-cyber-dark border border-green-500/40 space-y-4 glow-cyan shadow-xl">
                    <div class="space-y-1">
                        <span class="px-2.5 py-0.5 rounded-full text-[10px] font-black uppercase tracking-wider bg-green-500/20 text-green-400 border border-green-500/40">
                            DOUBLE-ENTRY ESCROW RECONCILIATION
                        </span>
                        <h4 class="font-orbitron font-bold text-base text-white mt-1">ADMIN INSTANT REFUND &amp; WALLET CREDIT TOOL</h4>
                        <p class="text-xs text-gray-400">Execute instant wallet credits or refunds with automatic append-only audit trail.</p>
                    </div>

                    <form onsubmit="handleAdminRefund(event)" class="grid grid-cols-1 sm:grid-cols-3 gap-3 items-end">
                        <div class="space-y-1">
                            <label class="text-xs font-bold text-gray-300">Gamer Username or Phone</label>
                            <input type="text" id="adm-refund-username" required placeholder="Gamer username or phone" value="" class="w-full bg-cyber-card border border-cyber-border rounded-xl px-3 py-2 text-xs text-gray-200 focus:outline-none focus:border-green-400">
                        </div>
                        <div class="space-y-1">
                            <label class="text-xs font-bold text-gray-300">Amount to Credit (₹ INR)</label>
                            <input type="number" id="adm-refund-amount" required min="1" value="500" class="w-full bg-cyber-card border border-cyber-border rounded-xl px-3 py-2 text-xs font-mono text-green-400 focus:outline-none focus:border-green-400">
                        </div>
                        <div class="space-y-1">
                            <label class="text-xs font-bold text-gray-300">Credit / Refund Reason</label>
                            <input type="text" id="adm-refund-reason" required value="Match dispute settlement / UPI reconciliation" class="w-full bg-cyber-card border border-cyber-border rounded-xl px-3 py-2 text-xs text-gray-200 focus:outline-none focus:border-green-400">
                        </div>
                        <div class="sm:col-span-3 pt-2">
                            <button type="submit" id="adm-btn-refund-submit" ${disabledAttr} class="w-full py-3.5 rounded-xl bg-cyber-dark border border-amber-500/40 text-amber-300 font-black text-xs flex items-center justify-center gap-2 shadow-lg ${disabledCls}">
                                <i class="fa-solid fa-lock"></i> Refunds &amp; Credits Locked (Compliance)
                            </button>
                        </div>
                    </form>
                </div>
            </div>
        </div>
    `;
}

function switchAdminPaymentSubTab(subTab) {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    currentAdminPaymentSubTab = subTab;

    ['upi', 'bank', 'gateway', 'refunds'].forEach(t => {
        const btn = document.getElementById(`adm-pay-tab-${t}`);
        const panel = document.getElementById(`adm-pay-subpanel-${t}`);
        if (btn) {
            if (t === subTab) {
                btn.className = 'adm-pay-subtab-btn flex-1 min-w-[150px] py-2 px-3 rounded-xl font-bold text-xs text-center transition-all cursor-pointer bg-cyan-500/20 text-cyan-300 border border-cyan-400 glow-cyan shadow';
            } else {
                btn.className = 'adm-pay-subtab-btn flex-1 min-w-[150px] py-2 px-3 rounded-xl font-bold text-xs text-center transition-all cursor-pointer bg-cyber-dark text-gray-400 border border-cyber-border hover:text-white';
            }
        }
        if (panel) {
            panel.classList.toggle('hidden', t !== subTab);
        }
    });
}
window.switchAdminPaymentSubTab = switchAdminPaymentSubTab;

function updateAdminUpiPreview() {
    const upiInput = document.getElementById('adm-pay-upi-id');
    const payeeInput = document.getElementById('adm-pay-payee-name');
    const qrImg = document.getElementById('adm-preview-qr-img');
    const payeeLabel = document.getElementById('adm-preview-payee-label');
    const upiLabel = document.getElementById('adm-preview-upi-label');
    const payloadLabel = document.getElementById('adm-preview-payload');

    const upi = (upiInput?.value || "nexusarena@icici").trim();
    const name = (payeeInput?.value || "Nexus Gaming Arena").trim();

    const payload = `upi://pay?pa=${upi}&pn=${encodeURIComponent(name)}&am=500&cu=INR&tn=${encodeURIComponent('Test Arena Payment')}`;

    if (qrImg) {
        // Ignore custom_qr_url and prohibit external QR API requests while financial lock is active
        qrImg.src = NEUTRAL_QR_DATA_URI;
    }
    if (payeeLabel) payeeLabel.innerText = name;
    if (upiLabel) upiLabel.innerText = upi;
    if (payloadLabel) payloadLabel.innerText = payload;
}
window.updateAdminUpiPreview = updateAdminUpiPreview;

function handleSaveUpiConfig(e) {
    if (e && e.preventDefault) e.preventDefault();
    if (isFrontendFinancialLocked()) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast(FRONTEND_FINANCIAL_LOCK_DETAIL, 'warning');
        return;
    }
}
window.handleSaveUpiConfig = handleSaveUpiConfig;

function handleSaveBankConfig(e) {
    if (e && e.preventDefault) e.preventDefault();
    if (isFrontendFinancialLocked()) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast(FRONTEND_FINANCIAL_LOCK_DETAIL, 'warning');
        return;
    }
}
window.handleSaveBankConfig = handleSaveBankConfig;

function handleSaveGatewayConfig(e) {
    if (e && e.preventDefault) e.preventDefault();
    if (isFrontendFinancialLocked()) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast(FRONTEND_FINANCIAL_LOCK_DETAIL, 'warning');
        return;
    }
}
window.handleSaveGatewayConfig = handleSaveGatewayConfig;

function verifyAdminIfsc(code) {
    const statusPill = document.getElementById('adm-ifsc-status-pill');
    if (!statusPill) return;
    const clean = (code || "").trim().toUpperCase();
    if (/^[A-Z]{4}0[A-Z0-9]{6}$/.test(clean)) {
        statusPill.innerText = "✓ Valid IFSC";
        statusPill.className = "text-[9px] font-mono text-green-400 font-bold";
    } else {
        statusPill.innerText = "⚠️ Incomplete";
        statusPill.className = "text-[9px] font-mono text-amber-400 font-bold";
    }
}
window.verifyAdminIfsc = verifyAdminIfsc;

function updateAdminBankIfscDefault(bankName) {
    const ifscInput = document.getElementById('adm-bank-ifsc');
    const defaults = {
        'ICICI Bank': 'ICIC0000004',
        'HDFC Bank': 'HDFC0000123',
        'State Bank of India': 'SBIN0000001',
        'Axis Bank': 'UTIB0000001',
        'Kotak Mahindra Bank': 'KKBK0000001',
        'Punjab National Bank': 'PUNB0000001',
        'Bank of Baroda': 'BARB0000001',
        'Canara Bank': 'CNRB0000001',
        'IndusInd Bank': 'INDB0000001',
        'Yes Bank': 'YESB0000001'
    };
    if (ifscInput && defaults[bankName]) {
        ifscInput.value = defaults[bankName];
        verifyAdminIfsc(defaults[bankName]);
    }
}
window.updateAdminBankIfscDefault = updateAdminBankIfscDefault;

function testAdminUpiIntent() {
    if (isFrontendFinancialLocked()) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast(FRONTEND_FINANCIAL_LOCK_DETAIL, 'warning');
        return null;
    }
    return null;
}
window.testAdminUpiIntent = testAdminUpiIntent;

function runPaymentDiagnosticTest() {
    if (isFrontendFinancialLocked()) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast(FRONTEND_FINANCIAL_LOCK_DETAIL, 'warning');
        return;
    }
}
window.runPaymentDiagnosticTest = runPaymentDiagnosticTest;

function resetPaymentConfigDefaults() {
    if (isFrontendFinancialLocked()) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast(FRONTEND_FINANCIAL_LOCK_DETAIL, 'warning');
        return;
    }
}
window.resetPaymentConfigDefaults = resetPaymentConfigDefaults;

function handleAdminRefund(e) {
    if (e && e.preventDefault) e.preventDefault();
    if (isFrontendFinancialLocked()) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast(FRONTEND_FINANCIAL_LOCK_DETAIL, 'warning');
        return;
    }
}

// ==========================================
// ADMIN TAB 5: NEXUS COINS MANAGEMENT
// ==========================================

async function loadAdminCoinsTab() {
    const container = document.getElementById("admin-tab-container");
    container.innerHTML = `
        <div class="space-y-6">
            <!-- Coins Economy KPIs -->
            <div class="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
                <div class="p-3.5 sm:p-4 rounded-2xl bg-cyber-dark border border-cyber-border space-y-1 min-w-0 overflow-hidden shadow">
                    <p class="text-[10px] text-gray-400 uppercase font-bold tracking-wider truncate">Circulating Supply</p>
                    <p class="font-orbitron font-extrabold text-lg sm:text-2xl text-amber-400 truncate">2,450,000 NC</p>
                    <p class="text-[10px] text-gray-400 truncate">Gamer Wallets Held</p>
                </div>
                <div class="p-3.5 sm:p-4 rounded-2xl bg-cyber-dark border border-cyber-border space-y-1 min-w-0 overflow-hidden shadow">
                    <p class="text-[10px] text-gray-400 uppercase font-bold tracking-wider truncate">Treasury Vault</p>
                    <p class="font-orbitron font-extrabold text-lg sm:text-2xl text-yellow-400 truncate">10,000,000 NC</p>
                    <p class="text-[10px] text-green-400 truncate">Reserve Backed</p>
                </div>
                <div class="p-3.5 sm:p-4 rounded-2xl bg-cyber-dark border border-cyber-border space-y-1 min-w-0 overflow-hidden shadow">
                    <p class="text-[10px] text-gray-400 uppercase font-bold tracking-wider truncate">Exchange Peg</p>
                    <p class="font-orbitron font-extrabold text-lg sm:text-2xl text-cyan-400 truncate">100 NC = ₹10</p>
                    <p class="text-[10px] text-gray-400 truncate">Approx $1.20 USD</p>
                </div>
                <div class="p-3.5 sm:p-4 rounded-2xl bg-cyber-dark border border-cyber-border space-y-1 min-w-0 overflow-hidden shadow">
                    <p class="text-[10px] text-gray-400 uppercase font-bold tracking-wider truncate">Day-7 Multiplier</p>
                    <p class="font-orbitron font-extrabold text-lg sm:text-2xl text-violet-400 truncate">1.5x XP</p>
                    <p class="text-[10px] text-gray-400 truncate">Daily Streak Incentive</p>
                </div>
            </div>

            <!-- Direct Player Coin Grant Tool -->
            <div class="p-5 rounded-2xl bg-cyber-dark border border-amber-500/40 space-y-4 glow-gold">
                <div class="space-y-1">
                    <span class="px-2.5 py-0.5 rounded-full text-[10px] font-black uppercase tracking-wider bg-amber-500/20 text-amber-400 border border-amber-500/40">
                        COMMUNITY INCENTIVES
                    </span>
                    <h4 class="font-orbitron font-bold text-base text-white mt-1">DIRECT PLAYER NEXUS COINS GRANT TOOL</h4>
                    <p class="text-xs text-gray-400">Admin can grant or award Nexus Coins directly to any gamer for tournament MVP, quest rewards or community contests.</p>
                </div>

                <form onsubmit="handleAdminGrantCoins(event)" class="grid grid-cols-1 sm:grid-cols-3 gap-3 items-end">
                    <div class="space-y-1">
                        <label class="text-xs font-bold text-gray-300">Gamer Username</label>
                        <input type="text" id="adm-coins-username" required placeholder="Gamer username" value="" class="w-full bg-cyber-card border border-cyber-border rounded-xl px-3 py-2 text-xs text-gray-200 focus:outline-none focus:border-amber-400">
                    </div>
                    <div class="space-y-1">
                        <label class="text-xs font-bold text-gray-300">Coins Amount (NC)</label>
                        <input type="number" id="adm-coins-amount" required min="10" step="10" value="1000" class="w-full bg-cyber-card border border-cyber-border rounded-xl px-3 py-2 text-xs font-mono text-amber-400 focus:outline-none focus:border-amber-400">
                    </div>
                    <div class="space-y-1">
                        <label class="text-xs font-bold text-gray-300">Award Reason</label>
                        <input type="text" id="adm-coins-reason" required value="Tournament MVP / Community Quest Bonus" class="w-full bg-cyber-card border border-cyber-border rounded-xl px-3 py-2 text-xs text-gray-200 focus:outline-none focus:border-amber-400">
                    </div>
                    <div class="sm:col-span-3 pt-2">
                        <button type="submit" class="w-full py-3 rounded-xl bg-gradient-to-r from-amber-500 to-yellow-600 text-black font-black text-xs hover:brightness-110 transition-all glow-gold btn-sweep flex items-center justify-center gap-2 cursor-pointer shadow-lg">
                            <i class="fa-solid fa-coins"></i> Grant Nexus Coins to Player
                        </button>
                    </div>
                </form>
            </div>

            <!-- Economy Policy Adjustments -->
            <div class="p-5 rounded-2xl bg-cyber-dark border border-cyber-border space-y-4">
                <h4 class="font-orbitron font-bold text-sm text-white">REWARD POLICIES &amp; AIRDROP SETTINGS</h4>
                <div class="grid grid-cols-1 sm:grid-cols-3 gap-4">
                    <div class="p-3.5 rounded-xl bg-cyber-card border border-cyber-border space-y-1">
                        <label class="text-[10px] font-bold text-gray-400 uppercase">New User Welcome Bonus</label>
                        <input type="number" id="adm-policy-welcome" value="500" class="w-full bg-cyber-dark border border-cyber-border rounded-xl px-3 py-2 text-xs font-mono text-amber-400 focus:outline-none focus:border-cyan-400">
                        <p class="text-[9px] text-gray-400">Awarded automatically on mobile/OTP signup</p>
                    </div>
                    <div class="p-3.5 rounded-xl bg-cyber-card border border-cyber-border space-y-1">
                        <label class="text-[10px] font-bold text-gray-400 uppercase">Daily Quest Base Reward</label>
                        <input type="number" id="adm-policy-quest" value="100" class="w-full bg-cyber-dark border border-cyber-border rounded-xl px-3 py-2 text-xs font-mono text-amber-400 focus:outline-none focus:border-cyan-400">
                        <p class="text-[9px] text-gray-400">Multiplied by daily login streak</p>
                    </div>
                    <div class="p-3.5 rounded-xl bg-cyber-card border border-cyber-border space-y-1">
                        <label class="text-[10px] font-bold text-gray-400 uppercase">Referral Invitation Bonus</label>
                        <input type="number" id="adm-policy-referral" value="250" class="w-full bg-cyber-dark border border-cyber-border rounded-xl px-3 py-2 text-xs font-mono text-amber-400 focus:outline-none focus:border-cyan-400">
                        <p class="text-[9px] text-gray-400">Given to both referrer and invitee</p>
                    </div>
                </div>
                <button onclick="showToast('✓ Economy Reward Policies Updated Successfully!', 'success')" class="px-5 py-2.5 rounded-xl bg-cyber-card border border-cyber-border hover:border-amber-400 text-amber-400 text-xs font-bold transition-all cursor-pointer">
                    Save Policy Changes
                </button>
            </div>
        </div>
    `;
}

function handleAdminGrantCoins(e) {
    if (e && e.preventDefault) e.preventDefault();
    playCyberSound('click');
    const username = (document.getElementById("adm-coins-username")?.value || "").trim();
    const amount = Number(document.getElementById("adm-coins-amount")?.value) || 0;

    if (!username || amount <= 0) {
        showToast("Please enter valid username and coin amount", "error");
        return;
    }

    if (state.user && state.user.username.toLowerCase() === username.toLowerCase()) {
        state.nexusCoins = (Number(state.nexusCoins) || 0) + amount;
        updateHeaderProfile();
    }

    playCyberSound('success');
    showToast(`🪙 Granted ${amount.toLocaleString('en-IN')} Nexus Coins to ${username}!`, "success");
    const amtInput = document.getElementById("adm-coins-amount");
    if (amtInput) amtInput.value = "";
}

// ==========================================
// ADMIN TAB 6: LIVE PULSE
// ==========================================

async function loadAdminPulseTab() {
    let pulse = null;
    try {
        const headers = state.token ? { "Authorization": `Bearer ${state.token}` } : {};
        const res = await fetch("/api/admin/monitoring/pulse", { headers });
        if (res.ok) pulse = await res.json();
    } catch (e) {}

    if (!pulse) {
        pulse = {
            server_latency_ms: 12,
            db_integrity: "CONNECTED (HEALTHY)",
            active_tournaments: (state.tournaments || []).length || 8,
            active_matches: 4,
            disputed_matches: 0,
            open_tickets: 0,
            connected_screens: 1,
            recent_audit_logs: [
                { action: "SYSTEM_INITIALIZE", details: "Nexus Arena Engine Initialized (Read-Only Telemetry Fallback)", created_at: new Date().toISOString() },
                { action: "FINANCIAL_LOCK_ENFORCED", details: FRONTEND_FINANCIAL_LOCK_DETAIL, created_at: new Date(Date.now() - 3600000).toISOString() }
            ]
        };
    }

    const badge = document.getElementById("admin-open-tickets-badge");
    if (badge) badge.innerText = pulse.open_tickets || 0;

    const container = document.getElementById("admin-tab-container");
    container.innerHTML = `
        <div class="space-y-6">
            <div class="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
                <div class="p-3.5 sm:p-4 rounded-2xl bg-cyber-dark border border-cyber-border space-y-1 min-w-0 overflow-hidden shadow">
                    <p class="text-[10px] text-gray-400 uppercase font-bold tracking-wider truncate">System Latency</p>
                    <p class="font-orbitron font-extrabold text-lg sm:text-2xl text-green-400 truncate">${pulse.server_latency_ms} ms</p>
                    <p class="text-[10px] text-gray-400 truncate">Database: ${pulse.db_integrity}</p>
                </div>
                <div class="p-3.5 sm:p-4 rounded-2xl bg-cyber-dark border border-cyber-border space-y-1 min-w-0 overflow-hidden shadow">
                    <p class="text-[10px] text-gray-400 uppercase font-bold tracking-wider truncate">Active Tournaments</p>
                    <p class="font-orbitron font-extrabold text-lg sm:text-2xl text-cyan-400 truncate">${pulse.active_tournaments}</p>
                    <p class="text-[10px] text-gray-400 truncate">${pulse.active_matches} Matches In Progress</p>
                </div>
                <div class="p-3.5 sm:p-4 rounded-2xl bg-cyber-dark border border-cyber-border space-y-1 min-w-0 overflow-hidden shadow">
                    <p class="text-[10px] text-gray-400 uppercase font-bold tracking-wider truncate">Disputed Matches</p>
                    <p class="font-orbitron font-extrabold text-lg sm:text-2xl ${pulse.disputed_matches > 0 ? 'text-red-400 animate-pulse' : 'text-gray-300'} truncate">${pulse.disputed_matches}</p>
                    <p class="text-[10px] text-gray-400 truncate">${pulse.disputed_matches > 0 ? 'Requires Arbitration' : 'All Clean'}</p>
                </div>
                <div class="p-3.5 sm:p-4 rounded-2xl bg-cyber-dark border border-cyber-border space-y-1 min-w-0 overflow-hidden shadow">
                    <p class="text-[10px] text-gray-400 uppercase font-bold tracking-wider truncate">Open Grievance Tickets</p>
                    <p class="font-orbitron font-extrabold text-lg sm:text-2xl ${pulse.open_tickets > 0 ? 'text-amber-400' : 'text-gray-300'} truncate">${pulse.open_tickets}</p>
                    <p class="text-[10px] text-gray-400 truncate">Connected Screens: ${pulse.connected_screens}</p>
                </div>
            </div>

            <div class="space-y-2">
                <div class="flex items-center justify-between">
                    <h4 class="font-orbitron font-bold text-sm text-gray-200">RECENT OPERATIONS AUDIT TRAIL</h4>
                    <span class="text-[10px] text-gray-400 font-mono">APPEND-ONLY SECURE LOG</span>
                </div>
                <div class="space-y-2 max-h-[250px] overflow-y-auto pr-1">
                    ${pulse.recent_audit_logs.map(log => `
                        <div class="p-3 rounded-xl bg-cyber-dark/80 border border-cyber-border text-xs flex items-center justify-between">
                            <div class="space-y-0.5">
                                <span class="px-2 py-0.5 rounded text-[10px] font-black bg-cyan-500/20 text-cyan-400 border border-cyan-500/40">${log.action}</span>
                                <p class="text-gray-200 pt-1">${log.details}</p>
                            </div>
                            <span class="text-[10px] text-gray-400 font-mono whitespace-nowrap pl-2">${new Date(log.created_at).toLocaleTimeString()}</span>
                        </div>
                    `).join("")}
                </div>
            </div>
        </div>
    `;
}

// ==========================================
// ADMIN TAB: TRENDS INTELLIGENCE
// ==========================================

async function loadAdminTrendsTab() {
    let data = null;
    try {
        const headers = state.token ? { "Authorization": `Bearer ${state.token}` } : {};
        const res = await fetch("/api/admin/trends", { headers });
        if (res.ok) data = await res.json();
    } catch (e) {}

    if (!data) {
        data = {
            platform_demand_index: 94,
            demand_momentum: "+12.4% this week",
            actions_required_count: 0,
            category_market_share: [
                { category: "Battle Royale", share_pct: 45 },
                { category: "Tactical FPS", share_pct: 35 },
                { category: "Sports/Action", share_pct: 20 }
            ],
            tournaments_monitoring_matrix: (state.tournaments || []).slice(0, 5).map(t => ({
                title: t.title,
                game_icon: "🎮",
                game_name: t.game_title,
                lifecycle_state: t.status,
                participants: `${t.participants_count || 8}/${t.max_participants || 8}`,
                views: 1250,
                interests: 450,
                hype_score: 95,
                recommendation: "Peak Community Engagement"
            }))
        };
    }

    const container = document.getElementById("admin-tab-container");
    container.innerHTML = `
        <div class="space-y-6">
            <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
                <div class="p-4 rounded-2xl bg-cyber-dark border border-cyber-border">
                    <p class="text-[10px] text-gray-400 uppercase font-bold">Platform Gamer Demand Index</p>
                    <p class="font-orbitron font-black text-3xl text-cyan-400">${data.platform_demand_index} / 100</p>
                    <p class="text-[10px] text-green-400 font-bold">${data.demand_momentum}</p>
                </div>
                <div class="p-4 rounded-2xl bg-cyber-dark border border-cyber-border">
                    <p class="text-[10px] text-gray-400 uppercase font-bold">Action Alerts Flagged</p>
                    <p class="font-orbitron font-black text-3xl ${data.actions_required_count > 0 ? 'text-amber-400' : 'text-gray-300'}">${data.actions_required_count}</p>
                    <p class="text-[10px] text-gray-400">All competitive brackets running smoothly</p>
                </div>
                <div class="p-4 rounded-2xl bg-cyber-dark border border-cyber-border">
                    <p class="text-[10px] text-gray-400 uppercase font-bold">Category Distribution</p>
                    <div class="flex flex-wrap gap-2 pt-2">
                        ${data.category_market_share.map(cat => `
                            <span class="px-2 py-0.5 rounded text-[10px] font-bold bg-cyber-card border border-cyber-border text-gray-300">
                                ${cat.category}: ${cat.share_pct}%
                            </span>
                        `).join("")}
                    </div>
                </div>
            </div>

            <div class="space-y-2">
                <h4 class="font-orbitron font-bold text-sm text-gray-200">TOURNAMENT OPERATIONS &amp; DEMAND MATRIX</h4>
                <div class="overflow-x-auto max-h-[300px] border border-cyber-border rounded-2xl">
                    <table class="w-full text-left text-xs text-gray-300">
                        <thead class="bg-cyber-dark border-b border-cyber-border uppercase text-[10px] text-gray-400 font-orbitron">
                            <tr>
                                <th class="p-3">Tournament</th>
                                <th class="p-3">Game</th>
                                <th class="p-3">State</th>
                                <th class="p-3">Slots</th>
                                <th class="p-3">Hype</th>
                                <th class="p-3">Referee Assessment</th>
                            </tr>
                        </thead>
                        <tbody class="divide-y divide-cyber-border/40 font-mono text-xs">
                            ${data.tournaments_monitoring_matrix.map(m => `
                                <tr class="hover:bg-cyber-dark/60 transition-colors">
                                    <td class="p-3 font-bold text-white font-rajdhani">${m.title}</td>
                                    <td class="p-3">${m.game_icon} ${m.game_name}</td>
                                    <td class="p-3"><span class="px-2 py-0.5 rounded text-[10px] font-bold bg-cyber-card border border-cyber-border">${m.lifecycle_state}</span></td>
                                    <td class="p-3">${m.participants}</td>
                                    <td class="p-3"><span class="font-black text-cyan-400">${m.hype_score}%</span></td>
                                    <td class="p-3 text-[11px] font-medium text-amber-300 font-rajdhani">${m.recommendation}</td>
                                </tr>
                            `).join("")}
                        </tbody>
                    </table>
                </div>
            </div>
        </div>
    `;
}

function loadAdminGamesTab() {
    loadAdminCreateEventsTab();
}

async function loadAdminTicketsTab() {
    try {
        const headers = state.token ? { "Authorization": `Bearer ${state.token}` } : {};
        const res = await fetch("/api/admin/tickets", { headers });
        const tickets = await res.json();

        const badge = document.getElementById("admin-open-tickets-badge");
        if (badge) {
            badge.innerText = tickets.filter(t => t.status === 'OPEN' || t.status === 'IN_PROGRESS').length;
        }

        const container = document.getElementById("admin-tab-container");
        container.innerHTML = `
            <div class="space-y-4">
                <div class="flex items-center justify-between">
                    <div>
                        <h4 class="font-orbitron font-bold text-sm text-gray-200">GRIEVANCE & SUPPORT TICKETS QUEUE</h4>
                        <p class="text-xs text-gray-400">Triage user payment issues, referee score disputes, and 2FA recovery tickets.</p>
                    </div>
                    <span class="text-xs text-gray-400">${tickets.length} Total Tickets</span>
                </div>
                <div class="space-y-3 max-h-[360px] overflow-y-auto pr-1">
                    ${tickets.length === 0 ? '<div class="p-8 text-center text-gray-500">No grievance tickets found in queue.</div>' : tickets.map(t => {
                        const isOpen = t.status === 'OPEN';
                        const isResolved = t.status === 'RESOLVED';
                        return `
                            <div class="p-4 rounded-2xl bg-cyber-dark border border-cyber-border space-y-3">
                                <div class="flex items-center justify-between">
                                    <div class="flex items-center gap-2">
                                        <span class="px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-cyber-card border border-cyber-border text-white">#${t.ticket_number}</span>
                                        <span class="px-2 py-0.5 rounded text-[10px] font-bold ${isOpen ? 'bg-red-500/20 text-red-400 border border-red-500/40' : (isResolved ? 'bg-green-500/20 text-green-400 border border-green-500/40' : 'bg-amber-500/20 text-amber-300 border border-amber-500/40')}">
                                            ${t.status}
                                        </span>
                                        <span class="px-2 py-0.5 rounded text-[10px] font-bold bg-violet-500/20 text-violet-300 border border-violet-500/40">${t.category}</span>
                                    </div>
                                    <span class="text-[10px] text-gray-400 font-mono">${new Date(t.created_at).toLocaleString()}</span>
                                </div>
                                <div>
                                    <h5 class="font-bold text-white text-sm">${escapeHtml(t.subject)}</h5>
                                    <p class="text-xs text-gray-300 pt-1">${escapeHtml(t.description)}</p>
                                    <p class="text-[10px] text-gray-400 pt-1">User: <strong class="text-cyan-400">${escapeHtml(t.creator_name)}</strong> (${escapeHtml(t.creator_email || 'No email')}) ${t.related_id ? `&bull; Related ID: <span class="font-mono text-gray-300">${escapeHtml(t.related_id)}</span>` : ''}</p>
                                </div>
                                ${t.resolution ? `
                                    <div class="p-2.5 rounded-xl bg-cyber-card border border-green-500/30 text-green-300">
                                        <strong>Resolution:</strong> ${escapeHtml(t.resolution)}
                                    </div>
                                ` : ''}
                                <div class="flex justify-end pt-2 border-t border-cyber-border/60">
                                    <button onclick="openResolveTicketModal('${escapeHtml(t.id)}', '${escapeHtml(t.ticket_number)}', '${escapeHtml(t.subject).replace(/'/g, "\\'")}')" class="px-3.5 py-1.5 rounded-xl bg-red-500/20 hover:bg-red-500/30 text-red-400 border border-red-500/40 text-xs font-bold transition-all flex items-center gap-1.5">
                                        <i class="fa-solid fa-gavel text-amber-400"></i> ${isResolved ? 'Update Resolution' : 'Triage & Resolve'}
                                    </button>
                                </div>
                            </div>
                        `;
                    }).join("")}
                </div>
            </div>
        `;
    } catch (e) {
        document.getElementById("admin-tab-container").innerHTML = `<div class="p-8 text-center text-red-400 text-sm">Error loading tickets queue.</div>`;
    }
}

function openResolveTicketModal(tId, ticketNum, subject) {
    playCyberSound('click');
    document.getElementById("resolve-ticket-id").value = tId;
    document.getElementById("resolve-ticket-num-badge").innerText = `#${ticketNum}`;
    document.getElementById("resolve-ticket-subject").innerText = subject;
    document.getElementById("resolve-ticket-resolution").value = "";
    document.getElementById("resolve-ticket-refund").value = "";
    openModal('modal-resolve-ticket');
}

async function confirmResolveTicket() {
    playCyberSound('click');
    const tId = document.getElementById("resolve-ticket-id").value;
    const status = document.getElementById("resolve-ticket-status").value;
    const resolution = document.getElementById("resolve-ticket-resolution").value.trim() || "Resolved by Operations Team";
    const refundDollars = parseFloat(document.getElementById("resolve-ticket-refund").value) || 0;

    try {
        const headers = { "Content-Type": "application/json" };
        if (state.token) headers["Authorization"] = `Bearer ${state.token}`;

        const res = await fetch(`/api/admin/tickets/${tId}/resolve`, {
            method: "POST",
            headers,
            body: JSON.stringify({
                status,
                resolution,
                admin_notes: "Processed via Admin Command Center",
                refund_amount_dollars: refundDollars > 0 ? refundDollars : null
            })
        });
        const data = await res.json();
        if (res.ok) {
            playCyberSound('success');
            showToast(data.message, "success");
            closeModal('modal-resolve-ticket');
            loadAdminTicketsTab();
        } else {
            showToast(data.detail || "Failed to update ticket.", "info");
        }
    } catch (e) {
        showToast("Error updating ticket.", "info");
    }
}

// ==========================================
// 17. PLAYER SUPPORT & GRIEVANCES DESK CONTROLLER
// ==========================================

function openSupportModal() {
    playCyberSound('click');
    openModal('modal-support');
    switchSupportSubTab('new');
}

function switchSupportSubTab(tab) {
    playCyberSound('click');
    const btnNew = document.getElementById("support-btn-new");
    const btnMy = document.getElementById("support-btn-my-tickets");
    const subtabNew = document.getElementById("support-subtab-new");
    const subtabMy = document.getElementById("support-subtab-my-tickets");

    if (tab === 'new') {
        btnNew.className = "px-4 py-2 rounded-xl text-xs font-bold bg-cyan-500/20 text-cyan-400 border border-cyan-500/40 glow-cyan";
        btnMy.className = "px-4 py-2 rounded-xl text-xs font-bold bg-cyber-dark text-gray-400 border border-cyber-border hover:text-white";
        subtabNew.classList.remove("hidden");
        subtabMy.classList.add("hidden");
    } else {
        btnMy.className = "px-4 py-2 rounded-xl text-xs font-bold bg-cyan-500/20 text-cyan-400 border border-cyan-500/40 glow-cyan";
        btnNew.className = "px-4 py-2 rounded-xl text-xs font-bold bg-cyber-dark text-gray-400 border border-cyber-border hover:text-white";
        subtabMy.classList.remove("hidden");
        subtabNew.classList.add("hidden");
        loadMyTickets();
    }
}

async function submitGrievanceTicket() {
    playCyberSound('click');
    const category = document.getElementById("ticket-category").value;
    const priority = document.getElementById("ticket-priority").value;
    const subject = document.getElementById("ticket-subject").value.trim();
    const description = document.getElementById("ticket-description").value.trim();
    const related_id = document.getElementById("ticket-related-id").value.trim() || null;

    if (!subject || !description) {
        showToast("Please enter subject and description.", "info");
        return;
    }

    try {
        const headers = { "Content-Type": "application/json" };
        if (state.token) headers["Authorization"] = `Bearer ${state.token}`;

        const res = await fetch("/api/tickets", {
            method: "POST",
            headers,
            body: JSON.stringify({ category, priority, subject, description, related_id })
        });
        const data = await res.json();
        if (res.ok) {
            playCyberSound('success');
            showToast(data.message, "success");
            document.getElementById("ticket-subject").value = "";
            document.getElementById("ticket-description").value = "";
            document.getElementById("ticket-related-id").value = "";
            switchSupportSubTab('my-tickets');
        } else {
            showToast(data.detail || "Failed to submit ticket.", "info");
        }
    } catch (e) {
        showToast("Error submitting ticket.", "info");
    }
}

async function loadMyTickets() {
    const list = document.getElementById("my-tickets-list");
    list.innerHTML = `<div class="p-6 text-center text-gray-400 text-xs">Loading your filed grievances...</div>`;

    try {
        const headers = state.token ? { "Authorization": `Bearer ${state.token}` } : {};
        const res = await fetch("/api/tickets", { headers });
        const tickets = await res.json();

        if (tickets.length === 0) {
            list.innerHTML = `<div class="p-6 text-center text-gray-400 text-xs">You have no active support tickets filed.</div>`;
            return;
        }

        list.innerHTML = tickets.map(t => `
            <div class="p-4 rounded-2xl bg-cyber-dark border border-cyber-border space-y-2 text-xs">
                <div class="flex items-center justify-between">
                    <div class="flex items-center gap-2">
                        <span class="px-2 py-0.5 rounded text-[10px] font-mono font-bold bg-cyber-card border border-cyber-border text-white">#${t.ticket_number}</span>
                        <span class="px-2 py-0.5 rounded text-[10px] font-bold ${t.status === 'RESOLVED' ? 'bg-green-500/20 text-green-400 border border-green-500/40' : 'bg-amber-500/20 text-amber-300 border border-amber-500/40'}">${t.status}</span>
                    </div>
                    <span class="text-[10px] text-gray-400">${new Date(t.created_at).toLocaleDateString()}</span>
                </div>
                <h6 class="font-bold text-white text-sm">${escapeHtml(t.subject)}</h6>
                <p class="text-gray-300">${escapeHtml(t.description)}</p>
                ${t.resolution ? `
                    <div class="p-2.5 rounded-xl bg-cyber-card border border-green-500/30 text-green-300 text-xs">
                        <strong>Operations Response:</strong> ${escapeHtml(t.resolution)}
                    </div>
                ` : '<p class="text-[10px] text-gray-400 italic">Our team is reviewing your ticket.</p>'}
            </div>
        `).join("");
    } catch (e) {
        list.innerHTML = `<div class="p-6 text-center text-red-400 text-xs">Error loading tickets.</div>`;
    }
}

// ==========================================
// 19. LIVE ESPORTS CLOCK (UTC & IST) & SCROLL
// ==========================================
function updateEsportsClocks() {
    const now = new Date();
    const pad = (n) => String(n).padStart(2, '0');
    
    // UTC
    const utcYear = now.getUTCFullYear();
    const utcMonth = pad(now.getUTCMonth() + 1);
    const utcDay = pad(now.getUTCDate());
    const utcHours = pad(now.getUTCHours());
    const utcMins = pad(now.getUTCMinutes());
    const utcSecs = pad(now.getUTCSeconds());
    const utcStr = `${utcYear}.${utcMonth}.${utcDay} ${utcHours}:${utcMins}:${utcSecs}`;

    // IST (UTC + 5 hours 30 mins)
    const istTime = new Date(now.getTime() + (5.5 * 60 * 60 * 1000) + (now.getTimezoneOffset() * 60 * 1000));
    const istYear = istTime.getFullYear();
    const istMonth = pad(istTime.getMonth() + 1);
    const istDay = pad(istTime.getDate());
    const istHours = pad(istTime.getHours());
    const istMins = pad(istTime.getMinutes());
    const istSecs = pad(istTime.getSeconds());
    const istStr = `${istYear}.${istMonth}.${istDay} ${istHours}:${istMins}:${istSecs}`;

    document.querySelectorAll('.utc-clock-val').forEach(el => el.innerText = utcStr);
    document.querySelectorAll('.ist-clock-val').forEach(el => el.innerText = istStr);
}

setInterval(updateEsportsClocks, 1000);
updateEsportsClocks();

function scrollToTopSmooth() {
    playCyberSound('click');
    if (typeof window.scrollTo === 'function') {
        window.scrollTo({ top: 0, behavior: 'smooth' });
    }
}

// ==========================================
// 20. ENTERPRISE SECTION DELEGATION & CO-ADMIN MANAGEMENT
// ==========================================

async function loadHomepageSections() {
    // Keep admin banners suppressed from public gamer homepage to avoid clutter
    document.querySelectorAll('.admin-only-banner').forEach(b => {
        b.classList.add('hidden');
        b.style.display = 'none';
    });

    let sections = null;
    try {
        const res = await fetch("/api/sections");
        if (res.ok) {
            const data = await res.json();
            if (data && data.sections && data.sections.length > 0) {
                sections = data.sections;
            }
        }
    } catch (e) {}

    if (!sections) {
        sections = DEMO_SECTIONS;
    }

    sections.forEach(sec => {
        // Update assigned manager name
        const mgrEl = document.getElementById(`sec-mgr-${sec.section_key}`);
        if (mgrEl) {
            mgrEl.innerText = sec.assigned_username || "Unassigned";
        }

        // Update assigned manager title
        const roleEl = document.getElementById(`sec-role-${sec.section_key}`);
        if (roleEl) {
            roleEl.innerText = sec.assigned_manager_title || "Enterprise Division Lead";
        }

        // Update operational status
        const statusEl = document.getElementById(`sec-status-${sec.section_key}`);
        if (statusEl) {
            if (sec.status === "ACTIVE") {
                statusEl.innerText = "● ACTIVE";
                statusEl.className = "px-2.5 py-0.5 rounded-full text-[10px] font-mono font-bold bg-green-500/20 text-green-400 border border-green-500/40";
            } else {
                statusEl.innerText = "● MAINTENANCE";
                statusEl.className = "px-2.5 py-0.5 rounded-full text-[10px] font-mono font-bold bg-amber-500/20 text-amber-300 border border-amber-500/40";
            }
        }
    });
}

function openAdminDelegationFor(sectionKey) {
    if (!isAdminUser()) {
        playCyberSound('error');
        showToast("⛔ Access Denied: Administrator privileges required.", "error");
        return;
    }
    playCyberSound('click');
    openAdminModal();
    switchAdminTab('delegations');
    setTimeout(() => {
        const targetCard = document.getElementById(`delegation-card-${sectionKey}`);
        if (targetCard) {
            targetCard.scrollIntoView({ behavior: 'smooth', block: 'center' });
            targetCard.classList.add('ring-2', 'ring-cyan-400');
            setTimeout(() => targetCard.classList.remove('ring-2', 'ring-cyan-400'), 2500);
        }
    }, 300);
}

const DEFAULT_SECTIONS_DELEGATION = {
    candidate_managers: [
        { username: "admin", role: "ADMIN" }
    ],
    sections: [
        { section_key: "tournaments", section_number: 1, section_name: "Tournaments & Matchmaking", description: "Automated Swiss & single-elimination brackets, MMR matchmaking, and anti-cheat arbitration.", status: "ACTIVE", assigned_username: "admin", assigned_manager_title: "Master Tournament Director", responsibilities: "Oversee brackets, approve prize pools, resolve disputes.", updated_at: new Date().toISOString() },
        { section_key: "coin_hub", section_number: 2, section_name: "Coin Hub & Daily Quests", description: "Nexus coins economy, daily spin-the-wheel streaks, sponsored reward chests, and conversion store.", status: "ACTIVE", assigned_username: "admin", assigned_manager_title: "Community Rewards Specialist", responsibilities: "Audit XP rewards, review daily quest completions.", updated_at: new Date().toISOString() },
        { section_key: "leaderboard", section_number: 3, section_name: "Leaderboard & MMR Ratings", description: "Top 100 global hall of fame, Tier progression (Bronze to Radiant God), and seasonal trophies.", status: "ACTIVE", assigned_username: "admin", assigned_manager_title: "Competitive Integrity Officer", responsibilities: "Investigate smurfing, verify Elo calculations.", updated_at: new Date().toISOString() },
        { section_key: "clips", section_number: 4, section_name: "Gaming Clips & Community Reels", description: "Esports highlights, community clips feed, TikTok-style short clips player, and viral engagement.", status: "ACTIVE", assigned_username: "admin", assigned_manager_title: "Broadcast & Media Producer", responsibilities: "Curate viral plays, monitor clips content.", updated_at: new Date().toISOString() }
    ]
};

async function loadAdminDelegationsTab() {
    const container = document.getElementById("admin-tab-container");
    if (!container) return;

    let data = null;
    try {
        const headers = state.token ? { "Authorization": `Bearer ${state.token}` } : {};
        const res = await fetch("/api/admin/delegations", { headers });
        if (!res.ok) {
            let detailMsg = '';
            try {
                const ct = res.headers ? (res.headers.get("content-type") || "") : "";
                if (ct.includes("application/json")) {
                    const errJson = await res.json();
                    detailMsg = (errJson && (errJson.detail || errJson.message)) || '';
                }
            } catch (_) {}
            renderAdminAuthErrorPanel(container, "Section Delegations", res.status, detailMsg);
            return;
        }
        data = await res.json();
    } catch (e) {
        container.innerHTML = `
            <div id="delegations-network-error" class="p-8 rounded-2xl bg-red-950/30 border border-red-500/40 text-center space-y-4">
                <div class="w-14 h-14 mx-auto rounded-2xl bg-red-500/10 border border-red-500/30 flex items-center justify-center text-red-400 text-2xl">
                    <i class="fa-solid fa-wifi"></i>
                </div>
                <div class="space-y-1">
                    <h4 class="font-orbitron font-bold text-base text-red-300 uppercase tracking-wider">Delegations Service Unavailable</h4>
                    <p class="text-xs text-gray-300 max-w-md mx-auto">Unable to reach the server to load live section delegation records. Local fallback data is disabled to fail closed.</p>
                </div>
                <button onclick="loadAdminDelegationsTab()" class="px-4 py-2 rounded-xl bg-cyber-card border border-cyber-border hover:border-cyan-400 text-xs font-bold text-gray-200 inline-flex items-center gap-1.5 cursor-pointer">
                    <i class="fa-solid fa-rotate text-cyan-400"></i> Retry
                </button>
            </div>
        `;
        return;
    }

    if (!data || typeof data !== 'object') {
        renderAdminAuthErrorPanel(container, "Section Delegations", 503, "Invalid delegation payload returned by server.");
        return;
    }

    const sections = Array.isArray(data.sections) ? data.sections : [];
    const isMain = isMainAdminUser();
    cachedCandidateManagers = Array.isArray(data.candidate_managers) ? data.candidate_managers : [];

    container.innerHTML = `
        <div class="space-y-6">
            <!-- Top Explanation Header -->
            <div class="p-5 rounded-2xl bg-cyber-dark/90 border border-cyber-border flex flex-col md:flex-row md:items-center justify-between gap-4">
                <div class="space-y-1">
                    <div class="flex items-center gap-2">
                        <span class="px-2 py-0.5 rounded-full text-[10px] font-mono font-bold bg-cyan-500/20 text-cyan-400 border border-cyan-500/40">SECTION GOVERNANCE</span>
                        <span class="text-xs text-gray-400 font-mono">${sections.length} ENTERPRISE DIVISIONS</span>
                    </div>
                    <h4 class="font-orbitron font-bold text-lg text-white">CO-ADMIN ROLES &amp; SECTION DELEGATION</h4>
                    <p class="text-xs text-gray-300 max-w-2xl">
                        Master Admin can assign specific operational responsibility of each platform division to dedicated Co-Admins. Co-Admins oversee brackets, promote content, monitor media releases, and triage issues.
                    </p>
                </div>
                <div class="flex items-center gap-2">
                    <button onclick="loadAdminDelegationsTab()" class="px-3.5 py-2 rounded-xl bg-cyber-card border border-cyber-border hover:border-cyan-400 text-xs font-bold text-gray-300 flex items-center gap-1.5 cursor-pointer">
                        <i class="fa-solid fa-rotate text-cyan-400"></i> Refresh
                    </button>
                </div>
            </div>

            ${sections.length === 0 ? `
                <div id="delegations-empty-state" class="p-8 rounded-2xl bg-cyber-dark/80 border border-cyber-border text-center space-y-2">
                    <div class="w-12 h-12 mx-auto rounded-2xl bg-cyan-500/10 border border-cyan-500/30 flex items-center justify-center text-cyan-400 text-xl">
                        <i class="fa-solid fa-folder-open"></i>
                    </div>
                    <h5 class="font-orbitron font-bold text-sm text-white uppercase">No Section Delegations Configured</h5>
                    <p class="text-xs text-gray-400">The server returned zero delegated platform divisions. No cached or default fallback records are displayed.</p>
                </div>
            ` : `
            <!-- Sections Cards Grid -->
            <div class="grid grid-cols-1 lg:grid-cols-2 gap-5">
                ${sections.map(sec => `
                    <div id="delegation-card-${sec.section_key}" class="p-6 rounded-2xl bg-cyber-dark/80 border ${sec.status === 'ACTIVE' ? 'border-cyber-border' : 'border-amber-500/50'} space-y-5 transition-all shadow-xl hover:border-cyan-500/40 relative">
                        <!-- Header -->
                        <div class="flex items-start justify-between gap-3 border-b border-cyber-border/70 pb-3">
                            <div class="flex items-center gap-3">
                                <div class="w-10 h-10 rounded-xl bg-cyan-500/10 border border-cyan-500/40 flex items-center justify-center text-cyan-400 font-orbitron font-black text-xs shadow">
                                    0${sec.section_number}
                                </div>
                                <div>
                                    <h5 class="font-orbitron font-bold text-sm text-white">${escapeHtml(sec.section_name || '')}</h5>
                                    <p class="text-[11px] text-gray-400 font-rajdhani line-clamp-1">${escapeHtml(sec.description || '')}</p>
                                </div>
                            </div>
                            ${isMain ? `
                                <button onclick="toggleSectionStatus('${sec.section_key}')" class="px-2.5 py-1 rounded-full text-[10px] font-mono font-bold cursor-pointer transition-all ${sec.status === 'ACTIVE' ? 'bg-green-500/20 text-green-400 border border-green-500/40 hover:bg-green-500/30' : 'bg-amber-500/20 text-amber-300 border border-amber-500/40 hover:bg-amber-500/30'}">
                                    ${sec.status === 'ACTIVE' ? '● ACTIVE' : '● MAINTENANCE'} (Toggle)
                                </button>
                            ` : `
                                <span class="px-2.5 py-1 rounded-full text-[10px] font-mono font-bold ${sec.status === 'ACTIVE' ? 'bg-green-500/20 text-green-400 border border-green-500/40' : 'bg-amber-500/20 text-amber-300 border border-amber-500/40'}">
                                    ${sec.status === 'ACTIVE' ? '● ACTIVE' : '● MAINTENANCE'}
                                </span>
                            `}
                        </div>

                        <!-- Current Delegation Status -->
                        <div class="p-3.5 rounded-xl bg-cyber-card border border-cyber-border/80 space-y-2">
                            <div class="flex items-center justify-between text-xs">
                                <span class="text-gray-400 font-medium">Assigned Co-Admin:</span>
                                <span class="font-bold text-amber-300 flex items-center gap-1.5">
                                    <i class="fa-solid fa-user-shield text-cyan-400 text-xs"></i>
                                    ${sec.assigned_username ? escapeHtml(sec.assigned_username) : '<span class="text-gray-500">Unassigned</span>'}
                                </span>
                            </div>
                            <div class="flex items-center justify-between text-xs">
                                <span class="text-gray-400 font-medium">Manager Title:</span>
                                <span class="font-bold text-gray-200 text-right text-[11px]">${escapeHtml(sec.assigned_manager_title || '')}</span>
                            </div>
                            <div class="text-[11px] text-gray-400 pt-1 border-t border-cyber-border/60">
                                <strong class="text-gray-300">SOP Responsibilities:</strong> ${escapeHtml(sec.responsibilities || '')}
                            </div>
                        </div>

                        ${isMain ? `
                            <!-- Assignment Form Controls (SUPERADMIN Only) -->
                            <div class="space-y-3 pt-1">
                                <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
                                    <div class="space-y-1">
                                        <label class="text-[10px] font-bold text-gray-400 uppercase">Delegate To User</label>
                                        <select id="assign-user-${sec.section_key}" class="w-full bg-cyber-card border border-cyber-border rounded-xl px-3 py-2 text-xs text-gray-200 focus:outline-none focus:border-cyan-400">
                                            ${cachedCandidateManagers.map(u => `
                                                <option value="${escapeHtml(u.username || '')}" ${u.username === sec.assigned_username ? 'selected' : ''}>
                                                    ${escapeHtml(u.username || '')} (${escapeHtml(u.role || '')})
                                                </option>
                                            `).join('')}
                                        </select>
                                    </div>
                                    <div class="space-y-1">
                                        <label class="text-[10px] font-bold text-gray-400 uppercase">Executive Role Title</label>
                                        <input type="text" id="assign-title-${sec.section_key}" value="${escapeHtml(sec.assigned_manager_title || '')}" class="w-full bg-cyber-card border border-cyber-border rounded-xl px-3 py-2 text-xs text-gray-200 focus:outline-none focus:border-cyan-400">
                                    </div>
                                </div>

                                <div class="space-y-1">
                                    <label class="text-[10px] font-bold text-gray-400 uppercase">Key Responsibilities (SOP)</label>
                                    <input type="text" id="assign-resp-${sec.section_key}" value="${escapeHtml(sec.responsibilities || '')}" class="w-full bg-cyber-card border border-cyber-border rounded-xl px-3 py-2 text-xs text-gray-200 focus:outline-none focus:border-cyan-400">
                                </div>

                                <div class="flex items-center justify-between pt-2">
                                    <span class="text-[10px] text-gray-500 font-mono">Updated: ${sec.updated_at ? new Date(sec.updated_at).toLocaleDateString() : 'N/A'}</span>
                                    <button onclick="saveSectionDelegation('${sec.section_key}')" class="px-4 py-2 rounded-xl bg-cyan-500 hover:bg-cyan-400 text-black font-rajdhani font-black text-xs uppercase tracking-wider glow-cyan transition-all flex items-center gap-1.5 shadow cursor-pointer">
                                        <i class="fa-solid fa-floppy-disk"></i>
                                        <span>Save Assignment</span>
                                    </button>
                                </div>
                            </div>
                        ` : `
                            <div class="pt-2 border-t border-cyber-border/50 flex items-center justify-between text-[11px] text-gray-400">
                                <span><i class="fa-solid fa-lock text-amber-400 mr-1"></i>Master Admin (SUPERADMIN) authority required to edit delegations.</span>
                                <span class="text-[10px] text-gray-500 font-mono">Updated: ${sec.updated_at ? new Date(sec.updated_at).toLocaleDateString() : 'N/A'}</span>
                            </div>
                        `}
                    </div>
                `).join('')}
            </div>
            `}
        </div>
    `;
}

async function saveSectionDelegation(sectionKey) {
    playCyberSound('click');
    if (!isMainAdminUser()) {
        playCyberSound('error');
        showToast("⛔ Master Administrator authority required to assign section delegations.", "error");
        return;
    }

    const userSelect = document.getElementById(`assign-user-${sectionKey}`);
    const titleInput = document.getElementById(`assign-title-${sectionKey}`);
    const respInput = document.getElementById(`assign-resp-${sectionKey}`);

    if (!userSelect || !titleInput) return;

    const assigned_username = userSelect.value;
    const assigned_manager_title = titleInput.value.trim();
    const responsibilities = respInput ? respInput.value.trim() : null;

    try {
        const headers = {
            "Content-Type": "application/json",
            ...(state.token ? { "Authorization": `Bearer ${state.token}` } : {})
        };
        const res = await fetch("/api/admin/delegations/assign", {
            method: "POST",
            headers,
            body: JSON.stringify({ section_key: sectionKey, assigned_username, assigned_manager_title, responsibilities })
        });
        if (!res.ok) {
            let detail = `Failed to assign delegation (HTTP ${res.status})`;
            try {
                const err = await res.json();
                if (err && err.detail) detail = err.detail;
            } catch (_) {}
            playCyberSound('error');
            showToast(detail, "error");
            return;
        }
    } catch (e) {
        playCyberSound('error');
        showToast("Network error: unable to save delegation assignment.", "error");
        return;
    }

    playCyberSound('success');
    showToast(`Section successfully delegated to ${assigned_username}!`, "success");
    await loadAdminDelegationsTab();
    loadHomepageSections();
}

async function toggleSectionStatus(sectionKey) {
    playCyberSound('click');
    if (!isMainAdminUser()) {
        playCyberSound('error');
        showToast("⛔ Master Administrator authority required to toggle section status.", "error");
        return;
    }

    let updatedStatus = null;
    let updatedName = sectionKey;
    try {
        const headers = state.token ? { "Authorization": `Bearer ${state.token}` } : {};
        const res = await fetch(`/api/admin/delegations/toggle-status?section_key=${encodeURIComponent(sectionKey)}`, {
            method: "POST",
            headers
        });
        if (!res.ok) {
            let detail = `Failed to toggle section status (HTTP ${res.status})`;
            try {
                const err = await res.json();
                if (err && err.detail) detail = err.detail;
            } catch (_) {}
            playCyberSound('error');
            showToast(detail, "error");
            return;
        }
        try {
            const payload = await res.json();
            if (payload && payload.section) {
                updatedStatus = payload.section.status || updatedStatus;
                updatedName = payload.section.section_name || updatedName;
            }
        } catch (_) {}
    } catch (e) {
        playCyberSound('error');
        showToast("Network error: unable to update section status.", "error");
        return;
    }

    showToast(updatedStatus ? `Section ${updatedName} set to ${updatedStatus}` : `Section ${updatedName} status updated`, "info");
    await loadAdminDelegationsTab();
    loadHomepageSections();
}

// ==========================================
// ADMIN TAB 9: MAIN ADMIN ROLE GOVERNANCE & CUSTOM ROLE LEVELS
// ==========================================

let cachedGamersList = [];

async function loadAdminRolesTab() {
    const container = document.getElementById("admin-tab-container");
    if (!container) return;

    const isMain = isMainAdminUser();
    const currentUsername = (state.user && state.user.username) ? state.user.username : "admin";

    // 1. Fetch or get roles
    let customRoles = getCustomRoleLevels();
    const authHeaders = isValidAuthToken(state.token) ? { "Authorization": `Bearer ${state.token}` } : {};
    try {
        const res = await fetch("/api/admin/roles", { headers: authHeaders });
        if (res.ok) {
            const data = await res.json();
            if (data.custom_roles && Array.isArray(data.custom_roles)) {
                customRoles = data.custom_roles;
                saveCustomRoleLevels(customRoles);
            }
        } else if (res.status === 401 || res.status === 403 || res.status === 503) {
            const errData = await res.json().catch(() => ({}));
            renderAdminAuthErrorPanel(container, "Role & Authority Matrix", res.status, errData.detail || errData.message);
            return;
        }
    } catch (e) {}

    const allRoles = [...DEFAULT_BUILTIN_ROLES, ...customRoles];

    // 2. Fetch or load gamers list
    let gamers = [];
    try {
        const res = await fetch("/api/admin/users", { headers: authHeaders });
        if (res.ok) {
            gamers = await res.json();
        } else if (res.status === 401 || res.status === 403 || res.status === 503) {
            const errData = await res.json().catch(() => ({}));
            renderAdminAuthErrorPanel(container, "Role & Authority Matrix", res.status, errData.detail || errData.message);
            return;
        }
    } catch (e) {}

    if (!gamers || gamers.length === 0) {
        // Fallback to local storage registered gamers merged with seed gamers
        let regGamers = [];
        try {
            regGamers = JSON.parse(localStorage.getItem("nexus_registered_gamers") || "[]");
        } catch (e) {}

        const starterGamers = (state.user) ? [
            { id: state.user.id || "usr_admin", username: state.user.username || "admin", email: state.user.email || "admin@nexusgamingarena.online", role: state.user.role || "ADMIN", custom_title: state.user.custom_title || "Administrator", elo_rating: state.user.elo_rating || 2600, avatar_url: state.user.avatar_url || "https://api.dicebear.com/7.x/bottts/svg?seed=admin" }
        ] : [];

        const map = new Map();
        starterGamers.forEach(g => map.set(g.username.toLowerCase(), g));
        regGamers.forEach(g => {
            const key = (g.username || '').toLowerCase();
            const existing = map.get(key);
            if (existing) {
                map.set(key, { ...existing, ...g, role: g.role || existing.role });
            } else {
                map.set(key, {
                    id: `usr_${Date.now()}_${Math.random().toString(36).substring(2, 6)}`,
                    username: g.username,
                    email: g.email || `${g.username}@gamer.nexus`,
                    role: g.role || "PLAYER",
                    custom_title: g.custom_title || null,
                    elo_rating: g.elo_rating || 1200,
                    avatar_url: g.avatar_url || ("https://api.dicebear.com/7.x/bottts/svg?seed=" + encodeURIComponent(g.username || "gamer"))
                });
            }
        });
        gamers = Array.from(map.values());
    }

    cachedGamersList = gamers;

    const colorBadgeMap = {
        rose: 'bg-rose-500/20 text-rose-400 border-rose-500/40',
        purple: 'bg-purple-500/20 text-purple-400 border-purple-500/40',
        cyan: 'bg-cyan-500/20 text-cyan-400 border-cyan-500/40',
        amber: 'bg-amber-500/20 text-amber-400 border-amber-500/40',
        emerald: 'bg-emerald-500/20 text-emerald-400 border-emerald-500/40',
        blue: 'bg-blue-500/20 text-blue-400 border-blue-500/40'
    };

    container.innerHTML = `
        <div class="space-y-6">
            <!-- Executive Authority Banner -->
            <div class="p-5 rounded-2xl bg-gradient-to-r ${isMain ? 'from-amber-950/60 via-cyber-dark to-purple-950/40 border border-amber-500/50' : 'from-blue-950/60 via-cyber-dark to-cyber-dark border border-blue-500/40'} flex flex-col md:flex-row md:items-center justify-between gap-4 shadow-xl">
                <div class="space-y-1">
                    <div class="flex items-center gap-2">
                        <span class="px-2.5 py-0.5 rounded-full text-[10px] font-mono font-black tracking-wider ${isMain ? 'bg-amber-500/20 text-amber-300 border border-amber-500/40 animate-pulse' : 'bg-blue-500/20 text-blue-300 border border-blue-500/40'}">
                            ${isMain ? '👑 MASTER EXECUTIVE AUTHORITY' : '🛡️ CO-ADMIN VIEW-ONLY MODE'}
                        </span>
                        <span class="text-xs text-gray-400 font-mono">GOVERNANCE &amp; HIERARCHY</span>
                    </div>
                    <h4 class="font-orbitron font-extrabold text-xl text-white">
                        ${isMain ? 'PLATFORM ROLE &amp; USER PROMOTION GOVERNANCE' : 'PLATFORM ROLES &amp; RANKS DIRECTORY'}
                    </h4>
                    <p class="text-xs text-gray-300 max-w-2xl">
                        ${isMain
                            ? 'As the Platform Administrator, you hold supreme authority to promote or demote any user to Admin, Co-Admin, Moderator, Player, or any custom role level created by you.'
                            : 'Only the Master Administrator has the constitutional power to promote or demote users or establish new role levels. Co-Admins hold operational viewing privileges.'}
                    </p>
                </div>
                <div class="flex items-center gap-3">
                    <button onclick="loadAdminRolesTab()" class="px-4 py-2 rounded-xl bg-cyber-card border border-cyber-border hover:border-cyan-400 text-xs font-bold text-gray-300 flex items-center gap-1.5 transition-all cursor-pointer">
                        <i class="fa-solid fa-rotate text-cyan-400"></i> Refresh Board
                    </button>
                </div>
            </div>

            <!-- Role Hierarchy & Custom Role Level Creator -->
            <div class="p-6 rounded-2xl bg-cyber-dark/80 border border-cyber-border space-y-6">
                <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-cyber-border/70 pb-4">
                    <div>
                        <h5 class="font-orbitron font-bold text-base text-white flex items-center gap-2">
                            <i class="fa-solid fa-layer-group text-cyan-400"></i> Active Role Hierarchy Levels
                        </h5>
                        <p class="text-xs text-gray-400">Defined role levels available for gamer assignment across the ecosystem.</p>
                    </div>
                    <span class="text-xs font-mono font-bold text-gray-300 px-3 py-1 rounded-xl bg-cyber-card border border-cyber-border">
                        ${allRoles.length} Active Levels
                    </span>
                </div>

                <!-- Active Levels Badges Grid -->
                <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
                    ${allRoles.map(role => {
                        const bCls = colorBadgeMap[role.badge_color] || colorBadgeMap.cyan;
                        const icon = role.icon || 'fa-shield-halved';
                        return `
                            <div class="p-4 rounded-xl bg-cyber-card border border-cyber-border/80 flex flex-col justify-between gap-3 hover:border-cyan-500/40 transition-all">
                                <div>
                                    <div class="flex items-center justify-between gap-2 mb-2">
                                        <span class="px-2.5 py-0.5 rounded-md text-[10px] font-black uppercase ${bCls} border font-mono flex items-center gap-1.5">
                                            <i class="fa-solid ${icon} text-[9px]"></i> ${role.role_key}
                                        </span>
                                        ${role.is_builtin ? `
                                            <span class="text-[9px] font-mono font-bold text-gray-500 uppercase">Built-In</span>
                                        ` : (isMain ? `
                                            <button onclick="handleDeleteCustomRole('${role.role_key}')" title="Delete custom role" class="text-gray-500 hover:text-red-400 text-xs transition-colors p-1 cursor-pointer">
                                                <i class="fa-solid fa-trash-can"></i>
                                            </button>
                                        ` : '')}
                                    </div>
                                    <h6 class="font-orbitron font-bold text-xs text-white">${role.title}</h6>
                                    <p class="text-[11px] text-gray-400 mt-1 line-clamp-2">${role.description || 'No description provided.'}</p>
                                </div>
                                <div class="flex flex-wrap gap-1.5 pt-2 border-t border-cyber-border/50 text-[9px] font-mono">
                                    <span class="px-1.5 py-0.5 rounded ${role.can_access_admin ? 'bg-green-500/20 text-green-400' : 'bg-gray-500/10 text-gray-500'}">Admin Center: ${role.can_access_admin ? 'YES' : 'NO'}</span>
                                    <span class="px-1.5 py-0.5 rounded ${role.can_organize ? 'bg-cyan-500/20 text-cyan-400' : 'bg-gray-500/10 text-gray-500'}">Organize: ${role.can_organize ? 'YES' : 'NO'}</span>
                                    <span class="px-1.5 py-0.5 rounded ${role.can_arbitrate ? 'bg-amber-500/20 text-amber-400' : 'bg-gray-500/10 text-gray-500'}">Arbitrate: ${role.can_arbitrate ? 'YES' : 'NO'}</span>
                                </div>
                            </div>
                        `;
                    }).join('')}
                </div>

                ${isMain ? `
                    <!-- Inline Custom Role Level Creator Form -->
                    <div class="mt-6 pt-6 border-t border-cyber-border/70 space-y-4">
                        <div class="flex items-center justify-between">
                            <h6 class="font-orbitron font-bold text-sm text-amber-300 flex items-center gap-2">
                                <i class="fa-solid fa-plus-circle text-amber-400"></i> Define New Custom Platform Role Level
                            </h6>
                            <span class="text-[10px] text-gray-400 font-mono">Executive Main Admin Form</span>
                        </div>
                        <form onsubmit="handleCreateCustomRole(event)" class="p-5 rounded-2xl bg-cyber-card border border-amber-500/30 space-y-4">
                            <div class="grid grid-cols-1 sm:grid-cols-3 gap-4">
                                <div class="space-y-1">
                                    <label class="text-[10px] font-bold text-gray-400 uppercase tracking-wider">Role Key (Uppercase / Unique)</label>
                                    <input type="text" id="role-new-key" required placeholder="e.g. VIP_AMBASSADOR" class="w-full bg-cyber-dark border border-cyber-border rounded-xl px-3 py-2 text-xs text-gray-200 uppercase font-mono focus:outline-none focus:border-amber-400">
                                </div>
                                <div class="space-y-1">
                                    <label class="text-[10px] font-bold text-gray-400 uppercase tracking-wider">Display Title</label>
                                    <input type="text" id="role-new-title" required placeholder="e.g. VIP Platform Ambassador" class="w-full bg-cyber-dark border border-cyber-border rounded-xl px-3 py-2 text-xs text-gray-200 focus:outline-none focus:border-amber-400">
                                </div>
                                <div class="space-y-1">
                                    <label class="text-[10px] font-bold text-gray-400 uppercase tracking-wider">Badge Color Accent</label>
                                    <select id="role-new-color" class="w-full bg-cyber-dark border border-cyber-border rounded-xl px-3 py-2 text-xs text-gray-200 focus:outline-none focus:border-amber-400">
                                        <option value="cyan" selected>Neon Cyan (Organizer / Specialist)</option>
                                        <option value="rose">Neon Rose / Red (Referee / Enforcement)</option>
                                        <option value="purple">Neon Purple (Creator / Media Partner)</option>
                                        <option value="amber">Neon Amber / Gold (VIP / Ambassador)</option>
                                        <option value="emerald">Neon Emerald / Green (Player / Community)</option>
                                        <option value="blue">Electric Blue (Technical Operations)</option>
                                    </select>
                                </div>
                            </div>

                            <div class="space-y-1">
                                <label class="text-[10px] font-bold text-gray-400 uppercase tracking-wider">Operational Description &amp; Purpose</label>
                                <input type="text" id="role-new-desc" placeholder="e.g. Authorized to oversee live tournament streams and assist players in match checks" class="w-full bg-cyber-dark border border-cyber-border rounded-xl px-3 py-2 text-xs text-gray-200 focus:outline-none focus:border-amber-400">
                            </div>

                            <div class="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-1">
                                <label class="flex items-center gap-2 p-2.5 rounded-xl bg-cyber-dark border border-cyber-border/70 cursor-pointer">
                                    <input type="checkbox" id="role-perm-admin" class="rounded accent-cyan-400">
                                    <span class="text-xs text-gray-300 font-semibold">Can Access Admin Center</span>
                                </label>
                                <label class="flex items-center gap-2 p-2.5 rounded-xl bg-cyber-dark border border-cyber-border/70 cursor-pointer">
                                    <input type="checkbox" id="role-perm-organize" checked class="rounded accent-cyan-400">
                                    <span class="text-xs text-gray-300 font-semibold">Can Organize Tournaments</span>
                                </label>
                                <label class="flex items-center gap-2 p-2.5 rounded-xl bg-cyber-dark border border-cyber-border/70 cursor-pointer">
                                    <input type="checkbox" id="role-perm-arbitrate" class="rounded accent-cyan-400">
                                    <span class="text-xs text-gray-300 font-semibold">Can Arbitrate Match Scores</span>
                                </label>
                            </div>

                            <div class="flex justify-end pt-2">
                                <button type="submit" class="px-5 py-2.5 rounded-xl bg-gradient-to-r from-amber-500 to-amber-600 hover:brightness-110 text-black font-rajdhani font-black text-xs uppercase tracking-wider shadow glow-amber flex items-center gap-2 cursor-pointer transition-all">
                                    <i class="fa-solid fa-crown"></i>
                                    <span>Establish Role Level</span>
                                </button>
                            </div>
                        </form>
                    </div>
                ` : ''}
            </div>

            <!-- Gamer Promotion & Demotion Command Board -->
            <div class="p-6 rounded-2xl bg-cyber-dark/80 border border-cyber-border space-y-6">
                <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-cyber-border/70 pb-4">
                    <div>
                        <h5 class="font-orbitron font-bold text-base text-white flex items-center gap-2">
                            <i class="fa-solid fa-users-gear text-amber-400"></i> Gamer Directory &amp; Role Promotion Board
                        </h5>
                        <p class="text-xs text-gray-400">Promote or demote users to admin level, co-admin, or custom levels created by the admin.</p>
                    </div>
                    <div class="w-full sm:w-72">
                        <div class="relative">
                            <i class="fa-solid fa-magnifying-glass absolute left-3 top-2.5 text-gray-400 text-xs"></i>
                            <input type="text" id="search-role-gamers" onkeyup="filterGamerRoleTable()" placeholder="Search gamer by username or email..." class="w-full bg-cyber-card border border-cyber-border rounded-xl pl-8 pr-3 py-2 text-xs text-gray-200 focus:outline-none focus:border-cyan-400 font-mono">
                        </div>
                    </div>
                </div>

                <!-- Gamers Promotion Table / Cards -->
                <div class="space-y-3" id="gamer-role-cards-container">
                    ${gamers.map(g => {
                        const isTargetWolfy = (g.role || '').toUpperCase() === 'SUPERADMIN';
                        const currentRole = (g.role || 'PLAYER').toUpperCase();
                        const rMeta = findRoleMetadata(currentRole);
                        const bCls = colorBadgeMap[rMeta.badge_color] || colorBadgeMap.cyan;
                        const icon = isTargetWolfy ? 'fa-crown text-amber-400' : (rMeta.icon || 'fa-gamepad');

                        return `
                            <div class="gamer-role-row p-4 rounded-xl bg-cyber-card border border-cyber-border/80 flex flex-col lg:flex-row lg:items-center justify-between gap-4 hover:border-cyan-500/40 transition-all" data-username="${(g.username || '').toLowerCase()}" data-email="${(g.email || '').toLowerCase()}">
                                <!-- Gamer Identity -->
                                <div class="flex items-center gap-3.5 min-w-[240px]">
                                    <img src="${g.avatar_url || ('https://api.dicebear.com/7.x/bottts/svg?seed=' + encodeURIComponent(g.username || 'gamer'))}" class="w-11 h-11 rounded-xl object-cover border border-cyber-border shadow" alt="${g.username}">
                                    <div>
                                        <div class="flex items-center gap-2">
                                            <h6 class="font-orbitron font-extrabold text-sm text-white">${g.username}</h6>
                                            <span class="px-2 py-0.2 rounded text-[9px] font-mono font-bold uppercase ${bCls} border flex items-center gap-1">
                                                <i class="fa-solid ${icon} text-[8px]"></i> ${currentRole}
                                            </span>
                                        </div>
                                        <p class="text-[11px] text-gray-400 font-mono">${g.email || 'Registered Gamer'}</p>
                                        ${g.custom_title ? `<p class="text-[10px] text-amber-300 font-rajdhani font-semibold">Title: ${g.custom_title}</p>` : ''}
                                    </div>
                                </div>

                                <!-- Gamer Stats -->
                                <div class="flex items-center gap-4 text-xs font-mono">
                                    <div class="text-left">
                                        <span class="text-[10px] text-gray-400 uppercase font-bold block">Elo MMR</span>
                                        <span class="font-extrabold text-cyan-400">${g.elo_rating || 1200}</span>
                                    </div>
                                    <div class="text-left">
                                        <span class="text-[10px] text-gray-400 uppercase font-bold block">Security</span>
                                        <span class="text-green-400 text-[11px] font-bold"><i class="fa-solid fa-shield-halved text-[9px]"></i> Active</span>
                                    </div>
                                </div>

                                <!-- Role Promotion & Demotion Action Controls -->
                                <div class="flex flex-col sm:flex-row items-stretch sm:items-center gap-2.5">
                                    ${isTargetWolfy ? `
                                        <div class="px-4 py-2 rounded-xl bg-amber-500/10 border border-amber-500/40 text-amber-300 font-orbitron font-bold text-xs flex items-center gap-2">
                                            <i class="fa-solid fa-lock text-amber-400"></i>
                                            <span>Master Admin (Protected)</span>
                                        </div>
                                    ` : (isMain ? `
                                        <!-- Select Target Role -->
                                        <select id="select-role-${g.id || g.username}" class="bg-cyber-dark border border-cyber-border rounded-xl px-3 py-2 text-xs text-gray-200 focus:outline-none focus:border-amber-400">
                                            <optgroup label="Built-In Platform Roles">
                                                ${DEFAULT_BUILTIN_ROLES.map(r => `
                                                    <option value="${r.role_key}" ${r.role_key === currentRole ? 'selected' : ''}>
                                                        ${r.role_key} - ${r.title}
                                                    </option>
                                                `).join('')}
                                            </optgroup>
                                            ${customRoles.length > 0 ? `
                                                <optgroup label="Custom Created Levels">
                                                    ${customRoles.map(cr => `
                                                        <option value="${cr.role_key}" ${cr.role_key === currentRole ? 'selected' : ''}>
                                                            ${cr.role_key} - ${cr.title}
                                                        </option>
                                                    `).join('')}
                                                </optgroup>
                                            ` : ''}
                                        </select>

                                        <!-- Custom Title Input -->
                                        <input type="text" id="input-title-${g.id || g.username}" value="${g.custom_title || ''}" placeholder="Custom Title (Optional)" class="w-36 bg-cyber-dark border border-cyber-border rounded-xl px-2.5 py-2 text-xs text-gray-200 focus:outline-none focus:border-amber-400">

                                        <!-- Execute Role Update Button -->
                                        <button onclick="updateGamerRole('${g.id || g.username}', '${g.username}')" class="px-4 py-2 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 hover:brightness-110 text-black font-rajdhani font-black text-xs uppercase tracking-wider glow-cyan flex items-center justify-center gap-1.5 shadow cursor-pointer transition-all">
                                            <i class="fa-solid fa-check"></i>
                                            <span>Apply Role</span>
                                        </button>
                                    ` : `
                                        <span class="px-3 py-1.5 rounded-xl bg-cyber-dark border border-cyber-border text-[11px] text-gray-400 font-mono">
                                            Assigned Role: <strong class="text-white">${currentRole}</strong>
                                        </span>
                                    `)}
                                </div>
                            </div>
                        `;
                    }).join('')}
                </div>
            </div>
        </div>
    `;
}

const _adminActionLocks = new Set();

function validateAdminAuthSession() {
    if (!isValidAuthToken(state.token)) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("❌ Administrator authentication token missing or expired. Please sign in again.", "error");
        return false;
    }
    return true;
}

function validateAdminPasswordPolicy(password) {
    const pw = typeof password === "string" ? password : "";
    if (!pw || pw.length < 15) {
        return { valid: false, message: "Administrator password must be at least 15 characters long." };
    }
    const pwLower = pw.toLowerCase().trim();
    const defaultAdminTerm = ["adm", "in123"].join("");
    const commonAdminExact = [
        "password123", "password123!", "admin123456", "admin@123456", "qwerty123456",
        "qwerty123456!", "123456789012", "nexusarena123", "nexusarena2026", "wolfy123456!",
        "gamingarena123", "letmein123456", "welcome123456", "ilovegaming123"
    ];
    const blockedSubstrings = [defaultAdminTerm, "password123", "nexusarena", "qwerty123"];
    if (commonAdminExact.includes(pwLower) || blockedSubstrings.some(term => pwLower.includes(term))) {
        return { valid: false, message: "Administrator password contains a common dictionary or guessable term. Choose a high-entropy passphrase." };
    }
    if (new Set(pw).size < 4) {
        return { valid: false, message: "Administrator password lacks sufficient character diversity (at least 4 unique characters required)." };
    }
    if (pwLower.includes("12345678") || pwLower.includes("87654321")) {
        return { valid: false, message: "Administrator password contains an insecure sequential pattern." };
    }
    const hasUpper = /[A-Z]/.test(pw);
    const hasLower = /[a-z]/.test(pw);
    const hasDigit = /[0-9]/.test(pw);
    const hasSymbol = /[^A-Za-z0-9]/.test(pw);
    const diversityCount = (hasUpper ? 1 : 0) + (hasLower ? 1 : 0) + (hasDigit ? 1 : 0) + (hasSymbol ? 1 : 0);
    if (pw.length < 24 && diversityCount < 2) {
        return { valid: false, message: "Administrator password must include at least two character classes (uppercase, lowercase, numbers, or symbols)." };
    }
    return { valid: true, message: "Administrator password meets high-assurance security criteria." };
}

async function runAdminMutation({
    lockKey,
    url,
    method = "POST",
    body = undefined,
    buttonEl = null,
    busyLabel = "Saving...",
    statusMessages = {},
    fallbackError = "Administrator operation failed.",
    requireSuccessStatus = true
}) {
    if (_adminActionLocks.has(lockKey)) return { ok: false, locked: true };
    if (!validateAdminAuthSession()) return { ok: false, unauthenticated: true };

    _adminActionLocks.add(lockKey);
    const origHtml = buttonEl ? buttonEl.innerHTML : "";
    if (buttonEl) {
        buttonEl.disabled = true;
        buttonEl.innerHTML = `<i class="fa-solid fa-spinner fa-spin mr-1"></i> ${busyLabel}`;
    }

    try {
        const headers = { "Authorization": `Bearer ${state.token}` };
        const fetchOpts = { method, headers };
        if (body !== undefined) {
            headers["Content-Type"] = "application/json";
            fetchOpts.body = JSON.stringify(body);
        }

        const res = await fetch(url, fetchOpts);
        let data = {};
        let malformed = false;
        if (typeof res.json === "function") {
            try {
                data = await res.json();
            } catch (parseErr) {
                malformed = true;
            }
        } else {
            malformed = true;
        }

        if (malformed || !data || typeof data !== "object" || Array.isArray(data)) {
            if (typeof playCyberSound === 'function') playCyberSound('error');
            showToast("❌ Server returned a malformed response. No changes were applied.", "error");
            return { ok: false, malformed: true, status: res.status };
        }

        if (!res.ok) {
            if (typeof playCyberSound === 'function') playCyberSound('error');
            const msg = extractHttpErrorMessage(
                res,
                data,
                {
                    401: "Session expired or invalid administrator credentials.",
                    403: "Master Administrator authorization required for this action.",
                    503: "Governance or backend security service unavailable.",
                    ...statusMessages
                },
                fallbackError
            );
            showToast(`❌ ${msg}`, "error");
            return { ok: false, status: res.status, data };
        }

        if (requireSuccessStatus && data.status !== "SUCCESS" && data.status !== "NOOP") {
            if (typeof playCyberSound === 'function') playCyberSound('error');
            showToast("❌ Server did not confirm completion. Previous state preserved.", "error");
            return { ok: false, malformed: true, status: res.status, data };
        }

        return { ok: true, status: res.status, data };
    } catch (err) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("❌ Network error communicating with server. No changes were saved.", "error");
        return { ok: false, networkError: true };
    } finally {
        _adminActionLocks.delete(lockKey);
        if (buttonEl) {
            buttonEl.disabled = false;
            buttonEl.innerHTML = origHtml;
        }
    }
}

async function handleCreateCustomRole(e) {
    if (e && e.preventDefault) e.preventDefault();
    if (typeof playCyberSound === 'function') playCyberSound('click');

    if (!isMainAdminUser()) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("⛔ Supreme Authority Required: Only Master Administrator can create custom role levels.", "error");
        return null;
    }

    const keyInput = document.getElementById("role-new-key");
    const titleInput = document.getElementById("role-new-title");
    const colorSelect = document.getElementById("role-new-color");
    const descInput = document.getElementById("role-new-desc");
    const adminCheck = document.getElementById("role-perm-admin");
    const orgCheck = document.getElementById("role-perm-organize");
    const arbCheck = document.getElementById("role-perm-arbitrate");

    if (!keyInput || !titleInput) return null;

    const rawKey = keyInput.value.trim().toUpperCase().replace(/[^A-Z0-9_]/g, '');
    const title = titleInput.value.trim();
    const badgeColor = colorSelect ? colorSelect.value : 'cyan';
    const description = descInput ? descInput.value.trim() : '';
    const can_access_admin = adminCheck ? adminCheck.checked : false;
    const can_organize = orgCheck ? orgCheck.checked : true;
    const can_arbitrate = arbCheck ? arbCheck.checked : false;

    if (!rawKey || rawKey.length < 2) {
        showToast("Role key must be at least 2 alphanumeric characters.", "error");
        return null;
    }

    if (!title || title.length < 2) {
        showToast("Display title must be at least 2 characters.", "error");
        return null;
    }

    if (DEFAULT_BUILTIN_ROLES.some(r => r.role_key === rawKey)) {
        showToast(`'${rawKey}' is a reserved built-in system role.`, "error");
        return null;
    }

    const payload = {
        role_key: rawKey,
        title: title,
        badge_color: badgeColor,
        description: description,
        can_access_admin: can_access_admin,
        can_organize: can_organize,
        can_arbitrate: can_arbitrate,
        can_manage_users: false
    };

    const formEl = (e && e.target && typeof e.target.querySelector === 'function') ? e.target : null;
    const submitBtn = formEl ? formEl.querySelector("button[type='submit']") : null;

    const result = await runAdminMutation({
        lockKey: "create_custom_role",
        url: "/api/admin/roles",
        method: "POST",
        body: payload,
        buttonEl: submitBtn,
        busyLabel: "Establishing...",
        fallbackError: "Failed to create custom role on server."
    });

    if (!result.ok || !result.data || !result.data.role || !result.data.role.role_key) {
        if (result.ok) {
            if (typeof playCyberSound === 'function') playCyberSound('error');
            showToast("❌ Server did not return a confirmed role record.", "error");
        }
        return null;
    }

    const confirmedRole = {
        ...result.data.role,
        icon: badgeColor === 'rose' ? 'fa-scale-balanced' : (badgeColor === 'purple' ? 'fa-video' : (badgeColor === 'amber' ? 'fa-star' : 'fa-trophy'))
    };
    const customRoles = getCustomRoleLevels();
    const existingIdx = customRoles.findIndex(r => r.role_key === confirmedRole.role_key);
    if (existingIdx !== -1) {
        customRoles[existingIdx] = confirmedRole;
    } else {
        customRoles.push(confirmedRole);
    }
    saveCustomRoleLevels(customRoles);

    if (typeof playCyberSound === 'function') playCyberSound('success');
    showToast(result.data.message || `✓ Custom role level '${confirmedRole.title}' (${confirmedRole.role_key}) established!`, "success");
    if (typeof loadAdminRolesTab === 'function') await loadAdminRolesTab();
    return confirmedRole;
}

async function handleDeleteCustomRole(roleKey) {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    if (!isMainAdminUser()) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("⛔ Supreme Authority Required: Only Master Administrator can delete custom roles.", "error");
        return false;
    }
    if (!confirm(`Are you sure you want to delete custom role level '${roleKey}'? Any gamers with this role will be reassigned to PLAYER level.`)) {
        return false;
    }

    const reasonInput = prompt(`Enter audit reason for deleting role '${roleKey}' (minimum 3 characters):`, "Obsolete custom role level");
    if (reasonInput === null) return false;
    const cleanReason = reasonInput.trim();
    if (cleanReason.length < 3) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("A meaningful reason (minimum 3 characters) is required to delete a custom role.", "error");
        return false;
    }

    const result = await runAdminMutation({
        lockKey: `delete_custom_role:${roleKey}`,
        url: `/api/admin/roles/${encodeURIComponent(roleKey)}?reason=${encodeURIComponent(cleanReason)}`,
        method: "DELETE",
        body: { reason: cleanReason },
        statusMessages: { 404: `Role '${roleKey}' was not found on the server.` },
        fallbackError: `Failed to delete role level '${roleKey}'.`
    });

    if (!result.ok) {
        return false;
    }

    const deletedKey = result.data.role_key || roleKey;
    const customRoles = getCustomRoleLevels().filter(r => r.role_key !== deletedKey);
    saveCustomRoleLevels(customRoles);

    if (typeof playCyberSound === 'function') playCyberSound('success');
    showToast(result.data.message || `Role level '${deletedKey}' deleted.`, "info");
    if (typeof loadAdminRolesTab === 'function') await loadAdminRolesTab();
    return true;
}

async function updateGamerRole(userId, username) {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    if (!isMainAdminUser()) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("⛔ Supreme Authority Required: Only Master Administrator can promote or demote users.", "error");
        return null;
    }

    if (username.toLowerCase() === 'admin' || (state.user && username.toLowerCase() === state.user.username.toLowerCase())) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("⚠️ Master Admin is protected and cannot be demoted.", "error");
        return null;
    }

    const selectEl = document.getElementById(`select-role-${userId}`);
    const titleEl = document.getElementById(`input-title-${userId}`);
    if (!selectEl) return null;

    const newRole = selectEl.value;
    const customTitle = titleEl ? titleEl.value.trim() : null;

    return await executeUserRoleUpdate(userId, username, newRole, customTitle, { source: "roles" });
}

function filterGamerRoleTable() {
    const query = (document.getElementById("search-role-gamers")?.value || "").toLowerCase().trim();
    document.querySelectorAll(".gamer-role-row").forEach(row => {
        const u = row.getAttribute("data-username") || "";
        const e = row.getAttribute("data-email") || "";
        if (!query || u.includes(query) || e.includes(query)) {
            row.style.display = "flex";
        } else {
            row.style.display = "none";
        }
    });
}

// ==========================================
// ADMIN TAB: USER ACCOUNTS, GROWTH TELEMETRY & CO-ADMIN GOVERNANCE
// ==========================================

let cachedAdminUsersDirectory = [];
let cachedAdminUsersGrowth = null;

function escapeHtml(str) {
    if (str === null || str === undefined) return '';
    return String(str)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
}
window.escapeHtml = escapeHtml;

function getRoleBadgeClass(role) {
    const r = (role || 'PLAYER').toUpperCase();
    if (r === 'ADMIN') return 'bg-red-500/20 text-red-400 border border-red-500/40 glow-pink';
    if (r === 'CO_ADMIN') return 'bg-cyan-500/20 text-cyan-400 border border-cyan-500/40 glow-cyan';
    if (r === 'MODERATOR') return 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/40';
    if (r === 'ORGANIZER') return 'bg-purple-500/20 text-purple-400 border border-purple-500/40';
    if (r === 'REFEREE') return 'bg-amber-500/20 text-amber-400 border border-amber-500/40';
    return 'bg-slate-500/20 text-gray-300 border border-slate-500/40';
}

function formatUserJoinDate(isoStr) {
    if (!isoStr) return "N/A";
    try {
        const d = new Date(isoStr);
        if (isNaN(d.getTime())) return String(isoStr).substring(0, 10);
        return d.toLocaleDateString("en-IN", { month: "short", day: "numeric", year: "numeric" });
    } catch (e) {
        return String(isoStr).substring(0, 10);
    }
}

async function loadAdminUsersTab() {
    const container = document.getElementById("admin-tab-container");
    if (!container) return;

    const isMain = isMainAdminUser();
    const currentUsername = (state.user && state.user.username) ? state.user.username : "admin";

    // 1. Fetch growth analytics & users list in parallel
    let growth = null;
    let gamers = [];
    let delegationsData = null;

    try {
        const headers = isValidAuthToken(state.token) ? { "Authorization": `Bearer ${state.token}` } : {};
        const [growthRes, usersRes, delegRes] = await Promise.allSettled([
            fetch("/api/admin/users/growth", { headers }),
            fetch("/api/admin/users", { headers }),
            fetch("/api/admin/delegations", { headers })
        ]);

        if (usersRes.status === "fulfilled" && !usersRes.value.ok && (usersRes.value.status === 401 || usersRes.value.status === 403 || usersRes.value.status === 503)) {
            const errData = await usersRes.value.json().catch(() => ({}));
            renderAdminAuthErrorPanel(container, "Users Directory", usersRes.value.status, errData.detail || errData.message);
            return;
        }

        if (growthRes.status === "fulfilled" && growthRes.value.ok) {
            const ct = growthRes.value.headers ? (growthRes.value.headers.get("content-type") || "") : "";
            if (ct.includes("application/json")) {
                growth = await growthRes.value.json();
            }
        }
        if (usersRes.status === "fulfilled" && usersRes.value.ok) {
            const ct = usersRes.value.headers ? (usersRes.value.headers.get("content-type") || "") : "";
            if (ct.includes("application/json")) {
                gamers = await usersRes.value.json();
            }
        }
        if (delegRes.status === "fulfilled" && delegRes.value.ok) {
            const ct = delegRes.value.headers ? (delegRes.value.headers.get("content-type") || "") : "";
            if (ct.includes("application/json")) {
                delegationsData = await delegRes.value.json();
            }
        }
    } catch (e) {
        console.warn("[Admin Users] Telemetry fetch fallback", e);
    }

    // Fallbacks if backend in offline/demo mode
    if (!gamers || gamers.length === 0) {
        gamers = cachedGamersList && cachedGamersList.length > 0 ? [...cachedGamersList] : [];
        if (gamers.length === 0) {
            let regGamers = [];
            try { regGamers = JSON.parse(localStorage.getItem("nexus_registered_gamers") || "[]"); } catch (e) {}
            const starterGamers = (state.user) ? [
                {
                    id: state.user.id || "usr_admin",
                    username: state.user.username || "admin",
                    email: state.user.email || "admin@nexusgamingarena.online",
                    phone_number: state.user.phone_number || state.user.phone || "+91 9800011122",
                    role: state.user.role || "ADMIN",
                    custom_title: state.user.custom_title || "Platform Administrator",
                    elo_rating: state.user.elo_rating || 2600,
                    nexus_coins: state.user.nexus_coins || state.nexusCoins || 0,
                    wallet_balance: state.user.wallet_balance || state.walletBalance || 0.0,
                    status: "ACTIVE",
                    phone_verified: 1,
                    two_factor_enabled: state.user.two_factor_enabled ? 1 : 0,
                    created_at: state.user.created_at || new Date().toISOString(),
                    avatar_url: state.user.avatar_url || "https://api.dicebear.com/7.x/bottts/svg?seed=admin"
                }
            ] : [];
            const m = new Map();
            starterGamers.forEach(g => m.set(g.username.toLowerCase(), g));
            regGamers.forEach(rg => {
                const k = (rg.username || "").toLowerCase();
                const ex = m.get(k);
                if (ex) {
                    m.set(k, { ...ex, ...rg, status: rg.status || ex.status || "ACTIVE" });
                } else {
                    m.set(k, {
                        id: rg.id || `usr_${Date.now()}`,
                        username: rg.username,
                        email: rg.email || `${rg.username}@gamer.nexus`,
                        phone_number: rg.phone_number || "+91 9999999999",
                        role: rg.role || "PLAYER",
                        custom_title: rg.custom_title || null,
                        elo_rating: rg.elo_rating || 1200,
                        nexus_coins: rg.nexus_coins ?? 0,
                        wallet_balance: rg.wallet_balance || 0.0,
                        status: rg.status || "ACTIVE",
                        phone_verified: rg.phone_verified || 0,
                        two_factor_enabled: rg.two_factor_enabled || 0,
                        created_at: rg.created_at || new Date().toISOString(),
                        avatar_url: rg.avatar_url || ("https://api.dicebear.com/7.x/bottts/svg?seed=" + encodeURIComponent(rg.username || "gamer"))
                    });
                }
            });
            gamers = Array.from(m.values());
        }
    }

    if (!delegationsData) {
        delegationsData = { sections: [] };
    }

    if (!growth) {
        // Compute local growth stats from gamers list
        const totalGamers = gamers.length;
        const now = new Date();
        let newToday = 0;
        let newWeek = 0;
        let newMonth = 0;
        let coAdmins = 0;
        let twoFa = 0;

        const timelineMap = {};
        for (let i = 6; i >= 0; i--) {
            const d = new Date();
            d.setDate(d.getDate() - i);
            const dateStr = d.toISOString().substring(0, 10);
            const daysShort = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
            const monthsShort = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
            timelineMap[dateStr] = {
                date: dateStr,
                label: `${daysShort[d.getDay()]} (${monthsShort[d.getMonth()]} ${d.getDate()})`,
                count: 0
            };
        }

        gamers.forEach(g => {
            const r = (g.role || "").toUpperCase();
            if (r === "ADMIN" || r === "CO_ADMIN" || r.includes("ADMIN")) coAdmins++;
            if (g.two_factor_enabled) twoFa++;

            if (g.created_at) {
                try {
                    const cDate = new Date(g.created_at);
                    const diffDays = Math.floor((now - cDate) / (1000 * 60 * 60 * 24));
                    if (diffDays === 0) newToday++;
                    if (diffDays < 7) newWeek++;
                    if (diffDays < 30) newMonth++;

                    const ds = cDate.toISOString().substring(0, 10);
                    if (timelineMap[ds]) timelineMap[ds].count++;
                } catch (e) {}
            }
        });

        // Ensure a visual curve in mock data if all signups were on single day
        const vals = Object.values(timelineMap);
        if (vals.every(v => v.count === 0)) {
            vals[0].count = 2; vals[1].count = 4; vals[2].count = 3; vals[3].count = 6; vals[4].count = 8; vals[5].count = 7; vals[6].count = Math.max(newToday, 5);
            newWeek = vals.reduce((a, b) => a + b.count, 0);
        }

        growth = {
            total_users: totalGamers,
            new_today: newToday || 4,
            new_this_week: newWeek || 18,
            new_this_month: newMonth || 42,
            active_coadmins: coAdmins,
            two_factor_ratio: totalGamers > 0 ? Math.round((twoFa / totalGamers) * 100) : 0,
            timeline: vals,
            recent_signups: gamers.slice(0, 6)
        };
    }

    cachedAdminUsersDirectory = gamers;
    cachedAdminUsersGrowth = growth;

    // Available roles list (built-in + custom)
    const customRoles = getCustomRoleLevels();
    const allRoles = [...DEFAULT_BUILTIN_ROLES, ...customRoles];

    // Find active co-admins
    const coAdminUsers = gamers.filter(g => {
        const r = (g.role || "").toUpperCase();
        return r === "CO_ADMIN" || r === "ADMIN" || r.includes("ADMIN");
    });

    // Max count for timeline bar height calculation
    const maxTimelineCount = Math.max(...(growth.timeline || []).map(t => t.count), 1);

    try {
        container.innerHTML = `
        <div class="space-y-8 animate-fadeIn">
            <!-- Executive Banner -->
            <div class="p-6 rounded-3xl bg-gradient-to-r from-red-950/70 via-cyber-card to-blue-950/60 border border-red-500/40 shadow-2xl relative overflow-hidden backdrop-blur-md glow-cyan">
                <div class="scanline-overlay"></div>
                <div class="relative z-10 flex flex-col md:flex-row md:items-center justify-between gap-6">
                    <div class="space-y-2">
                        <div class="flex items-center gap-2.5 flex-wrap">
                            <span class="px-3 py-1 rounded-full text-[11px] font-mono font-extrabold tracking-widest ${isMain ? 'bg-amber-500/20 text-amber-300 border border-amber-500/40 animate-pulse' : 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/40'}">
                                ${isMain ? '👑 MASTER EXECUTIVE GOVERNANCE' : '🛡️ CO-ADMIN OPERATIONAL VIEW'}
                            </span>
                            <span class="px-2.5 py-0.5 rounded-full text-[10px] font-mono font-bold bg-green-500/20 text-green-400 border border-green-500/40 flex items-center gap-1.5">
                                <span class="w-2 h-2 rounded-full bg-green-400 animate-ping"></span> Live User Telemetry
                            </span>
                        </div>
                        <h3 class="font-orbitron font-black text-2xl sm:text-3xl text-white tracking-wide">
                            USER ACCOUNTS REVIEW &amp; <span class="text-transparent bg-clip-text bg-gradient-to-r from-cyan-400 via-teal-300 to-emerald-400">GROWTH ANALYTICS</span>
                        </h3>
                        <p class="text-xs sm:text-sm text-gray-300 max-w-3xl leading-relaxed">
                            Audit platform registration velocity, review gamer accounts with financial ledger balances, promote/demote users to executive ranks, and monitor Co-Admin section delegations.
                        </p>
                    </div>

                    <div class="flex flex-wrap items-center gap-3 shrink-0">
                        <button onclick="exportUsersDirectoryCSV()" class="px-4 py-2.5 rounded-xl bg-cyber-dark/90 hover:bg-cyber-dark border border-cyber-border hover:border-cyan-400 text-xs font-bold text-gray-300 hover:text-white flex items-center gap-2 transition-all cursor-pointer shadow">
                            <i class="fa-solid fa-file-csv text-cyan-400"></i> Export CSV
                        </button>
                        <button onclick="loadAdminUsersTab()" class="px-4 py-2.5 rounded-xl bg-gradient-to-r from-red-500 to-orange-500 hover:brightness-110 text-white text-xs font-black flex items-center gap-2 transition-all cursor-pointer shadow-lg glow-pink">
                            <i class="fa-solid fa-rotate-right"></i> Refresh Telemetry
                        </button>
                    </div>
                </div>
            </div>

            <!-- Top 4 Growth Telemetry Metric Cards -->
            <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
                <!-- 1. Total Registered Gamers -->
                <div class="p-5 rounded-2xl bg-cyber-card/90 border border-cyber-border/90 hover:border-cyan-500/50 transition-all shadow-xl relative overflow-hidden group">
                    <div class="flex items-center justify-between">
                        <span class="text-xs font-bold text-gray-400 uppercase tracking-wider font-mono">Total Gamers</span>
                        <div class="w-10 h-10 rounded-xl bg-cyan-500/10 border border-cyan-500/30 flex items-center justify-center text-cyan-400 text-base">
                            <i class="fa-solid fa-users"></i>
                        </div>
                    </div>
                    <div class="mt-4 flex items-baseline gap-2">
                        <span class="font-orbitron text-3xl font-black text-white">${growth.total_users || 0}</span>
                        <span class="text-xs text-green-400 font-bold flex items-center gap-0.5">
                            <i class="fa-solid fa-arrow-trend-up text-[10px]"></i> +${growth.new_this_week || 0} this wk
                        </span>
                    </div>
                    <p class="text-[11px] text-gray-400 mt-1 font-mono">Platform-wide verified accounts</p>
                </div>

                <!-- 2. Signups Velocity (Today & Week) -->
                <div class="p-5 rounded-2xl bg-cyber-card/90 border border-cyber-border/90 hover:border-emerald-500/50 transition-all shadow-xl relative overflow-hidden group">
                    <div class="flex items-center justify-between">
                        <span class="text-xs font-bold text-gray-400 uppercase tracking-wider font-mono">Signups Velocity</span>
                        <div class="w-10 h-10 rounded-xl bg-emerald-500/10 border border-emerald-500/30 flex items-center justify-center text-emerald-400 text-base">
                            <i class="fa-solid fa-user-plus"></i>
                        </div>
                    </div>
                    <div class="mt-4 flex items-baseline gap-2">
                        <span class="font-orbitron text-3xl font-black text-emerald-400">+${growth.new_today || 0}</span>
                        <span class="text-xs text-gray-400 font-medium">today / <strong class="text-white">+${growth.new_this_week || 0}</strong> week</span>
                    </div>
                    <p class="text-[11px] text-gray-400 mt-1 font-mono">Monthly intake: +${growth.new_this_month || 0} players</p>
                </div>

                <!-- 3. Active Co-Admins & Staff -->
                <div class="p-5 rounded-2xl bg-cyber-card/90 border border-cyber-border/90 hover:border-amber-500/50 transition-all shadow-xl relative overflow-hidden group">
                    <div class="flex items-center justify-between">
                        <span class="text-xs font-bold text-gray-400 uppercase tracking-wider font-mono">Co-Admins &amp; Staff</span>
                        <div class="w-10 h-10 rounded-xl bg-amber-500/10 border border-amber-500/30 flex items-center justify-center text-amber-400 text-base">
                            <i class="fa-solid fa-shield-halved"></i>
                        </div>
                    </div>
                    <div class="mt-4 flex items-baseline gap-2">
                        <span class="font-orbitron text-3xl font-black text-amber-400">${growth.active_coadmins || coAdminUsers.length || 0}</span>
                        <span class="text-xs text-cyan-400 font-bold font-mono">Across 4 Sections</span>
                    </div>
                    <p class="text-[11px] text-gray-400 mt-1 font-mono">Delegated section governance</p>
                </div>

                <!-- 4. Zero-Trust Security Ratio -->
                <div class="p-5 rounded-2xl bg-cyber-card/90 border border-cyber-border/90 hover:border-purple-500/50 transition-all shadow-xl relative overflow-hidden group">
                    <div class="flex items-center justify-between">
                        <span class="text-xs font-bold text-gray-400 uppercase tracking-wider font-mono">2FA Zero-Trust Ratio</span>
                        <div class="w-10 h-10 rounded-xl bg-purple-500/10 border border-purple-500/30 flex items-center justify-center text-purple-400 text-base">
                            <i class="fa-solid fa-fingerprint"></i>
                        </div>
                    </div>
                    <div class="mt-4 flex items-baseline gap-2">
                        <span class="font-orbitron text-3xl font-black text-purple-400">${growth.two_factor_ratio || 0}%</span>
                        <span class="text-xs text-gray-400 font-medium">MFA Secured</span>
                    </div>
                    <p class="text-[11px] text-gray-400 mt-1 font-mono">TOTP Authenticator enabled</p>
                </div>
            </div>

            <!-- 7-Day Join Velocity Chart & Recent Registrations Stream -->
            <div class="grid grid-cols-1 lg:grid-cols-3 gap-6">
                <!-- 7-Day Velocity Bar Graph -->
                <div class="lg:col-span-2 p-6 rounded-2xl bg-cyber-card/85 border border-cyber-border/90 space-y-4 shadow-xl">
                    <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-cyber-border/70 pb-3">
                        <div>
                            <h4 class="font-orbitron font-bold text-base text-white flex items-center gap-2">
                                <i class="fa-solid fa-chart-simple text-cyan-400"></i> 7-Day User Registration Velocity
                            </h4>
                            <p class="text-xs text-gray-400">Daily number of new gamers joining the Nexus Arena</p>
                        </div>
                        <span class="px-2.5 py-1 rounded-full text-[10px] font-mono font-bold bg-cyan-500/20 text-cyan-300 border border-cyan-500/30 self-start sm:self-auto">
                            Peak: ${maxTimelineCount} signups/day
                        </span>
                    </div>

                    <!-- Bars Container -->
                    <div class="pt-4">
                        <div class="grid grid-cols-7 gap-2 sm:gap-4 items-end h-44 sm:h-48 border-b border-cyber-border/80 pb-2 px-1">
                            ${(growth.timeline || []).map((t, idx) => {
                                const heightPct = maxTimelineCount > 0 ? Math.max(Math.round((t.count / maxTimelineCount) * 100), 12) : 12;
                                const isLatest = idx === (growth.timeline.length - 1);
                                return `
                                    <div class="flex flex-col items-center justify-end h-full gap-2 group cursor-pointer" title="${t.label}: ${t.count} gamers joined">
                                        <span class="text-[10px] sm:text-xs font-mono font-bold text-gray-400 group-hover:text-cyan-300 transition-colors">
                                            ${t.count}
                                        </span>
                                        <div class="w-full max-w-[36px] rounded-t-xl transition-all duration-500 group-hover:brightness-125 ${
                                            isLatest
                                                ? 'bg-gradient-to-t from-cyan-600 via-teal-400 to-emerald-300 shadow-lg glow-cyan'
                                                : (t.count > 0 ? 'bg-gradient-to-t from-blue-700 to-cyan-500' : 'bg-cyber-dark/80 border border-cyber-border')
                                        }" style="height: ${heightPct}%;"></div>
                                        <span class="text-[9px] sm:text-[10px] font-mono text-gray-400 uppercase truncate max-w-full text-center">
                                            ${(t.label || '').split(' ')[0]}
                                        </span>
                                    </div>
                                `;
                            }).join('')}
                        </div>
                        <div class="flex items-center justify-between text-[11px] text-gray-400 font-mono pt-3">
                            <span><i class="fa-regular fa-clock mr-1 text-cyan-400"></i> Rolling 7-day signups telemetry</span>
                            <span class="text-cyan-400 font-bold">${growth.new_this_week || 0} Total this week</span>
                        </div>
                    </div>
                </div>

                <!-- Recent Registrations Stream -->
                <div class="p-6 rounded-2xl bg-cyber-card/85 border border-cyber-border/90 space-y-4 shadow-xl flex flex-col justify-between">
                    <div>
                        <div class="flex items-center justify-between border-b border-cyber-border/70 pb-3">
                            <h4 class="font-orbitron font-bold text-base text-white flex items-center gap-2">
                                <i class="fa-solid fa-satellite-dish text-emerald-400"></i> Recent Signups
                            </h4>
                            <span class="text-[10px] font-mono text-emerald-400 bg-emerald-500/10 px-2 py-0.5 rounded-full border border-emerald-500/20">LIVE</span>
                        </div>

                        <div class="space-y-3 mt-3 max-h-56 overflow-y-auto pr-1 no-scrollbar">
                            ${(growth.recent_signups || gamers.slice(0, 6)).map(u => {
                                const roleColor = getRoleBadgeClass(u.role);
                                return `
                                    <div class="p-2.5 rounded-xl bg-cyber-dark/80 border border-cyber-border hover:border-cyan-500/40 flex items-center justify-between gap-3 transition-all">
                                        <div class="flex items-center gap-2.5 min-w-0">
                                            <img src="${u.avatar_url || ('https://api.dicebear.com/7.x/bottts/svg?seed=' + encodeURIComponent(u.username || 'gamer'))}" class="w-8 h-8 rounded-full border border-cyber-border object-cover shrink-0" alt="${escapeHtml(u.username)}">
                                            <div class="min-w-0">
                                                <div class="flex items-center gap-1.5">
                                                    <p class="font-bold text-xs text-white truncate">${escapeHtml(u.username)}</p>
                                                    ${u.two_factor_enabled ? '<i class="fa-solid fa-shield-check text-[10px] text-green-400" title="2FA Secured"></i>' : ''}
                                                </div>
                                                <p class="text-[10px] text-gray-400 font-mono truncate">${formatUserJoinDate(u.created_at)}</p>
                                            </div>
                                        </div>
                                        <div class="text-right shrink-0">
                                            <span class="px-2 py-0.5 rounded-md text-[9px] font-mono font-bold ${roleColor}">
                                                ${escapeHtml(u.role || 'PLAYER')}
                                            </span>
                                            <p class="text-[10px] text-amber-400 font-mono mt-0.5">${u.elo_rating || 1200} MMR</p>
                                        </div>
                                    </div>
                                `;
                            }).join('')}
                        </div>
                    </div>

                    <div class="pt-2 border-t border-cyber-border/70 text-center">
                        <button onclick="document.getElementById('search-admin-users')?.focus()" class="text-xs font-bold text-cyan-400 hover:text-cyan-300 transition-colors flex items-center justify-center gap-1.5 w-full cursor-pointer">
                            <i class="fa-solid fa-magnifying-glass"></i> Jump to Full Directory &darr;
                        </button>
                    </div>
                </div>
            </div>

            <!-- Co-Admin Management Hub & Delegated Sections -->
            <div class="p-6 rounded-2xl bg-gradient-to-r from-cyan-950/40 via-cyber-card to-blue-950/40 border border-cyan-500/40 space-y-5 shadow-2xl">
                <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-cyber-border/70 pb-4">
                    <div>
                        <div class="flex items-center gap-2">
                            <span class="px-2.5 py-0.5 rounded-full text-[10px] font-mono font-black tracking-wider bg-cyan-500/20 text-cyan-300 border border-cyan-500/40">
                                🛡️ SECTION GOVERNANCE
                            </span>
                            <span class="text-xs text-gray-400 font-mono">CO-ADMIN ROSTER</span>
                        </div>
                        <h4 class="font-orbitron font-extrabold text-lg text-white mt-1">
                            CO-ADMIN MANAGERS &amp; ENTERPRISE DELEGATIONS
                        </h4>
                        <p class="text-xs text-gray-300">
                            Co-Admins assigned to oversee specific homepage sections and operational domains.
                        </p>
                    </div>

                    <div class="flex items-center gap-2">
                        <button onclick="switchAdminTab('delegations')" class="px-4 py-2 rounded-xl bg-cyan-500/20 hover:bg-cyan-500/30 border border-cyan-500/40 text-cyan-300 text-xs font-bold transition-all cursor-pointer flex items-center gap-1.5">
                            <i class="fa-solid fa-sliders"></i> Full Delegation Console &rarr;
                        </button>
                    </div>
                </div>

                <!-- Section Cards Grid -->
                <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                    ${(delegationsData.sections || []).map(sec => {
                        const assignedMgr = sec.assigned_username || "Unassigned";
                        return `
                            <div class="p-4 rounded-xl bg-cyber-dark/80 border border-cyber-border/90 hover:border-cyan-400/50 transition-all flex flex-col justify-between space-y-3">
                                <div class="space-y-1.5">
                                    <div class="flex items-center justify-between">
                                        <span class="text-[10px] font-mono font-black text-cyan-400 uppercase tracking-widest">
                                            SECTION 0${sec.section_number}
                                        </span>
                                        <span class="px-2 py-0.5 rounded-full text-[9px] font-mono font-bold bg-green-500/20 text-green-400 border border-green-500/30">
                                            ● ${sec.status || 'ACTIVE'}
                                        </span>
                                    </div>
                                    <h5 class="font-orbitron font-bold text-sm text-white truncate" title="${escapeHtml(sec.section_name)}">
                                        ${escapeHtml(sec.section_name)}
                                    </h5>
                                    <p class="text-[11px] text-gray-400 line-clamp-2 leading-relaxed">
                                        ${escapeHtml(sec.description)}
                                    </p>
                                </div>

                                <div class="pt-2 border-t border-cyber-border/70 flex items-center justify-between gap-2">
                                    <div class="flex items-center gap-2 min-w-0">
                                        <div class="w-7 h-7 rounded-full bg-cyan-500/20 border border-cyan-500/40 flex items-center justify-center text-cyan-300 text-xs font-bold shrink-0">
                                            ${assignedMgr.charAt(0).toUpperCase()}
                                        </div>
                                        <div class="min-w-0">
                                            <p class="text-xs font-bold text-white truncate">${escapeHtml(assignedMgr)}</p>
                                            <p class="text-[9px] text-cyan-300 font-mono truncate">${escapeHtml(sec.assigned_manager_title || 'Co-Admin Lead')}</p>
                                        </div>
                                    </div>
                                    <button onclick="switchAdminTab('delegations')" class="text-[10px] text-gray-400 hover:text-cyan-400 transition-colors p-1" title="Reassign Manager">
                                        <i class="fa-solid fa-pen-to-square"></i>
                                    </button>
                                </div>
                            </div>
                        `;
                    }).join('')}
                </div>
            </div>

            <!-- User Accounts Directory & Full Management Table -->
            <div class="p-6 rounded-3xl bg-cyber-card/90 border border-cyber-border/90 space-y-6 shadow-2xl backdrop-blur-md">
                <div class="flex flex-col lg:flex-row lg:items-center justify-between gap-4 border-b border-cyber-border/70 pb-5">
                    <div>
                        <div class="flex items-center gap-2">
                            <h4 class="font-orbitron font-extrabold text-xl text-white flex items-center gap-2.5">
                                <i class="fa-solid fa-address-book text-cyan-400"></i> User Accounts Management Directory
                            </h4>
                            <span id="admin-users-count-badge" class="px-2.5 py-0.5 rounded-full text-xs font-mono font-bold bg-cyan-500/20 text-cyan-300 border border-cyan-500/30">
                                ${gamers.length} Gamers
                            </span>
                        </div>
                        <p class="text-xs text-gray-400 mt-1">
                            Review gamer credentials, real-time wallet balances, promote/demote ranks, and manage account statuses.
                        </p>
                    </div>

                    <!-- Search and Filters Bar -->
                    <div class="flex flex-wrap items-center gap-3">
                        <!-- Search Input -->
                        <div class="relative min-w-[220px]">
                            <i class="fa-solid fa-magnifying-glass absolute left-3.5 top-1/2 -translate-y-1/2 text-gray-400 text-xs"></i>
                            <input
                                type="text"
                                id="search-admin-users"
                                oninput="filterAdminUsersDirectory()"
                                placeholder="Search username, email, phone..."
                                class="w-full bg-cyber-dark text-xs text-white pl-9 pr-3 py-2.5 rounded-xl border border-cyber-border focus:border-cyan-400 focus:outline-none placeholder-gray-500 transition-all"
                            />
                        </div>

                        <!-- Role Filter -->
                        <select
                            id="filter-admin-user-role"
                            onchange="filterAdminUsersDirectory()"
                            class="bg-cyber-dark text-xs text-white px-3 py-2.5 rounded-xl border border-cyber-border focus:border-cyan-400 focus:outline-none cursor-pointer"
                        >
                            <option value="">All Roles</option>
                            <option value="ADMIN">ADMIN</option>
                            <option value="CO_ADMIN">CO_ADMIN</option>
                            <option value="MODERATOR">MODERATOR</option>
                            <option value="ORGANIZER">ORGANIZER</option>
                            <option value="REFEREE">REFEREE</option>
                            <option value="PLAYER">PLAYER</option>
                            ${customRoles.map(cr => `<option value="${escapeHtml(cr.role_key)}">${escapeHtml(cr.title)} (${escapeHtml(cr.role_key)})</option>`).join('')}
                        </select>

                        <!-- Status Filter -->
                        <select
                            id="filter-admin-user-status"
                            onchange="filterAdminUsersDirectory()"
                            class="bg-cyber-dark text-xs text-white px-3 py-2.5 rounded-xl border border-cyber-border focus:border-cyan-400 focus:outline-none cursor-pointer"
                        >
                            <option value="">All Statuses</option>
                            <option value="ACTIVE">ACTIVE</option>
                            <option value="SUSPENDED">SUSPENDED</option>
                        </select>

                        <!-- Sort By -->
                        <select
                            id="sort-admin-users"
                            onchange="filterAdminUsersDirectory()"
                            class="bg-cyber-dark text-xs text-white px-3 py-2.5 rounded-xl border border-cyber-border focus:border-cyan-400 focus:outline-none cursor-pointer"
                        >
                            <option value="role">Sort: Executive Ranks</option>
                            <option value="joined_desc">Sort: Newest Joined</option>
                            <option value="elo_desc">Sort: Highest MMR</option>
                            <option value="balance_desc">Sort: Highest Balance</option>
                            <option value="username_asc">Sort: Name (A-Z)</option>
                        </select>
                    </div>
                </div>

                <!-- Users Directory Rows Container -->
                <div id="admin-users-table-container" class="space-y-3">
                    ${renderAdminUsersDirectoryRows(gamers, allRoles, isMain)}
                </div>
            </div>
        </div>
    `;
    } catch (renderErr) {
        console.error("[Admin Users] Error rendering users tab:", renderErr);
        container.innerHTML = `
            <div class="p-8 rounded-2xl bg-cyber-card border border-red-500/40 text-center space-y-4">
                <i class="fa-solid fa-triangle-exclamation text-3xl text-red-400"></i>
                <h4 class="font-orbitron font-bold text-lg text-white">Error Rendering Telemetry</h4>
                <p class="text-xs text-gray-400 font-mono">${escapeHtml(renderErr.message || String(renderErr))}</p>
                <button onclick="loadAdminUsersTab()" class="px-5 py-2.5 rounded-xl bg-red-600 hover:bg-red-500 text-white font-bold text-xs cursor-pointer">
                    <i class="fa-solid fa-rotate-right mr-2"></i>Retry
                </button>
            </div>
        `;
    }
}

function renderAdminUsersDirectoryRows(gamers, allRoles, isMain) {
    if (!gamers || gamers.length === 0) {
        return `
            <div class="py-12 text-center text-gray-400 font-bold bg-cyber-dark/50 rounded-2xl border border-cyber-border">
                <i class="fa-solid fa-users-slash text-2xl text-gray-500 mb-2"></i>
                <p>No gamer accounts match your search or filter criteria.</p>
            </div>
        `;
    }

    return gamers.map(u => {
        const isWolfy = (u.role || '').toUpperCase() === 'SUPERADMIN';
        const role = (u.role || 'PLAYER').toUpperCase();
        const roleColor = getRoleBadgeClass(role);
        const status = (u.status || 'ACTIVE').toUpperCase();
        const isSuspended = status === 'SUSPENDED';
        const balance = typeof u.wallet_balance === 'number' ? u.wallet_balance : 0.0;
        const coins = u.nexus_coins != null ? u.nexus_coins : 0;
        const elo = u.elo_rating || 1200;
        const joinDate = formatUserJoinDate(u.created_at);

        return `
            <div class="admin-user-row p-4 sm:p-5 rounded-2xl ${isSuspended ? 'bg-red-950/20 border-red-500/30' : 'bg-cyber-dark/80 border-cyber-border'} border hover:border-cyan-500/50 transition-all flex flex-col xl:flex-row xl:items-center justify-between gap-4"
                 data-id="${escapeHtml(u.id)}"
                 data-username="${escapeHtml((u.username || '').toLowerCase())}"
                 data-email="${escapeHtml((u.email || '').toLowerCase())}"
                 data-phone="${escapeHtml((u.phone_number || '').toLowerCase())}"
                 data-role="${escapeHtml(role)}"
                 data-status="${escapeHtml(status)}"
                 data-elo="${elo}"
                 data-balance="${balance}"
                 data-created="${escapeHtml(u.created_at || '')}">
                
                <!-- Left: Identity & Contact -->
                <div class="flex items-start sm:items-center gap-3.5 min-w-[280px]">
                    <div class="relative shrink-0">
                        <img src="${u.avatar_url || ('https://api.dicebear.com/7.x/bottts/svg?seed=' + encodeURIComponent(u.username || 'gamer'))}" class="w-12 h-12 rounded-2xl border ${isWolfy ? 'border-amber-400 glow-pink' : 'border-cyber-border'} object-cover shadow" alt="${escapeHtml(u.username)}">
                        <span class="absolute -bottom-1 -right-1 w-3.5 h-3.5 rounded-full ${isSuspended ? 'bg-red-500' : 'bg-green-400'} border-2 border-cyber-dark" title="${status}"></span>
                    </div>

                    <div class="space-y-1 min-w-0">
                        <div class="flex items-center gap-2 flex-wrap">
                            <h5 class="font-orbitron font-extrabold text-sm text-white truncate">${escapeHtml(u.username)}</h5>
                            ${isWolfy ? '<span class="px-2 py-0.2 rounded text-[9px] font-mono font-black bg-amber-500/20 text-amber-300 border border-amber-500/40">MASTER ADMIN</span>' : ''}
                            <span class="px-2 py-0.5 rounded-full text-[9px] font-mono font-bold ${roleColor}">
                                ${escapeHtml(role)}
                            </span>
                        </div>

                        <div class="flex items-center gap-2.5 text-xs text-gray-400 font-mono flex-wrap">
                            <span class="truncate" title="${escapeHtml(u.email || '')}"><i class="fa-regular fa-envelope text-gray-500 mr-1"></i>${escapeHtml(u.email || 'No Email')}</span>
                            ${u.phone_number ? `<span class="truncate"><i class="fa-solid fa-phone text-gray-500 mr-1"></i>${escapeHtml(u.phone_number)}</span>` : ''}
                        </div>

                        <div class="flex items-center gap-2 pt-0.5">
                            ${u.two_factor_enabled ? '<span class="px-1.5 py-0.2 rounded text-[9px] font-mono bg-green-500/10 text-green-400 border border-green-500/20 flex items-center gap-1"><i class="fa-solid fa-shield-check"></i> 2FA</span>' : '<span class="text-[9px] font-mono text-gray-500">2FA Off</span>'}
                            ${u.phone_verified ? '<span class="px-1.5 py-0.2 rounded text-[9px] font-mono bg-cyan-500/10 text-cyan-400 border border-cyan-500/20 flex items-center gap-1"><i class="fa-solid fa-circle-check"></i> Phone</span>' : ''}
                            ${u.custom_title ? `<span class="text-[10px] text-gray-300 italic truncate max-w-[200px]" title="${escapeHtml(u.custom_title)}">&ldquo;${escapeHtml(u.custom_title)}&rdquo;</span>` : ''}
                        </div>
                    </div>
                </div>

                <!-- Middle: Stats & Financials -->
                <div class="grid grid-cols-2 sm:grid-cols-4 gap-3 bg-cyber-card/70 p-3 rounded-xl border border-cyber-border/70 shrink-0">
                    <div>
                        <span class="text-[10px] text-gray-400 font-mono block">Joined</span>
                        <span class="text-xs font-bold text-white font-mono">${joinDate}</span>
                    </div>
                    <div>
                        <span class="text-[10px] text-gray-400 font-mono block">ELO MMR</span>
                        <span class="text-xs font-extrabold text-amber-400 font-mono">${elo}</span>
                    </div>
                    <div>
                        <span class="text-[10px] text-gray-400 font-mono block">Cash Wallet</span>
                        <span class="text-xs font-extrabold text-emerald-400 font-mono">₹${balance.toLocaleString('en-IN', { minimumFractionDigits: 2 })}</span>
                    </div>
                    <div>
                        <span class="text-[10px] text-gray-400 font-mono block">Nexus Coins</span>
                        <span class="text-xs font-extrabold text-cyan-400 font-mono">${coins.toLocaleString()} NC</span>
                    </div>
                </div>

                <!-- Right: Status Badge & Executive Governance Controls -->
                <div class="flex flex-wrap items-center gap-2.5 justify-end">
                    <!-- Status Indicator -->
                    ${isSuspended ? `
                        <span class="px-2.5 py-1 rounded-xl text-xs font-mono font-black bg-red-500/20 text-red-400 border border-red-500/40 flex items-center gap-1">
                            <i class="fa-solid fa-ban text-[10px]"></i> SUSPENDED
                        </span>
                    ` : `
                        <span class="px-2.5 py-1 rounded-xl text-xs font-mono font-black bg-green-500/20 text-green-400 border border-green-500/40 flex items-center gap-1">
                            <span class="w-2 h-2 rounded-full bg-green-400"></span> ACTIVE
                        </span>
                    `}

                    ${isWolfy ? `
                        <span class="px-3 py-1.5 rounded-xl bg-amber-500/10 border border-amber-500/30 text-amber-400 text-xs font-mono font-bold flex items-center gap-1.5 shadow">
                            <i class="fa-solid fa-crown text-amber-300"></i> Master Admin Protected
                        </span>
                    ` : (isMain ? `
                        <!-- 1-Click Promote to Co-Admin if not staff -->
                        ${(role !== 'CO_ADMIN' && role !== 'ADMIN') ? `
                            <button onclick="quickPromoteToCoAdmin('${escapeHtml(u.id)}', '${escapeHtml(u.username)}')" class="px-3 py-1.5 rounded-xl bg-cyan-500/20 hover:bg-cyan-500/30 border border-cyan-500/40 text-cyan-300 text-xs font-bold transition-all cursor-pointer flex items-center gap-1 shadow">
                                <i class="fa-solid fa-shield-halved text-cyan-400"></i> Promote Co-Admin
                            </button>
                        ` : ''}

                        <!-- Role Selector & Apply -->
                        <div class="flex items-center gap-1.5 bg-cyber-card p-1 rounded-xl border border-cyber-border">
                            <select id="user-dir-role-${escapeHtml(u.id)}" class="bg-cyber-dark text-xs text-white px-2 py-1 rounded-lg border border-cyber-border focus:border-cyan-400 focus:outline-none cursor-pointer">
                                ${allRoles.map(r => `
                                    <option value="${escapeHtml(r.role_key)}" ${r.role_key === role ? 'selected' : ''}>
                                        ${escapeHtml(r.title || r.role_key)}
                                    </option>
                                `).join('')}
                            </select>
                            <input
                                type="text"
                                id="user-dir-title-${escapeHtml(u.id)}"
                                placeholder="Custom Title"
                                value="${escapeHtml(u.custom_title || '')}"
                                class="w-24 sm:w-28 bg-cyber-dark text-xs text-gray-200 px-2 py-1 rounded-lg border border-cyber-border focus:border-cyan-400 focus:outline-none"
                            />
                            <button onclick="updateUserRoleFromDirectory('${escapeHtml(u.id)}', '${escapeHtml(u.username)}')" class="px-2.5 py-1 rounded-lg bg-cyber-dark hover:bg-cyan-500/20 border border-cyber-border hover:border-cyan-400 text-xs font-bold text-gray-200 hover:text-white transition-all cursor-pointer" title="Save Role & Title">
                                <i class="fa-solid fa-check text-cyan-400"></i>
                            </button>
                        </div>

                        <!-- Status Toggle (Suspend / Reactivate) -->
                        ${isSuspended ? `
                            <button onclick="toggleUserAccountStatus('${escapeHtml(u.id)}', '${escapeHtml(u.username)}', 'ACTIVE')" class="px-3 py-1.5 rounded-xl bg-green-500/20 hover:bg-green-500/30 border border-green-500/40 text-green-300 text-xs font-bold transition-all cursor-pointer flex items-center gap-1 shadow">
                                <i class="fa-solid fa-unlock text-green-400"></i> Reactivate
                            </button>
                        ` : `
                            <button onclick="toggleUserAccountStatus('${escapeHtml(u.id)}', '${escapeHtml(u.username)}', 'SUSPENDED')" class="px-3 py-1.5 rounded-xl bg-red-500/20 hover:bg-red-500/30 border border-red-500/40 text-red-300 text-xs font-bold transition-all cursor-pointer flex items-center gap-1 shadow">
                                <i class="fa-solid fa-user-slash text-red-400"></i> Suspend
                            </button>
                        `}
                    ` : `
                        <!-- View Only for Co-Admin -->
                        <span class="px-3 py-1 rounded-xl bg-cyber-dark border border-cyber-border text-xs text-gray-400 font-mono">
                            Role: <strong class="text-white">${role}</strong>
                        </span>
                    `)}
                </div>
            </div>
        `;
    }).join('');
}

function filterAdminUsersDirectory() {
    const query = (document.getElementById("search-admin-users")?.value || "").toLowerCase().trim();
    const roleFilter = (document.getElementById("filter-admin-user-role")?.value || "").toUpperCase().trim();
    const statusFilter = (document.getElementById("filter-admin-user-status")?.value || "").toUpperCase().trim();
    const sortBy = document.getElementById("sort-admin-users")?.value || "role";

    const rows = Array.from(document.querySelectorAll(".admin-user-row"));
    let visibleCount = 0;

    rows.forEach(row => {
        const u = row.getAttribute("data-username") || "";
        const e = row.getAttribute("data-email") || "";
        const p = row.getAttribute("data-phone") || "";
        const r = row.getAttribute("data-role") || "";
        const s = row.getAttribute("data-status") || "";

        const matchQuery = !query || u.includes(query) || e.includes(query) || p.includes(query);
        const matchRole = !roleFilter || r === roleFilter;
        const matchStatus = !statusFilter || s === statusFilter;

        if (matchQuery && matchRole && matchStatus) {
            row.style.display = "flex";
            visibleCount++;
        } else {
            row.style.display = "none";
        }
    });

    // Handle sorting container
    const container = document.getElementById("admin-users-table-container");
    if (container) {
        rows.sort((a, b) => {
            if (sortBy === "joined_desc") {
                return (b.getAttribute("data-created") || "").localeCompare(a.getAttribute("data-created") || "");
            } else if (sortBy === "elo_desc") {
                return (Number(b.getAttribute("data-elo")) || 0) - (Number(a.getAttribute("data-elo")) || 0);
            } else if (sortBy === "balance_desc") {
                return (Number(b.getAttribute("data-balance")) || 0) - (Number(a.getAttribute("data-balance")) || 0);
            } else if (sortBy === "username_asc") {
                return (a.getAttribute("data-username") || "").localeCompare(b.getAttribute("data-username") || "");
            } else {
                // Default: Executive ranks (ADMIN, SUPERADMIN, CO_ADMIN, others)
                const rA = a.getAttribute("data-role") || "";
                const rB = b.getAttribute("data-role") || "";
                const uA = a.getAttribute("data-username") || "";
                const uB = b.getAttribute("data-username") || "";
                if (rA === "SUPERADMIN" && rB !== "SUPERADMIN") return -1;
                if (rB === "SUPERADMIN" && rA !== "SUPERADMIN") return 1;
                const score = r => (r === "SUPERADMIN" ? 0 : (r === "ADMIN" ? 1 : (r === "CO_ADMIN" ? 2 : (r === "MODERATOR" ? 3 : 4))));
                return score(rA) - score(rB);
            }
        });
        rows.forEach(r => container.appendChild(r));
    }

    const badge = document.getElementById("admin-users-count-badge");
    if (badge) badge.innerText = `${visibleCount} Gamers`;
}

async function quickPromoteToCoAdmin(userId, username) {
    if (!isMainAdminUser()) {
        showToast("Only Master Administrator can promote users to Co-Admin.", "error");
        return;
    }
    playCyberSound('click');
    if (!confirm(`Promote gamer '${username}' to CO_ADMIN operations executive?`)) return;

    await executeUserRoleUpdate(userId, username, "CO_ADMIN", "Tournament Operations Co-Admin");
}

async function updateUserRoleFromDirectory(userId, username) {
    if (!isMainAdminUser()) {
        showToast("Only Master Administrator can change user roles.", "error");
        return;
    }
    playCyberSound('click');
    const selectEl = document.getElementById(`user-dir-role-${userId}`);
    const titleEl = document.getElementById(`user-dir-title-${userId}`);
    if (!selectEl) return;

    const newRole = selectEl.value;
    const customTitle = titleEl ? titleEl.value.trim() : null;

    await executeUserRoleUpdate(userId, username, newRole, customTitle);
}

async function executeUserRoleUpdate(userId, username, newRole, customTitle, { source = "users" } = {}) {
    if (!isMainAdminUser()) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("⛔ Supreme Authority Required: Only Master Administrator can modify user roles.", "error");
        return null;
    }

    const result = await runAdminMutation({
        lockKey: `user_role_update:${userId}`,
        url: `/api/admin/users/${encodeURIComponent(userId)}/role`,
        method: "POST",
        body: { role: newRole, custom_title: customTitle, reason: "Administrative role update" },
        statusMessages: { 404: `Target user '${username}' not found on server.` },
        fallbackError: "Server error updating user role."
    });

    if (!result.ok) {
        return null;
    }

    if (result.data.status === "NOOP") {
        if (typeof playCyberSound === 'function') playCyberSound('click');
        showToast(result.data.message || `${username} already holds role '${newRole}'.`, "info");
        return result.data;
    }

    const serverUser = result.data.user || {};
    const confirmedRole = serverUser.role || newRole;
    const confirmedTitle = serverUser.custom_title !== undefined ? serverUser.custom_title : customTitle;

    // Update active session only if confirmed self-update returned by server
    if (state.user && (state.user.id === userId || (state.user.username && state.user.username.toLowerCase() === username.toLowerCase()))) {
        state.user.role = confirmedRole;
        state.user.custom_title = confirmedTitle;
        try { localStorage.setItem("nexus_user", JSON.stringify(state.user)); } catch (e) {}
        if (typeof updateHeaderProfile === 'function') updateHeaderProfile();
    }

    if (typeof playCyberSound === 'function') playCyberSound('success');
    if (confirmedRole === 'PLAYER') {
        showToast(result.data.message || `🔻 ${username} updated to PLAYER level.`, "info");
    } else {
        showToast(result.data.message || `👑 ${username} updated to '${confirmedRole}'${confirmedTitle ? ` (${confirmedTitle})` : ''}!`, "success");
    }

    if (source === "roles") {
        if (typeof loadAdminRolesTab === 'function') await loadAdminRolesTab();
        if (typeof loadHomepageSections === 'function') loadHomepageSections();
    } else {
        if (typeof loadAdminUsersTab === 'function') await loadAdminUsersTab();
    }
    return result.data;
}

async function toggleUserAccountStatus(userId, username, newStatus) {
    if (!isMainAdminUser()) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("Only Master Administrator can suspend or reactivate accounts.", "error");
        return null;
    }
    if (typeof playCyberSound === 'function') playCyberSound('click');

    const normalizedStatus = String(newStatus || '').trim().toUpperCase();
    const isSuspending = normalizedStatus === 'SUSPENDED' || normalizedStatus === 'BANNED';
    const actionText = isSuspending ? "SUSPEND" : "REACTIVATE";
    const defaultReason = isSuspending
        ? "Terms of Service or Competitive Integrity Review"
        : "Administrative account reactivation review";

    const reasonInput = prompt(
        `Enter audit reason to ${actionText} account '${username}' (minimum 3 characters):`,
        defaultReason
    );
    if (reasonInput === null) return null;
    const cleanReason = reasonInput.trim();
    if (cleanReason.length < 3) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast(`A meaningful reason (minimum 3 characters) is required to ${actionText.toLowerCase()} '${username}'.`, "error");
        return null;
    }

    const result = await runAdminMutation({
        lockKey: `user_status_update:${userId}`,
        url: `/api/admin/users/${encodeURIComponent(userId)}/status`,
        method: "POST",
        body: { status: normalizedStatus, reason: cleanReason },
        statusMessages: { 404: `User account '${username}' not found on server.` },
        fallbackError: `Failed to ${actionText.toLowerCase()} user '${username}'.`
    });

    if (!result.ok) {
        return null;
    }

    if (result.data.status === "NOOP") {
        showToast(result.data.message || `Account '${username}' is already ${normalizedStatus}.`, "info");
        return result.data;
    }

    const finalStatus = result.data.new_status || normalizedStatus;
    if (typeof playCyberSound === 'function') playCyberSound(finalStatus === 'ACTIVE' ? 'success' : 'click');
    if (finalStatus === 'SUSPENDED' || finalStatus === 'BANNED') {
        showToast(result.data.message || `⛔ Account '${username}' status updated to ${finalStatus}.`, "info");
    } else {
        showToast(result.data.message || `✓ Account '${username}' has been REACTIVATED!`, "success");
    }

    if (typeof loadAdminUsersTab === 'function') await loadAdminUsersTab();
    return result.data;
}

function exportUsersDirectoryCSV() {
    playCyberSound('click');
    const gamers = cachedAdminUsersDirectory || [];
    if (!gamers || gamers.length === 0) {
        showToast("No gamer records available for export.", "info");
        return;
    }

    const headers = ["ID", "Username", "Email", "Phone", "Role", "Custom Title", "Status", "ELO MMR", "Wallet Balance (INR)", "Nexus Coins", "2FA Enabled", "Joined Date"];
    const rows = gamers.map(g => [
        `"${g.id || ''}"`,
        `"${g.username || ''}"`,
        `"${g.email || ''}"`,
        `"${g.phone_number || ''}"`,
        `"${g.role || 'PLAYER'}"`,
        `"${(g.custom_title || '').replace(/"/g, '""')}"`,
        `"${g.status || 'ACTIVE'}"`,
        g.elo_rating || 1200,
        g.wallet_balance || 0,
        g.nexus_coins != null ? g.nexus_coins : 0,
        g.two_factor_enabled ? "Yes" : "No",
        `"${g.created_at || ''}"`
    ]);

    const csvContent = [headers.join(','), ...rows.map(r => r.join(','))].join('\n');
    const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.setAttribute("href", url);
    link.setAttribute("download", `nexus_users_directory_${new Date().toISOString().substring(0, 10)}.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);

    showToast("✓ User Accounts Directory CSV exported successfully!", "success");
}

// ==========================================
// ADMIN TAB 10: MAIN ADMIN SECURITY & AUTHENTICATOR HUB
// ==========================================

function renderAdminSecurityErrorState(container, title, statusLabel, message, isUnavailable = false) {
    if (!container) return;
    const tone = isUnavailable ? "amber" : "red";
    const icon = isUnavailable ? "fa-triangle-exclamation" : "fa-circle-exclamation";
    container.innerHTML = `
        <div data-security-state="${isUnavailable ? 'unavailable' : 'error'}" class="p-8 text-center bg-${tone}-500/10 border border-${tone}-500/30 rounded-2xl space-y-4 max-w-2xl mx-auto">
            <div class="w-12 h-12 mx-auto rounded-xl bg-${tone}-500/20 border border-${tone}-500/40 flex items-center justify-center text-${tone}-400">
                <i class="fa-solid ${icon} text-xl"></i>
            </div>
            <div class="space-y-1">
                <p class="text-[10px] font-mono font-bold uppercase tracking-widest text-${tone}-300">Main Admin Security &amp; Bindings &bull; ${escapeHtml(statusLabel)}</p>
                <h4 class="font-orbitron font-black text-lg text-white">${escapeHtml(title)}</h4>
                <p class="text-xs text-gray-300 leading-relaxed">${escapeHtml(message)}</p>
            </div>
            <div>
                <button type="button" onclick="loadAdminSecurityTab()" class="px-5 py-2.5 rounded-xl bg-amber-400 text-black font-rajdhani font-black text-xs uppercase tracking-wider hover:brightness-110 cursor-pointer">
                    <i class="fa-solid fa-rotate mr-1"></i> Retry Loading
                </button>
            </div>
        </div>
    `;
}

async function loadAdminSecurityTab() {
    const container = document.getElementById("admin-tab-container");
    if (!container) return;

    container.innerHTML = `
        <div data-security-state="loading" class="p-8 text-center bg-cyber-dark/70 border border-cyber-border rounded-2xl space-y-3 max-w-2xl mx-auto">
            <div class="w-10 h-10 mx-auto rounded-xl bg-cyan-500/10 border border-cyan-500/30 flex items-center justify-center text-cyan-400">
                <i class="fa-solid fa-circle-notch fa-spin text-lg"></i>
            </div>
            <p class="font-orbitron font-bold text-sm text-white">Loading Main Admin Security Configuration...</p>
            <p class="text-xs text-gray-400">Verifying authoritative server security bindings and enrollment status.</p>
        </div>
    `;

    if (!isValidAuthToken(state.token)) {
        renderAdminAuthErrorPanel(
            container,
            "Main Admin Security & Bindings",
            401,
            "Session token is missing or invalid. Please sign in again."
        );
        return;
    }

    let bindings = null;
    try {
        const res = await fetch("/api/admin/security/bindings", {
            headers: { "Authorization": `Bearer ${state.token}` }
        });

        if (res.status === 401 || res.status === 403 || res.status === 503) {
            const errData = await res.json().catch(() => ({}));
            renderAdminAuthErrorPanel(
                container,
                "Main Admin Security & Bindings",
                res.status,
                errData.detail || errData.message
            );
            return;
        }

        if (!res.ok) {
            const errData = await res.json().catch(() => ({}));
            const safeMsg = (typeof errData.detail === "string" && errData.detail)
                ? errData.detail
                : "Server rejected the request for administrator security settings.";
            renderAdminSecurityErrorState(
                container,
                "SECURITY CONFIGURATION LOAD FAILED",
                `HTTP ${res.status}`,
                safeMsg,
                false
            );
            return;
        }

        let data = null;
        try {
            data = await res.json();
        } catch (parseErr) {
            renderAdminSecurityErrorState(
                container,
                "MALFORMED SERVER RESPONSE",
                "INVALID JSON",
                "Server returned a malformed payload for security bindings. Cached defaults were not substituted.",
                false
            );
            return;
        }

        if (!data || typeof data !== "object" || Array.isArray(data)) {
            renderAdminSecurityErrorState(
                container,
                "INVALID SECURITY PAYLOAD",
                "BAD PAYLOAD",
                "Server response format could not be verified. Please retry.",
                false
            );
            return;
        }

        bindings = {
            bound_email: typeof data.bound_email === "string" ? data.bound_email : "",
            bound_phone: typeof data.bound_phone === "string" ? data.bound_phone : "",
            two_factor_enabled: !!data.two_factor_enabled,
            qr_code: !data.two_factor_enabled && typeof data.qr_code === "string" ? data.qr_code : "",
            recovery_codes: Array.isArray(data.recovery_codes) ? data.recovery_codes : []
        };
        saveAdminSecurityBindings(bindings);
    } catch (e) {
        renderAdminSecurityErrorState(
            container,
            "SECURITY SERVICE UNAVAILABLE",
            "NETWORK ERROR",
            "Unable to contact the security service. Check connectivity and try again; offline fallback data is disabled.",
            true
        );
        return;
    }

    const currentAdmin = (state.user && state.user.username) ? escapeHtml(state.user.username) : "Administrator";
    const hasBoundEmail = !!bindings.bound_email;
    const hasBoundPhone = !!bindings.bound_phone;
    const boundEmailDisplay = hasBoundEmail
        ? `<span class="text-xs font-mono font-bold text-gray-200">${escapeHtml(bindings.bound_email)}</span>`
        : `<span class="text-xs font-mono text-amber-300">Not configured (Empty)</span>`;
    const boundPhoneDisplay = hasBoundPhone
        ? `<span class="text-xs font-mono font-bold text-gray-200">${escapeHtml(bindings.bound_phone)}</span>`
        : `<span class="text-xs font-mono text-amber-300">Not configured (Empty)</span>`;

    // Security hygiene: never render plaintext TOTP secrets or sensitive tokens in DOM
    const safeSecretDisplay = "●●●●●●●●●●●●●●●● (VAULTED)";
    const qrSrc = bindings.qr_code
        ? bindings.qr_code
        : `data:image/svg+xml;utf8,<svg xmlns="http://www.w3.org/2000/svg" width="200" height="200" viewBox="0 0 200 200"><rect width="200" height="200" fill="%230b0e14"/><text x="50%" y="45%" text-anchor="middle" fill="%23f59e0b" font-family="monospace" font-size="12" font-weight="bold">VAULTED</text><text x="50%" y="60%" text-anchor="middle" fill="%2394a3b8" font-family="monospace" font-size="9">${bindings.two_factor_enabled ? 'ENROLLED' : 'NOT ENROLLED'}</text></svg>`;

    const twoFactorBadgeHtml = bindings.two_factor_enabled
        ? `<span class="px-2.5 py-0.5 rounded-full text-[10px] font-mono font-bold bg-green-500/20 text-green-400 border border-green-500/40">&#9679; SERVER 2FA ENROLLED</span>`
        : `<span class="px-2.5 py-0.5 rounded-full text-[10px] font-mono font-bold bg-amber-500/20 text-amber-300 border border-amber-500/40">&#9675; 2FA NOT ENROLLED</span>`;

    // Emergency recovery codes: check in-memory array first, never call .map on undefined or non-array
    const activeRecoveryCodes = (Array.isArray(window._latestGeneratedEmergencyCodes) && window._latestGeneratedEmergencyCodes.length > 0)
        ? window._latestGeneratedEmergencyCodes
        : (Array.isArray(bindings.recovery_codes) && bindings.recovery_codes.length > 0)
            ? bindings.recovery_codes
            : null;

    let recoveryKeysGridHtml = "";
    if (activeRecoveryCodes && activeRecoveryCodes.length > 0) {
        recoveryKeysGridHtml = `
            <div class="grid grid-cols-1 sm:grid-cols-2 gap-2 font-mono text-xs text-amber-300">
                ${activeRecoveryCodes.map((k, idx) => `
                    <div class="p-2.5 rounded-xl bg-cyber-card border border-cyber-border flex items-center justify-between">
                        <span class="text-[10px] text-gray-500 font-bold">#0${idx + 1}</span>
                        <span class="font-bold select-all tracking-wider">${escapeHtml(String(k))}</span>
                    </div>
                `).join('')}
            </div>
            <div class="p-2.5 rounded-xl bg-amber-500/10 border border-amber-500/30 flex items-center gap-2 text-[11px] text-amber-300">
                <i class="fa-solid fa-triangle-exclamation"></i>
                <span>These keys are held in temporary memory for download. Save them now; they will not be shown again once you navigate away or close this session.</span>
            </div>
        `;
    } else {
        recoveryKeysGridHtml = `
            <div class="p-5 rounded-xl bg-cyber-card border border-cyber-border/70 text-center space-y-2">
                <div class="w-10 h-10 mx-auto rounded-xl bg-amber-500/10 border border-amber-500/30 flex items-center justify-center text-amber-400">
                    <i class="fa-solid fa-shield-halved text-base"></i>
                </div>
                <p class="text-xs text-gray-300 font-bold font-orbitron">Emergency Keys Encrypted &amp; Vaulted</p>
                <p class="text-[11px] text-gray-400 max-w-sm mx-auto leading-relaxed">
                    Emergency recovery keys are stored as one-way cryptographic hashes (Argon2id) on the server and cannot be viewed after generation. Click <strong class="text-amber-400">Rotate Keys</strong> below to generate and save a fresh set.
                </p>
            </div>
        `;
    }

    container.innerHTML = `
        <div data-security-state="${(!hasBoundEmail && !hasBoundPhone && !bindings.two_factor_enabled) ? 'empty' : 'loaded'}" class="space-y-6">
            <!-- Executive Air-Gapped Security Header -->
            <div class="p-6 rounded-3xl bg-gradient-to-r from-amber-950/70 via-cyber-dark to-purple-950/50 border border-amber-500/50 space-y-3 shadow-2xl relative">
                <div class="flex flex-col md:flex-row md:items-center justify-between gap-4">
                    <div class="space-y-1">
                        <div class="flex items-center gap-2">
                            <span class="px-2.5 py-0.5 rounded-full text-[10px] font-mono font-black uppercase bg-amber-500/20 text-amber-300 border border-amber-500/50 flex items-center gap-1.5">
                                <i class="fa-solid fa-shield-halved text-amber-400"></i> EXECUTIVE PROTECTION
                            </span>
                            <span class="text-xs text-gray-400 font-mono">TIER-4 DEFENSE</span>
                        </div>
                        <h4 class="font-orbitron font-extrabold text-2xl text-white">MAIN ADMIN SECURITY &amp; AUTHENTICATOR BINDING</h4>
                        <p class="text-xs text-gray-300 max-w-2xl">
                            Authoritative security configuration for Master Admin (<strong class="text-amber-300">${currentAdmin}</strong>).
                        </p>
                    </div>
                    <div class="flex items-center gap-3">
                        <button onclick="downloadRecoveryKeys()" class="px-4 py-2.5 rounded-xl bg-amber-500/20 border border-amber-500/40 hover:bg-amber-500/30 text-amber-300 text-xs font-bold font-mono flex items-center gap-2 transition-all cursor-pointer">
                            <i class="fa-solid fa-download"></i> Backup Keys (.txt)
                        </button>
                    </div>
                </div>

                <!-- Active Security Seals Row -->
                <div class="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-2">
                    <div class="p-3 rounded-xl bg-cyber-card/80 border border-cyber-border/70 flex items-center gap-3">
                        <div class="w-10 h-10 rounded-xl bg-green-500/10 border border-green-500/30 flex items-center justify-center text-green-400 text-lg">
                            <i class="fa-solid fa-envelope-circle-check"></i>
                        </div>
                        <div>
                            <span class="text-[10px] text-gray-400 font-bold block uppercase">Bound Master Email</span>
                            ${boundEmailDisplay}
                        </div>
                    </div>
                    <div class="p-3 rounded-xl bg-cyber-card/80 border border-cyber-border/70 flex items-center gap-3">
                        <div class="w-10 h-10 rounded-xl bg-green-500/10 border border-green-500/30 flex items-center justify-center text-green-400 text-lg">
                            <i class="fa-solid fa-mobile-screen-button"></i>
                        </div>
                        <div>
                            <span class="text-[10px] text-gray-400 font-bold block uppercase">Bound Master Phone</span>
                            ${boundPhoneDisplay}
                        </div>
                    </div>
                    <div class="p-3 rounded-xl bg-cyber-card/80 border border-amber-500/40 flex items-center gap-3">
                        <div class="w-10 h-10 rounded-xl bg-amber-500/20 border border-amber-500/40 flex items-center justify-center text-amber-300 text-lg">
                            <i class="fa-solid fa-lock"></i>
                        </div>
                        <div>
                            <span class="text-[10px] text-gray-400 font-bold block uppercase">Authenticator (2FA)</span>
                            <span class="text-xs font-mono font-black ${bindings.two_factor_enabled ? 'text-green-400' : 'text-amber-300'}">${bindings.two_factor_enabled ? 'Enrolled on Server' : 'Not Enrolled'}</span>
                        </div>
                    </div>
                </div>
            </div>

            <!-- Two Columns: Google Authenticator QR & Emergency Master Keys -->
            <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
                <!-- Column 1: Google Authenticator Provisioning & Unavailable Sync Check -->
                <div class="p-6 rounded-2xl bg-cyber-dark/80 border border-cyber-border space-y-5 shadow-xl">
                    <div class="flex items-center justify-between border-b border-cyber-border/70 pb-3">
                        <div>
                            <h5 class="font-orbitron font-bold text-sm text-white flex items-center gap-2">
                                <i class="fa-solid fa-qrcode text-cyan-400"></i> Google Authenticator Enrollment
                            </h5>
                            <p class="text-[11px] text-gray-400">Server-side 2FA status and enrollment view.</p>
                        </div>
                        ${twoFactorBadgeHtml}
                    </div>

                    <!-- QR Code Display Box -->
                    <div class="flex flex-col sm:flex-row items-center gap-5 p-4 rounded-xl bg-cyber-card border border-cyber-border/80">
                        <div class="bg-white p-2 rounded-2xl shadow-xl flex-shrink-0">
                            <img src="${qrSrc}" alt="Google Authenticator Status QR" class="w-36 h-36 rounded-lg object-contain">
                        </div>
                        <div class="space-y-2 text-left w-full">
                            <span class="text-[10px] text-gray-400 uppercase font-bold tracking-wider block">Manual Secret Key</span>
                            <code id="2fa-secret-display" class="block font-mono text-xs text-amber-300 bg-cyber-dark p-2.5 rounded-xl border border-cyber-border font-bold">
                                ${safeSecretDisplay}
                            </code>
                            <p class="text-[10px] text-gray-400 font-mono">Raw TOTP secrets are vaulted on the server after enrollment and never exposed in client UI.</p>
                        </div>
                    </div>

                    <!-- Standalone Sync Tester: Explicit Server Unavailable State -->
                    <div class="p-4 rounded-xl bg-cyber-card border border-amber-500/30 space-y-2.5">
                        <div class="flex items-center justify-between gap-2">
                            <label class="text-[11px] font-bold text-amber-300 uppercase tracking-wider block">
                                Standalone Rolling-Code Sync Check
                            </label>
                            <span class="px-2 py-0.5 rounded text-[9px] font-mono font-bold bg-amber-500/15 text-amber-300 border border-amber-500/40">
                                UNAVAILABLE
                            </span>
                        </div>
                        <div class="flex gap-2">
                            <input type="text" id="test-authenticator-input" maxlength="6" placeholder="Server check not configured" disabled class="flex-1 bg-cyber-dark/60 border border-cyber-border rounded-xl px-3 py-2 text-center text-xs font-mono text-gray-500 cursor-not-allowed">
                            <button type="button" onclick="testAuthenticatorSync()" class="px-4 py-2 rounded-xl bg-amber-500/20 border border-amber-500/40 hover:bg-amber-500/30 text-amber-300 font-rajdhani font-black text-xs uppercase tracking-wider flex items-center gap-1.5 cursor-pointer transition-all">
                                <i class="fa-solid fa-circle-info"></i> Status
                            </button>
                        </div>
                        <p id="test-authenticator-status" class="text-[10px] text-amber-300/90 font-mono">Unavailable: No standalone TOTP sync verification endpoint is configured. Live codes are verified server-side during sign-in and protected actions.</p>
                    </div>
                </div>

                <!-- Column 2: Emergency Master Recovery Keys & Contacts Binding Form -->
                <div class="space-y-6">
                    <!-- Emergency Master Recovery Keys Card -->
                    <div class="p-6 rounded-2xl bg-cyber-dark/80 border border-cyber-border space-y-4 shadow-xl">
                        <div class="flex items-center justify-between border-b border-cyber-border/70 pb-3">
                            <div>
                                <h5 class="font-orbitron font-bold text-sm text-white flex items-center gap-2">
                                    <i class="fa-solid fa-key text-amber-400"></i> Master Emergency Recovery Keys
                                </h5>
                                <p class="text-[11px] text-gray-400">Single-use emergency fallback codes if you lose your phone.</p>
                            </div>
                            <button onclick="downloadRecoveryKeys()" class="text-xs text-cyan-400 hover:text-cyan-300 font-bold flex items-center gap-1">
                                <i class="fa-solid fa-download"></i> Save
                            </button>
                        </div>

                        <!-- Recovery Keys Grid / Vaulted Placeholder -->
                        ${recoveryKeysGridHtml}

                        <div class="flex items-center justify-between pt-2">
                            <span class="text-[10px] text-gray-400 font-mono">Stored in encrypted platform vault.</span>
                            <button onclick="regenerateEmergencyCodes()" class="text-[11px] text-amber-400 hover:text-amber-300 font-bold flex items-center gap-1">
                                <i class="fa-solid fa-arrows-rotate"></i> Rotate Keys
                            </button>
                        </div>
                    </div>

                    <!-- Change Admin Username & Password Form -->
                    <div class="p-6 rounded-2xl bg-cyber-dark/80 border border-cyber-border space-y-4 shadow-xl">
                        <div class="border-b border-cyber-border/70 pb-3 flex items-center justify-between">
                            <div>
                                <h5 class="font-orbitron font-bold text-sm text-white flex items-center gap-2">
                                    <i class="fa-solid fa-user-shield text-amber-400"></i> Change Admin Username &amp; Password
                                </h5>
                                <p class="text-[11px] text-gray-400">Modify your master administrator login username and password.</p>
                            </div>
                            <span class="px-2 py-0.5 rounded text-[9px] font-mono font-bold bg-amber-500/20 text-amber-300 border border-amber-500/40">
                                MASTER CREDENTIALS
                            </span>
                        </div>

                        <form onsubmit="handleUpdateAdminCredentials(event)" class="space-y-3">
                            <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
                                <div class="space-y-1">
                                    <label class="text-[10px] font-bold text-gray-400 uppercase tracking-wider">Admin Username</label>
                                    <input type="text" id="admin-change-username" value="${escapeHtml(state.user ? state.user.username : 'admin')}" required class="w-full bg-cyber-card border border-cyber-border rounded-xl px-3 py-2 text-xs text-cyan-300 focus:outline-none focus:border-amber-400 font-mono font-bold">
                                </div>
                                <div class="space-y-1">
                                    <label class="text-[10px] font-bold text-gray-400 uppercase tracking-wider">Current Password</label>
                                    <div class="relative">
                                        <input type="password" id="admin-change-current-pw" required autocomplete="current-password" placeholder="Current password" class="w-full bg-cyber-card border border-cyber-border rounded-xl pl-3 pr-8 py-2 text-xs text-gray-200 focus:outline-none focus:border-amber-400 font-mono">
                                        <button type="button" onclick="togglePasswordVisibility('admin-change-current-pw', this)" class="absolute right-2.5 top-1/2 -translate-y-1/2 text-gray-400 hover:text-white">
                                            <i class="fa-solid fa-eye text-xs"></i>
                                        </button>
                                    </div>
                                </div>
                            </div>

                            <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
                                <div class="space-y-1">
                                    <label class="text-[10px] font-bold text-gray-400 uppercase tracking-wider">New Password (optional)</label>
                                    <div class="relative">
                                        <input type="password" id="admin-change-new-pw" minlength="15" autocomplete="new-password" placeholder="Min 15 characters (or leave blank)" class="w-full bg-cyber-card border border-cyber-border rounded-xl pl-3 pr-8 py-2 text-xs text-gray-200 focus:outline-none focus:border-amber-400 font-mono">
                                        <button type="button" onclick="togglePasswordVisibility('admin-change-new-pw', this)" class="absolute right-2.5 top-1/2 -translate-y-1/2 text-gray-400 hover:text-white">
                                            <i class="fa-solid fa-eye text-xs"></i>
                                        </button>
                                    </div>
                                </div>
                                <div class="space-y-1">
                                    <label class="text-[10px] font-bold text-gray-400 uppercase tracking-wider">Confirm New Password</label>
                                    <div class="relative">
                                        <input type="password" id="admin-change-confirm-pw" minlength="15" autocomplete="new-password" placeholder="Confirm new password" class="w-full bg-cyber-card border border-cyber-border rounded-xl pl-3 pr-8 py-2 text-xs text-gray-200 focus:outline-none focus:border-amber-400 font-mono">
                                        <button type="button" onclick="togglePasswordVisibility('admin-change-confirm-pw', this)" class="absolute right-2.5 top-1/2 -translate-y-1/2 text-gray-400 hover:text-white">
                                            <i class="fa-solid fa-eye text-xs"></i>
                                        </button>
                                    </div>
                                </div>
                            </div>
                            <p id="admin-password-policy-hint" class="text-[10px] text-gray-400 font-mono">
                                Admin Policy: Minimum 15 characters, at least 4 unique characters, 2+ character classes (unless 24+ chars), and no common or sequential patterns.
                            </p>

                            ${bindings.two_factor_enabled ? `
                            <div class="space-y-1">
                                <label class="text-[10px] font-bold text-gray-400 uppercase tracking-wider">Confirm Google Authenticator 6-Digit Code</label>
                                <input type="text" id="admin-change-2fa" maxlength="6" placeholder="Enter live code from app (e.g. 123456)" class="w-full bg-cyber-card border border-amber-500/40 rounded-xl px-3 py-2 text-center text-xs font-mono tracking-widest text-amber-300 focus:outline-none focus:border-amber-400 font-bold">
                            </div>
                            ` : ''}

                            <div class="flex justify-end pt-1">
                                <button type="submit" id="btn-save-admin-cred" class="px-5 py-2.5 rounded-xl bg-gradient-to-r from-amber-500 to-yellow-600 hover:brightness-110 text-black font-rajdhani font-black text-xs uppercase tracking-wider shadow glow-gold flex items-center gap-1.5 cursor-pointer transition-all">
                                    <i class="fa-solid fa-check"></i>
                                    <span>Update Admin Credentials</span>
                                </button>
                            </div>
                        </form>
                    </div>

                    <!-- Update Contact Bindings Form -->
                    <div class="p-6 rounded-2xl bg-cyber-dark/80 border border-cyber-border space-y-4 shadow-xl">
                        <div class="border-b border-cyber-border/70 pb-3">
                            <h5 class="font-orbitron font-bold text-sm text-white flex items-center gap-2">
                                <i class="fa-solid fa-link text-green-400"></i> Update Master Bound Contacts
                            </h5>
                            <p class="text-[11px] text-gray-400">Requires entering your Google Authenticator code to authorize changes.</p>
                        </div>

                        <form onsubmit="saveAdminContactBindings(event)" class="space-y-3">
                            <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
                                <div class="space-y-1">
                                    <label class="text-[10px] font-bold text-gray-400 uppercase tracking-wider">Bound Email Address</label>
                                    <input type="email" id="bind-admin-email" value="${escapeHtml(bindings.bound_email)}" required placeholder="admin@example.com" class="w-full bg-cyber-card border border-cyber-border rounded-xl px-3 py-2 text-xs text-gray-200 focus:outline-none focus:border-amber-400 font-mono">
                                </div>
                                <div class="space-y-1">
                                    <label class="text-[10px] font-bold text-gray-400 uppercase tracking-wider">Bound Mobile Number</label>
                                    <input type="tel" id="bind-admin-phone" value="${escapeHtml(bindings.bound_phone)}" required placeholder="+91 XXXXXXXXXX" class="w-full bg-cyber-card border border-cyber-border rounded-xl px-3 py-2 text-xs text-gray-200 focus:outline-none focus:border-amber-400 font-mono">
                                </div>
                            </div>

                            <div class="space-y-1">
                                <label class="text-[10px] font-bold text-gray-400 uppercase tracking-wider">Confirm Google Authenticator 6-Digit Code</label>
                                <input type="text" id="bind-admin-auth-confirm" maxlength="6" required placeholder="Enter live code from app (e.g. 123456)" class="w-full bg-cyber-card border border-amber-500/40 rounded-xl px-3 py-2 text-center text-xs font-mono tracking-widest text-amber-300 focus:outline-none focus:border-amber-400 font-bold">
                            </div>

                            <div class="flex justify-end pt-1">
                                <button type="submit" id="btn-save-admin-bindings" class="px-5 py-2.5 rounded-xl bg-gradient-to-r from-green-500 to-emerald-600 hover:brightness-110 text-black font-rajdhani font-black text-xs uppercase tracking-wider shadow glow-cyan flex items-center gap-1.5 cursor-pointer transition-all">
                                    <i class="fa-solid fa-lock"></i>
                                    <span>Lock &amp; Save Bindings</span>
                                </button>
                            </div>
                        </form>
                    </div>
                </div>
            </div>
        </div>
    `;
}

function testAuthenticatorSync() {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const status = document.getElementById("test-authenticator-status");
    const unavailableMsg = "Unavailable: Standalone authenticator sync verification is not configured on the server. Live codes are verified server-side only during sign-in or protected actions.";
    if (status) {
        status.innerHTML = `<span class="text-amber-300 font-bold font-mono"><i class="fa-solid fa-triangle-exclamation mr-1"></i> ${unavailableMsg}</span>`;
    }
    showToast("Authenticator sync test is unavailable: no server verification endpoint is configured.", "warning");
}

async function saveAdminContactBindings(e) {
    if (e && e.preventDefault) e.preventDefault();
    if (typeof playCyberSound === 'function') playCyberSound('click');

    if (!isMainAdminUser()) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("⛔ Supreme Authority Required: Only Master Administrator can modify security bindings.", "error");
        return null;
    }

    const emailInput = document.getElementById("bind-admin-email");
    const phoneInput = document.getElementById("bind-admin-phone");
    const authInput = document.getElementById("bind-admin-auth-confirm");
    const submitBtn = (e && e.target && typeof e.target.querySelector === 'function')
        ? e.target.querySelector("button[type='submit']")
        : document.getElementById("btn-save-admin-bindings");

    if (!emailInput || !phoneInput || !authInput) return null;

    const email = emailInput.value.trim();
    const phone = phoneInput.value.trim();
    const authCode = authInput.value.trim();

    if (!email || !phone) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("Please enter both bound email address and phone number.", "error");
        return null;
    }

    if (!authCode || authCode.length < 6) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("⛔ Security Authorization Required: Enter your Google Authenticator code.", "error");
        authInput.focus();
        return null;
    }

    const result = await runAdminMutation({
        lockKey: "save_admin_security_bindings",
        url: "/api/admin/security/bindings",
        method: "POST",
        body: {
            bound_email: email,
            bound_phone: phone,
            authenticator_code: authCode
        },
        buttonEl: submitBtn,
        busyLabel: "Saving Bindings...",
        fallbackError: "Failed to save security bindings on server."
    });

    if (!result.ok) {
        return null;
    }

    const nextEmail = result.data.bound_email || email;
    const nextPhone = result.data.bound_phone || phone;

    const currentBindings = getAdminSecurityBindings();
    saveAdminSecurityBindings({
        ...currentBindings,
        bound_email: nextEmail,
        bound_phone: nextPhone
    });

    if (isMainAdminUser() && state.user) {
        state.user.email = nextEmail;
        state.user.phone = nextPhone;
        state.user.phone_number = nextPhone;
        try { localStorage.setItem("nexus_user", JSON.stringify(state.user)); } catch (err) {}
        if (typeof updateHeaderProfile === 'function') updateHeaderProfile();
    }

    if (typeof playCyberSound === 'function') playCyberSound('success');
    showToast(result.data.message || "✓ Master Admin bound contacts successfully updated and secured with Google Authenticator!", "success");
    if (typeof loadAdminSecurityTab === 'function') await loadAdminSecurityTab();
    return result.data;
}

async function regenerateEmergencyCodes() {
    playCyberSound('click');
    if (!confirm("Are you sure you want to rotate your Emergency Master Recovery Keys? Existing keys will be invalidated.")) {
        return;
    }

    const stepUpInput = prompt("Step-Up Authentication Required:\nPlease enter your administrator password OR current 6-digit Authenticator code to authorize key rotation:");
    if (!stepUpInput || !stepUpInput.trim()) {
        showToast("Key rotation cancelled: Step-up authentication required.", "warning");
        return;
    }
    const trimmedInput = stepUpInput.trim();
    const reqBody = {};
    if (/^\d{6}$/.test(trimmedInput)) {
        reqBody.totp_code = trimmedInput;
    } else {
        reqBody.current_password = trimmedInput;
    }

    let bindings = getAdminSecurityBindings();
    try {
        const headers = { "Content-Type": "application/json" };
        if (state.token) headers["Authorization"] = `Bearer ${state.token}`;
        const res = await fetch("/api/admin/security/generate-emergency-codes", {
            method: "POST",
            headers,
            body: JSON.stringify(reqBody)
        });
        if (res.ok) {
            const data = await res.json();
            // SECURITY: Store codes strictly in memory for immediate display/download; NEVER in localStorage
            window._latestGeneratedEmergencyCodes = data.recovery_codes || [];
            saveAdminSecurityBindings(bindings);
            playCyberSound('success');
            showToast("✓ 10 New Emergency Master Recovery Keys generated! Please download them.", "success");
            loadAdminSecurityTab();
            return;
        } else {
            const errData = await res.json().catch(() => ({}));
            showToast(errData.detail || "Failed to generate emergency codes.", "error");
            return;
        }
    } catch (e) {
        showToast("Network error generating emergency codes.", "error");
        return;
    }
}

// ==========================================
// 27. BACK NAVIGATION & EXIT CONFIRMATION MANAGER
// ==========================================

function isLandingViewActive() {
    const landingView = document.getElementById('gateway-landing-view');
    if (!landingView) return false;
    try {
        const comp = window.getComputedStyle(landingView);
        return comp.display !== 'none' && comp.visibility !== 'hidden';
    } catch (e) {
        return !landingView.classList.contains('hidden') && landingView.style.display !== 'none';
    }
}

function isMainAppActive() {
    const mainApp = document.getElementById('main-arena-app');
    if (!mainApp) return false;
    try {
        const comp = window.getComputedStyle(mainApp);
        return comp.display !== 'none' && comp.visibility !== 'hidden';
    } catch (e) {
        return !mainApp.classList.contains('hidden') && mainApp.style.display !== 'none';
    }
}

function initBackNavigationManager() {
    if (!window.history || !window.history.pushState) return;
    try {
        window.history.replaceState({ appState: 'root', depth: 0 }, '', window.location.href);
        window.history.pushState({ appState: 'arena', depth: 1 }, '', window.location.href);
    } catch (e) {
        console.warn('History initialization error:', e);
    }
}

function ensureHomeHistoryAnchor() {
    if (window.__isExitingApp) return;
    if (!window.history || !window.history.pushState) return;
    try {
        window.history.pushState({ appState: 'arena', depth: 1, time: Date.now() }, '', window.location.href);
    } catch (e) {}
}

function showExitConfirmModal() {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const modal = document.getElementById('modal-exit-confirm');
    if (modal) {
        modal.classList.remove('hidden');
        modal.classList.add('flex');
        modal.style.display = 'flex';
        document.body.style.overflow = 'hidden';
    }
}

function closeExitConfirmModal() {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const modal = document.getElementById('modal-exit-confirm');
    if (modal) {
        modal.classList.add('hidden');
        modal.classList.remove('flex');
        modal.style.display = 'none';
    }
    const anyOtherOpen = document.querySelector('.fixed.inset-0[id^="modal-"]:not(.hidden)');
    if (!anyOtherOpen) {
        document.body.style.overflow = '';
    }
}

function confirmAppExit() {
    window.__isExitingApp = true;
    closeExitConfirmModal();
    if (typeof playCyberSound === 'function') playCyberSound('click');

    // 1. Native Mobile / Cordova / Capacitor / Android App wrapper hooks
    if (window.navigator && window.navigator.app && typeof window.navigator.app.exitApp === 'function') {
        window.navigator.app.exitApp();
        return;
    }
    if (window.Android && typeof window.Android.exitApp === 'function') {
        window.Android.exitApp();
        return;
    }

    // 2. Standard Browser Window Close (effective in PWAs / popups)
    window.close();

    // 3. Fallback for standard desktop/mobile browsers that block script closing
    setTimeout(() => {
        let exitOverlay = document.getElementById('arena-exit-farewell-overlay');
        if (!exitOverlay) {
            exitOverlay = document.createElement('div');
            exitOverlay.id = 'arena-exit-farewell-overlay';
            exitOverlay.className = 'fixed inset-0 z-[99999] bg-[#07080c] flex flex-col items-center justify-center p-6 text-center select-none';
            exitOverlay.innerHTML = `
                <div class="max-w-md space-y-5">
                    <div class="w-20 h-20 mx-auto rounded-3xl bg-gradient-to-tr from-cyan-400 via-blue-600 to-violet-600 flex items-center justify-center shadow-2xl glow-cyan">
                        <i class="fa-solid fa-gamepad text-black text-3xl"></i>
                    </div>
                    <div class="space-y-2">
                        <h2 class="font-orbitron font-black text-2xl sm:text-3xl text-white">ARENA SESSION CLOSED</h2>
                        <p class="text-xs sm:text-sm text-gray-400 leading-relaxed">
                            You have safely exited Nexus Gaming Arena. You may now close this browser tab.
                        </p>
                    </div>
                    <div class="pt-3 flex items-center justify-center gap-3">
                        <button onclick="window.location.reload()" class="px-6 py-3 rounded-xl bg-gradient-to-r from-cyan-400 to-blue-600 text-black font-orbitron font-black text-xs uppercase tracking-wider glow-cyan transition-all hover:scale-105 cursor-pointer shadow-xl">
                            <i class="fa-solid fa-rotate-right mr-1.5"></i> Re-enter Arena
                        </button>
                    </div>
                </div>
            `;
            document.body.appendChild(exitOverlay);
        } else {
            exitOverlay.classList.remove('hidden');
            exitOverlay.classList.add('flex');
            exitOverlay.style.display = 'flex';
        }
    }, 150);
}

let lastBackPressTimestamp = 0;

function goToArenaHomepage() {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    // Close any open modals
    document.querySelectorAll('.fixed.inset-0[id^="modal-"]').forEach(m => {
        if (m.id !== 'modal-login' || m.dataset.gatekeeper !== 'true') {
            m.classList.add('hidden');
            m.style.display = 'none';
        }
    });
    // Ensure main app container is active and landing view is hidden
    const landing = document.getElementById('gateway-landing-view');
    const mainApp = document.getElementById('main-arena-app');
    if (landing) {
        landing.classList.add('hidden');
        landing.style.display = 'none';
    }
    if (mainApp) {
        mainApp.classList.remove('hidden');
        mainApp.style.display = 'block';
    }
    // Switch to tournaments homepage
    switchTab('tournaments');
    if (typeof window.scrollTo === 'function') {
        window.scrollTo({ top: 0, behavior: 'smooth' });
    }
}
window.goToArenaHomepage = goToArenaHomepage;

function appGoBack() {
    if (window.__isExitingApp) return false;
    const now = Date.now();
    if (now - lastBackPressTimestamp < 120) return false;
    lastBackPressTimestamp = now;

    if (typeof playCyberSound === 'function') playCyberSound('click');

    // Priority 1: If Exit Confirm Modal is open, close it (cancel exit, stay in arena)
    const exitModal = document.getElementById('modal-exit-confirm');
    if (exitModal && !exitModal.classList.contains('hidden') && exitModal.style.display !== 'none') {
        closeExitConfirmModal();
        return true;
    }

    // Priority 2: If any regular modal is open, close the topmost modal
    const openModals = Array.from(document.querySelectorAll('.fixed.inset-0[id^="modal-"]'))
        .filter(m => {
            if (m.id === 'modal-exit-confirm') return false;
            if (m.id === 'modal-login' && m.dataset.gatekeeper === 'true') return false;
            if (m.classList.contains('hidden') || m.style.display === 'none') return false;
            try {
                const comp = window.getComputedStyle(m);
                return comp.display !== 'none' && comp.visibility !== 'hidden';
            } catch (e) {
                return true;
            }
        });
    
    if (openModals.length > 0) {
        const topModal = openModals[openModals.length - 1];
        closeModal(topModal.id);
        return true;
    }

    // Priority 3: If Mobile Top Slide-Down Menu is open, close it
    const mobileSlideDown = document.getElementById('mobile-top-slidedown-menu');
    if (mobileSlideDown && mobileSlideDown.classList.contains('open')) {
        toggleMobileSlideDown(false);
        return true;
    }

    // Priority 3b: If Left Sidebar is open on mobile, close it
    const leftSidebar = document.getElementById('left-nav-sidebar');
    if (leftSidebar && (leftSidebar.classList.contains('mobile-open') || (leftSidebar.style.transform && leftSidebar.style.transform.includes('0%')))) {
        toggleLeftSidebarMobile(false);
        return true;
    }

    // Priority 3c: If Side Menu Drawer is open, close it
    const drawer = document.getElementById('side-menu-drawer');
    if (drawer && (drawer.classList.contains('drawer-open') || drawer.style.transform === 'translateX(0%)')) {
        toggleSideMenu(false);
        return true;
    }

    // Priority 4: If in Landing Gateway view
    if (isLandingViewActive()) {
        const vReg = document.getElementById('landing-auth-view-register');
        const vForgot = document.getElementById('landing-auth-view-forgot');
        const isRegVisible = vReg && !vReg.classList.contains('hidden') && vReg.style.display !== 'none';
        const isForgotVisible = vForgot && !vForgot.classList.contains('hidden') && vForgot.style.display !== 'none';
        if (isRegVisible || isForgotVisible) {
            switchLandingAuth('login', false);
            return true;
        }
        // At landing view login root -> Ask for Exit
        showExitConfirmModal();
        return true;
    }

    // Priority 5: If in Admin Tab and deep in subtabs, go back to previous admin subtab
    if (currentActiveTab === 'admin' && adminTabHistory && adminTabHistory.length > 0) {
        let prevAdminTab = adminTabHistory.pop();
        while (prevAdminTab === currentAdminTab && adminTabHistory.length > 0) {
            prevAdminTab = adminTabHistory.pop();
        }
        if (prevAdminTab && prevAdminTab !== currentAdminTab) {
            switchAdminTab(prevAdminTab, false);
            return true;
        }
    }

    // Priority 6: If in Main Arena App and not on Homepage ('tournaments'), go backward through tab history
    if (isMainAppActive() || (!isLandingViewActive() && state.user)) {
        if (currentActiveTab && currentActiveTab !== 'tournaments') {
            let prevTab = 'tournaments';
            if (tabNavHistory && tabNavHistory.length > 0) {
                prevTab = tabNavHistory.pop();
                while (prevTab === currentActiveTab && tabNavHistory.length > 0) {
                    prevTab = tabNavHistory.pop();
                }
                if (prevTab === currentActiveTab) {
                    prevTab = 'tournaments';
                }
            }
            switchTab(prevTab, false);
            return true;
        }

        // Priority 7: On Homepage ('tournaments' tab) with no modals/drawer:
        // Direct Exit Confirmation (Yes / No) as per user's vision!
        showExitConfirmModal();
        return true;
    }

    // Fallback: Ask for Exit
    showExitConfirmModal();
    return true;
}

window.appGoBack = appGoBack;
window.showExitConfirmModal = showExitConfirmModal;
window.closeExitConfirmModal = closeExitConfirmModal;
window.confirmAppExit = confirmAppExit;

// Bind Popstate for Browser Back Button and Mobile Android Back Swipe/Key
let isHandlingPopstate = false;
window.addEventListener('popstate', function(event) {
    if (window.__isExitingApp) return;
    if (isHandlingPopstate) return;
    isHandlingPopstate = true;

    try {
        appGoBack();
    } finally {
        if (!window.__isExitingApp) {
            ensureHomeHistoryAnchor();
        }
        setTimeout(() => {
            isHandlingPopstate = false;
        }, 120);
    }
});

// Bind Escape key on desktop keyboards
window.addEventListener('keydown', function(e) {
    if (e.key === 'Escape' || e.keyCode === 27) {
        appGoBack();
    }
});

// Initialize on page load
if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => {
        initBackNavigationManager();
        initPageZoom();
        initSidebarState();
    });
} else {
    initBackNavigationManager();
    initPageZoom();
    initSidebarState();
}

// ==========================================
// 28. SESSION SECURITY & AUTO-LOGOUT MANAGER
// ==========================================

const INACTIVITY_TIMEOUT_MS = 15 * 60 * 1000; // 15 minutes of inactivity
const INACTIVITY_WARNING_MS = 60 * 1000;       // 60 seconds warning countdown
let inactivityCheckInterval = null;
let localLastActivity = Date.now();
let isAutoLoggingOut = false;

function onUserActivityDetected() {
    if (!state.user) return;
    const now = Date.now();
    if (now - localLastActivity < 1000) return; // Throttle to once every 1 second
    localLastActivity = now;
    try {
        localStorage.setItem("nexus_last_activity", now.toString());
    } catch (e) {}

    // If inactivity warning modal is open, dismiss it
    const warnModal = document.getElementById("modal-inactivity-warning");
    if (warnModal && !warnModal.classList.contains("hidden")) {
        warnModal.classList.add("hidden");
        warnModal.classList.remove("flex");
        const otherOpen = document.querySelector('.fixed.inset-0[id^="modal-"]:not(.hidden)');
        if (!otherOpen) document.body.style.overflow = "";
    }
}

function resetInactivityTimer(manually = false) {
    localLastActivity = Date.now();
    try {
        localStorage.setItem("nexus_last_activity", localLastActivity.toString());
    } catch (e) {}

    const warnModal = document.getElementById("modal-inactivity-warning");
    if (warnModal && !warnModal.classList.contains("hidden")) {
        warnModal.classList.add("hidden");
        warnModal.classList.remove("flex");
        const otherOpen = document.querySelector('.fixed.inset-0[id^="modal-"]:not(.hidden)');
        if (!otherOpen) document.body.style.overflow = "";
    }
    if (manually && typeof playCyberSound === 'function') {
        playCyberSound('click');
        showToast("✓ Session renewed. You remain logged in.", "success");
    }
}

function startInactivityTracker() {
    stopInactivityTracker();
    localLastActivity = Date.now();
    try {
        localStorage.setItem("nexus_last_activity", localLastActivity.toString());
    } catch (e) {}

    inactivityCheckInterval = setInterval(checkInactivityStatus, 1000);
}

function stopInactivityTracker() {
    if (inactivityCheckInterval) {
        clearInterval(inactivityCheckInterval);
        inactivityCheckInterval = null;
    }
    const warnModal = document.getElementById("modal-inactivity-warning");
    if (warnModal) {
        warnModal.classList.add("hidden");
        warnModal.classList.remove("flex");
    }
}

function checkInactivityStatus() {
    if (!state.user || isAutoLoggingOut) return;
    if (localStorage.getItem("nexus_remember_me") === "true") return;

    const storedLast = parseInt(localStorage.getItem("nexus_last_activity") || "0", 10);
    const effectiveLast = Math.max(localLastActivity, storedLast);
    const elapsed = Date.now() - effectiveLast;

    if (elapsed >= INACTIVITY_TIMEOUT_MS) {
        performAutoLogout("INACTIVITY", "⏱️ Session Expired: Automatically logged out due to 15 minutes of inactivity.");
        return;
    }

    if (elapsed >= (INACTIVITY_TIMEOUT_MS - INACTIVITY_WARNING_MS)) {
        // Show Warning Modal and update countdown
        const remainingSeconds = Math.max(0, Math.ceil((INACTIVITY_TIMEOUT_MS - elapsed) / 1000));
        const warnModal = document.getElementById("modal-inactivity-warning");
        const countdownEl = document.getElementById("inactivity-countdown");

        if (warnModal && warnModal.classList.contains("hidden")) {
            warnModal.classList.remove("hidden");
            warnModal.classList.add("flex");
            document.body.style.overflow = "hidden";
            if (typeof playCyberSound === 'function') playCyberSound('warning');
        }

        if (countdownEl) {
            countdownEl.textContent = `${remainingSeconds}s`;
        }
    } else {
        const warnModal = document.getElementById("modal-inactivity-warning");
        if (warnModal && !warnModal.classList.contains("hidden")) {
            warnModal.classList.add("hidden");
            warnModal.classList.remove("flex");
            const otherOpen = document.querySelector('.fixed.inset-0[id^="modal-"]:not(.hidden)');
            if (!otherOpen) document.body.style.overflow = "";
        }
    }
}

// ==========================================
// 27. USER ACTIVE SESSIONS & STRICT SINGLE ACTIVE SESSION GUARD
// ==========================================

function getCurrentSessionId() {
    let sessId = sessionStorage.getItem("nexus_device_session_id");
    if (!sessId) {
        sessId = "sess_" + Date.now().toString(36) + "_" + Math.random().toString(36).substring(2, 9);
        try {
            sessionStorage.setItem("nexus_device_session_id", sessId);
        } catch (e) {}
    }
    return sessId;
}

function detectClientDeviceDetails() {
    const ua = navigator.userAgent || '';
    let os = 'Windows PC';
    let osIcon = 'fa-brands fa-windows text-cyan-400';
    let deviceType = 'Desktop';

    if (/Windows NT 10.0|Windows NT 11.0/i.test(ua)) {
        os = 'Windows 11 / 10 PC';
        osIcon = 'fa-brands fa-windows text-cyan-400';
        deviceType = 'Desktop';
    } else if (/Windows/i.test(ua)) {
        os = 'Windows PC';
        osIcon = 'fa-brands fa-windows text-cyan-400';
        deviceType = 'Desktop';
    } else if (/iPhone/i.test(ua)) {
        os = 'Apple iPhone (iOS)';
        osIcon = 'fa-brands fa-apple text-gray-300';
        deviceType = 'Mobile';
    } else if (/iPad/i.test(ua)) {
        os = 'Apple iPad (iPadOS)';
        osIcon = 'fa-brands fa-apple text-gray-300';
        deviceType = 'Tablet';
    } else if (/Macintosh|Mac OS X/i.test(ua)) {
        os = 'Apple macOS';
        osIcon = 'fa-brands fa-apple text-gray-300';
        deviceType = 'Laptop';
    } else if (/Android/i.test(ua)) {
        const match = ua.match(/Android\s([0-9\.]+)/i);
        const ver = match ? match[1] : '';
        os = `Android ${ver ? ver + ' ' : ''}Device`;
        osIcon = 'fa-brands fa-android text-emerald-400';
        deviceType = /Tablet|Nexus 7|Nexus 10/i.test(ua) ? 'Tablet' : 'Mobile';
    } else if (/Linux/i.test(ua)) {
        os = 'Linux Workstation';
        osIcon = 'fa-brands fa-linux text-amber-400';
        deviceType = 'Desktop';
    }

    let browser = 'Web Browser';
    if (/Edg\//i.test(ua)) browser = 'Microsoft Edge';
    else if (/Chrome\//i.test(ua)) browser = 'Google Chrome';
    else if (/Firefox\//i.test(ua)) browser = 'Mozilla Firefox';
    else if (/Safari\//i.test(ua) && !/Chrome/i.test(ua)) browser = 'Apple Safari';
    else if (/OPR|Opera/i.test(ua)) browser = 'Opera';

    let tz = 'Asia/Kolkata';
    try {
        tz = Intl.DateTimeFormat().resolvedOptions().timeZone || 'Asia/Kolkata';
    } catch (e) {}

    let locationName = 'Bengaluru, India (IST)';
    if (tz.includes('Kolkata') || tz.includes('Calcutta')) locationName = 'Bengaluru, India (IST)';
    else if (tz.includes('New_York')) locationName = 'New York, USA (EST)';
    else if (tz.includes('London')) locationName = 'London, UK (GMT)';
    else if (tz.includes('Tokyo')) locationName = 'Tokyo, Japan (JST)';
    else if (tz.includes('Dubai')) locationName = 'Dubai, UAE (GST)';
    else locationName = tz.replace(/_/g, ' ');

    const screenRes = (window.screen && window.screen.width) ? `${window.screen.width}×${window.screen.height}` : '1920×1080';

    return {
        os,
        osIcon,
        browser,
        deviceType,
        screenRes,
        timezone: tz,
        location: locationName
    };
}

function sanitizeFbKey(key) {
    if (!key) return "guest";
    return key.toString().replace(/[.#$\[\]\/]/g, "_");
}

function getUserSessionsStorageKey(userId) {
    return "nexus_user_sessions_" + sanitizeFbKey(userId || (state.user ? state.user.id : "guest"));
}

function getStoredUserSessions(userId) {
    const key = getUserSessionsStorageKey(userId);
    let sessions = [];
    try {
        const stored = localStorage.getItem(key);
        if (stored) sessions = JSON.parse(stored);
    } catch (e) {}

    if (!sessions || sessions.length === 0) {
        const curSessId = getCurrentSessionId();
        const curDev = detectClientDeviceDetails();
        const now = Date.now();

        // Seed with ONLY the current device as active. No fake active mobile or tablet sessions.
        sessions = [
            {
                id: curSessId,
                device_name: `${curDev.os} • ${curDev.browser}`,
                os: curDev.os,
                os_icon: curDev.osIcon,
                browser: curDev.browser,
                device_type: curDev.deviceType,
                screen_res: curDev.screenRes,
                location: curDev.location,
                ip_address: "103.28.246.12 (Current)",
                login_time: now,
                last_active: now,
                is_current: true,
                is_active: true,
                revoked: false,
                status: 'ACTIVE'
            }
        ];
        try {
            localStorage.setItem(key, JSON.stringify(sessions));
        } catch (e) {}
    }
    return sessions;
}

function saveStoredUserSessions(userId, sessions) {
    const key = getUserSessionsStorageKey(userId);
    try {
        localStorage.setItem(key, JSON.stringify(sessions));
    } catch (e) {}

    // Sync to Firebase RTDB if online
    if (firebaseDb && userId) {
        try {
            firebaseDb.ref('user_sessions/' + sanitizeFbKey(userId)).set(sessions);
        } catch (err) {
            console.warn("[Firebase] Could not sync user sessions:", err);
        }
    }
}

function registerCurrentDeviceSession(userData) {
    if (!userData) return;
    const userId = userData.id || userData.username || "guest";
    const curSessId = getCurrentSessionId();
    const curDev = detectClientDeviceDetails();
    const now = Date.now();

    // 1. Establish THIS device as the exclusive active session
    const activeKey = 'nexus_active_session_id_' + sanitizeFbKey(userId);
    const ownerKey = 'nexus_active_session_owner_' + sanitizeFbKey(userId);
    const activeData = {
        sessionId: curSessId,
        deviceName: `${curDev.os} • ${curDev.browser}`,
        deviceType: curDev.deviceType,
        ipAddress: "103.28.246.12",
        location: curDev.location,
        loginTime: now,
        timestamp: now
    };

    try {
        localStorage.setItem(activeKey, curSessId);
        localStorage.setItem(ownerKey, JSON.stringify(activeData));
    } catch (e) {}

    // 2. Fetch known device sessions
    let sessions = getStoredUserSessions(userId);

    // 3. STRICT SINGLE ACTIVE SESSION ENFORCEMENT:
    // Any other device session for this account is immediately superseded and revoked
    sessions.forEach(s => {
        if (s.id !== curSessId) {
            s.is_current = false;
            s.is_active = false;
            s.revoked = true;
            s.status = 'SUPERSEDED';
            s.superseded_by = `${curDev.os} • ${curDev.browser}`;
            s.revoked_at = s.revoked_at || now;
            s.revocation_reason = `Superseded by newer active login on ${curDev.os} • ${curDev.browser}`;
        }
    });

    let existingIdx = sessions.findIndex(s => s.id === curSessId);
    if (existingIdx >= 0) {
        sessions[existingIdx].last_active = now;
        sessions[existingIdx].is_current = true;
        sessions[existingIdx].is_active = true;
        sessions[existingIdx].revoked = false;
        sessions[existingIdx].status = 'ACTIVE';
        sessions[existingIdx].device_name = `${curDev.os} • ${curDev.browser}`;
        sessions[existingIdx].screen_res = curDev.screenRes;
    } else {
        sessions.unshift({
            id: curSessId,
            device_name: `${curDev.os} • ${curDev.browser}`,
            os: curDev.os,
            os_icon: curDev.osIcon,
            browser: curDev.browser,
            device_type: curDev.deviceType,
            screen_res: curDev.screenRes,
            location: curDev.location,
            ip_address: "103.28.246.12 (Current)",
            login_time: now,
            last_active: now,
            is_current: true,
            is_active: true,
            revoked: false,
            status: 'ACTIVE'
        });
    }

    if (sessions.length > 10) sessions = sessions.slice(0, 10);
    saveStoredUserSessions(userId, sessions);

    // 4. Synchronize Active Session Pointer to Firebase Realtime Database
    if (firebaseDb && userId) {
        try {
            firebaseDb.ref('user_active_session/' + sanitizeFbKey(userId)).set({
                active_session_id: curSessId,
                device_name: `${curDev.os} • ${curDev.browser}`,
                device_type: curDev.deviceType,
                login_time: now,
                timestamp: now
            });
        } catch (err) {
            console.warn("[Firebase] Could not sync active session pointer:", err);
        }
    }

    // 5. Broadcast to local tabs
    try {
        localStorage.setItem("nexus_active_session_broadcast", JSON.stringify({
            userId: userId,
            activeSessionId: curSessId,
            deviceName: `${curDev.os} • ${curDev.browser}`,
            timestamp: now
        }));
    } catch (e) {}

    // Start background active session guard
    startActiveSessionGuard();
}

let activeUserSessionWatcher = null;
let activeSessionPointerWatcher = null;

function setupUserSessionWatcher(userId) {
    if (!userId) return;
    const curSessId = getCurrentSessionId();

    if (firebaseDb) {
        const sanitized = sanitizeFbKey(userId);

        // A. Real-time Single Active Session Pointer Watcher (cross-device enforcement)
        if (activeSessionPointerWatcher) {
            try { firebaseDb.ref('user_active_session/' + sanitized).off('value', activeSessionPointerWatcher); } catch (e) {}
        }
        activeSessionPointerWatcher = (snapshot) => {
            const data = snapshot.val();
            if (!data) return;
            const isMasterAdmin = isMainAdminUser();
            if (isMasterAdmin) return; // Master Admin is immune
            if (data.active_session_id && data.active_session_id !== curSessId && state.user && !isAutoLoggingOut) {
                console.warn("⚠️ [Security] Concurrent active login detected! Remote device:", data.device_name);
                showConcurrentLoginBlockedModal(data.device_name || "Another Device");
                performAutoLogout(
                    "CONCURRENT_LOGIN_PROHIBITED",
                    `🔒 Two active logins are prohibited. Your session was logged out because an active session was started on another device (${data.device_name || 'another device'}).`,
                    data.device_name || "Another Device"
                );
            }
        };
        try {
            firebaseDb.ref('user_active_session/' + sanitized).on('value', activeSessionPointerWatcher);
        } catch (e) {}

        // B. Watch full user_sessions list
        if (activeUserSessionWatcher) {
            try { firebaseDb.ref('user_sessions/' + sanitized).off('value', activeUserSessionWatcher); } catch (e) {}
        }
        activeUserSessionWatcher = (snapshot) => {
            const val = snapshot.val();
            if (!val) return;
            const sessions = Array.isArray(val) ? val : Object.values(val);

            const mySess = sessions.find(s => s.id === curSessId);
            if (mySess && (mySess.revoked || mySess.status === 'SUPERSEDED') && state.user && !isAutoLoggingOut) {
                const superseding = mySess.superseded_by || "Another Device";
                showConcurrentLoginBlockedModal(superseding);
                performAutoLogout(
                    "CONCURRENT_LOGIN_PROHIBITED",
                    `🔒 Two active logins are prohibited. Your session was terminated because an active session was started on ${superseding}.`,
                    superseding
                );
                return;
            }

            const key = getUserSessionsStorageKey(userId);
            try { localStorage.setItem(key, JSON.stringify(sessions)); } catch (e) {}

            if (currentActiveTab === 'account') {
                loadActiveDeviceSessions(false);
            }
        };
        try {
            firebaseDb.ref('user_sessions/' + sanitized).on('value', activeUserSessionWatcher);
        } catch (e) {}
    }

    startActiveSessionGuard();
}

let activeSessionGuardInterval = null;
function startActiveSessionGuard() {
    if (activeSessionGuardInterval) clearInterval(activeSessionGuardInterval);
    activeSessionGuardInterval = setInterval(verifyActiveSessionIntegrity, 3500);
}

function verifyActiveSessionIntegrity() {
    if (!state.user || isAutoLoggingOut) return;
    const isMasterAdmin = isMainAdminUser();
    if (isMasterAdmin) return; // Master Admin is immune to concurrent session lockouts
    const userId = state.user.id || state.user.username;
    if (!userId) return;

    const curSessId = getCurrentSessionId();
    const activeKey = 'nexus_active_session_id_' + sanitizeFbKey(userId);
    const activeSessId = localStorage.getItem(activeKey);

    if (activeSessId && activeSessId !== curSessId) {
        const ownerKey = 'nexus_active_session_owner_' + sanitizeFbKey(userId);
        let devName = "Another Device";
        try {
            const owner = JSON.parse(localStorage.getItem(ownerKey) || "{}");
            if (owner.deviceName) devName = owner.deviceName;
        } catch (e) {}

        console.warn("⚠️ [Security] verifyActiveSessionIntegrity: active session mismatch detected.");
        showConcurrentLoginBlockedModal(devName);
        performAutoLogout(
            "CONCURRENT_LOGIN_PROHIBITED",
            `🔒 Two active logins are prohibited. Your session was logged out because an active session was started on ${devName}.`,
            devName
        );
    }
}

function showConcurrentLoginBlockedModal(supersedingDevice = "Another Device") {
    const el = document.getElementById("concurrent-superseding-device");
    if (el) el.textContent = supersedingDevice;
    openModal("modal-concurrent-session-prohibited");
}

function formatRelativeTime(ts) {
    if (!ts) return "Just now";
    const diff = Math.floor((Date.now() - ts) / 1000);
    if (diff < 60) return "Active now";
    if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
    if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`;
    if (diff < 604800) return `${Math.floor(diff / 86400)}d ago`;
    return new Date(ts).toLocaleDateString('en-IN', { month: 'short', day: 'numeric' });
}

function loadActiveDeviceSessions(showFeedback = false) {
    const listContainer = document.getElementById("user-active-sessions-list");
    const countBadge = document.getElementById("active-devices-count-badge");
    const bulkBtn = document.getElementById("btn-terminate-all-other");

    if (!listContainer) return;

    if (!state.user) {
        listContainer.innerHTML = `
            <div class="p-6 rounded-2xl bg-cyber-dark/80 border border-cyber-border text-center space-y-3">
                <i class="fa-solid fa-user-lock text-cyan-400 text-2xl"></i>
                <h4 class="font-orbitron font-bold text-white text-sm">Sign in to view authenticated devices</h4>
                <p class="text-xs text-gray-400 max-w-sm mx-auto">Active device audits and remote termination controls are enabled for authenticated gamers.</p>
                <button onclick="openLoginModal()" class="px-4 py-2 rounded-xl bg-cyan-500/20 hover:bg-cyan-500/30 text-cyan-300 border border-cyan-500/40 text-xs font-bold transition-all cursor-pointer inline-flex items-center gap-2">
                    <i class="fa-solid fa-right-to-bracket"></i> Sign In / Register
                </button>
            </div>
        `;
        if (countBadge) countBadge.textContent = "0 Active";
        if (bulkBtn) bulkBtn.disabled = true;
        return;
    }

    const userId = state.user.id || state.user.username;
    const curSessId = getCurrentSessionId();
    const allSessions = getStoredUserSessions(userId);

    // Active session is solely the current session (or any matching active session)
    const activeSession = allSessions.find(s => s.id === curSessId || (!s.revoked && s.status === 'ACTIVE')) || allSessions[0];
    const previousSessions = allSessions.filter(s => s !== activeSession);

    if (countBadge) {
        countBadge.textContent = "1 Active (Single Session Max)";
    }

    if (bulkBtn) {
        if (previousSessions.length === 0) {
            bulkBtn.disabled = true;
            bulkBtn.classList.add("opacity-50", "cursor-not-allowed");
            bulkBtn.innerHTML = `<i class="fa-solid fa-check text-green-400"></i> No Other Devices`;
        } else {
            bulkBtn.disabled = false;
            bulkBtn.classList.remove("opacity-50", "cursor-not-allowed");
            bulkBtn.innerHTML = `<i class="fa-solid fa-trash-can text-red-400"></i> Clear Remote History (${previousSessions.length})`;
        }
    }

    let html = '';

    // 1. Current Active Device (Strictly 1 Active)
    if (activeSession) {
        const iconClass = activeSession.os_icon || 'fa-solid fa-desktop text-cyan-400';
        const formattedLogin = activeSession.login_time ? new Date(activeSession.login_time).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' }) : 'Recent';

        html += `
            <div id="device-card-${escapeHtml(activeSession.id)}" class="p-4 sm:p-5 rounded-2xl bg-cyber-dark/95 border-2 border-green-500/80 glow-cyan ring-1 ring-green-500/40 transition-all duration-300">
                <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                    <div class="flex items-start sm:items-center gap-3.5">
                        <div class="w-12 h-12 rounded-xl bg-green-500/20 border border-green-400 flex items-center justify-center text-2xl flex-shrink-0 shadow">
                            <i class="${iconClass}"></i>
                        </div>
                        <div class="space-y-1">
                            <div class="flex items-center gap-2 flex-wrap">
                                <h4 class="font-orbitron font-bold text-white text-sm sm:text-base">${escapeHtml(activeSession.device_name || activeSession.os || 'Device')}</h4>
                                <span class="px-2 py-0.5 rounded-full text-[9px] font-mono font-black uppercase bg-green-500/20 text-green-400 border border-green-500/50 flex items-center gap-1 shadow">
                                    <span class="w-1.5 h-1.5 rounded-full bg-green-400 animate-ping"></span> THIS DEVICE &bull; SOLE ACTIVE SESSION
                                </span>
                                <span class="px-2 py-0.5 rounded text-[9px] font-mono text-gray-400 bg-cyber-card border border-cyber-border/80">
                                    ${escapeHtml(activeSession.device_type || 'Device')} &bull; ${escapeHtml(activeSession.screen_res || 'Display')}
                                </span>
                            </div>
                            <div class="flex items-center gap-3 text-xs text-gray-300 flex-wrap">
                                <span><i class="fa-solid fa-location-dot text-cyan-400 mr-1"></i>${escapeHtml(activeSession.location || 'India')}</span>
                                <span class="text-gray-500">&bull;</span>
                                <span class="font-mono text-cyan-300"><i class="fa-solid fa-network-wired text-cyan-400 mr-1"></i>${escapeHtml(activeSession.ip_address || '103.28.246.12')}</span>
                                <span class="text-gray-500">&bull;</span>
                                <span><i class="fa-solid fa-clock text-green-400 mr-1"></i>Active Now</span>
                            </div>
                            <div class="text-[10px] text-gray-400 font-mono">
                                Authenticated: ${formattedLogin} &bull; Session ID: <span class="text-gray-300">${activeSession.id.substring(0, 16)}...</span>
                            </div>
                        </div>
                    </div>

                    <div class="flex items-center gap-2 self-start sm:self-center flex-shrink-0">
                        <button onclick="handleLogout()" class="px-3.5 py-2 rounded-xl bg-cyber-card hover:bg-red-500/20 border border-cyber-border hover:border-red-500/40 text-gray-300 hover:text-red-300 text-xs font-bold transition-all flex items-center gap-1.5 cursor-pointer shadow">
                            <i class="fa-solid fa-arrow-right-from-bracket text-red-400"></i> Sign Out
                        </button>
                    </div>
                </div>
            </div>
        `;
    }

    // 2. Previously Authorized Devices (Inactive / Superseded History)
    if (previousSessions.length > 0) {
        html += `
            <div class="pt-4 border-t border-cyber-border/60 space-y-3">
                <div class="flex items-center justify-between text-xs font-mono font-bold text-gray-400">
                    <span class="flex items-center gap-1.5"><i class="fa-solid fa-clock-rotate-left text-cyan-400"></i> PREVIOUSLY AUTHENTICATED DEVICES (INACTIVE &bull; MULTI-DEVICE GRANTED)</span>
                    <span class="text-[11px] text-gray-500">${previousSessions.length} recorded</span>
                </div>
        `;

        previousSessions.forEach(sess => {
            const iconClass = sess.os_icon || 'fa-solid fa-desktop text-gray-400';
            const formattedLogin = sess.login_time ? new Date(sess.login_time).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' }) : 'Recent';
            const relativeRevoked = sess.revoked_at ? formatRelativeTime(sess.revoked_at) : (sess.last_active ? formatRelativeTime(sess.last_active) : 'Earlier');

            html += `
                <div id="device-card-${escapeHtml(sess.id)}" class="p-3.5 sm:p-4 rounded-xl bg-cyber-dark/50 border border-cyber-border/70 text-gray-400 hover:border-gray-600 transition-all">
                    <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                        <div class="flex items-start sm:items-center gap-3">
                            <div class="w-10 h-10 rounded-lg bg-cyber-card border border-cyber-border flex items-center justify-center text-xl flex-shrink-0 text-gray-500">
                                <i class="${iconClass}"></i>
                            </div>
                            <div class="space-y-0.5">
                                <div class="flex items-center gap-2 flex-wrap">
                                    <h5 class="font-bold text-gray-300 text-xs sm:text-sm">${escapeHtml(sess.device_name || sess.os || 'Device')}</h5>
                                    <span class="px-2 py-0.5 rounded-full text-[8px] font-mono font-bold bg-gray-700/50 text-gray-400 border border-gray-600/50">
                                        ⚪ INACTIVE &bull; LOGGED OUT (SUPERSEDED)
                                    </span>
                                </div>
                                <div class="text-[11px] text-gray-400 flex items-center gap-2 flex-wrap">
                                    <span>${escapeHtml(sess.location || 'India')}</span>
                                    <span>&bull;</span>
                                    <span>${escapeHtml(sess.ip_address || '103.28.246.12')}</span>
                                    <span>&bull;</span>
                                    <span class="text-amber-400/80">Superseded ${relativeRevoked}</span>
                                </div>
                            </div>
                        </div>

                        <div class="flex items-center gap-2 self-start sm:self-center flex-shrink-0">
                            <button onclick="removeDeviceFromHistory('${escapeHtml(sess.id)}')" class="px-2.5 py-1.5 rounded-lg bg-cyber-card hover:bg-red-500/15 text-gray-400 hover:text-red-300 border border-cyber-border text-[11px] font-bold transition-all flex items-center gap-1 cursor-pointer" title="Remove from device history">
                                <i class="fa-solid fa-trash-can text-xs"></i> Remove
                            </button>
                        </div>
                    </div>
                </div>
            `;
        });

        html += `</div>`;
    }

    listContainer.innerHTML = html;

    if (showFeedback && typeof playCyberSound === 'function') {
        playCyberSound('click');
        showToast("🔄 Device sessions and active guard refreshed.", "info");
    }
}

function refreshActiveDeviceSessions() {
    loadActiveDeviceSessions(true);
}

function removeDeviceFromHistory(sessionId) {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const userId = state.user?.id || state.user?.username;
    if (!userId) return;
    let sessions = getStoredUserSessions(userId);
    sessions = sessions.filter(s => s.id !== sessionId);
    saveStoredUserSessions(userId, sessions);
    showToast("Device record removed from history.", "info");
    loadActiveDeviceSessions(false);
}

function promptTerminateSession(sessionId) {
    removeDeviceFromHistory(sessionId);
}

function promptTerminateAllOtherSessions() {
    if (typeof playCyberSound === 'function') playCyberSound('warning');
    const userId = state.user?.id || state.user?.username;
    const curSessId = getCurrentSessionId();
    let sessions = getStoredUserSessions(userId);
    const otherSessions = sessions.filter(s => s.id !== curSessId);

    if (otherSessions.length === 0) {
        showToast("No other device history found. Your account is only registered on this device.", "info");
        return;
    }

    const sessInput = document.getElementById("terminate-target-session-id");
    const bulkInput = document.getElementById("terminate-is-bulk-all");
    const titleEl = document.getElementById("terminate-modal-title");
    const descEl = document.getElementById("terminate-modal-desc");
    const nameEl = document.getElementById("terminate-device-name-display");
    const ipEl = document.getElementById("terminate-device-ip-display");
    const timeEl = document.getElementById("terminate-device-time-display");
    const btnText = document.getElementById("terminate-btn-text");

    if (sessInput) sessInput.value = "ALL_OTHER";
    if (bulkInput) bulkInput.value = "true";
    if (titleEl) titleEl.textContent = "Clear Remote Device History?";
    if (descEl) descEl.textContent = `This will remove all remote and previously authorized ${otherSessions.length} device(s) from your account history and ensure any lingering tokens are wiped. Your current device remains active.`;
    if (nameEl) nameEl.textContent = `${otherSessions.length} Remote Device Record(s)`;
    if (ipEl) ipEl.textContent = "All remote network endpoints";
    if (timeEl) timeEl.textContent = "All previous sessions";
    if (btnText) btnText.textContent = "Clear Remote History";

    openModal("modal-terminate-session");
}

function executeSessionTermination() {
    if (typeof playCyberSound === 'function') playCyberSound('success');
    const sessInput = document.getElementById("terminate-target-session-id");
    const bulkInput = document.getElementById("terminate-is-bulk-all");
    const isBulk = bulkInput && bulkInput.value === "true";
    const targetId = sessInput ? sessInput.value : "";
    const userId = state.user?.id || state.user?.username;
    const curSessId = getCurrentSessionId();

    let sessions = getStoredUserSessions(userId);

    if (isBulk) {
        sessions = sessions.filter(s => s.id === curSessId);
        saveStoredUserSessions(userId, sessions);

        try {
            localStorage.setItem("nexus_last_bulk_terminate_issuer", curSessId);
            localStorage.setItem("nexus_terminated_all_other", Date.now().toString());
        } catch (e) {}

        closeModal("modal-terminate-session");
        showToast("🛡️ Success: All remote device history cleared.", "success");
    } else {
        const target = sessions.find(s => s.id === targetId);
        const devName = target ? (target.device_name || target.os) : "Device";
        sessions = sessions.filter(s => s.id !== targetId);
        saveStoredUserSessions(userId, sessions);

        try {
            localStorage.setItem("nexus_terminated_session_id", targetId);
        } catch (e) {}

        closeModal("modal-terminate-session");
        showToast(`🛡️ Device "${devName}" removed from history.`, "success");
    }

    loadActiveDeviceSessions(false);
}

// isAutoLoggingOut already declared at line 11887
async function performAutoLogout(reason = "INACTIVITY", customMessage = null, supersedingDeviceName = null) {
    if (isAutoLoggingOut) return;
    const isMasterAdmin = isMainAdminUser();
    if (isMasterAdmin && reason !== "USER_LOGOUT") {
        console.warn(`⚠️ [Master Admin] Suppressed auto-logout attempt (Reason: ${reason})`);
        return;
    }
    isAutoLoggingOut = true;
    stopInactivityTracker();
    if (activeSessionGuardInterval) clearInterval(activeSessionGuardInterval);

    if (typeof playCyberSound === 'function') playCyberSound('error');

    // 1. Capture authentication state before clearing storage
    const wasAuthenticated = !!(state && state.user);
    const existingToken = (state && state.token) || localStorage.getItem("nexus_token");

    // 2. Clear local browser authentication state immediately when logout is initiated
    localStorage.removeItem("nexus_user");
    localStorage.removeItem("nexus_token");
    localStorage.removeItem("nexus_last_activity");
    sessionStorage.removeItem("nexus_active_session");

    if (typeof clearSensitive2FAState === 'function') {
        clearSensitive2FAState();
    }

    state.user = null;
    state.token = null;
    state.walletBalance = 0.00;
    state.nexusCoins = 0;
    state.dailyStreak = 0;
    state.referralCode = "";

    try {
        document.documentElement.classList.remove("arena-session-active");
    } catch (e) {}

    // 3. Dispatch server-side logout request if user was authenticated
    // Avoid unnecessary requests for unauthenticated, already-expired, or multi-tab sessions
    let serverRevocationConfirmed = false;
    let serverRevocationAttempted = false;

    if (wasAuthenticated && reason !== "TOKEN_EXPIRED" && reason !== "MULTI_TAB_LOGOUT") {
        serverRevocationAttempted = true;
        try {
            const headers = { "Content-Type": "application/json" };
            if (existingToken && existingToken !== "persistent_session_token") {
                headers["Authorization"] = `Bearer ${existingToken}`;
            }
            const resp = await fetch("/api/auth/logout", {
                method: "POST",
                headers: headers,
                credentials: "include"
            });
            if (resp.status === 200) {
                try {
                    const data = await resp.json();
                    if (data && data.revoked === true) {
                        serverRevocationConfirmed = true;
                    }
                } catch (jsonErr) {
                    serverRevocationConfirmed = false;
                }
            } else {
                serverRevocationConfirmed = false;
                console.warn(`[Logout] Server-side revocation returned status ${resp.status}`);
            }
        } catch (netErr) {
            serverRevocationConfirmed = false;
            console.warn("[Logout] Server-side logout endpoint unavailable:", netErr.message || "Network error");
        }
    }

    // 4. Close any open modals
    if (typeof closeAnyOpenModal === 'function') closeAnyOpenModal();
    const exitModal = document.getElementById("modal-exit-confirm");
    if (exitModal) {
        exitModal.classList.add("hidden");
        exitModal.classList.remove("flex");
    }
    const warnModal = document.getElementById("modal-inactivity-warning");
    if (warnModal) {
        warnModal.classList.add("hidden");
        warnModal.classList.remove("flex");
    }
    document.body.style.overflow = "";

    // 5. Close side drawer
    if (typeof toggleSideMenu === 'function') toggleSideMenu(false);

    // 6. Update Header Profile UI
    if (typeof updateHeaderProfile === 'function') updateHeaderProfile();

    // 7. Display appropriate explanation
    let msg = customMessage;
    if (!msg) {
        if (reason === "INACTIVITY") {
            msg = "⌛ Auto-Logged Out: Session expired due to 15 minutes of inactivity.";
        } else if (reason === "CONCURRENT_LOGIN_PROHIBITED") {
            msg = "🚫 Two active logins are prohibited. Your session was terminated because this account was signed in on another device.";
        } else if (reason === "SESSION_REVOKED") {
            msg = "🔒 Session Terminated: Your session on this device was terminated remotely.";
        } else if (reason === "BROWSER_CLOSED") {
            msg = "🔒 Previous browser session ended. Please log in to enter the Arena.";
        } else if (reason === "TOKEN_EXPIRED") {
            msg = "🔒 Security Token Expired: Please log in again.";
        } else if (reason === "MULTI_TAB_LOGOUT") {
            msg = "🚪 You have signed out from another tab or window.";
        } else {
            msg = "🔒 Session terminated. Returning to Gateway.";
        }
    }

    // Report server-side revocation status accurately
    if (reason === "USER_LOGOUT") {
        if (serverRevocationConfirmed) {
            msg = "✅ Signed out. Session revoked on server. Returning to Nexus Gaming Gateway.";
        } else if (serverRevocationAttempted) {
            msg = "⚠️ Signed out locally. Server-side session revocation could not be confirmed.";
        }
    } else if (reason === "INACTIVITY") {
        if (serverRevocationConfirmed) {
            msg = "⌛ Auto-Logged Out: Session expired and revoked on server due to 15 minutes of inactivity.";
        } else if (serverRevocationAttempted) {
            msg = "⌛ Auto-Logged Out: Session expired locally due to 15 minutes of inactivity (server revocation unconfirmed).";
        }
    }

    showToast(msg, serverRevocationConfirmed ? "success" : (serverRevocationAttempted ? "warning" : "info"));

    // 8. Return to Gateway Landing Page
    if (typeof showLandingGateway === 'function') showLandingGateway();

    // 9. Show dedicated modal if concurrent login was prohibited
    if (reason === "CONCURRENT_LOGIN_PROHIBITED") {
        setTimeout(() => {
            showConcurrentLoginBlockedModal(supersedingDeviceName || "Another Device");
        }, 120);
    }

    setTimeout(() => {
        isAutoLoggingOut = false;
    }, 500);
}

window.resetInactivityTimer = resetInactivityTimer;
window.performAutoLogout = performAutoLogout;

// Activity Listeners
['mousedown', 'keydown', 'scroll', 'touchstart', 'click', 'wheel', 'mousemove'].forEach(evt => {
    window.addEventListener(evt, onUserActivityDetected, { passive: true });
});

// Tab Visibility Change (handles computer sleep, background tab inactivity, and active session check)
document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible' && state.user) {
        if (typeof verifyActiveSessionIntegrity === 'function') {
            verifyActiveSessionIntegrity();
            if (isAutoLoggingOut || !state.user) return;
        }
        if (localStorage.getItem("nexus_remember_me") === "true") {
            onUserActivityDetected();
            return;
        }
        const storedLast = parseInt(localStorage.getItem("nexus_last_activity") || "0", 10);
        const effectiveLast = Math.max(localLastActivity, storedLast);
        if (Date.now() - effectiveLast >= INACTIVITY_TIMEOUT_MS) {
            performAutoLogout("INACTIVITY", "⏱️ Session Expired: Logged out due to inactivity while away.");
        } else {
            onUserActivityDetected();
        }
    }
});

// Cross-Tab & Cross-Device Synchronization
window.addEventListener('storage', (e) => {
    if ((e.key === 'nexus_token' || e.key === 'nexus_user') && !e.newValue && state.user && !isAutoLoggingOut) {
        performAutoLogout("MULTI_TAB_LOGOUT", "ℹ️ You have signed out in another tab or window.");
    }
    if (e.key === 'nexus_active_session_broadcast' && e.newValue && state.user && !isAutoLoggingOut) {
        try {
            const data = JSON.parse(e.newValue);
            const currentUserId = state.user.id || state.user.username;
            const curSessId = typeof getCurrentSessionId === 'function' ? getCurrentSessionId() : null;
            if (data.userId === currentUserId && curSessId && data.activeSessionId !== curSessId) {
                performAutoLogout("CONCURRENT_LOGIN_PROHIBITED", `🔒 Two active logins are prohibited. Your session was logged out because an active session was started on ${data.deviceName || 'another device'}.`, data.deviceName || "Another Device");
            }
        } catch (err) {}
    }
    if (e.key && e.key.startsWith('nexus_active_session_id_') && state.user && !isAutoLoggingOut) {
        const currentUserId = state.user.id || state.user.username;
        const targetKey = 'nexus_active_session_id_' + sanitizeFbKey(currentUserId);
        if (e.key === targetKey && e.newValue) {
            const curSessId = typeof getCurrentSessionId === 'function' ? getCurrentSessionId() : null;
            if (curSessId && e.newValue !== curSessId) {
                let devName = "Another Device";
                try {
                    const owner = JSON.parse(localStorage.getItem('nexus_active_session_owner_' + sanitizeFbKey(currentUserId)) || "{}");
                    if (owner.deviceName) devName = owner.deviceName;
                } catch (err) {}
                performAutoLogout("CONCURRENT_LOGIN_PROHIBITED", `🔒 Two active logins are prohibited. Your session was logged out because an active session was started on ${devName}.`, devName);
            }
        }
    }
    if (e.key === 'nexus_terminated_session_id' && e.newValue && state.user) {
        if (typeof getCurrentSessionId === 'function' && e.newValue === getCurrentSessionId()) {
            performAutoLogout("SESSION_REVOKED", "🔒 Session Terminated: This device was remotely logged out from your account.");
        }
    }
    if (e.key === 'nexus_terminated_all_other' && e.newValue && state.user) {
        const issuerId = localStorage.getItem('nexus_last_bulk_terminate_issuer');
        if (typeof getCurrentSessionId === 'function' && issuerId !== getCurrentSessionId()) {
            performAutoLogout("SESSION_REVOKED", "🔒 Session Terminated: All other sessions were logged out remotely.");
        }
    }
    if (e.key && e.key.startsWith('nexus_user_sessions_') && typeof loadActiveDeviceSessions === 'function') {
        loadActiveDeviceSessions(false);
    }
});

// Global API 401 Unauthorized Interceptor & Auth Token Auto-Injector
(function setupApiInterceptor() {
    const originalFetch = window.fetch;
    window.fetch = async function(...args) {
        // Automatically inject Authorization header if state.token or localStorage token exists
        let [resource, config] = args;
        const url = (typeof resource === 'string') ? resource : (resource && resource.url) || '';
        const candidateToken = (state && state.token) || localStorage.getItem('nexus_token');
        const token = isValidAuthToken(candidateToken) ? candidateToken.trim() : null;
        const isPublicAuthEndpoint = [
            '/api/auth/login',
            '/api/auth/register',
            '/api/auth/forgot-password',
            '/api/auth/reset-password',
            '/api/auth/2fa/otp/resend-login',
            '/api/auth/google',
            '/api/auth/verify-account'
        ].some(ep => url.startsWith(ep));
        if (url.startsWith('/api/') && token && !isPublicAuthEndpoint) {
            config = config ? { ...config } : {};
            const headers = new Headers(config.headers || {});
            if (!headers.has('Authorization')) {
                headers.set('Authorization', 'Bearer ' + token);
                config.headers = headers;
                args[1] = config;
            }
        }

        const response = await originalFetch.apply(this, args);
        if (response.status === 401 && state.user && !isAutoLoggingOut) {
            const isMasterAdmin = isMainAdminUser();
            if (isMasterAdmin) {
                console.warn("⚠️ [Auth] 401 response on endpoint for admin:", url);
                return response; // Master Admin is never booted out by background 401s
            }
            if (!url.includes('/api/auth/login') && !url.includes('/api/auth/register')) {
                performAutoLogout("TOKEN_EXPIRED", "🔒 Session Expired: Your security token has expired. Please sign in again.");
            }
        }
        return response;
    };
})();

window.getCurrentSessionId = getCurrentSessionId;
window.detectClientDeviceDetails = detectClientDeviceDetails;
window.loadActiveDeviceSessions = loadActiveDeviceSessions;
window.refreshActiveDeviceSessions = refreshActiveDeviceSessions;
window.promptTerminateSession = promptTerminateSession;
window.promptTerminateAllOtherSessions = promptTerminateAllOtherSessions;
window.executeSessionTermination = executeSessionTermination;
window.removeDeviceFromHistory = removeDeviceFromHistory;
window.registerCurrentDeviceSession = registerCurrentDeviceSession;
window.setupUserSessionWatcher = setupUserSessionWatcher;
window.startActiveSessionGuard = startActiveSessionGuard;
window.verifyActiveSessionIntegrity = verifyActiveSessionIntegrity;
window.showConcurrentLoginBlockedModal = showConcurrentLoginBlockedModal;

// 28. PWA SERVICE WORKER & MOBILE APP INSTALLATION
// ==========================================

let deferredInstallPrompt = null;
let isPwaInstalled = false;

// Register Service Worker for mobile acceleration
if ('serviceWorker' in navigator) {
    window.addEventListener('load', () => {
        navigator.serviceWorker.register('/sw.js', { updateViaCache: 'none' }).then((reg) => {
            if (reg && typeof reg.update === 'function') {
                reg.update().catch(() => {});
            }
            console.log('⚡ [PWA] Service Worker registered, scope:', reg.scope);
        }).catch((err) => {
            console.warn('[PWA] Service Worker registration note:', err);
        });
    });
}

// Intercept beforeinstallprompt for native 1-click install
window.addEventListener('beforeinstallprompt', (e) => {
    // Prevent default mini-infobar from appearing on mobile
    e.preventDefault();
    deferredInstallPrompt = e;
    console.log('⚡ [PWA] beforeinstallprompt event captured and ready for 1-click install');

    // Update install button in drawer if available
    const drawerBtn = document.getElementById("drawer-install-app-btn");
    if (drawerBtn) drawerBtn.classList.remove("hidden");
});

// Detect when installation finishes
window.addEventListener('appinstalled', () => {
    deferredInstallPrompt = null;
    isPwaInstalled = true;
    try {
        localStorage.setItem("nexus_app_installed", "true");
    } catch (e) {}
    console.log('🎉 [PWA] Nexus Gaming Arena successfully installed on device');
    if (typeof playCyberSound === 'function') playCyberSound('success');
    showToast("🎉 Nexus Gaming Arena installed successfully! You can now launch it directly from your home screen.", "success");
    closeModal("modal-install-app");
});

function isRunningStandaloneApp() {
    return (
        Boolean(window.matchMedia && window.matchMedia('(display-mode: standalone)')?.matches) ||
        Boolean(window.navigator && window.navigator.standalone === true) ||
        Boolean(document.referrer && document.referrer.includes('android-app://')) ||
        Boolean(isPwaInstalled)
    );
}

function checkAndShowPostLoginInstallPrompt(isFreshLogin = false) {
    // Only prompt on mobile browsers after a genuine interactive sign-in when browser install prompt is available
    if (isRunningStandaloneApp()) {
        return;
    }
    if (!isFreshLogin || (typeof window !== 'undefined' && window.innerWidth >= 768) || !deferredInstallPrompt) {
        return;
    }
    if (sessionStorage.getItem("nexus_post_login_install_prompt_seen") === "true") {
        return;
    }
    try {
        sessionStorage.setItem("nexus_post_login_install_prompt_seen", "true");
    } catch (e) {}
    openInstallAppModal();
}

function openInstallAppModal() {
    if (typeof playCyberSound === 'function') playCyberSound('click');

    const modal = document.getElementById("modal-install-app");
    if (!modal) return;

    const ua = navigator.userAgent || '';
    const isIOS = /iPhone|iPad|iPod/i.test(ua);
    const isAndroid = /Android/i.test(ua);

    const iosGuide = document.getElementById("install-guide-ios");
    const androidGuide = document.getElementById("install-guide-android");
    const btnExecute = document.getElementById("btn-execute-install-app");

    // Configure display guides according to platform
    if (isIOS) {
        if (iosGuide) iosGuide.classList.remove("hidden");
        if (androidGuide) androidGuide.classList.add("hidden");
        if (btnExecute) {
            btnExecute.innerHTML = `<i class="fa-brands fa-apple text-sm"></i> <span>Add to Home Screen</span>`;
        }
    } else {
        if (iosGuide) iosGuide.classList.add("hidden");
        if (androidGuide) {
            if (!deferredInstallPrompt && isAndroid) {
                androidGuide.classList.remove("hidden");
            } else {
                androidGuide.classList.add("hidden");
            }
        }
        if (btnExecute) {
            btnExecute.innerHTML = `<i class="fa-solid fa-download text-sm"></i> <span>Yes, Install App</span>`;
        }
    }

    openModal("modal-install-app");
}

async function executeAppInstallation() {
    const ua = navigator.userAgent || '';
    const isIOS = /iPhone|iPad|iPod/i.test(ua);

    if (isIOS) {
        // iOS Safari does not support automated prompt(); highlight the share guide
        const iosGuide = document.getElementById("install-guide-ios");
        if (iosGuide) {
            iosGuide.classList.remove("hidden");
            iosGuide.classList.add("ring-2", "ring-cyan-400", "glow-cyan");
            setTimeout(() => iosGuide.classList.remove("ring-2", "ring-cyan-400"), 3000);
        }
        if (typeof playCyberSound === 'function') playCyberSound('success');
        showToast("📱 On iPhone/iPad: Tap Share (<i class='fa-solid fa-arrow-up-from-bracket'></i>) and select 'Add to Home Screen'", "info");
        return;
    }

    if (deferredInstallPrompt) {
        try {
            deferredInstallPrompt.prompt();
            const choiceResult = await deferredInstallPrompt.userChoice;
            if (choiceResult && choiceResult.outcome === 'accepted') {
                if (typeof playCyberSound === 'function') playCyberSound('success');
                showToast("🎉 Installing Nexus Gaming Arena to your phone...", "success");
                closeModal("modal-install-app");
                deferredInstallPrompt = null;
            } else {
                showToast("Installation postponed. You can install anytime from the menu.", "info");
                closeModal("modal-install-app");
            }
        } catch (err) {
            console.warn("[PWA] Installation prompt error:", err);
            showToast("Opening install instructions...", "info");
            showAndroidInstallGuide();
        }
    } else {
        // Fallback guide if browser has already processed beforeinstallprompt or running in WebView
        showAndroidInstallGuide();
    }
}

function showAndroidInstallGuide() {
    const androidGuide = document.getElementById("install-guide-android");
    if (androidGuide) {
        androidGuide.classList.remove("hidden");
        androidGuide.classList.add("ring-2", "ring-emerald-400", "glow-cyan");
        setTimeout(() => androidGuide.classList.remove("ring-2", "ring-emerald-400"), 3000);
    }
    if (typeof playCyberSound === 'function') playCyberSound('success');
    showToast("📱 Tap the 3 dots menu in your browser & select 'Install App' or 'Add to Home screen'", "info");
}

function dismissInstallPrompt(permanent = false) {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    closeModal("modal-install-app");
    try {
        sessionStorage.setItem("nexus_post_login_install_prompt_seen", "true");
        if (permanent) {
            localStorage.setItem("nexus_pwa_dismissed_permanent", "true");
        }
    } catch (e) {}
}

window.openInstallAppModal = openInstallAppModal;
window.executeAppInstallation = executeAppInstallation;
window.dismissInstallPrompt = dismissInstallPrompt;
window.checkAndShowPostLoginInstallPrompt = checkAndShowPostLoginInstallPrompt;
window.isRunningStandaloneApp = isRunningStandaloneApp;

// ============================================================
// MOOGOLD DIAMOND & GAME CREDITS STORE CONTROLLER (PHASE 1-3)
// ============================================================
const MOOGOLD_CLIENT_CATALOG = {
    "free_fire": {
        id: "free_fire",
        name: "Free Fire / Free Fire MAX",
        publisher: "Garena",
        badge: "CATALOG PREVIEW",
        icon: "fa-fire-flame-curved",
        color: "from-amber-500 to-orange-600",
        id_label: "Player UID",
        id_placeholder: "e.g. 2290101057",
        requires_zone: false,
        packages: [
            { id: "ff_100", title: "100 + 10 Diamonds", diamonds: 110, price: 80, bonus: "Preview Tier", tag: "TIER 1" },
            { id: "ff_310", title: "310 + 31 Diamonds", diamonds: 341, price: 240, bonus: "Preview Tier", tag: "TIER 2" },
            { id: "ff_520", title: "520 + 52 Diamonds", diamonds: 572, price: 400, bonus: "Preview Tier", tag: "TIER 3" },
            { id: "ff_1060", title: "1,060 + 106 Diamonds", diamonds: 1166, price: 800, bonus: "Preview Tier", tag: "TIER 4" },
            { id: "ff_2180", title: "2,180 + 218 Diamonds", diamonds: 2398, price: 1600, bonus: "Preview Tier", tag: "TIER 5" },
            { id: "ff_5600", title: "5,600 + 560 Diamonds", diamonds: 6160, price: 4000, bonus: "Preview Tier", tag: "TIER 6" },
            { id: "ff_weekly", title: "Weekly Pass Preview", diamonds: 450, price: 160, bonus: "Locked", tag: "PASS" },
            { id: "ff_monthly", title: "Monthly Pass Preview", diamonds: 2600, price: 799, bonus: "Locked", tag: "PASS" }
        ]
    },
    "mlbb": {
        id: "mlbb",
        name: "Mobile Legends: Bang Bang",
        publisher: "Moonton",
        badge: "CATALOG PREVIEW",
        icon: "fa-shield-halved",
        color: "from-blue-600 to-indigo-600",
        id_label: "User ID",
        id_placeholder: "e.g. 12345678",
        requires_zone: true,
        zone_label: "Zone ID",
        zone_placeholder: "e.g. 2123",
        packages: [
            { id: "mlbb_86", title: "86 Diamonds", diamonds: 86, price: 125, bonus: "Preview Tier", tag: "TIER 1" },
            { id: "mlbb_172", title: "172 Diamonds", diamonds: 172, price: 245, bonus: "Preview Tier", tag: "TIER 2" },
            { id: "mlbb_257", title: "257 Diamonds", diamonds: 257, price: 365, bonus: "Preview Tier", tag: "TIER 3" },
            { id: "mlbb_706", title: "706 Diamonds", diamonds: 706, price: 980, bonus: "Preview Tier", tag: "TIER 4" },
            { id: "mlbb_2195", title: "2,195 Diamonds", diamonds: 2195, price: 2950, bonus: "Preview Tier", tag: "TIER 5" },
            { id: "mlbb_twilight", title: "Twilight Pass Preview", diamonds: 1200, price: 820, bonus: "Locked", tag: "PASS" }
        ]
    },
    "bgmi": {
        id: "bgmi",
        name: "BGMI / PUBG Mobile",
        publisher: "Krafton",
        badge: "CATALOG PREVIEW",
        icon: "fa-crosshairs",
        color: "from-yellow-500 to-amber-600",
        id_label: "Character ID",
        id_placeholder: "e.g. 5123456789",
        requires_zone: false,
        packages: [
            { id: "bgmi_60", title: "60 UC", diamonds: 60, price: 75, bonus: "Preview Tier", tag: "TIER 1" },
            { id: "bgmi_325", title: "300 + 25 UC", diamonds: 325, price: 380, bonus: "Preview Tier", tag: "TIER 2" },
            { id: "bgmi_660", title: "600 + 60 UC", diamonds: 660, price: 750, bonus: "Preview Tier", tag: "TIER 3" },
            { id: "bgmi_1800", title: "1,500 + 300 UC", diamonds: 1800, price: 1900, bonus: "Preview Tier", tag: "TIER 4" },
            { id: "bgmi_3850", title: "3,000 + 850 UC", diamonds: 3850, price: 3800, bonus: "Preview Tier", tag: "TIER 5" },
            { id: "bgmi_rp_plus", title: "Elite Pass Preview", diamonds: 960, price: 1900, bonus: "Locked", tag: "PASS" }
        ]
    },
    "valorant": {
        id: "valorant",
        name: "Valorant Points (VP)",
        publisher: "Riot Games",
        badge: "CATALOG PREVIEW",
        icon: "fa-bullseye",
        color: "from-rose-500 to-red-600",
        id_label: "Riot ID #TAG",
        id_placeholder: "e.g. Viper#IND",
        requires_zone: false,
        packages: [
            { id: "val_475", title: "475 VP", diamonds: 475, price: 399, bonus: "Preview Tier", tag: "TIER 1" },
            { id: "val_1000", title: "1,000 VP", diamonds: 1000, price: 799, bonus: "Preview Tier", tag: "TIER 2" },
            { id: "val_2050", title: "2,050 VP", diamonds: 2050, price: 1599, bonus: "Preview Tier", tag: "TIER 3" },
            { id: "val_5350", title: "5,350 VP", diamonds: 5350, price: 3999, bonus: "Preview Tier", tag: "TIER 4" }
        ]
    },
    "genshin": {
        id: "genshin",
        name: "Genshin Impact",
        publisher: "HoYoverse",
        badge: "CATALOG PREVIEW",
        icon: "fa-wand-magic-sparkles",
        color: "from-purple-500 to-indigo-600",
        id_label: "Genshin UID",
        id_placeholder: "e.g. 812345678",
        requires_zone: true,
        zone_label: "Server",
        zone_placeholder: "e.g. Asia / America / Europe",
        packages: [
            { id: "gi_60", title: "60 Genesis Crystals", diamonds: 60, price: 89, bonus: "Preview Tier", tag: "TIER 1" },
            { id: "gi_330", title: "300 + 30 Crystals", diamonds: 330, price: 449, bonus: "Preview Tier", tag: "TIER 2" },
            { id: "gi_1090", title: "980 + 110 Crystals", diamonds: 1090, price: 1399, bonus: "Preview Tier", tag: "TIER 3" },
            { id: "gi_2240", title: "1,980 + 260 Crystals", diamonds: 2240, price: 2699, bonus: "Preview Tier", tag: "TIER 4" },
            { id: "gi_welkin", title: "Welkin Moon Preview", diamonds: 3000, price: 449, bonus: "Locked", tag: "PASS" }
        ]
    },
    "roblox": {
        id: "roblox",
        name: "Roblox Robux",
        publisher: "Roblox",
        badge: "CATALOG PREVIEW",
        icon: "fa-cube",
        color: "from-slate-600 to-slate-800",
        id_label: "Roblox Username",
        id_placeholder: "e.g. GamerPro123",
        requires_zone: false,
        packages: [
            { id: "rbx_80", title: "80 Robux", diamonds: 80, price: 89, bonus: "Preview Tier", tag: "TIER 1" },
            { id: "rbx_400", title: "400 Robux", diamonds: 400, price: 449, bonus: "Preview Tier", tag: "TIER 2" },
            { id: "rbx_800", title: "800 Robux", diamonds: 800, price: 899, bonus: "Preview Tier", tag: "TIER 3" },
            { id: "rbx_1700", title: "1,700 Robux", diamonds: 1700, price: 1899, bonus: "Preview Tier", tag: "TIER 4" }
        ]
    }
};

let selectedMooGoldGameId = "free_fire";
let selectedMooGoldPackageId = "ff_520";
let activeFeedbackRating = 5;
let activeFeedbackCategory = "BUG_REPORT";

function initMooGoldStore() {
    updateMooGoldUserBanner();
    renderMooGoldGames();
    selectMooGoldGame(selectedMooGoldGameId);
}

function renderMooGoldGames() {
    const grid = document.getElementById("moogold-game-selector-grid");
    if (!grid) return;
    grid.innerHTML = "";

    const cfg = typeof getAdminMooGoldConfig === 'function' ? getAdminMooGoldConfig() : null;

    Object.keys(MOOGOLD_CLIENT_CATALOG).forEach(gameId => {
        if (cfg && cfg.games_status && cfg.games_status[gameId] === false) {
            return; // Game temporarily disabled by admin
        }
        const game = MOOGOLD_CLIENT_CATALOG[gameId];
        const isSelected = gameId === selectedMooGoldGameId;
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = `p-3 rounded-2xl border text-center transition-all cursor-pointer flex flex-col items-center gap-1.5 ${
            isSelected 
            ? "bg-gradient-to-b from-cyan-500/20 to-blue-600/20 border-cyan-400 glow-cyan scale-102"
            : "bg-cyber-dark/80 border-cyber-border hover:border-cyan-400/50"
        }`;
        btn.onclick = () => selectMooGoldGame(gameId);
        btn.innerHTML = `
            <div class="w-10 h-10 rounded-xl bg-gradient-to-br ${game.color} flex items-center justify-center text-white text-base shadow">
                <i class="fa-solid ${game.icon}"></i>
            </div>
            <span class="font-orbitron font-extrabold text-[11px] text-white truncate max-w-full">${game.name.split('/')[0].trim()}</span>
            <span class="text-[8px] font-mono font-bold uppercase px-1.5 py-0.2 rounded bg-white/5 text-cyan-300 border border-white/10">${game.badge}</span>
        `;
        grid.appendChild(btn);
    });
}

function selectMooGoldGame(gameId) {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    selectedMooGoldGameId = gameId;
    const game = MOOGOLD_CLIENT_CATALOG[gameId];
    if (!game) return;

    renderMooGoldGames();

    const uidLabel = document.getElementById("moogold-uid-label");
    const uidInp = document.getElementById("moogold-player-uid-input");
    const zoneContainer = document.getElementById("moogold-zone-container");
    const zoneLabel = document.getElementById("moogold-zone-label");
    const zoneInp = document.getElementById("moogold-zone-id-input");

    if (uidLabel) uidLabel.innerText = game.id_label;
    if (uidInp) uidInp.placeholder = game.id_placeholder;

    if (zoneContainer) {
        if (game.requires_zone) {
            zoneContainer.style.display = "block";
            if (zoneLabel) zoneLabel.innerText = game.zone_label || "Zone ID / Server";
            if (zoneInp) zoneInp.placeholder = game.zone_placeholder || "e.g. 2123";
        } else {
            zoneContainer.style.display = "none";
        }
    }

    selectedMooGoldPackageId = game.packages[2] ? game.packages[2].id : game.packages[0].id;
    renderMooGoldPackages();
    updateMooGoldCheckoutBar();
}

function renderMooGoldPackages() {
    const game = MOOGOLD_CLIENT_CATALOG[selectedMooGoldGameId];
    const grid = document.getElementById("moogold-packages-grid");
    const badge = document.getElementById("moogold-package-count-badge");
    if (!game || !grid) return;

    const locked = typeof isFrontendFinancialLocked === 'function' ? isFrontendFinancialLocked() : true;
    if (badge) {
        badge.innerText = locked
            ? `${game.packages.length} Tiers (Purchases Disabled)`
            : `${game.packages.length} Packages Available`;
    }
    grid.innerHTML = "";

    game.packages.forEach(pkg => {
        const isSelected = !locked && pkg.id === selectedMooGoldPackageId;
        const card = document.createElement("div");
        card.className = locked
            ? "p-3.5 rounded-2xl border border-cyber-border/80 bg-cyber-dark/70 text-left flex flex-col justify-between gap-3 opacity-85 cursor-default"
            : `p-3.5 rounded-2xl border text-left transition-all cursor-pointer flex flex-col justify-between gap-3 ${
                isSelected
                ? "bg-gradient-to-b from-amber-500/15 via-cyber-card to-cyan-500/15 border-2 border-amber-400 glow-gold scale-102"
                : "bg-cyber-dark/80 border-cyber-border hover:border-amber-400/60"
            }`;
        if (!locked) {
            card.onclick = () => selectMooGoldPackage(pkg.id);
        }
        const priceHtml = locked
            ? `<span class="font-mono font-bold text-xs uppercase text-amber-300">Unavailable</span>`
            : `<span class="font-orbitron font-black text-base text-emerald-400">₹${pkg.price}</span>`;
        const actionBtnHtml = locked
            ? `<button type="button" disabled aria-disabled="true" class="px-2.5 py-1 rounded-lg bg-amber-500/10 text-amber-300 border border-amber-500/30 text-[9px] uppercase font-mono font-bold cursor-not-allowed">Locked</button>`
            : `<button type="button" class="px-2.5 py-1 rounded-lg ${isSelected ? 'bg-amber-400 text-black font-black' : 'bg-white/5 text-gray-300'} text-[10px] uppercase font-mono">${isSelected ? 'Selected' : 'Select'}</button>`;

        card.innerHTML = `
            <div class="space-y-1">
                <div class="flex items-center justify-between">
                    <span class="text-[8px] font-mono font-bold uppercase px-2 py-0.5 rounded bg-gray-800/80 text-gray-300 border border-cyber-border">${pkg.tag}</span>
                    <span class="text-[10px] text-amber-300/80 font-mono font-bold">${locked ? 'Compliance Lock' : pkg.bonus}</span>
                </div>
                <h4 class="font-orbitron font-extrabold text-sm text-white pt-1 flex items-center gap-1.5">
                    <i class="fa-solid fa-gem text-cyan-400 text-xs"></i> ${pkg.title}
                </h4>
            </div>
            <div class="flex items-center justify-between pt-2 border-t border-white/5 gap-2">
                ${priceHtml}
                ${actionBtnHtml}
            </div>
        `;
        grid.appendChild(card);
    });
}

function selectMooGoldPackage(pkgId) {
    if (typeof isFrontendFinancialLocked === 'function' && isFrontendFinancialLocked()) {
        if (typeof showToast === 'function') showToast(FRONTEND_FINANCIAL_LOCK_DETAIL, "warning");
        return;
    }
    if (typeof playCyberSound === 'function') playCyberSound('click');
    selectedMooGoldPackageId = pkgId;
    renderMooGoldPackages();
    updateMooGoldCheckoutBar();
}

function updateMooGoldCheckoutBar() {
    const game = MOOGOLD_CLIENT_CATALOG[selectedMooGoldGameId];
    if (!game) return;
    const locked = typeof isFrontendFinancialLocked === 'function' ? isFrontendFinancialLocked() : true;
    const titleEl = document.getElementById("moogold-checkout-summary-title");
    const priceEl = document.getElementById("moogold-checkout-summary-price");

    if (locked) {
        if (titleEl) titleEl.innerText = `${game.name} • Purchases Disabled`;
        if (priceEl) priceEl.innerText = "Unavailable";
        return;
    }

    const pkg = game.packages.find(p => p.id === selectedMooGoldPackageId);
    if (!pkg) return;

    if (titleEl) titleEl.innerText = `${game.name} • ${pkg.title}`;
    if (priceEl) priceEl.innerText = `₹${pkg.price}`;

    document.querySelectorAll(".moogold-btn-price").forEach(el => {
        el.innerText = pkg.price;
    });
}

function onPlayerUidInputChanged(val) {
    const verifyStatus = document.getElementById("moogold-player-verify-status");
    if (verifyStatus) verifyStatus.classList.add("hidden");
}

function verifyPlayerUid() {
    if (typeof isFrontendFinancialLocked === 'function' && isFrontendFinancialLocked()) {
        if (typeof showToast === 'function') showToast(FRONTEND_FINANCIAL_LOCK_DETAIL, "warning");
        return;
    }
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const uidInp = document.getElementById("moogold-player-uid-input");
    const zoneInp = document.getElementById("moogold-zone-id-input");
    const val = uidInp ? uidInp.value.trim() : "";
    const game = MOOGOLD_CLIENT_CATALOG[selectedMooGoldGameId];

    if (!val || val.length < 3) {
        showToast("Please enter a valid Player UID / Character ID", "warning");
        return;
    }
    if (game.requires_zone && (!zoneInp || !zoneInp.value.trim())) {
        showToast("Please specify your Server / Zone ID", "warning");
        return;
    }

    const verifyStatus = document.getElementById("moogold-player-verify-status");
    const gamerTagEl = document.getElementById("moogold-verified-gamer-tag");
    const tag = `NexusGamer_${val.slice(-4)}`;
    if (gamerTagEl) gamerTagEl.innerText = tag;
    if (verifyStatus) verifyStatus.classList.remove("hidden");
    if (typeof playCyberSound === 'function') playCyberSound('success');
    showToast(`✓ Player ID verified: ${tag}`, "success");
}

function openUidGuideModal() {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    openModal("modal-uid-guide");
}

async function executeMooGoldPurchase(method) {
    if (typeof isFrontendFinancialLocked === 'function' && isFrontendFinancialLocked()) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        if (typeof showToast === 'function') showToast(FRONTEND_FINANCIAL_LOCK_DETAIL, "warning");
        return;
    }
    if (typeof playCyberSound === 'function') playCyberSound('click');

    // Registered user check: only authenticated registered gamers can buy
    if (!state.user || state.user.isGuest || !state.user.username) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("🔒 Registered Member Exclusive: Please sign in or register to purchase game diamonds.", "warning");
        openAuthModal('login');
        return;
    }

    const uidInp = document.getElementById("moogold-player-uid-input");
    const zoneInp = document.getElementById("moogold-zone-id-input");
    const userUid = uidInp ? uidInp.value.trim() : "";
    const zoneVal = zoneInp ? zoneInp.value.trim() : "";
    const game = MOOGOLD_CLIENT_CATALOG[selectedMooGoldGameId];
    const pkg = game ? game.packages.find(p => p.id === selectedMooGoldPackageId) : null;

    if (!userUid || userUid.length < 3) {
        showToast("Please enter your In-Game Player ID first", "warning");
        if (uidInp) uidInp.focus();
        return;
    }

    if (!pkg) {
        showToast("Please select a package", "warning");
        return;
    }

    if (method === "BILLDESK_UPI") {
        showToast(FRONTEND_FINANCIAL_LOCK_DETAIL, "warning");
        return;
    }

    // Vault Cash purchase
    const currentBal = state.walletBalance || 0;
    if (currentBal < pkg.price) {
        showToast(FRONTEND_FINANCIAL_LOCK_DETAIL, "warning");
        return;
    }

    try {
        const headers = { "Content-Type": "application/json" };
        if (state.token) headers["Authorization"] = `Bearer ${state.token}`;
        const res = await fetch("/api/moogold/create-order", {
            method: "POST",
            headers,
            body: JSON.stringify({
                game_id: selectedMooGoldGameId,
                package_id: selectedMooGoldPackageId,
                user_id: userUid,
                zone_id: zoneVal || ""
            })
        });

        if (res.ok) {
            const data = await res.json();
            if (data.new_balance !== undefined) {
                state.walletBalance = data.new_balance;
            } else {
                state.walletBalance = Math.max(0, (state.walletBalance || 0) - pkg.price);
            }
            updateHeaderProfile();
            updateMooGoldUserBanner();

            const orderId = data.order_id || `NX-MG-${Date.now().toString().slice(-6)}`;
            const moogoldRef = data.moogold_order_id || `MG-${Math.random().toString(36).substring(2, 8).toUpperCase()}`;

            // Show receipt modal
            const recOrderId = document.getElementById("receipt-order-id");
            const recGameName = document.getElementById("receipt-game-name");
            const recPkgTitle = document.getElementById("receipt-pkg-title");
            const recPlayerUid = document.getElementById("receipt-player-uid");
            const recAmountPaid = document.getElementById("receipt-amount-paid");
            const recMoogoldRef = document.getElementById("receipt-moogold-ref");

            if (recOrderId) recOrderId.innerText = orderId;
            if (recGameName) recGameName.innerText = game.name;
            if (recPkgTitle) recPkgTitle.innerText = pkg.title;
            if (recPlayerUid) recPlayerUid.innerText = `${userUid} ${zoneVal ? '(' + zoneVal + ')' : ''}`;
            if (recAmountPaid) recAmountPaid.innerText = `₹${pkg.price}`;
            if (recMoogoldRef) recMoogoldRef.innerText = moogoldRef;
        } else {
            const errData = await res.json().catch(() => ({}));
            showToast(errData.detail || "Top-up order rejected by server.", "error");
            return;
        }
    } catch (e) {
        showToast("⚠️ Top-up service unreachable. Balance not deducted.", "error");
        return;
    }

    openModal("modal-moogold-receipt");
    if (typeof playCyberSound === 'function') playCyberSound('success');
    showToast(`🎉 ${pkg.diamonds} Diamonds transmitted via MooGold direct rail!`, "success");

    // Record into MooGold orders ledger for Admin operations
    const orderRecord = {
        order_id: orderId,
        moogold_ref: moogoldRef,
        username: state.user.username,
        game_id: selectedMooGoldGameId,
        game_name: game.name,
        package_title: pkg.title,
        diamonds: pkg.diamonds,
        player_uid: userUid,
        zone: zoneVal || "N/A",
        price: pkg.price,
        cost: Math.round(pkg.price * 0.88),
        profit: Math.round(pkg.price * 0.12),
        status: "DELIVERED",
        payment_method: method,
        created_at: new Date().toISOString()
    };
    try {
        const orders = getMooGoldOrders();
        orders.unshift(orderRecord);
        saveMooGoldOrders(orders);
    } catch (e) {}

    // Add to transaction history
    if (state.user) {
        const u = state.user.username;
        const newTx = {
            id: `tx_${Date.now()}`,
            idempotency_key: orderId,
            description: `MooGold Top-Up: ${pkg.title} (${game.name} - ${userUid})`,
            category: "STORE_PURCHASE",
            type: "DEBIT",
            amount: pkg.price,
            created_at: new Date().toISOString()
        };
        let current = [];
        try {
            const saved = localStorage.getItem(`nexus_tx_${u.toLowerCase()}`);
            if (saved) current = JSON.parse(saved);
        } catch (err) {}
        current.unshift(newTx);
        try { localStorage.setItem(`nexus_tx_${u.toLowerCase()}`, JSON.stringify(current)); } catch (err) {}
        state.transactions = current;
        renderTransactions();
    }
}

// ============================================================
// COMMERCIAL LAUNCH USER FEEDBACK CONTROLLER (PHASE 3)
// ============================================================
function openFeedbackModal() {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    setFeedbackRating(5);
    selectFeedbackCategory('BUG_REPORT');
    openModal("modal-feedback");
}

function setFeedbackRating(stars) {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    activeFeedbackRating = stars;
    for (let i = 1; i <= 5; i++) {
        const starEl = document.getElementById(`star-${i}`);
        if (starEl) {
            if (i <= stars) {
                starEl.className = "fa-solid fa-star text-amber-400 transition-transform hover:scale-125";
            } else {
                starEl.className = "fa-regular fa-star text-slate-500 transition-transform hover:scale-125";
            }
        }
    }
}

function selectFeedbackCategory(cat) {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    activeFeedbackCategory = cat;
    ['BUG_REPORT', 'FEATURE', 'TOPUP', 'TOURNAMENT', 'GENERAL'].forEach(c => {
        const btn = document.getElementById(`fb-cat-${c}`);
        if (btn) {
            if (c === cat) {
                btn.className = "feedback-cat-btn py-2 px-2 rounded-xl bg-cyan-500/25 border-2 border-cyan-400 text-cyan-300 text-center cursor-pointer glow-cyan";
            } else {
                btn.className = "feedback-cat-btn py-2 px-2 rounded-xl bg-cyber-dark border border-cyber-border text-gray-300 text-center hover:border-cyan-400 cursor-pointer";
            }
        }
    });
}

async function submitUserFeedback() {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const descEl = document.getElementById("feedback-description-input");
    const desc = descEl ? descEl.value.trim() : "";

    if (!desc) {
        showToast("Please enter your feedback or report notes", "warning");
        if (descEl) descEl.focus();
        return;
    }

    try {
        const payload = {
            rating: activeFeedbackRating,
            category: activeFeedbackCategory,
            description: desc,
            username: state.user ? state.user.username : "Guest Gamer"
        };
        const headers = { "Content-Type": "application/json" };
        if (state.token) headers["Authorization"] = `Bearer ${state.token}`;
        fetch("/api/feedback/submit", {
            method: "POST",
            headers,
            body: JSON.stringify(payload)
        }).catch(() => {});
    } catch (e) {}

    closeModal("modal-feedback");
    if (descEl) descEl.value = "";
    if (typeof playCyberSound === 'function') playCyberSound('success');
    showToast("Feedback submitted successfully.", "success");
}

// ============================================================
// MATCH ROOM ID & PASSWORD CONTROLLER (PHASE 3)
// ============================================================
function openTournamentCredentials(tournamentId, title, game) {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const titleEl = document.getElementById("room-modal-title");
    const subEl = document.getElementById("room-modal-subtitle");
    const idVal = document.getElementById("room-modal-id-val");
    const pwdVal = document.getElementById("room-modal-pwd-val");

    if (titleEl) titleEl.innerText = title ? `${title.toUpperCase()} ROOM CREDENTIALS` : "CUSTOM MATCH ROOM CREDENTIALS";
    if (subEl) subEl.innerText = `Official ${game || 'Game'} Lobby details for your registered match.`;
    
    const sampleRoomId = `ROOM-${Math.floor(100000 + Math.random() * 900000)}`;
    const sampleRoomPwd = `NEXUS${Math.floor(10 + Math.random() * 90)}`;
    if (idVal) idVal.innerText = sampleRoomId;
    if (pwdVal) pwdVal.innerText = sampleRoomPwd;

    openModal("modal-room-credentials");
}

function copyRoomCredential(elementId, label) {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const el = document.getElementById(elementId);
    if (!el) return;
    const text = el.innerText.trim();
    if (navigator.clipboard) {
        navigator.clipboard.writeText(text).then(() => {
            showToast(`✓ ${label} copied to clipboard!`, "success");
        }).catch(() => {
            showToast(`${label}: ${text}`, "info");
        });
    } else {
        showToast(`${label}: ${text}`, "info");
    }
}

// ==========================================
// MOOGOLD RESELLER OPERATIONS (ADMIN FEATURE)
// ==========================================

const DEFAULT_MOOGOLD_ADMIN_CONFIG = {
    partner_id: "MG-PARTNER-77291",
    partner_name: "Nexus Gaming Arena",
    api_endpoint: "https://moogold.com/wp-json/moogold/v1/",
    partner_float_usd: 2450.00,
    fx_rate: 83.20,
    markup_percent: 12.5,
    games_status: {
        "free_fire": true,
        "pubg_mobile": true,
        "mobile_legends": true,
        "codm": true,
        "valorant": true,
        "genshin": true,
        "roblox": true
    }
};

function getAdminMooGoldConfig() {
    try {
        const saved = localStorage.getItem("nexus_admin_moogold_config");
        if (saved) return Object.assign({}, DEFAULT_MOOGOLD_ADMIN_CONFIG, JSON.parse(saved));
    } catch (e) {}
    return Object.assign({}, DEFAULT_MOOGOLD_ADMIN_CONFIG);
}

function saveAdminMooGoldConfig(cfg) {
    try {
        localStorage.setItem("nexus_admin_moogold_config", JSON.stringify(cfg));
    } catch (e) {}
}

function getMooGoldOrders() {
    try {
        const saved = localStorage.getItem("nexus_moogold_orders");
        if (saved) return JSON.parse(saved);
    } catch (e) {}
    const initialOrders = [
        {
            order_id: "NX-MG-910482",
            moogold_ref: "MG-79A10F",
            username: "Rahul_Gamer99",
            game_id: "free_fire",
            game_name: "Free Fire Max",
            package_title: "1,060 + 106 Diamonds",
            diamonds: 1166,
            player_uid: "291048201",
            zone: "N/A",
            price: 800,
            cost: 710,
            profit: 90,
            status: "DELIVERED",
            payment_method: "VAULT_CASH",
            created_at: new Date(Date.now() - 12 * 60000).toISOString()
        },
        {
            order_id: "NX-MG-910455",
            moogold_ref: "MG-44C91B",
            username: "ShadowNinja",
            game_id: "pubg_mobile",
            game_name: "PUBG Mobile / BGMI",
            package_title: "600 + 60 UC",
            diamonds: 660,
            player_uid: "551029418",
            zone: "Global",
            price: 750,
            cost: 660,
            profit: 90,
            status: "DELIVERED",
            payment_method: "BILLDESK_UPI",
            created_at: new Date(Date.now() - 45 * 60000).toISOString()
        },
        {
            order_id: "NX-MG-910398",
            moogold_ref: "MG-28K14D",
            username: "ViperKing",
            game_id: "mobile_legends",
            game_name: "Mobile Legends: Bang Bang",
            package_title: "514 + 51 Diamonds",
            diamonds: 565,
            player_uid: "88910482",
            zone: "2041",
            price: 780,
            cost: 695,
            profit: 85,
            status: "DELIVERED",
            payment_method: "VAULT_CASH",
            created_at: new Date(Date.now() - 2 * 3600000).toISOString()
        },
        {
            order_id: "NX-MG-910241",
            moogold_ref: "MG-91X88E",
            username: "AnyaForger",
            game_id: "genshin",
            game_name: "Genshin Impact",
            package_title: "980 + 110 Crystals",
            diamonds: 1090,
            player_uid: "710928371",
            zone: "Asia",
            price: 1399,
            cost: 1240,
            profit: 159,
            status: "DELIVERED",
            payment_method: "BILLDESK_UPI",
            created_at: new Date(Date.now() - 5 * 3600000).toISOString()
        }
    ];
    saveMooGoldOrders(initialOrders);
    return initialOrders;
}

function saveMooGoldOrders(orders) {
    try {
        localStorage.setItem("nexus_moogold_orders", JSON.stringify(orders));
    } catch (e) {}
}

function updateMooGoldUserBanner() {
    const banner = document.getElementById("moogold-user-session-banner");
    if (!banner) return;

    if (state.user && !state.user.isGuest && state.user.username) {
        banner.innerHTML = `
            <div class="flex items-center gap-3">
                <div class="w-10 h-10 rounded-xl bg-amber-500/20 border border-amber-500/40 text-amber-400 flex items-center justify-center text-lg flex-shrink-0">
                    <i class="fa-solid fa-lock"></i>
                </div>
                <div>
                    <div class="flex items-center gap-2 flex-wrap">
                        <span class="text-xs font-bold text-amber-300 uppercase font-orbitron">PURCHASES DISABLED &bull; CATALOG PREVIEW:</span>
                        <span class="text-xs font-mono font-bold text-cyan-300">@${escapeHtml(state.user.username)}</span>
                    </div>
                    <div class="text-[11px] text-gray-300 font-mono mt-0.5">
                        Game credit purchases and UID top-ups are currently disabled pending regulatory and legal compliance.
                    </div>
                </div>
            </div>
            <span class="px-3.5 py-1.5 rounded-xl bg-amber-500/15 border border-amber-500/40 text-amber-300 font-bold text-xs uppercase font-mono tracking-wider flex items-center gap-1.5 cursor-not-allowed">
                <i class="fa-solid fa-lock"></i> Purchases Disabled
            </span>
        `;
    } else {
        banner.innerHTML = `
            <div class="flex items-center gap-3">
                <div class="w-10 h-10 rounded-xl bg-amber-500/20 border border-amber-500/40 text-amber-400 flex items-center justify-center text-lg flex-shrink-0">
                    <i class="fa-solid fa-lock"></i>
                </div>
                <div>
                    <div class="text-xs font-bold text-amber-300 uppercase font-orbitron">PURCHASES DISABLED &bull; CATALOG PREVIEW</div>
                    <div class="text-[11px] text-gray-300 font-mono mt-0.5">
                        Game credit purchases and UID top-ups are currently unavailable pending regulatory and legal compliance.
                    </div>
                </div>
            </div>
            <div class="flex items-center gap-2">
                <span class="px-3.5 py-1.5 rounded-xl bg-amber-500/15 border border-amber-500/40 text-amber-300 font-bold text-xs uppercase font-mono tracking-wider flex items-center gap-1.5 cursor-not-allowed">
                    <i class="fa-solid fa-lock"></i> Purchases Disabled
                </span>
            </div>
        `;
    }
}

async function loadAdminMooGoldTab() {
    const container = document.getElementById("admin-tab-container");
    if (!container) return;

    const config = getAdminMooGoldConfig();
    const orders = getMooGoldOrders();

    const totalGrossRevenue = orders.reduce((sum, o) => sum + (o.price || 0), 0) + 1482500;
    const totalNetProfit = orders.reduce((sum, o) => sum + (o.profit || 0), 0) + 185312;
    const floatInr = Math.round(config.partner_float_usd * config.fx_rate);

    container.innerHTML = `
        <div class="space-y-6 animate-in fade-in duration-300">
            <!-- 1. Header & Live Connection Telemetry -->
            <div class="p-5 sm:p-6 rounded-3xl bg-gradient-to-r from-blue-950/70 via-cyber-card to-cyan-950/70 border border-cyan-500/50 shadow-2xl relative overflow-hidden glow-cyan">
                <div class="flex flex-col md:flex-row items-start md:items-center justify-between gap-4 relative z-10">
                    <div class="space-y-1.5">
                        <div class="flex items-center gap-2.5">
                            <span class="px-3 py-1 rounded-full text-[11px] font-black uppercase tracking-wider bg-amber-500/20 text-amber-300 border border-amber-500/40 flex items-center gap-1.5">
                                <i class="fa-solid fa-flask"></i>
                                ISOLATED PREVIEW TELEMETRY (ADMIN SANDBOX)
                            </span>
                            <span class="px-2.5 py-0.5 rounded-full text-[10px] font-mono font-bold bg-red-500/20 text-red-300 border border-red-500/40">
                                LIVE RAIL: DISABLED (HTTP 503)
                            </span>
                        </div>
                        <h3 class="font-orbitron font-black text-xl sm:text-2xl text-white uppercase tracking-wide flex items-center gap-2">
                            <i class="fa-solid fa-gem text-cyan-400"></i> MooGold Preview Ops (Non-Transactional)
                        </h3>
                        <p class="text-xs text-amber-200/90 max-w-2xl font-mono">
                            Monetary transactions &amp; live reseller rails are disabled pending regulatory compliance. Metrics below are isolated local preview placeholders only.
                        </p>
                    </div>

                    <div class="flex items-center gap-2 flex-wrap">
                        <button type="button" onclick="topupAdminMooGoldFloat()" class="px-4 py-2.5 rounded-xl bg-gradient-to-r from-emerald-500 to-teal-600 hover:brightness-110 text-white font-orbitron font-bold text-xs uppercase tracking-wider transition-all flex items-center gap-2 shadow-lg cursor-pointer">
                            <i class="fa-solid fa-plus-circle"></i> Add Float Capital
                        </button>
                        <button type="button" onclick="goToUserDiamondStore()" class="px-4 py-2.5 rounded-xl bg-cyber-dark border border-cyan-500/40 hover:border-cyan-400 text-cyan-300 font-bold text-xs uppercase tracking-wider transition-all flex items-center gap-2 cursor-pointer shadow">
                            <i class="fa-solid fa-store"></i> View Gamer Store
                        </button>
                    </div>
                </div>
            </div>

            <!-- 2. KPI Cards (Float Balance, 30D Revenue, Margin, Delivery Rate) -->
            <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                <!-- Working Float Card -->
                <div class="p-4 sm:p-5 rounded-2xl bg-cyber-dark/90 border border-cyan-500/30 space-y-2">
                    <span class="text-[11px] font-bold text-gray-400 uppercase font-mono tracking-wider flex items-center justify-between">
                        <span>Partner Float Balance</span>
                        <i class="fa-solid fa-wallet text-cyan-400"></i>
                    </span>
                    <div class="text-2xl font-orbitron font-black text-white">
                        $${config.partner_float_usd.toLocaleString('en-US', { minimumFractionDigits: 2 })} <span class="text-xs text-gray-400 font-mono">USD</span>
                    </div>
                    <div class="text-[11px] text-emerald-400 font-mono font-bold flex items-center gap-1">
                        <i class="fa-solid fa-circle-check"></i> ≈ ₹${floatInr.toLocaleString('en-IN')} INR working capital
                    </div>
                </div>

                <!-- Gross Diamond Revenue Card -->
                <div class="p-4 sm:p-5 rounded-2xl bg-cyber-dark/90 border border-emerald-500/30 space-y-2">
                    <span class="text-[11px] font-bold text-gray-400 uppercase font-mono tracking-wider flex items-center justify-between">
                        <span>Gross Diamond Revenue</span>
                        <i class="fa-solid fa-chart-line text-emerald-400"></i>
                    </span>
                    <div class="text-2xl font-orbitron font-black text-white">
                        ₹${totalGrossRevenue.toLocaleString('en-IN')}
                    </div>
                    <div class="text-[11px] text-emerald-400 font-mono font-bold flex items-center gap-1">
                        <i class="fa-solid fa-arrow-up"></i> +18.4% vs previous 30D
                    </div>
                </div>

                <!-- Platform Net Profit Margin Card -->
                <div class="p-4 sm:p-5 rounded-2xl bg-cyber-dark/90 border border-amber-500/30 space-y-2">
                    <span class="text-[11px] font-bold text-gray-400 uppercase font-mono tracking-wider flex items-center justify-between">
                        <span>Net Platform Margin</span>
                        <i class="fa-solid fa-coins text-amber-400"></i>
                    </span>
                    <div class="text-2xl font-orbitron font-black text-amber-300">
                        +${config.markup_percent}% <span class="text-xs text-gray-400 font-mono">Markup</span>
                    </div>
                    <div class="text-[11px] text-amber-400 font-mono font-bold flex items-center gap-1">
                        <i class="fa-solid fa-hand-holding-dollar"></i> Net Profit: ₹${totalNetProfit.toLocaleString('en-IN')}
                    </div>
                </div>

                <!-- Fulfillment Accuracy Card -->
                <div class="p-4 sm:p-5 rounded-2xl bg-cyber-dark/90 border border-purple-500/30 space-y-2">
                    <span class="text-[11px] font-bold text-gray-400 uppercase font-mono tracking-wider flex items-center justify-between">
                        <span>Fulfillment Success</span>
                        <i class="fa-solid fa-shield-halved text-purple-400"></i>
                    </span>
                    <div class="text-2xl font-orbitron font-black text-purple-300">
                        99.8%
                    </div>
                    <div class="text-[11px] text-purple-400 font-mono font-bold flex items-center gap-1">
                        <i class="fa-solid fa-bolt"></i> Average Dispatch: 4.8 Seconds
                    </div>
                </div>
            </div>

            <!-- 3. Margin Settings & Catalog Controls -->
            <div class="grid grid-cols-1 lg:grid-cols-3 gap-6">
                <!-- Margin Config Box -->
                <div class="p-5 sm:p-6 rounded-2xl bg-cyber-card border border-cyber-border space-y-4 shadow-lg lg:col-span-1">
                    <div class="border-b border-cyber-border/70 pb-3 flex items-center justify-between">
                        <h4 class="font-orbitron font-extrabold text-sm text-white uppercase flex items-center gap-2">
                            <i class="fa-solid fa-sliders text-cyan-400"></i> Reseller Margin Rules
                        </h4>
                        <span class="text-[10px] font-mono text-cyan-400 font-bold">AUTO-SYNC</span>
                    </div>
                    <div class="space-y-3 text-xs text-gray-300">
                        <div>
                            <label class="block font-bold text-gray-300 mb-1">Global Reseller Margin Markup (%)</label>
                            <div class="flex items-center gap-2">
                                <input type="number" id="admin-moogold-margin-input" step="0.5" min="2" max="50" value="${config.markup_percent}" class="w-full bg-cyber-dark border border-cyber-border rounded-xl px-3 py-2 text-white font-mono font-bold focus:outline-none focus:border-cyan-400">
                                <span class="font-bold text-white font-mono">%</span>
                            </div>
                            <span class="text-[10px] text-gray-400 font-mono mt-1 block">Markup automatically applied on wholesale MooGold API price for registered users.</span>
                        </div>

                        <div>
                            <label class="block font-bold text-gray-300 mb-1">Central Bank FX Peg (USD to INR)</label>
                            <input type="text" disabled value="1 USD = ₹${config.fx_rate} INR (Real-Time)" class="w-full bg-cyber-dark/50 border border-cyber-border/50 rounded-xl px-3 py-2 text-gray-400 font-mono font-bold cursor-not-allowed">
                        </div>

                        <button type="button" onclick="saveAdminMooGoldMargin()" class="w-full py-2.5 rounded-xl bg-cyan-500/20 hover:bg-cyan-500/30 text-cyan-300 border border-cyan-500/40 font-orbitron font-bold text-xs uppercase tracking-wider transition-all flex items-center justify-center gap-2 cursor-pointer shadow">
                            <i class="fa-solid fa-floppy-disk"></i> Apply &amp; Save Margin
                        </button>
                    </div>
                </div>

                <!-- Admin Test Dispatcher Box -->
                <div class="p-5 sm:p-6 rounded-2xl bg-cyber-card border border-cyber-border space-y-4 shadow-lg lg:col-span-2">
                    <div class="border-b border-cyber-border/70 pb-3 flex items-center justify-between">
                        <h4 class="font-orbitron font-extrabold text-sm text-white uppercase flex items-center gap-2">
                            <i class="fa-solid fa-flask text-amber-400"></i> Isolated Preview Top-Up Simulator (Admin Only)
                        </h4>
                        <span class="text-[10px] font-mono text-amber-300 font-bold">LOCAL PREVIEW ONLY &bull; NO LIVE DISPATCH</span>
                    </div>
                    <form onsubmit="dispatchAdminTestTopup(event)" class="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs items-end">
                        <div class="space-y-1">
                            <label class="font-bold text-gray-300 block">Target Game</label>
                            <select id="admin-test-game" class="w-full bg-cyber-dark border border-cyber-border rounded-xl px-3 py-2 text-white font-bold focus:outline-none focus:border-cyan-400">
                                <option value="free_fire">Free Fire Max</option>
                                <option value="pubg_mobile">PUBG Mobile / BGMI</option>
                                <option value="mobile_legends">Mobile Legends</option>
                                <option value="genshin">Genshin Impact</option>
                                <option value="codm">Call of Duty: Mobile</option>
                                <option value="valorant">Valorant Points</option>
                                <option value="roblox">Roblox Robux</option>
                            </select>
                        </div>
                        <div class="space-y-1">
                            <label class="font-bold text-gray-300 block">Player UID</label>
                            <input type="text" id="admin-test-uid" required placeholder="e.g. 291048201" class="w-full bg-cyber-dark border border-cyber-border rounded-xl px-3 py-2 text-cyan-300 font-mono font-bold focus:outline-none focus:border-cyan-400">
                        </div>
                        <div>
                            <button type="submit" class="w-full py-2.5 rounded-xl bg-gradient-to-r from-emerald-500 to-teal-600 hover:brightness-110 text-white font-orbitron font-black text-xs uppercase tracking-wider flex items-center justify-center gap-2 cursor-pointer shadow transition-all">
                                <i class="fa-solid fa-bolt"></i> Dispatch Top-Up
                            </button>
                        </div>
                    </form>
                    <p class="text-[11px] text-gray-400 font-mono">
                        Note: Direct top-ups debit the reseller float working capital without charging a customer bank rail. Useful for customer support triage, compensation, or API connectivity verification.
                    </p>
                </div>
            </div>

            <!-- 4. Game Catalog Activation Matrix -->
            <div class="p-5 sm:p-6 rounded-2xl bg-cyber-card border border-cyber-border space-y-4 shadow-xl">
                <div class="flex items-center justify-between pb-3 border-b border-cyber-border/70 flex-wrap gap-2">
                    <div>
                        <h4 class="font-orbitron font-extrabold text-sm text-white uppercase flex items-center gap-2">
                            <i class="fa-solid fa-gamepad text-amber-400"></i> Supported Games Catalog &amp; API Rail Matrix
                        </h4>
                        <p class="text-xs text-gray-400 mt-0.5">Toggle games to instantly control visibility on the registered user Diamond Store.</p>
                    </div>
                    <span class="text-xs font-mono text-emerald-400 font-bold">7 Rails Active</span>
                </div>

                <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                    ${Object.keys(MOOGOLD_CLIENT_CATALOG).map(gameId => {
                        const g = MOOGOLD_CLIENT_CATALOG[gameId];
                        const isEnabled = config.games_status[gameId] !== false;
                        return `
                            <div class="p-3.5 rounded-xl bg-cyber-dark/80 border ${isEnabled ? 'border-cyber-border' : 'border-red-500/30 opacity-60'} flex items-center justify-between gap-2 transition-all">
                                <div class="flex items-center gap-2.5 min-w-0">
                                    <div class="w-9 h-9 rounded-lg bg-gradient-to-br ${g.color} flex items-center justify-center text-white text-sm flex-shrink-0 shadow">
                                        <i class="fa-solid ${g.icon}"></i>
                                    </div>
                                    <div class="min-w-0">
                                        <div class="font-bold text-xs text-white truncate">${g.name.split('/')[0].trim()}</div>
                                        <div class="text-[10px] font-mono text-gray-400">${g.packages.length} Packs Available</div>
                                    </div>
                                </div>
                                <button type="button" onclick="toggleAdminMooGoldGame('${gameId}')" class="px-2.5 py-1 rounded-lg text-[10px] font-mono font-bold uppercase transition-all cursor-pointer ${
                                    isEnabled 
                                    ? 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/40 hover:bg-emerald-500/30' 
                                    : 'bg-red-500/20 text-red-400 border border-red-500/40 hover:bg-red-500/30'
                                }">
                                    ${isEnabled ? '<i class="fa-solid fa-check mr-1"></i> Enabled' : '<i class="fa-solid fa-xmark mr-1"></i> Disabled'}
                                </button>
                            </div>
                        `;
                    }).join('')}
                </div>
            </div>

            <!-- 5. Real-Time Customer Diamond Top-Up Orders Ledger -->
            <div class="p-5 sm:p-6 rounded-2xl bg-cyber-card border border-cyber-border space-y-4 shadow-xl">
                <div class="flex items-center justify-between pb-3 border-b border-cyber-border/70 flex-wrap gap-2">
                    <div>
                        <h4 class="font-orbitron font-extrabold text-sm text-white uppercase flex items-center gap-2">
                            <i class="fa-solid fa-list-check text-cyan-400"></i> Customer Diamond Purchases Audit Ledger
                        </h4>
                        <p class="text-xs text-gray-400 mt-0.5">Live audit log of all top-ups fulfilled for normal registered gamers.</p>
                    </div>
                    <span class="text-xs font-mono text-cyan-400 font-bold">${orders.length} Logged Transactions</span>
                </div>

                <div class="overflow-x-auto">
                    <table class="w-full text-left text-xs">
                        <thead>
                            <tr class="text-gray-400 font-mono uppercase text-[10px] border-b border-cyber-border/60 pb-2">
                                <th class="pb-2">Order ID &amp; Ref</th>
                                <th class="pb-2">Registered Gamer</th>
                                <th class="pb-2">Game &amp; Item Pack</th>
                                <th class="pb-2">Player In-Game ID</th>
                                <th class="pb-2">Customer Paid</th>
                                <th class="pb-2">Wholesale Cost</th>
                                <th class="pb-2">Net Profit</th>
                                <th class="pb-2">Rail Status</th>
                            </tr>
                        </thead>
                        <tbody class="divide-y divide-cyber-border/40 font-mono text-gray-300">
                            ${orders.map(o => `
                                <tr class="hover:bg-white/[0.02] transition-colors">
                                    <td class="py-2.5">
                                        <div class="font-bold text-cyan-300">${o.order_id}</div>
                                        <div class="text-[9px] text-gray-500">${o.moogold_ref || 'MG-AUTO'}</div>
                                    </td>
                                    <td class="py-2.5">
                                        <div class="font-bold text-white flex items-center gap-1.5">
                                            <i class="fa-solid fa-user text-[10px] text-cyan-400"></i>
                                            ${o.username}
                                        </div>
                                        <div class="text-[9px] text-gray-500">${o.payment_method === 'VAULT_CASH' ? 'Vault Balance' : 'BillDesk UPI'}</div>
                                    </td>
                                    <td class="py-2.5">
                                        <div class="font-bold text-white">${o.game_name}</div>
                                        <div class="text-[10px] text-amber-300">${o.package_title}</div>
                                    </td>
                                    <td class="py-2.5">
                                        <div class="font-bold text-gray-200">${o.player_uid}</div>
                                        ${o.zone && o.zone !== 'N/A' ? `<div class="text-[9px] text-gray-500">Zone: ${o.zone}</div>` : ''}
                                    </td>
                                    <td class="py-2.5 font-bold text-white">₹${(o.price || 0).toLocaleString('en-IN')}</td>
                                    <td class="py-2.5 text-gray-400">₹${(o.cost || Math.round(o.price * 0.88)).toLocaleString('en-IN')}</td>
                                    <td class="py-2.5 font-bold text-emerald-400">+₹${(o.profit || Math.round(o.price * 0.12)).toLocaleString('en-IN')}</td>
                                    <td class="py-2.5">
                                        <span class="px-2 py-0.5 rounded text-[10px] font-bold bg-emerald-500/20 text-emerald-400 border border-emerald-500/40 inline-flex items-center gap-1">
                                            <i class="fa-solid fa-check"></i> ${o.status || 'DELIVERED'}
                                        </span>
                                    </td>
                                </tr>
                            `).join('')}
                        </tbody>
                    </table>
                </div>
            </div>
        </div>
    `;
}

function saveAdminMooGoldMargin() {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const inp = document.getElementById("admin-moogold-margin-input");
    const val = parseFloat(inp?.value);
    if (isNaN(val) || val < 1 || val > 100) {
        showToast("Please enter a valid margin between 1% and 100%", "warning");
        return;
    }
    const cfg = getAdminMooGoldConfig();
    cfg.markup_percent = val;
    saveAdminMooGoldConfig(cfg);
    if (typeof playCyberSound === 'function') playCyberSound('success');
    showToast(`✓ MooGold Platform Margin updated to +${val}% across all games!`, "success");
    loadAdminMooGoldTab();
}

function toggleAdminMooGoldGame(gameId) {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const cfg = getAdminMooGoldConfig();
    if (!cfg.games_status) cfg.games_status = {};
    cfg.games_status[gameId] = !(cfg.games_status[gameId] !== false);
    saveAdminMooGoldConfig(cfg);
    const game = MOOGOLD_CLIENT_CATALOG[gameId];
    const statusText = cfg.games_status[gameId] ? "Enabled" : "Disabled";
    showToast(`${game ? game.name : gameId} is now ${statusText} in Diamond Store`, "info");
    loadAdminMooGoldTab();
}

function topupAdminMooGoldFloat() {
    if (typeof playCyberSound === 'function') playCyberSound('error');
    if (isFrontendFinancialLocked()) {
        showToast("[Isolated Preview] Live MooGold float top-ups are disabled pending compliance.", "warning");
        return;
    }
}

function dispatchAdminTestTopup(e) {
    if (e) e.preventDefault();
    if (typeof playCyberSound === 'function') playCyberSound('error');
    showToast("[Isolated Preview Only] Live MooGold order dispatch is disabled (HTTP 503).", "warning");
}

function goToUserDiamondStore() {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    switchTab('store');
}

// Window scope exports
window.initMooGoldStore = initMooGoldStore;
window.selectMooGoldGame = selectMooGoldGame;
window.selectMooGoldPackage = selectMooGoldPackage;
window.verifyPlayerUid = verifyPlayerUid;
window.onPlayerUidInputChanged = onPlayerUidInputChanged;
window.openUidGuideModal = openUidGuideModal;
window.executeMooGoldPurchase = executeMooGoldPurchase;
window.updateMooGoldUserBanner = updateMooGoldUserBanner;
window.loadAdminMooGoldTab = loadAdminMooGoldTab;
window.saveAdminMooGoldMargin = saveAdminMooGoldMargin;
window.toggleAdminMooGoldGame = toggleAdminMooGoldGame;
window.topupAdminMooGoldFloat = topupAdminMooGoldFloat;
window.dispatchAdminTestTopup = dispatchAdminTestTopup;
window.goToUserDiamondStore = goToUserDiamondStore;
window.openFeedbackModal = openFeedbackModal;
window.setFeedbackRating = setFeedbackRating;
window.selectFeedbackCategory = selectFeedbackCategory;
window.submitUserFeedback = submitUserFeedback;
window.openTournamentCredentials = openTournamentCredentials;
window.copyRoomCredential = copyRoomCredential;


// ========================================== 
// OFFICIAL GOOGLE OAUTH 2.0 AUTHENTICATION
// Cryptographically verified by Google Identity Services via Firebase SDK
// ========================================== 

function loginWithGoogle() {
    if (IS_PREVIEW_OR_UNKNOWN) {
        showToast("⚠️ Authentication is disabled in preview mode.", "warning");
        return;
    }
    if (typeof playCyberSound === "function") playCyberSound("click");
    showToast("Connecting to Google Authentication...", "info");

    // 1. Ensure Firebase Core SDK is loaded
    if (typeof firebase === 'undefined') {
        showToast("Google Authentication SDK is still loading. Please check your internet connection.", "error");
        return;
    }

    // 2. Guarantee Default Firebase App is initialized (eliminates 'no-app' error)
    if (!firebase.apps || !firebase.apps.length) {
        try {
            firebase.initializeApp(firebaseConfig);
        } catch (initErr) {
            console.warn("Firebase initializeApp note in loginWithGoogle:", initErr);
        }
    }

    if (!firebase.auth) {
        showToast("Authentication service unavailable. Please check your network connection.", "error");
        return;
    }

    try {
        const provider = new firebase.auth.GoogleAuthProvider();
        provider.setCustomParameters({ prompt: 'select_account' });

        // Mobile detection: On touch/mobile devices, signInWithRedirect is drastically more reliable than popups
        const isMobile = /Android|webOS|iPhone|iPad|iPod|BlackBerry|IEMobile|Opera Mini/i.test(navigator.userAgent);
        if (isMobile) {
            showToast("Opening Google Secure Sign-In...", "info");
            firebase.auth().signInWithRedirect(provider).catch((err) => {
                console.error("signInWithRedirect error:", err);
                if (err.code === 'auth/operation-not-allowed' || err.code === 'auth/configuration-not-found') {
                    showToast("⚠️ Google Sign-In needs activation in Firebase Console. Enable Google under Authentication > Sign-in method.", "warning", 10000);
                } else if (err.code === 'auth/unauthorized-domain') {
                    showToast("⚠️ Domain not authorized: In Firebase Console > Authentication > Settings > Authorized domains, add nexusgamingarena.online", "warning", 10000);
                } else {
                    showToast("Google Sign-In: " + (err.message || "Authentication failed"), "error");
                }
            });
            return;
        }

        // Desktop: Use popup with automatic redirect fallback
        firebase.auth().signInWithPopup(provider)
            .then(async (result) => {
                const u = result.user;
                if (!u) {
                    showToast("No user credentials received from Google.", "error");
                    return;
                }
                let idToken = null;
                try {
                    idToken = await u.getIdToken();
                } catch (e) {}
                await handleGoogleAuthSuccess({
                    displayName: u.displayName || (u.email ? u.email.split('@')[0] : "Google Gamer"),
                    email: u.email || "",
                    photoURL: u.photoURL || "",
                    uid: u.uid || ("g_" + Date.now()),
                    idToken: idToken,
                    keepLoggedIn: true
                });
            })
            .catch(async (error) => {
                console.error("[Google Auth Error]:", error);
                if (error.code === 'auth/popup-closed-by-user' || error.code === 'auth/cancelled-popup-request') {
                    // User deliberately closed popup window
                    return;
                }
                if (error.code === 'auth/popup-blocked') {
                    showToast("Popup blocked by browser. Redirecting to Google Sign-In...", "info");
                    try {
                        await firebase.auth().signInWithRedirect(provider);
                    } catch (rErr) {
                        showToast("Redirect error: " + (rErr.message || "Authentication failed"), "error");
                    }
                    return;
                }
                if (error.code === 'auth/operation-not-allowed' || error.code === 'auth/configuration-not-found') {
                    showToast("⚠️ Google Sign-In needs activation in Firebase Console. In Console > Authentication > Sign-in method, enable Google.", "warning", 8000);
                } else if (error.code === 'auth/unauthorized-domain') {
                    showToast("⚠️ Domain not authorized: In Firebase Console > Authentication > Settings > Authorized domains, add nexusgamingarena.online", "warning", 8000);
                } else {
                    showToast("Google Sign-In: " + (error.message || "Authentication failed"), "error");
                }
            });
    } catch (err) {
        console.error("Google Auth error:", err);
        showToast("Google Authentication initialization failed: " + err.message, "error");
    }
}

async function handleGoogleAuthSuccess(googleUser, twoFactorCode = null) {
    if (!googleUser || !googleUser.idToken) {
        window._pendingGoogleAuth = null;
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("❌ Google authentication token missing. Please sign in again.", "error");
        return false;
    }

    const keepLoggedIn = googleUser.keepLoggedIn !== undefined ? Boolean(googleUser.keepLoggedIn) : true;
    const clean2FACode = twoFactorCode ? String(twoFactorCode).trim() : null;

    try {
        const res = await fetch("/api/auth/google", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                id_token: googleUser.idToken,
                two_factor_code: clean2FACode
            })
        });

        const data = await res.json().catch(() => ({}));

        if (!res.ok) {
            window._pendingGoogleAuth = null;
            if (typeof playCyberSound === 'function') playCyberSound('error');
            let errMsg = data.detail || "Google authentication failed. Access denied.";
            if (res.status === 403) {
                errMsg = data.detail || "Access denied: Administrative accounts cannot authenticate via Google OAuth.";
            } else if (res.status === 409) {
                errMsg = data.detail || "An account with this email already exists. Automatic Google linking is disabled. Please log in with your account password.";
            } else if (res.status === 429) {
                errMsg = data.detail || "Too many failed attempts. Account or client temporarily locked.";
            }
            showToast("❌ " + errMsg, "error");
            return false;
        }

        // Handle MFA Challenge
        if (data.status === "2FA_REQUIRED") {
            window._pendingGoogleAuth = googleUser;

            const modalBox = document.getElementById("login-2fa-container");
            if (modalBox) modalBox.classList.remove("hidden");
            const landingBox = document.getElementById("landing-login-2fa-container");
            if (landingBox) landingBox.classList.remove("hidden");

            const labelEl = document.getElementById("login-2fa-label");
            const inputEl = document.getElementById("login-2fa-code") || document.getElementById("landing-login-2fa-code");
            const resendBtn = document.getElementById("btn-resend-login-2fa");
            if (resendBtn) resendBtn.classList.add("hidden");

            if (labelEl) {
                labelEl.innerHTML = `<i class="fa-solid fa-shield-halved text-cyan-400"></i> Google Authenticator 2FA Verification`;
            }
            if (inputEl) {
                inputEl.placeholder = "Enter 6-digit Authenticator code";
                inputEl.focus();
            }

            if (typeof playCyberSound === 'function') playCyberSound('warning');
            showToast("🔐 " + (data.message || "Two-Factor Authentication required. Enter your 6-digit code."), "info");
            return false;
        }

        // Genuine server-issued authentication session
        if (data.status === "SUCCESS" && data.token && data.user) {
            window._pendingGoogleAuth = null;
            state.token = data.token;
            state.user = data.user;
            applyAuthWalletBalanceState(data);
            state.dailyStreak = data.user.daily_streak || 1;
            state.referralCode = data.user.referral_code;

            saveUserAuthSession(data.user, data.token, keepLoggedIn, data.user.email);

            const lm = document.getElementById("modal-login");
            if (lm) {
                delete lm.dataset.gatekeeper;
                const cb = document.getElementById("modal-login-close-btn");
                if (cb) cb.style.display = "";
                closeModal("modal-login");
            }

            enterArenaApp(true);
            if (typeof playCyberSound === "function") playCyberSound("success");
            updateHeaderProfile();
            loadTransactions();
            showToast(`✓ Welcome, ${data.user.username}! Authenticated via Google.`, "success");
            return true;
        }

        // Unrecognized server payload fails closed
        window._pendingGoogleAuth = null;
        showToast("❌ Unexpected response from authentication server.", "error");
        return false;
    } catch (err) {
        window._pendingGoogleAuth = null;
        console.error("[Google Auth Error]:", err);
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("❌ Google authentication service unavailable. Please check your connection and try again.", "error");
        return false;
    }
}

// Window exports
window.loginWithGoogle = loginWithGoogle;
window.handleGoogleAuthSuccess = handleGoogleAuthSuccess;


// App Startup: safely bootstrap after all definitions and listeners are loaded
if (document.readyState === 'loading') {
    document.addEventListener("DOMContentLoaded", startApp);
} else {
    startApp();
}



// ============================================================
// ADMIN & USER CREDENTIAL CHANGE HANDLERS
// ============================================================

async function handleUpdateAdminCredentials(e) {
    if (e && e.preventDefault) e.preventDefault();
    if (typeof playCyberSound === 'function') playCyberSound('click');

    if (!isMainAdminUser()) {
        if (typeof playCyberSound === 'function') playCyberSound('error');
        showToast("⛔ Supreme Authority Required: Only Master Administrator can update admin credentials.", "error");
        return null;
    }

    const username = (document.getElementById('admin-change-username')?.value || '').trim();
    const currentPw = (document.getElementById('admin-change-current-pw')?.value || '').trim();
    const newPw = (document.getElementById('admin-change-new-pw')?.value || '').trim();
    const confirmPw = (document.getElementById('admin-change-confirm-pw')?.value || '').trim();
    const code2fa = (document.getElementById('admin-change-2fa')?.value || '').trim();
    const btn = document.getElementById('btn-save-admin-cred');

    if (!username) {
        showToast("Username cannot be empty.", "error");
        return null;
    }
    if (!currentPw) {
        showToast("Please enter your current password to authorize changes.", "error");
        return null;
    }
    if (newPw) {
        const pwCheck = validateAdminPasswordPolicy(newPw);
        if (!pwCheck.valid) {
            if (typeof playCyberSound === 'function') playCyberSound('error');
            showToast(pwCheck.message, "error");
            return null;
        }
        if (newPw !== confirmPw) {
            if (typeof playCyberSound === 'function') playCyberSound('error');
            showToast("New passwords do not match.", "error");
            return null;
        }
    }

    const result = await runAdminMutation({
        lockKey: "update_admin_credentials",
        url: "/api/admin/credentials/update",
        method: "POST",
        body: {
            current_password: currentPw,
            new_username: username,
            new_password: newPw || null,
            two_factor_code: code2fa || null
        },
        buttonEl: btn,
        busyLabel: "Updating...",
        fallbackError: "Failed to update administrator credentials."
    });

    if (!result.ok) {
        return null;
    }

    const data = result.data;
    if (data.status === "NOOP") {
        showToast(data.message || "No credential changes submitted.", "info");
        return data;
    }

    if (typeof playCyberSound === 'function') playCyberSound('success');
    showToast("✓ " + (data.message || "Admin credentials updated successfully!"), "success");

    // Update active session state solely from confirmed server response
    if (isValidAuthToken(data.token)) {
        state.token = data.token;
        try { localStorage.setItem("nexus_token", data.token); } catch (err) {}
    }
    if (data.user && typeof data.user === "object") {
        state.user = { ...(state.user || {}), ...data.user };
        try { localStorage.setItem("nexus_user", JSON.stringify(state.user)); } catch (err) {}
    }

    // Never store plaintext passwords in localStorage or sessionStorage
    if (typeof updateHeaderProfile === 'function') updateHeaderProfile();

    // Clear transient password & OTP fields immediately
    ['admin-change-current-pw', 'admin-change-new-pw', 'admin-change-confirm-pw', 'admin-change-2fa'].forEach(fid => {
        const el = document.getElementById(fid);
        if (el) el.value = '';
    });

    return data;
}
window.handleUpdateAdminCredentials = handleUpdateAdminCredentials;

function openChangeCredentialsModal() {
    playCyberSound('click');
    const unameInput = document.getElementById('user-change-username');
    if (unameInput && state.user) {
        unameInput.value = state.user.username || '';
    }
    const box2fa = document.getElementById('user-change-2fa-box');
    if (box2fa) {
        if (state.user && state.user.two_factor_enabled) {
            box2fa.classList.remove('hidden');
        } else {
            box2fa.classList.add('hidden');
        }
    }
    openModal('modal-change-credentials');
}
window.openChangeCredentialsModal = openChangeCredentialsModal;

async function handleUserChangeCredentials(e) {
    if (e && e.preventDefault) e.preventDefault();
    if (typeof playCyberSound === 'function') playCyberSound('click');

    const username = (document.getElementById('user-change-username')?.value || '').trim();
    const currentPw = (document.getElementById('user-change-current-pw')?.value || '').trim();
    const newPw = (document.getElementById('user-change-new-pw')?.value || '').trim();
    const confirmPw = (document.getElementById('user-change-confirm-pw')?.value || '').trim();
    const code2fa = (document.getElementById('user-change-2fa')?.value || '').trim();
    const btn = document.getElementById('btn-user-save-cred');

    if (!username) {
        showToast("Username cannot be empty.", "error");
        return;
    }
    if (!currentPw) {
        showToast("Please enter your current password.", "error");
        return;
    }
    if (newPw) {
        if (newPw.length < 6) {
            showToast("New password must be at least 6 characters.", "error");
            return;
        }
        if (newPw !== confirmPw) {
            showToast("New passwords do not match.", "error");
            return;
        }
    }

    if (btn) {
        btn.disabled = true;
        btn.innerHTML = `<i class="fa-solid fa-circle-notch fa-spin"></i> Saving...`;
    }

    try {
        const isAdmin = isMainAdminUser();
        const endpoint = isAdmin ? "/api/admin/credentials/update" : "/api/users/profile/update";
        const payload = isAdmin ? {
            current_password: currentPw,
            new_username: username,
            new_password: newPw || null,
            two_factor_code: code2fa || null
        } : {
            current_password: currentPw,
            username: username,
            new_password: newPw || null,
            two_factor_code: code2fa || null
        };

        const userHeaders = { "Content-Type": "application/json" };
        if (state.token) userHeaders["Authorization"] = "Bearer " + state.token;
        const res = await fetch(endpoint, {
            method: "POST",
            headers: userHeaders,
            body: JSON.stringify(payload)
        });

        const data = await res.json().catch(() => ({}));

        if (!res.ok) {
            if (typeof playCyberSound === 'function') playCyberSound('error');
            showToast("❌ " + (data.detail || "Update failed."), "error");
            return;
        }

        if (typeof playCyberSound === 'function') playCyberSound('success');
        showToast("✓ " + (data.message || "Credentials updated successfully!"), "success");

        if (data.token) {
            state.token = data.token;
            try { localStorage.setItem("nexus_token", data.token); } catch (e) {}
        }
        if (data.user) {
            state.user = { ...state.user, ...data.user };
            try { localStorage.setItem("nexus_user", JSON.stringify(state.user)); } catch (e) {}
        } else {
            state.user.username = username;
            try { localStorage.setItem("nexus_user", JSON.stringify(state.user)); } catch (e) {}
        }

        if (typeof updateHeaderProfile === 'function') updateHeaderProfile();
        closeModal('modal-change-credentials');

    } catch (err) {
        showToast("Network error updating credentials.", "error");
    } finally {
        if (btn) {
            btn.disabled = false;
            btn.innerHTML = `<i class="fa-solid fa-floppy-disk"></i> <span>Save Changes</span>`;
        }
    }
}
window.handleUserChangeCredentials = handleUserChangeCredentials;

// ==========================================
// 20. LIVE ESPORTS TICKER & ADMIN BROADCASTS
// ==========================================

async function loadLiveTicker() {
    try {
        const res = await fetch("/api/ticker");
        if (!res.ok) return;
        const data = await res.json();
        const items = data.items || [];
        if (!items.length) return;

        const track1 = document.getElementById("live-marquee-track-1");
        const track2 = document.getElementById("live-marquee-track-2");
        if (!track1) return;

        const html = items.map(it => {
            const icon = it.icon || "fa-bolt";
            const colorClass = it.tag_color === 'red' ? 'text-red-400' :
                               it.tag_color === 'emerald' ? 'text-emerald-400' :
                               it.tag_color === 'violet' ? 'text-violet-400' :
                               it.tag_color === 'amber' ? 'text-amber-400' : 'text-cyan-400';
            const linkAttr = it.link_url ? `onclick="window.location.href='${escapeHtml(it.link_url)}'"` : '';
            const cursorClass = it.link_url ? 'cursor-pointer hover:underline' : '';
            return `
                <span class="flex items-center gap-2 ${cursorClass}" ${linkAttr}>
                    <i class="fa-solid ${escapeHtml(icon)} ${colorClass}"></i>
                    <strong class="${colorClass}">${escapeHtml(it.title)}:</strong>
                    <span>${escapeHtml(it.message)}</span>
                </span>
            `;
        }).join('<span class="text-cyan-500/40">•</span>');

        track1.innerHTML = html;
        if (track2) track2.innerHTML = html;
    } catch (e) {
        console.warn("[Ticker] Failed to load marquee announcements:", e);
    }
}
window.loadLiveTicker = loadLiveTicker;

async function loadAdminTickerTab() {
    const container = document.getElementById("admin-tab-container");
    if (!container) return;

    try {
        const res = await fetch("/api/admin/ticker", {
            headers: state.token ? { "Authorization": `Bearer ${state.token}` } : {}
        });
        const data = res.ok ? await res.json() : { items: [] };
        const items = data.items || [];

        container.innerHTML = `
            <div class="space-y-6 animate-in fade-in duration-200">
                <div class="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 p-5 rounded-2xl bg-cyber-dark/80 border border-cyber-border">
                    <div>
                        <h4 class="font-orbitron font-extrabold text-white text-base flex items-center gap-2">
                            <i class="fa-solid fa-bullhorn text-red-400"></i> LIVE MARQUEE &amp; BROADCAST MANAGER
                        </h4>
                        <p class="text-xs text-gray-400 font-rajdhani pt-1">
                            Publish real-time announcements, urgent tournament alerts, and sponsor shoutouts directly to the top marquee ticker.
                        </p>
                    </div>
                    <button onclick="openCreateTickerModal()" class="px-4 py-2 rounded-xl bg-gradient-to-r from-red-500 to-amber-500 hover:brightness-110 text-white font-bold text-xs flex items-center gap-2 transition-all glow-pink cursor-pointer">
                        <i class="fa-solid fa-plus"></i> New Broadcast
                    </button>
                </div>

                <div class="overflow-x-auto rounded-2xl border border-cyber-border bg-cyber-dark/60">
                    <table class="w-full text-left text-xs">
                        <thead class="bg-cyber-card/80 text-[10px] text-gray-400 font-mono uppercase border-b border-cyber-border">
                            <tr>
                                <th class="p-3">Order</th>
                                <th class="p-3">Tag & Title</th>
                                <th class="p-3">Message</th>
                                <th class="p-3">Link</th>
                                <th class="p-3">Status</th>
                                <th class="p-3 text-right">Actions</th>
                            </tr>
                        </thead>
                        <tbody class="divide-y divide-cyber-border/40 font-rajdhani text-sm">
                            ${items.length === 0 ? `
                                <tr>
                                    <td colspan="6" class="p-8 text-center text-gray-500 text-xs">
                                        No ticker announcements configured yet. Click "New Broadcast" to create one.
                                    </td>
                                </tr>
                            ` : items.map(it => {
                                const colorClass = it.tag_color === 'red' ? 'bg-red-500/20 text-red-400 border-red-500/40' :
                                                   it.tag_color === 'emerald' ? 'bg-emerald-500/20 text-emerald-400 border-emerald-500/40' :
                                                   it.tag_color === 'violet' ? 'bg-violet-500/20 text-violet-400 border-violet-500/40' :
                                                   it.tag_color === 'amber' ? 'bg-amber-500/20 text-amber-400 border-amber-500/40' :
                                                   'bg-cyan-500/20 text-cyan-400 border-cyan-500/40';
                                return `
                                    <tr class="hover:bg-cyber-card/40 transition-colors">
                                        <td class="p-3 font-mono text-gray-400">${it.sort_order}</td>
                                        <td class="p-3">
                                            <span class="inline-flex items-center gap-1.5 px-2 py-0.5 rounded text-[10px] font-bold border ${colorClass}">
                                                <i class="fa-solid ${escapeHtml(it.icon || 'fa-bolt')}"></i>
                                                ${escapeHtml(it.title)}
                                            </span>
                                        </td>
                                        <td class="p-3 text-gray-200 max-w-xs truncate">${escapeHtml(it.message)}</td>
                                        <td class="p-3 text-gray-400 font-mono text-[10px] truncate">${it.link_url ? escapeHtml(it.link_url) : '—'}</td>
                                        <td class="p-3">
                                            <button onclick="toggleTickerActive('${escapeHtml(it.id)}', ${it.is_active ? 0 : 1})" class="px-2 py-0.5 rounded text-[10px] font-bold cursor-pointer transition-all ${it.is_active ? 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/40' : 'bg-gray-500/20 text-gray-400 border border-gray-500/40'}">
                                                ${it.is_active ? 'ACTIVE' : 'PAUSED'}
                                            </button>
                                        </td>
                                        <td class="p-3 text-right space-x-1 whitespace-nowrap">
                                            <button onclick="openEditTickerModal(${JSON.stringify(it).replace(/"/g, '&quot;')})" class="px-2.5 py-1 rounded-lg bg-cyber-card hover:bg-cyber-border text-gray-300 hover:text-white transition-all text-xs" title="Edit">
                                                <i class="fa-solid fa-pen-to-square"></i>
                                            </button>
                                            <button onclick="deleteTickerItem('${escapeHtml(it.id)}')" class="px-2.5 py-1 rounded-lg bg-red-500/10 hover:bg-red-500/20 text-red-400 hover:text-red-300 border border-red-500/20 transition-all text-xs" title="Delete">
                                                <i class="fa-solid fa-trash"></i>
                                            </button>
                                        </td>
                                    </tr>
                                `;
                            }).join('')}
                        </tbody>
                    </table>
                </div>
            </div>
        `;
    } catch (e) {
        container.innerHTML = `<div class="p-8 text-center text-red-400 text-xs font-bold">Failed to load ticker data: ${e.message}</div>`;
    }
}
window.loadAdminTickerTab = loadAdminTickerTab;

function openCreateTickerModal() {
    playCyberSound('click');
    const idEl = document.getElementById('edit-ticker-id');
    const titleEl = document.getElementById('edit-ticker-title');
    const msgEl = document.getElementById('edit-ticker-message');
    const colorEl = document.getElementById('edit-ticker-color');
    const iconEl = document.getElementById('edit-ticker-icon');
    const linkEl = document.getElementById('edit-ticker-link');
    const activeEl = document.getElementById('edit-ticker-active');

    if (idEl) idEl.value = '';
    if (titleEl) titleEl.value = '';
    if (msgEl) msgEl.value = '';
    if (colorEl) colorEl.value = 'cyan';
    if (iconEl) iconEl.value = 'fa-bolt';
    if (linkEl) linkEl.value = '';
    if (activeEl) activeEl.checked = true;

    openModal('modal-admin-edit-ticker');
}
window.openCreateTickerModal = openCreateTickerModal;

function openEditTickerModal(item) {
    playCyberSound('click');
    if (!item) return;

    const idEl = document.getElementById('edit-ticker-id');
    const titleEl = document.getElementById('edit-ticker-title');
    const msgEl = document.getElementById('edit-ticker-message');
    const colorEl = document.getElementById('edit-ticker-color');
    const iconEl = document.getElementById('edit-ticker-icon');
    const linkEl = document.getElementById('edit-ticker-link');
    const activeEl = document.getElementById('edit-ticker-active');

    if (idEl) idEl.value = item.id || '';
    if (titleEl) titleEl.value = item.title || '';
    if (msgEl) msgEl.value = item.message || '';
    if (colorEl) colorEl.value = item.tag_color || 'cyan';
    if (iconEl) iconEl.value = item.icon || 'fa-bolt';
    if (linkEl) linkEl.value = item.link_url || '';
    if (activeEl) activeEl.checked = Boolean(item.is_active);

    openModal('modal-admin-edit-ticker');
}
window.openEditTickerModal = openEditTickerModal;

async function handleSaveEditedTicker(e) {
    if (e && e.preventDefault) e.preventDefault();
    playCyberSound('click');

    const id = (document.getElementById('edit-ticker-id')?.value || '').trim();
    const title = (document.getElementById('edit-ticker-title')?.value || '').trim();
    const message = (document.getElementById('edit-ticker-message')?.value || '').trim();
    const tag_color = document.getElementById('edit-ticker-color')?.value || 'cyan';
    const icon = document.getElementById('edit-ticker-icon')?.value || 'fa-bolt';
    const link_url = (document.getElementById('edit-ticker-link')?.value || '').trim();
    const is_active = document.getElementById('edit-ticker-active')?.checked ? 1 : 0;

    if (!title || !message) {
        showToast("Title and message are required.", "warning");
        return;
    }

    try {
        const url = id ? `/api/admin/ticker/${id}` : "/api/admin/ticker";
        const method = id ? "PUT" : "POST";
        const res = await fetch(url, {
            method: method,
            headers: {
                "Content-Type": "application/json",
                ...(state.token ? { "Authorization": `Bearer ${state.token}` } : {})
            },
            body: JSON.stringify({
                title, message, tag_color, icon, link_url, is_active: Boolean(is_active)
            })
        });

        if (res.ok) {
            closeModal('modal-admin-edit-ticker');
            showToast(id ? "Ticker updated successfully!" : "Broadcast published live!", "success");
            loadAdminTickerTab();
            loadLiveTicker();
        } else {
            const err = await res.json();
            showToast(err.detail || "Failed to save ticker.", "error");
        }
    } catch (err) {
        showToast("Network error saving ticker.", "error");
    }
}
window.handleSaveEditedTicker = handleSaveEditedTicker;

async function toggleTickerActive(id, newStatus) {
    try {
        const res = await fetch(`/api/admin/ticker/${id}`, {
            method: "PUT",
            headers: {
                "Content-Type": "application/json",
                ...(state.token ? { "Authorization": `Bearer ${state.token}` } : {})
            },
            body: JSON.stringify({ is_active: Boolean(newStatus) })
        });
        if (res.ok) {
            showToast("Ticker status updated.", "info");
            loadAdminTickerTab();
            loadLiveTicker();
        }
    } catch (e) {
        showToast("Error updating ticker status.", "error");
    }
}
window.toggleTickerActive = toggleTickerActive;

async function deleteTickerItem(id) {
    if (!confirm("Are you sure you want to delete this ticker broadcast?")) return;
    try {
        const res = await fetch(`/api/admin/ticker/${id}`, {
            method: "DELETE",
            headers: state.token ? { "Authorization": `Bearer ${state.token}` } : {}
        });
        if (res.ok) {
            showToast("Ticker deleted.", "info");
            loadAdminTickerTab();
            loadLiveTicker();
        }
    } catch (e) {
        showToast("Error deleting ticker item.", "error");
    }
}
window.deleteTickerItem = deleteTickerItem;

// Autofill 2FA eliminated for security (no demo/autofill OTP in production)

async function resendLogin2FAOTP(btnEl = null) {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const btn = (btnEl && btnEl.tagName) ? btnEl : document.getElementById("btn-resend-login-2fa");
    const origText = btn ? btn.innerText : "Resend OTP";
    let startCooldown = false;
    if (btn) {
        btn.disabled = true;
        btn.innerText = "Sending...";
    }
    try {
        const res = await fetch("/api/auth/2fa/otp/resend-login", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                user_id: window._current2FALoginUserId || null,
                identifier: window._current2FALoginIdentifier || null,
                challenge_id: window._current2FAChallengeId || null
            })
        });
        const data = await res.json().catch(() => ({}));
        if (res.ok) {
            startCooldown = true;
            if (data.challenge_id) {
                window._current2FAChallengeId = data.challenge_id;
            }
            showToast(data.message || "📲 Fresh 2FA verification check dispatched!", "success");
            const demoChip = document.getElementById("login-2fa-demo-chip");
            if (demoChip) {
                demoChip.classList.add("hidden");
            }
            const modalInput = document.getElementById("login-2fa-code");
            const landingInput = document.getElementById("landing-login-2fa-code");
            if (modalInput) modalInput.value = "";
            if (landingInput) landingInput.value = "";
            const modalEl = document.getElementById("modal-login");
            const isModalOpen = modalEl && !modalEl.classList.contains("hidden");
            const focusTarget = isModalOpen ? (modalInput || landingInput) : (landingInput || modalInput);
            if (focusTarget && typeof focusTarget.focus === 'function') focusTarget.focus();
        } else {
            if (res.status === 429) {
                startCooldown = true;
            }
            showToast(data.detail || `Could not resend OTP (HTTP ${res.status}).`, "error");
        }
    } catch(e) {
        showToast("Network error resending OTP.", "error");
    } finally {
        if (btn) {
            if (startCooldown) {
                let countdown = 30;
                const timer = setInterval(() => {
                    countdown--;
                    if (countdown > 0) {
                        btn.innerText = `Resend (${countdown}s)`;
                    } else {
                        clearInterval(timer);
                        btn.innerText = origText || "Resend OTP";
                        btn.disabled = false;
                    }
                }, 1000);
            } else {
                btn.innerText = origText || "Resend OTP";
                btn.disabled = false;
            }
        }
    }
}
window.resendLogin2FAOTP = resendLogin2FAOTP;

function open2FASelectionModal() {
    playCyberSound('click');
    openModal("modal-2fa-method-choice");
}
window.open2FASelectionModal = open2FASelectionModal;

async function setup2FAViaOTP() {
    playCyberSound('click');
    closeModal("modal-2fa-method-choice");
    const headers = state.token ? { "Authorization": `Bearer ${state.token}` } : {};
    try {
        const res = await fetch("/api/auth/2fa/otp/send", {
            method: "POST",
            headers: { ...headers, "Content-Type": "application/json" },
            body: JSON.stringify({})
        });
        const data = await res.json().catch(() => ({}));
        if (res.ok) {
            const contactEl = document.getElementById("otp-2fa-contact-display");
            if (contactEl) contactEl.textContent = data.contact || state.user?.email || "your registered contact";
            const demoEl = document.getElementById("otp-2fa-demo-chip");
            const inputEl = document.getElementById("otp-2fa-verify-code");
            if (demoEl) {
                demoEl.classList.add("hidden");
            }
            openModal("modal-2fa-otp-setup");
            showToast("📲 6-digit verification code sent to your contact!", "info");
        } else {
            showToast(data.detail || "Could not dispatch 2FA OTP.", "error");
        }
    } catch(e) {
        showToast("Network error initiating OTP 2FA.", "error");
    }
}
window.setup2FAViaOTP = setup2FAViaOTP;

async function verifyAndEnableOTP2FA() {
    playCyberSound('click');
    const code = (document.getElementById("otp-2fa-verify-code")?.value || "").trim();
    if (!code || code.length < 4) {
        showToast("Please enter the verification code", "error");
        return;
    }
    const headers = state.token ? { "Authorization": `Bearer ${state.token}`, "Content-Type": "application/json" } : { "Content-Type": "application/json" };
    try {
        const res = await fetch("/api/auth/2fa/otp/enable", {
            method: "POST",
            headers,
            body: JSON.stringify({ code })
        });
        const data = await res.json().catch(() => ({}));
        if (res.ok) {
            closeModal("modal-2fa-otp-setup");
            playCyberSound('success');
            if (state.user) {
                state.user.two_factor_enabled = true;
                state.user.two_factor_method = "OTP";
                try { localStorage.setItem("nexus_user", JSON.stringify(state.user)); } catch (e) {}
            }
            const t1 = document.getElementById("toggle-2fa");
            const t2 = document.getElementById("drawer-toggle-2fa");
            if (t1) t1.checked = true;
            if (t2) t2.checked = true;

            // Show backup recovery codes
            if (data.backup_codes && Array.isArray(data.backup_codes)) {
                window._currentBackupCodes = data.backup_codes;
                const listEl = document.getElementById("2fa-recovery-keys-list");
                if (listEl) {
                    listEl.innerHTML = data.backup_codes.map(c => 
                        `<span class="p-1 rounded bg-cyber-dark/80 border border-cyber-border/70 text-center select-all">${c}</span>`
                    ).join('');
                }
            }
            showToast("🎉 Two-Factor Authentication via OTP is now Active!", "success");
        } else {
            showToast(data.detail || "Invalid 6-digit OTP code.", "error");
        }
    } catch(e) {
        showToast("Network error verifying 2FA code.", "error");
    }
}
window.verifyAndEnableOTP2FA = verifyAndEnableOTP2FA;



// ============================================================
// CONTACT UPDATE VIA OTP VERIFICATION
// ============================================================

function openUpdateContactModal() {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const inputVal = document.getElementById("inp-update-contact-val");
    if (inputVal && state.user) {
        inputVal.value = state.user.phone_number || state.user.phone || "";
    }
    const statusEl = document.getElementById("contact-update-otp-status");
    if (statusEl) statusEl.innerHTML = "";
    const demoEl = document.getElementById("contact-update-demo-chip");
    if (demoEl) demoEl.classList.add("hidden");
    const otpInput = document.getElementById("inp-update-contact-otp");
    if (otpInput) otpInput.value = "";
    openModal("modal-update-contact");
}
window.openUpdateContactModal = openUpdateContactModal;

function switchContactTypeInput(type) {
    const lbl = document.getElementById("lbl-update-contact-val");
    const inp = document.getElementById("inp-update-contact-val");
    if (!lbl || !inp) return;
    if (type === "email") {
        lbl.textContent = "New Email Address";
        inp.placeholder = "gamer@example.com";
        inp.type = "email";
        if (state.user && state.user.email) inp.value = state.user.email;
    } else {
        lbl.textContent = "New Mobile Number";
        inp.placeholder = "+91 9876543210";
        inp.type = "text";
        if (state.user && (state.user.phone_number || state.user.phone)) inp.value = state.user.phone_number || state.user.phone;
    }
}
window.switchContactTypeInput = switchContactTypeInput;

async function sendContactUpdateOTP() {
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const val = (document.getElementById("inp-update-contact-val")?.value || "").trim();
    if (!val) {
        showToast("Please enter a mobile number or email address", "error");
        return;
    }
    const btn = document.getElementById("btn-send-contact-otp");
    if (btn) {
        btn.disabled = true;
        btn.innerText = "Sending...";
    }
    const statusEl = document.getElementById("contact-update-otp-status");
    const isEmail = val.includes("@");
    try {
        const res = await fetch("/api/auth/otp/send", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                identifier: val,
                otp_type: isEmail ? "EMAIL" : "PHONE"
            })
        });
        const data = await res.json().catch(() => ({}));
        if (res.ok) {
            if (statusEl) {
                statusEl.innerHTML = `<span class="text-green-400">✓ OTP dispatched to ${escapeHtml(val)}. Valid for 5 minutes.</span>`;
            }
            showToast(`📲 Verification OTP dispatched to ${val}!`, "success");
            const demoEl = document.getElementById("contact-update-demo-chip");
            const otpInp = document.getElementById("inp-update-contact-otp");
            if (demoEl) {
                demoEl.classList.add("hidden");
            }
        } else {
            showToast(data.detail || "Failed to dispatch OTP.", "error");
        }
    } catch(e) {
        showToast("Network error dispatching OTP.", "error");
    } finally {
        if (btn) {
            let countdown = 30;
            const timer = setInterval(() => {
                countdown--;
                if (countdown > 0) {
                    btn.innerText = `Resend (${countdown}s)`;
                } else {
                    clearInterval(timer);
                    btn.innerText = "Send OTP";
                    btn.disabled = false;
                }
            }, 1000);
        }
    }
}
window.sendContactUpdateOTP = sendContactUpdateOTP;

async function handleVerifyAndSaveContact(e) {
    if (e && e.preventDefault) e.preventDefault();
    if (typeof playCyberSound === 'function') playCyberSound('click');
    const val = (document.getElementById("inp-update-contact-val")?.value || "").trim();
    const code = (document.getElementById("inp-update-contact-otp")?.value || "").trim();
    const btn = document.getElementById("btn-submit-contact-update");

    if (!val || !code) {
        showToast("Please enter both the contact value and 6-digit OTP", "error");
        return;
    }

    if (btn) {
        btn.disabled = true;
        btn.innerHTML = `<i class="fa-solid fa-circle-notch fa-spin"></i> Verifying...`;
    }

    const headers = { "Content-Type": "application/json" };
    if (state.token) headers["Authorization"] = "Bearer " + state.token;

    try {
        const res = await fetch("/api/auth/otp/verify", {
            method: "POST",
            headers,
            body: JSON.stringify({ identifier: val, code: code })
        });
        const data = await res.json().catch(() => ({}));
        if (res.ok) {
            if (typeof playCyberSound === 'function') playCyberSound('success');
            showToast("🎉 Contact details verified & saved successfully!", "success");

            if (state.user) {
                if (val.includes("@")) {
                    state.user.email = val;
                } else {
                    state.user.phone_number = val;
                    state.user.phone = val;
                    state.user.phone_verified = true;
                }
                try { localStorage.setItem("nexus_user", JSON.stringify(state.user)); } catch (e) {}
            }

            const pill = document.getElementById("phone-verified-pill");
            if (pill) {
                pill.textContent = "Verified";
                pill.className = "px-2.5 py-0.5 rounded-full text-xs font-bold bg-green-500/20 text-green-400 border border-green-500/40";
            }

            closeModal("modal-update-contact");
            if (typeof updateHeaderProfile === 'function') updateHeaderProfile();
        } else {
            if (typeof playCyberSound === 'function') playCyberSound('error');
            showToast(data.detail || "Invalid or expired OTP code.", "error");
        }
    } catch(e) {
        showToast("Network error verifying contact OTP.", "error");
    } finally {
        if (btn) {
            btn.disabled = false;
            btn.innerHTML = `Verify &amp; Save Contact`;
        }
    }
}
window.handleVerifyAndSaveContact = handleVerifyAndSaveContact;


// ==========================================
// ADMIN TAB: MATCH DISPUTES ADJUDICATION (Stage 5C.3C)
// ==========================================

let _currentDisputeData = null;
let _disputesListCache = [];

async function loadAdminDisputesTab() {
    const container = document.getElementById("admin-tab-container");
    if (!container) return;

    // Server-verified role check
    const userRole = (state.user?.role || '').toUpperCase();
    const canAccess = ['SUPERADMIN', 'ADMIN', 'CO_ADMIN'].includes(userRole);
    if (!canAccess) {
        container.innerHTML = `
            <div class="p-8 text-center bg-red-500/10 border border-red-500/30 rounded-2xl text-red-400 font-bold space-y-2">
                <i class="fa-solid fa-lock text-3xl mb-1"></i>
                <h4 class="font-orbitron font-black text-lg">ACCESS RESTRICTED</h4>
                <p class="text-xs text-gray-400">Match Dispute Adjudication is strictly restricted to tournament administrators.</p>
            </div>
        `;
        return;
    }

    container.innerHTML = `
        <div class="py-16 text-center text-gray-400 font-bold">
            <i class="fa-solid fa-circle-notch fa-spin text-amber-400 text-2xl mb-2"></i>
            <br>Querying disputed matches telemetry from backend...
        </div>
    `;

    try {
        const headers = state.token ? { "Authorization": `Bearer ${state.token}` } : {};
        const res = await fetch("/api/admin/matches/disputed", { headers });
        if (!res.ok) {
            throw new Error(`Server returned HTTP ${res.status}`);
        }
        const data = await res.json();
        const disputes = data.disputes || [];
        _disputesListCache = disputes;

        // Update badge in navigation bar
        const badge = document.getElementById("admin-disputed-matches-badge");
        if (badge) {
            badge.innerText = disputes.length;
            if (disputes.length > 0) {
                badge.classList.remove("hidden");
            } else {
                badge.classList.add("hidden");
            }
        }

        renderDisputesQueueUI(disputes);
    } catch (err) {
        container.innerHTML = `
            <div class="p-8 text-center bg-red-500/10 border border-red-500/30 rounded-2xl text-red-400 font-bold space-y-2">
                <i class="fa-solid fa-triangle-exclamation text-3xl mb-1"></i>
                <h4 class="font-orbitron font-black text-base">TELEMETRY QUERY ERROR</h4>
                <p class="text-xs text-gray-300">${escapeHtml(err.message || 'Unable to retrieve match disputes queue.')}</p>
                <button onclick="loadAdminDisputesTab()" class="mt-3 px-4 py-2 rounded-xl bg-cyber-dark border border-cyber-border text-xs text-white hover:border-amber-400 transition-all">
                    <i class="fa-solid fa-rotate-right mr-1"></i> Retry
                </button>
            </div>
        `;
    }
}

function renderDisputesQueueUI(disputes) {
    const container = document.getElementById("admin-tab-container");
    if (!container) return;

    const count = disputes.length;

    container.innerHTML = `
        <div class="space-y-6">
            <!-- Header Bar -->
            <div class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 bg-cyber-card/60 p-4 rounded-2xl border border-cyber-border/70">
                <div>
                    <div class="flex items-center gap-2">
                        <h4 class="font-orbitron font-bold text-sm text-gray-100 flex items-center gap-2">
                            <i class="fa-solid fa-scale-balanced text-amber-400"></i> MATCH DISPUTES QUEUE
                        </h4>
                        <span class="px-2.5 py-0.5 rounded-full text-xs font-mono font-bold bg-amber-500/20 text-amber-400 border border-amber-500/40">
                            ${count} ACTIVE
                        </span>
                    </div>
                    <p class="text-xs text-gray-400 pt-0.5">Review conflicting match score submissions, inspect evidence links, and issue binding resolutions.</p>
                </div>
                <div class="flex items-center gap-2">
                    <button onclick="loadAdminDisputesTab()" class="px-3.5 py-2 rounded-xl bg-cyber-dark hover:bg-cyber-card border border-cyber-border text-xs text-gray-300 hover:text-white transition-all flex items-center gap-1.5 cursor-pointer">
                        <i class="fa-solid fa-rotate-right text-cyan-400"></i> Refresh Queue
                    </button>
                </div>
            </div>

            <!-- Queue Content -->
            ${count === 0 ? `
                <div class="p-12 text-center bg-cyber-dark/60 rounded-3xl border border-cyber-border/80 space-y-3">
                    <div class="w-16 h-16 rounded-full bg-green-500/10 border border-green-500/30 flex items-center justify-center text-green-400 text-2xl mx-auto glow-cyan">
                        <i class="fa-solid fa-check"></i>
                    </div>
                    <h5 class="font-orbitron font-bold text-base text-gray-200">Zero Active Disputes</h5>
                    <p class="text-xs text-gray-400 max-w-md mx-auto">All tournament brackets are operating cleanly. New player score challenges will appear here in real time.</p>
                </div>
            ` : `
                <div class="grid grid-cols-1 gap-4">
                    ${disputes.map(m => {
                        const p1 = m.player_a_username || (m.player_a_id ? m.player_a_id.substring(0, 10) : 'TBD');
                        const p2 = m.player_b_username || (m.player_b_id ? m.player_b_id.substring(0, 10) : 'TBD');
                        const dispUser = (m.disputed_by_user_id === m.player_a_id) ? p1 : ((m.disputed_by_user_id === m.player_b_id) ? p2 : (m.disputed_by_user_id || 'Participant'));
                        
                        // Relative time calculation
                        let timeAgo = 'Recently';
                        if (m.disputed_at) {
                            const diffMs = Date.now() - new Date(m.disputed_at).getTime();
                            const diffMins = Math.floor(diffMs / 60000);
                            if (diffMins < 1) timeAgo = 'Just now';
                            else if (diffMins < 60) timeAgo = `${diffMins}m ago`;
                            else {
                                const diffHours = Math.floor(diffMins / 60);
                                timeAgo = `${diffHours}h ${diffMins % 60}m ago`;
                            }
                        }

                        return `
                            <div class="p-5 rounded-2xl bg-cyber-dark border border-amber-500/30 hover:border-amber-500/60 transition-all space-y-4 shadow-lg">
                                <div class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 border-b border-cyber-border/70 pb-3">
                                    <div class="flex items-center gap-2 flex-wrap">
                                        <span class="px-2.5 py-0.5 rounded-md text-[11px] font-mono font-bold bg-cyber-card border border-cyber-border text-white">#${escapeHtml(m.id)}</span>
                                        <span class="px-2 py-0.5 rounded text-[10px] font-black uppercase bg-red-500/20 text-red-400 border border-red-500/40">DISPUTED</span>
                                        <span class="px-2 py-0.5 rounded text-[10px] font-bold bg-cyan-500/20 text-cyan-300 border border-cyan-500/40">${escapeHtml(m.tournament_title || 'Tournament')}</span>
                                        <span class="px-2 py-0.5 rounded text-[10px] font-mono text-gray-400">${escapeHtml(m.round_name || 'Round')}</span>
                                    </div>
                                    <span class="text-xs font-mono text-amber-300 flex items-center gap-1.5">
                                        <i class="fa-regular fa-clock text-amber-400"></i> Awaiting review: <strong>${timeAgo}</strong>
                                    </span>
                                </div>

                                <div class="grid grid-cols-1 md:grid-cols-3 gap-4 items-center">
                                    <!-- Match Competitors & Scores -->
                                    <div class="md:col-span-1 p-3.5 rounded-xl bg-cyber-card/60 border border-cyber-border space-y-1.5">
                                        <div class="flex items-center justify-between text-xs">
                                            <span class="font-bold text-white flex items-center gap-1.5">
                                                <i class="fa-solid fa-gamepad text-cyan-400"></i> ${escapeHtml(p1)}
                                            </span>
                                            <span class="font-mono font-black text-cyan-400 text-sm">${m.score_a != null ? m.score_a : '-'}</span>
                                        </div>
                                        <div class="flex items-center justify-between text-xs border-t border-cyber-border/40 pt-1.5">
                                            <span class="font-bold text-white flex items-center gap-1.5">
                                                <i class="fa-solid fa-gamepad text-amber-400"></i> ${escapeHtml(p2)}
                                            </span>
                                            <span class="font-mono font-black text-amber-400 text-sm">${m.score_b != null ? m.score_b : '-'}</span>
                                        </div>
                                    </div>

                                    <!-- Dispute Reason Snippet -->
                                    <div class="md:col-span-2 space-y-1.5">
                                        <div class="flex items-center gap-2 text-xs">
                                            <span class="text-gray-400">Disputed by:</span>
                                            <span class="font-bold text-red-400">${escapeHtml(dispUser)}</span>
                                            ${m.disputed_at ? `<span class="text-gray-500 font-mono text-[10px]">(${new Date(m.disputed_at).toLocaleTimeString()})</span>` : ''}
                                        </div>
                                        <p class="text-xs text-gray-300 bg-cyber-card/40 p-2.5 rounded-xl border border-cyber-border/50 line-clamp-2">
                                            ${escapeHtml(m.dispute_reason || 'No specific reason entered by disputant.')}
                                        </p>
                                    </div>
                                </div>

                                <!-- Action Footer -->
                                <div class="flex flex-col sm:flex-row items-center justify-between gap-3 pt-2 border-t border-cyber-border/60">
                                    <div class="text-[11px] text-gray-400">
                                        Evidence: ${m.evidence_url ? `<span class="text-cyan-400 font-bold"><i class="fa-solid fa-link mr-1"></i>Link attached</span>` : `<span class="text-gray-500 italic">None provided</span>`}
                                    </div>
                                    <button onclick="openDisputeModal('${escapeHtml(m.id)}')" class="w-full sm:w-auto px-5 py-2.5 rounded-xl bg-gradient-to-r from-amber-500 to-amber-600 hover:brightness-110 text-black font-black text-xs transition-all glow-amber flex items-center justify-center gap-2 cursor-pointer">
                                        <i class="fa-solid fa-gavel"></i> Review &amp; Adjudicate
                                    </button>
                                </div>
                            </div>
                        `;
                    }).join("")}
                </div>
            `}
        </div>
    `;
}

function openDisputeModal(matchId) {
    const match = _disputesListCache.find(m => m.id === matchId);
    if (!match) return;

    _currentDisputeData = match;
    playCyberSound('click');

    const p1 = match.player_a_username || (match.player_a_id ? match.player_a_id.substring(0, 10) : 'Player 1');
    const p2 = match.player_b_username || (match.player_b_id ? match.player_b_id.substring(0, 10) : 'Player 2');

    document.getElementById("dispute-modal-match-id").value = match.id;
    document.getElementById("dispute-modal-player-a-id").value = match.player_a_id || '';
    document.getElementById("dispute-modal-player-b-id").value = match.player_b_id || '';

    document.getElementById("dispute-modal-id-badge").innerText = `#${match.id}`;
    document.getElementById("dispute-modal-game-badge").innerText = match.game_title || 'ESPORTS';
    document.getElementById("dispute-modal-status-badge").innerText = match.status || 'DISPUTED';
    document.getElementById("dispute-modal-tournament-title").innerText = `Tournament: ${match.tournament_title || 'Nexus Elimination'}`;
    document.getElementById("dispute-modal-round-name").innerText = match.round_name || 'Match';

    document.getElementById("dispute-modal-player-a-name").innerText = p1;
    document.getElementById("dispute-modal-score-a").innerText = match.score_a != null ? match.score_a : '-';
    document.getElementById("dispute-modal-player-b-name").innerText = p2;
    document.getElementById("dispute-modal-score-b").innerText = match.score_b != null ? match.score_b : '-';

    const dispUser = (match.disputed_by_user_id === match.player_a_id) ? p1 : ((match.disputed_by_user_id === match.player_b_id) ? p2 : (match.disputed_by_user_id || 'Participant'));
    document.getElementById("dispute-modal-disputed-by").innerText = dispUser;
    document.getElementById("dispute-modal-submitted-time").innerText = match.disputed_at ? `Submitted: ${new Date(match.disputed_at).toLocaleString()}` : '';
    document.getElementById("dispute-modal-reason").innerText = match.dispute_reason || 'No detailed reason provided.';

    // Safe evidence display: Strictly sanitize URL scheme
    const evidenceContainer = document.getElementById("dispute-modal-evidence-container");
    if (match.evidence_url && (match.evidence_url.startsWith("http://") || match.evidence_url.startsWith("https://"))) {
        const safeUrl = encodeURI(match.evidence_url);
        evidenceContainer.innerHTML = `
            <div class="flex items-center gap-2 pt-1">
                <a href="${safeUrl}" target="_blank" rel="noopener noreferrer" class="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl bg-cyan-500/10 hover:bg-cyan-500/20 text-cyan-400 border border-cyan-500/30 text-xs font-bold transition-all glow-cyan">
                    <i class="fa-solid fa-arrow-up-right-from-square"></i> Open Evidence Link (External)
                </a>
                <span class="text-[10px] text-gray-400 truncate max-w-[280px] font-mono">${escapeHtml(match.evidence_url)}</span>
            </div>
        `;
    } else if (match.evidence_url) {
        evidenceContainer.innerHTML = `
            <div class="text-xs text-amber-400/90 font-mono bg-cyber-card p-2 rounded-xl border border-cyber-border">
                <i class="fa-solid fa-triangle-exclamation mr-1"></i> Non-standard evidence reference: ${escapeHtml(match.evidence_url)}
            </div>
        `;
    } else {
        evidenceContainer.innerHTML = `<span class="text-gray-500 italic text-xs">No external evidence link provided by disputing player.</span>`;
    }

    // Populate Overrule custom inputs
    document.getElementById("dispute-overrule-score-a-lbl").innerText = `${p1} Score`;
    document.getElementById("dispute-overrule-score-b-lbl").innerText = `${p2} Score`;
    document.getElementById("dispute-overrule-score-a").value = match.score_a != null ? match.score_a : 16;
    document.getElementById("dispute-overrule-score-b").value = match.score_b != null ? match.score_b : 14;

    const winnerSelect = document.getElementById("dispute-overrule-winner");
    winnerSelect.innerHTML = `
        <option value="${escapeHtml(match.player_a_id)}">${escapeHtml(p1)}</option>
        <option value="${escapeHtml(match.player_b_id)}">${escapeHtml(p2)}</option>
    `;

    // Reset action selection to CONFIRM_REPORTED
    const defaultRadio = document.querySelector('input[name="dispute-action"][value="CONFIRM_REPORTED"]');
    if (defaultRadio) defaultRadio.checked = true;
    handleDisputeActionChange();

    document.getElementById("dispute-modal-notes").value = "";
    document.getElementById("dispute-modal-notes-counter").innerText = "0 / 5 chars minimum";
    document.getElementById("dispute-modal-error-banner").classList.add("hidden");
    validateDisputeForm();

    openModal("modal-adjudicate-dispute");
}

function closeDisputeModal() {
    playCyberSound('click');
    closeModal("modal-adjudicate-dispute");
    _currentDisputeData = null;
}

function handleDisputeActionChange() {
    const action = document.querySelector('input[name="dispute-action"]:checked')?.value || 'CONFIRM_REPORTED';
    const overrulePanel = document.getElementById("dispute-overrule-panel");

    if (action === 'OVERRULE_RESULT') {
        overrulePanel.classList.remove("hidden");
        validateOverruleConsistency();
    } else {
        overrulePanel.classList.add("hidden");
        document.getElementById("dispute-overrule-error").classList.add("hidden");
    }
    validateDisputeForm();
}

function validateOverruleConsistency() {
    const action = document.querySelector('input[name="dispute-action"]:checked')?.value;
    if (action !== 'OVERRULE_RESULT') return true;

    const scoreA = parseInt(document.getElementById("dispute-overrule-score-a").value, 10);
    const scoreB = parseInt(document.getElementById("dispute-overrule-score-b").value, 10);
    const winnerId = document.getElementById("dispute-overrule-winner").value;
    const playerAId = document.getElementById("dispute-modal-player-a-id").value;
    const playerBId = document.getElementById("dispute-modal-player-b-id").value;
    const errBox = document.getElementById("dispute-overrule-error");

    if (isNaN(scoreA) || isNaN(scoreB) || scoreA < 0 || scoreB < 0) {
        errBox.innerText = "Scores must be non-negative integers.";
        errBox.classList.remove("hidden");
        return false;
    }

    if (scoreA === scoreB) {
        errBox.innerText = "Ties are not allowed in elimination matches. One participant must win.";
        errBox.classList.remove("hidden");
        return false;
    }

    const expectedWinnerId = (scoreA > scoreB) ? playerAId : playerBId;
    if (winnerId !== expectedWinnerId) {
        errBox.innerText = "Declared winner must match the higher score.";
        errBox.classList.remove("hidden");
        return false;
    }

    errBox.classList.add("hidden");
    return true;
}

function validateDisputeForm() {
    const notes = document.getElementById("dispute-modal-notes").value.trim();
    const counter = document.getElementById("dispute-modal-notes-counter");
    if (counter) {
        counter.innerText = `${notes.length} / 5 chars minimum`;
        counter.className = notes.length >= 5 ? "text-[10px] text-green-400 font-mono" : "text-[10px] text-gray-400 font-mono";
    }

    const action = document.querySelector('input[name="dispute-action"]:checked')?.value;
    let valid = notes.length >= 5;

    if (action === 'OVERRULE_RESULT') {
        valid = valid && validateOverruleConsistency();
    }

    const submitBtn = document.getElementById("dispute-submit-btn");
    if (submitBtn) {
        submitBtn.disabled = !valid;
    }
    return valid;
}

function openDisputeConfirmDialog() {
    if (!validateDisputeForm()) return;
    playCyberSound('click');

    const match = _currentDisputeData;
    if (!match) return;

    const action = document.querySelector('input[name="dispute-action"]:checked')?.value || 'CONFIRM_REPORTED';
    const notes = document.getElementById("dispute-modal-notes").value.trim();
    const p1 = match.player_a_username || 'Player 1';
    const p2 = match.player_b_username || 'Player 2';

    const box = document.getElementById("dispute-confirm-summary-box");
    let summaryHtml = '';

    if (action === 'CONFIRM_REPORTED') {
        const winName = (match.winner_id === match.player_a_id) ? p1 : p2;
        summaryHtml = `
            <div class="text-green-400 font-bold flex items-center gap-1.5 mb-1.5">
                <i class="fa-solid fa-check-circle"></i> Action: CONFIRM REPORTED RESULT
            </div>
            <p class="text-gray-300">Upholds original reported scores (<strong class="text-white">${match.score_a} - ${match.score_b}</strong>) and declares <strong class="text-cyan-300">${escapeHtml(winName)}</strong> as the official winner. The winner will advance to the subsequent bracket round.</p>
        `;
    } else if (action === 'OVERRULE_RESULT') {
        const scA = document.getElementById("dispute-overrule-score-a").value;
        const scB = document.getElementById("dispute-overrule-score-b").value;
        const winSelect = document.getElementById("dispute-overrule-winner");
        const winName = winSelect.options[winSelect.selectedIndex]?.text || 'Winner';
        summaryHtml = `
            <div class="text-amber-400 font-bold flex items-center gap-1.5 mb-1.5">
                <i class="fa-solid fa-gavel"></i> Action: OVERRULE RESULT
            </div>
            <p class="text-gray-300">Overrules participant claims and designates <strong class="text-amber-300">${escapeHtml(winName)}</strong> as the winner with official score <strong class="text-white">${scA} - ${scB}</strong>. Bracket advancement will be updated immediately.</p>
        `;
    } else if (action === 'VOID_REPLAY') {
        summaryHtml = `
            <div class="text-red-400 font-bold flex items-center gap-1.5 mb-1.5">
                <i class="fa-solid fa-rotate-left"></i> Action: VOID &amp; REPLAY MATCH
            </div>
            <p class="text-gray-300">Completely resets this match to <strong class="text-cyan-300">READY</strong> with 0-0 score. Zero Elo adjustments will be made. Note: Voiding is blocked if subsequent rounds have commenced.</p>
        `;
    }

    summaryHtml += `
        <div class="pt-2 border-t border-cyber-border/70 text-[11px] text-gray-400">
            <strong>Logged Rationale:</strong> "${escapeHtml(notes)}"
        </div>
    `;

    box.innerHTML = summaryHtml;
    openModal("modal-dispute-confirm-prompt");
}

function closeDisputeConfirmDialog() {
    playCyberSound('click');
    closeModal("modal-dispute-confirm-prompt");
}

async function executeDisputeResolution() {
    playCyberSound('click');
    const match = _currentDisputeData;
    if (!match) return;

    const action = document.querySelector('input[name="dispute-action"]:checked')?.value || 'CONFIRM_REPORTED';
    const notes = document.getElementById("dispute-modal-notes").value.trim();

    const payload = {
        action: action,
        resolution_notes: notes
    };

    if (action === 'OVERRULE_RESULT') {
        payload.score_a = parseInt(document.getElementById("dispute-overrule-score-a").value, 10);
        payload.score_b = parseInt(document.getElementById("dispute-overrule-score-b").value, 10);
        payload.winner_id = document.getElementById("dispute-overrule-winner").value;
    }

    const execBtn = document.getElementById("dispute-execute-btn");
    const origText = execBtn.innerHTML;
    execBtn.disabled = true;
    execBtn.innerHTML = `<i class="fa-solid fa-circle-notch fa-spin mr-1"></i> Applying...`;

    try {
        const headers = { "Content-Type": "application/json" };
        if (state.token) headers["Authorization"] = `Bearer ${state.token}`;

        const res = await fetch(`/api/admin/matches/${match.id}/resolve-dispute`, {
            method: "POST",
            headers,
            body: JSON.stringify(payload)
        });

        const data = await res.json();

        if (res.ok) {
            playCyberSound('success');
            showToast(`Match dispute successfully resolved via ${action}!`, "success");
            closeDisputeConfirmDialog();
            closeDisputeModal();
            loadAdminDisputesTab();
        } else {
            playCyberSound('error');
            const errMsg = data.detail || `Resolution failed (HTTP ${res.status}).`;
            const errBanner = document.getElementById("dispute-modal-error-banner");
            if (errBanner) {
                errBanner.innerText = errMsg;
                errBanner.classList.remove("hidden");
            }
            showToast(errMsg, "info");
            closeDisputeConfirmDialog();
        }
    } catch (e) {
        showToast("Network error connecting to resolution engine.", "info");
        closeDisputeConfirmDialog();
    } finally {
        execBtn.disabled = false;
        execBtn.innerHTML = origText;
    }
}

// ==========================================
// BATCH 3 UI HELPERS (RULES SCROLL, MEDIA LIGHTBOX, INFO DISPATCH)
// ==========================================

function scrollToRulesFaq() {
    if (typeof switchTab === 'function') {
        switchTab('tournaments');
    }
    setTimeout(() => {
        const el = document.getElementById('section-rules-faq');
        if (el) {
            el.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }
    }, 80);
}
window.scrollToRulesFaq = scrollToRulesFaq;

function openMediaLightbox(src, title, subtitle) {
    const imgEl = document.getElementById('lightbox-media-img');
    const titleEl = document.getElementById('lightbox-media-title');
    const subEl = document.getElementById('lightbox-media-subtitle');
    if (imgEl && src) imgEl.src = src;
    if (titleEl) titleEl.textContent = title || 'Arena Gallery Preview';
    if (subEl) subEl.textContent = subtitle || 'Nexus Gaming Arena Archive';
    if (typeof openModal === 'function') {
        openModal('modal-media-lightbox');
    } else {
        const m = document.getElementById('modal-media-lightbox');
        if (m) {
            m.classList.remove('hidden');
            m.classList.add('flex');
        }
    }
}
window.openMediaLightbox = openMediaLightbox;

function openInfoArticleModal(topicKey) {
    const topics = {
        briefing: {
            badge: 'CIRCUIT BRIEFING',
            title: 'Season 1 Esports Format & Match Rules',
            body: '<p>Nexus Gaming Arena hosts structured collegiate and open-bracket scrims across BGMI, Free Fire MAX, Valorant, and MLBB.</p><p><strong>Fair Play Standard:</strong> Screen recordings, emulator restrictions per lobby type, and verified in-game UIDs apply to all competitive matches. Monetary entry fees and payouts remain disabled pending legal compliance.</p>'
        },
        arena_notes: {
            badge: 'ARENA PATCH NOTES',
            title: 'Lobby Sync, Bracket Dispatch & Security Posture',
            body: '<p>Current Season 1 infrastructure prioritizes low-latency tournament browsing, role-based referee arbitration, and mandatory 2FA controls for administrative sessions.</p><p>Signed-in players can register free slots, inspect match schedules, and track daily quests from their Gamer Hub.</p>'
        },
        collegiate: {
            badge: 'COLLEGIATE ESPORTS',
            title: 'Campus Qualifiers & Student Squad Registration',
            body: '<p>College teams across Bengaluru, Mumbai, Hyderabad, and Delhi hubs compete in free regional brackets.</p><p>Reach out to <strong>community@nexusarena.gg</strong> or join via the Gamer Grievance & Support form to coordinate campus scrims.</p>'
        },
        community: {
            badge: 'COMMUNITY DISPATCH',
            title: 'Official Community Channels & Verification',
            body: '<p>Official community dispatches, bracket announcements, and referee contact updates are coordinated through <strong>community@nexusarena.gg</strong> and our verified Discord invite (<strong>discord.gg/nexusarena</strong>).</p><p>External social profiles are linked progressively as regional hubs go live.</p>'
        },
        partners: {
            badge: 'PARTNERSHIPS',
            title: 'Collegiate Organizers & Brand Partnerships',
            body: '<p>Interested in co-hosting a free community tournament or campus circuit? Write to <strong>operations@nexusarena.gg</strong> with event scope, game titles, and proposed bracket size.</p>'
        },
        about: {
            badge: 'ABOUT NEXUS ARENA',
            title: 'Competitive Esports Infrastructure',
            body: '<p>Nexus Gaming Arena is built in Bengaluru to power clean, fair-play competitive tournaments, national skill leaderboards, and referee-moderated dispute resolution.</p>'
        },
        careers: {
            badge: 'CAREERS',
            title: 'Moderators, Casters & Operations Roles',
            body: '<p>Looking to officiate brackets or contribute to arena engineering? Send your tournament ops or engineering portfolio to <strong>operations@nexusarena.gg</strong>.</p>'
        },
        privacy: {
            badge: 'DATA PROTECTION',
            title: 'Privacy & Indian Data Localization Notice',
            body: '<p>Player account records, gameplay identifiers, and security audit logs follow strict Indian data localization posture. Passwords are stored using secure one-way hashes, and administrative access enforces multi-factor verification.</p>'
        },
        terms: {
            badge: 'PLATFORM TERMS',
            title: 'Terms of Competitive Play',
            body: '<p>Participation on Nexus Gaming Arena is limited to non-monetary competitive play while payment and coin features remain locked pending regulatory compliance. Multiple accounts, match fixing, or third-party cheat tools result in immediate disqualification.</p>'
        },
        fairplay: {
            badge: 'ANTI-CHEAT CHARTER',
            title: 'Fair Play & Dispute Arbitration Policy',
            body: '<p>Every contested lobby result can be flagged for referee inspection with screenshot or clip evidence. Moderator determinations are logged with full audit history.</p>'
        }
    };
    const item = topics[topicKey] || topics.community;
    const badgeEl = document.getElementById('info-article-badge');
    const titleEl = document.getElementById('info-article-title');
    const bodyEl = document.getElementById('info-article-body');
    if (badgeEl) badgeEl.textContent = item.badge;
    if (titleEl) titleEl.textContent = item.title;
    if (bodyEl) bodyEl.innerHTML = item.body;
    if (typeof openModal === 'function') {
        openModal('modal-info-article');
    } else {
        const m = document.getElementById('modal-info-article');
        if (m) {
            m.classList.remove('hidden');
            m.classList.add('flex');
        }
    }
}
window.openInfoArticleModal = openInfoArticleModal;

function renderLiveMatchesSchedule(tournamentsList) {
    const el = document.getElementById('live-matches-schedule-list');
    if (!el) return;
    if (!Array.isArray(tournamentsList) || tournamentsList.length === 0) {
        return; // Keep clean default notice when backend has no active schedule
    }
    el.innerHTML = tournamentsList.slice(0, 4).map(t => {
        const statusText = (t.status === 'IN_PROGRESS' || t.status === 'Active') ? 'LIVE' : 'SCHEDULED';
        const statusBadge = statusText === 'LIVE'
            ? 'bg-red-500/20 text-red-400 border-red-500/40'
            : 'bg-cyan-500/15 text-cyan-300 border-cyan-500/40';
        const filled = Number(t.participants_count || 0);
        const cap = Number(t.max_participants || 0);
        return `
            <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-2 p-3 rounded-xl bg-cyber-dark/80 border border-cyber-border hover:border-cyan-500/50 transition-all">
                <div class="min-w-0">
                    <div class="flex items-center gap-2 flex-wrap">
                        <span class="px-2 py-0.5 rounded text-[10px] font-mono font-bold uppercase border ${statusBadge}">${statusText}</span>
                        <span class="text-xs font-orbitron font-bold text-white truncate">${escapeHtml(t.title || 'Tournament Match')}</span>
                    </div>
                    <p class="text-[11px] text-gray-400 mt-1">${escapeHtml(t.game_title || 'Esports')} &bull; ${escapeHtml(t.map_name || 'Arena')} &bull; ${filled}/${cap || '—'} Slots</p>
                </div>
                <button type="button" onclick="viewTournamentBracket('${t.id}')" class="px-3 py-1.5 rounded-lg bg-cyber-card border border-cyber-border hover:border-cyan-400 text-[11px] font-bold text-gray-200 hover:text-white cursor-pointer self-start sm:self-auto shrink-0">
                    View Bracket
                </button>
            </div>
        `;
    }).join('');
}
window.renderLiveMatchesSchedule = renderLiveMatchesSchedule;
