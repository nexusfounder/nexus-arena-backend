import hashlib
import json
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
os.environ.setdefault("NEXUS_SECRET_KEY", "r5966_isolated_test_secret_key_min_32_bytes_ok")

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import app.config as config
import app.database as database
import app.main as main_mod
from app.database import (
    compute_anchor_hmac,
    get_db_connection,
    init_db,
    migrate_ui3a_stage2a_anchor_schema,
    serialize_anchor_payload,
    validate_governance_key,
)
from app.security import clear_rate_limits, create_jwt_token, hash_password
from tests.test_r5918b_qr_and_locked_ux import _run_node_harness

CANONICAL_DB_PATH = (REPO_ROOT / "data" / "nexus_arena.db").resolve()
SYNTHETIC_ANCHOR_KEY_HEX = "a1b2c3d4e5f60718293a4b5c6d7e8f9011223344556677889900aabbccddeeff"


@pytest.fixture(scope="module", autouse=True)
def isolated_r5966_sandbox(tmp_path_factory):
    live_cfg = sys.modules.get("app.config", config)
    live_db = sys.modules.get("app.database", database)
    live_main = sys.modules.get("app.main", main_mod)

    sandbox_dir = tmp_path_factory.mktemp("r5966_sandbox")
    test_db_path = (sandbox_dir / "test_r5966_isolated.db").resolve()
    orig_cfg_db = live_cfg.DB_PATH
    orig_db_mod_db = live_db.DB_PATH
    orig_env = os.environ.get("NEXUS_TEST_DB_PATH")
    orig_iso = os.environ.get("NEXUS_ISOLATED_TEST_MODE")
    orig_fin = os.environ.get("NEXUS_ENABLE_FINANCIAL_TRANSACTIONS")
    orig_anchor = os.environ.get("NEXUS_GOVERNANCE_ANCHOR_KEY")

    os.environ["NEXUS_TEST_DB_PATH"] = str(test_db_path)
    os.environ["NEXUS_ISOLATED_TEST_MODE"] = "true"
    os.environ["NEXUS_ENABLE_FINANCIAL_TRANSACTIONS"] = "false"
    os.environ["NEXUS_GOVERNANCE_ANCHOR_KEY"] = SYNTHETIC_ANCHOR_KEY_HEX
    live_cfg.DB_PATH = test_db_path
    live_db.DB_PATH = test_db_path
    globals()["config"] = live_cfg
    globals()["database"] = live_db
    globals()["main_mod"] = live_main

    assert live_cfg.DB_PATH.resolve() == test_db_path
    assert live_cfg.DB_PATH.resolve() != CANONICAL_DB_PATH

    init_db(db_path=test_db_path, suppress_credential_backup=True, skip_admin_bootstrap=True)
    clear_rate_limits()

    now_iso = datetime.now(timezone.utc).isoformat()
    conn = get_db_connection()
    try:
        conn.execute(
            """
            INSERT INTO users (id, username, email, password_hash, role, status, two_factor_enabled, two_factor_secret, two_factor_method, nexus_coins, token_version, created_at)
            VALUES ('r5966_sa', 'r5966_sa', 'sa@r5966.local', ?, 'SUPERADMIN', 'ACTIVE', 1, 'JBSWY3DPEHPK3PXP', 'TOTP', 0, 1, ?)
            """,
            (hash_password("InitialAdmin!HighEntropy2026"), now_iso),
        )
        conn.execute(
            """
            INSERT INTO users (id, username, email, password_hash, role, status, two_factor_enabled, two_factor_method, nexus_coins, token_version, created_at)
            VALUES ('r5966_bare_admin', 'r5966_bare_admin', 'bare@r5966.local', ?, 'ADMIN', 'ACTIVE', 0, 'OTP', 0, 1, ?)
            """,
            (hash_password("BareAdminPass!HighEntropy2026"), now_iso),
        )
        conn.execute(
            """
            INSERT INTO users (id, username, email, password_hash, role, status, two_factor_enabled, two_factor_method, nexus_coins, token_version, created_at)
            VALUES ('r5966_player', 'r5966_player', 'player@r5966.local', ?, 'PLAYER', 'ACTIVE', 0, 'OTP', 0, 1, ?)
            """,
            (hash_password("PlayerPass!2026"), now_iso),
        )

        migrate_ui3a_stage2a_anchor_schema(conn)
        key_bytes = validate_governance_key(SYNTHETIC_ANCHOR_KEY_HEX)
        payload = serialize_anchor_payload(
            anchor_id=1,
            genesis_admin_id="r5966_sa",
            genesis_username="r5966_sa",
            genesis_email="sa@r5966.local",
            genesis_role="SUPERADMIN",
            genesis_created_at=now_iso,
            key_version="v1",
            bootstrapped_at=now_iso,
        )
        anchor_hmac = compute_anchor_hmac(payload, key_bytes)
        conn.execute(
            """
            INSERT OR REPLACE INTO canonical_governance_anchor (
                id, genesis_admin_id, genesis_username, genesis_email, genesis_role,
                genesis_created_at, key_version, bootstrapped_at, anchor_hmac
            ) VALUES (1, 'r5966_sa', 'r5966_sa', 'sa@r5966.local', 'SUPERADMIN', ?, 'v1', ?, ?)
            """,
            (now_iso, now_iso, anchor_hmac),
        )
        conn.commit()
    finally:
        conn.close()

    try:
        yield sandbox_dir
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
        if orig_anchor is None:
            os.environ.pop("NEXUS_GOVERNANCE_ANCHOR_KEY", None)
        else:
            os.environ["NEXUS_GOVERNANCE_ANCHOR_KEY"] = orig_anchor


def test_ux03_backend_admin_contracts_and_role_boundaries(isolated_r5966_sandbox):
    """Backend contracts enforce SUPERADMIN, audit reasons, bindings TOTP, and >=15 char admin passwords."""
    sa_tok = create_jwt_token({"sub": "r5966_sa", "username": "r5966_sa", "role": "SUPERADMIN", "token_version": 1})
    bare_tok = create_jwt_token({"sub": "r5966_bare_admin", "username": "r5966_bare_admin", "role": "ADMIN", "token_version": 1})
    sa_headers = {"Authorization": f"Bearer {sa_tok}"}
    bare_headers = {"Authorization": f"Bearer {bare_tok}"}

    with TestClient(main_mod.app) as client:
        # Non-SUPERADMIN must be rejected (403)
        assert client.post("/api/admin/roles", json={"role_key": "MOD_TEST", "title": "Mod Test"}, headers=bare_headers).status_code == 403
        assert client.delete("/api/admin/roles/MOD_TEST?reason=cleanup", headers=bare_headers).status_code == 403
        assert client.post("/api/admin/users/r5966_player/role", json={"role": "CO_ADMIN"}, headers=bare_headers).status_code == 403
        assert client.post("/api/admin/users/r5966_player/status", json={"status": "SUSPENDED", "reason": "Audit"}, headers=bare_headers).status_code == 403
        assert client.get("/api/admin/security/bindings", headers=bare_headers).status_code == 403

        # 1) Create & Delete custom role (delete requires reason >= 3 chars)
        cr = client.post(
            "/api/admin/roles",
            json={"role_key": "QA_ARBITER", "title": "QA Arbiter", "badge_color": "cyan", "can_organize": True},
            headers=sa_headers,
        )
        assert cr.status_code == 200
        assert cr.json()["status"] == "SUCCESS"
        assert cr.json()["role"]["role_key"] == "QA_ARBITER"

        del_no_reason = client.delete("/api/admin/roles/QA_ARBITER", headers=sa_headers)
        assert del_no_reason.status_code == 400

        del_ok = client.delete("/api/admin/roles/QA_ARBITER?reason=Obsolete%20QA%20role", headers=sa_headers)
        assert del_ok.status_code == 200
        assert del_ok.json()["status"] == "SUCCESS"

        # 2) User role update & status suspend/reactivate require reason >= 3 chars
        role_ok = client.post(
            "/api/admin/users/r5966_player/role",
            json={"role": "CO_ADMIN", "custom_title": "Ops Lead", "reason": "Promotion"},
            headers=sa_headers,
        )
        assert role_ok.status_code == 200
        assert role_ok.json()["status"] == "SUCCESS"
        assert role_ok.json()["user"]["role"] == "CO_ADMIN"

        susp_ok = client.post(
            "/api/admin/users/r5966_player/status",
            json={"status": "SUSPENDED", "reason": "Integrity review"},
            headers=sa_headers,
        )
        assert susp_ok.status_code == 200
        assert susp_ok.json()["new_status"] == "SUSPENDED"

        react_no_reason = client.post(
            "/api/admin/users/r5966_player/status",
            json={"status": "ACTIVE"},
            headers=sa_headers,
        )
        assert react_no_reason.status_code == 400

        react_ok = client.post(
            "/api/admin/users/r5966_player/status",
            json={"status": "ACTIVE", "reason": "Review completed"},
            headers=sa_headers,
        )
        assert react_ok.status_code == 200
        assert react_ok.json()["new_status"] == "ACTIVE"

        # 3) Security bindings GET & POST (never exposes totp_secret when enrolled)
        sec_get = client.get("/api/admin/security/bindings", headers=sa_headers)
        assert sec_get.status_code == 200
        assert sec_get.json()["totp_secret"] is None

        # Invalid TOTP fails 400; valid TOTP updates bindings cleanly
        sec_bad = client.post(
            "/api/admin/security/bindings",
            json={"bound_email": "new@r5966.local", "bound_phone": "+919000011111", "authenticator_code": "000000"},
            headers=sa_headers,
        )
        assert sec_bad.status_code == 400

        with mock.patch.object(main_mod, "verify_user_2fa_factor", return_value=(True, "TOTP")):
            sec_ok = client.post(
                "/api/admin/security/bindings",
                json={"bound_email": "sa@r5966.local", "bound_phone": "+919000011111", "authenticator_code": "123456"},
                headers=sa_headers,
            )
        assert sec_ok.status_code == 200
        assert sec_ok.json()["status"] == "SUCCESS"
        assert sec_ok.json()["bound_email"] == "sa@r5966.local"
        assert sec_ok.json()["bound_phone"] == "+919000011111"

        # 4) Admin credentials update enforces >= 15 char policy without touching canonical backup file
        scratch_backup = isolated_r5966_sandbox / "scratch_admin_backup.json"
        with (
            mock.patch.object(main_mod, "ADMIN_CREDENTIALS_BACKUP_PATH", scratch_backup),
            mock.patch.object(main_mod, "verify_user_2fa_factor", return_value=(True, "TOTP")),
        ):
            short_pw_res = client.post(
                "/api/admin/credentials/update",
                json={
                    "current_password": "InitialAdmin!HighEntropy2026",
                    "new_username": "r5966_sa",
                    "new_password": "ShortPass!99",
                    "two_factor_code": "123456",
                },
                headers=sa_headers,
            )
            assert short_pw_res.status_code == 400
            assert "15" in short_pw_res.json()["detail"]

            strong_pw_res = client.post(
                "/api/admin/credentials/update",
                json={
                    "current_password": "InitialAdmin!HighEntropy2026",
                    "new_username": "r5966_sa",
                    "new_password": "NewHighEntropy!Admin2026",
                    "two_factor_code": "123456",
                },
                headers=sa_headers,
            )
            assert strong_pw_res.status_code == 200
            assert strong_pw_res.json()["status"] == "SUCCESS"


def test_ux03_all_six_admin_mutations_fail_closed_and_prevent_duplicate_submits():
    """UX-03: All 6 admin mutations preserve state on 401/403/503/malformed/network error, prevent duplicate submits, and commit only on server OK."""
    result = _run_node_harness(
        """
        state.user = { id: 'sa1', username: 'canonical_sa', role: 'SUPERADMIN', email: 'old@sa.local' };
        state.token = 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJzYTEifQ.sig';

        confirm = () => true;
        prompt = (_msg, defVal) => defVal || 'Audit reason valid';

        let loadRolesCalls = 0;
        let loadUsersCalls = 0;
        let loadSecCalls = 0;
        loadAdminRolesTab = async () => { loadRolesCalls++; };
        loadAdminUsersTab = async () => { loadUsersCalls++; };
        loadAdminSecurityTab = async () => { loadSecCalls++; };
        loadHomepageSections = () => {};
        updateHeaderProfile = () => {};

        // Baseline localStorage snapshots before any failure tests
        const seedRoles = [{ role_key: 'EXISTING_CUSTOM', title: 'Existing Custom' }];
        const seedGamers = [{ id: 'u_t1', username: 'TargetUser', role: 'PLAYER', status: 'ACTIVE' }];
        const seedBindings = { bound_email: 'old@sa.local', bound_phone: '+919000000001', two_factor_enabled: true };
        localStorage.setItem('nexus_custom_roles', JSON.stringify(seedRoles));
        localStorage.setItem('nexus_registered_gamers', JSON.stringify(seedGamers));
        localStorage.setItem('nexus_admin_security_bindings', JSON.stringify(seedBindings));
        localStorage.setItem('nexus_user', JSON.stringify(state.user));

        // Seed DOM controls
        ensureEl('role-new-key', 'input').value = 'NEW_TEST_ROLE';
        ensureEl('role-new-title', 'input').value = 'New Test Role';
        ensureEl('role-new-color', 'select').value = 'cyan';
        ensureEl('role-new-desc', 'input').value = 'Desc';
        ensureEl('select-role-u_t1', 'select').value = 'CO_ADMIN';
        ensureEl('input-title-u_t1', 'input').value = 'Ops Director';
        ensureEl('bind-admin-email', 'input').value = 'updated@sa.local';
        ensureEl('bind-admin-phone', 'input').value = '+919999999999';
        ensureEl('bind-admin-auth-confirm', 'input').value = '654321';

        const createBtn = { disabled: false, innerHTML: 'Establish Role Level' };
        const roleFormEv = { preventDefault() {}, target: { querySelector: () => createBtn } };
        const bindBtn = { disabled: false, innerHTML: 'Lock & Save Bindings' };
        const bindFormEv = { preventDefault() {}, target: { querySelector: () => bindBtn } };

        const failureCases = [
            { name: '401', fn: async () => ({ ok: false, status: 401, json: async () => ({ detail: 'Token expired' }) }) },
            { name: '403', fn: async () => ({ ok: false, status: 403, json: async () => ({ detail: 'Forbidden' }) }) },
            { name: '503', fn: async () => ({ ok: false, status: 503, json: async () => ({ detail: 'Governance locked' }) }) },
            { name: 'malformed', fn: async () => ({ ok: true, status: 200, json: async () => { throw new SyntaxError('Unexpected token <'); } }) },
            { name: 'network', fn: async () => { throw new Error('offline'); } },
        ];

        const failureMatrix = [];
        for (const fc of failureCases) {
            setFetch(fc.fn);
            const startToastLen = toasts.length;
            await handleCreateCustomRole(roleFormEv);
            await handleDeleteCustomRole('EXISTING_CUSTOM');
            await updateGamerRole('u_t1', 'TargetUser');
            await executeUserRoleUpdate('u_t1', 'TargetUser', 'CO_ADMIN', 'Ops Director');
            await toggleUserAccountStatus('u_t1', 'TargetUser', 'SUSPENDED');
            await toggleUserAccountStatus('u_t1', 'TargetUser', 'ACTIVE');
            await saveAdminContactBindings(bindFormEv);

            const batchToasts = toasts.slice(startToastLen);
            failureMatrix.push({
                name: fc.name,
                anySuccessToast: batchToasts.some(t => t.type === 'success'),
                allErrorToasts: batchToasts.length === 7 && batchToasts.every(t => t.type === 'error'),
                rolesUnchanged: localStorage.getItem('nexus_custom_roles') === JSON.stringify(seedRoles),
                gamersUnchanged: localStorage.getItem('nexus_registered_gamers') === JSON.stringify(seedGamers),
                bindingsUnchanged: localStorage.getItem('nexus_admin_security_bindings') === JSON.stringify(seedBindings),
                stateEmailUnchanged: state.user.email === 'old@sa.local',
                buttonsRestored: createBtn.disabled === false && bindBtn.disabled === false,
                zeroTabReloads: loadRolesCalls === 0 && loadUsersCalls === 0 && loadSecCalls === 0,
            });
        }

        // Non-SUPERADMIN blocked client-side with zero network calls
        const prevRole = state.user.role;
        state.user.role = 'ADMIN';
        const beforeAdminFetches = fetchLog.length;
        await handleCreateCustomRole(roleFormEv);
        await handleDeleteCustomRole('EXISTING_CUSTOM');
        await updateGamerRole('u_t1', 'TargetUser');
        await executeUserRoleUpdate('u_t1', 'TargetUser', 'CO_ADMIN', 'Ops Director');
        await toggleUserAccountStatus('u_t1', 'TargetUser', 'ACTIVE');
        await saveAdminContactBindings(bindFormEv);
        const nonSaFetchDelta = fetchLog.length - beforeAdminFetches;
        state.user.role = prevRole;

        // Duplicate submission guard: fire two concurrent calls while first fetch is suspended
        let releaseFetch = null;
        let concurrentCalls = 0;
        let btnDisabledInFlight = false;
        setFetch(async () => {
            concurrentCalls++;
            btnDisabledInFlight = createBtn.disabled;
            await new Promise(resolve => { releaseFetch = resolve; });
            return {
                ok: true,
                status: 200,
                json: async () => ({ status: 'SUCCESS', role: { role_key: 'NEW_TEST_ROLE', title: 'New Test Role', badge_color: 'cyan' } })
            };
        });
        const p1 = handleCreateCustomRole(roleFormEv);
        const p2 = handleCreateCustomRole(roleFormEv);
        const p2Res = await p2;
        releaseFetch();
        const p1Res = await p1;

        // Success paths for delete, role updates, status toggle, and bindings save
        const sentUrlsAndBodies = [];
        setFetch(async (url, opts) => {
            sentUrlsAndBodies.push({ url, method: opts.method || 'GET', auth: opts.headers && opts.headers['Authorization'], body: opts.body ? JSON.parse(opts.body) : null });
            if (url.includes('/api/admin/roles/')) {
                return { ok: true, status: 200, json: async () => ({ status: 'SUCCESS', role_key: 'EXISTING_CUSTOM', message: 'Deleted' }) };
            }
            if (url.includes('/role')) {
                return { ok: true, status: 200, json: async () => ({ status: 'SUCCESS', user: { id: 'u_t1', username: 'TargetUser', role: 'CO_ADMIN', custom_title: 'Ops Director' }, message: 'Role updated' }) };
            }
            if (url.includes('/status')) {
                return { ok: true, status: 200, json: async () => ({ status: 'SUCCESS', new_status: 'ACTIVE', message: 'Reactivated' }) };
            }
            if (url.includes('/api/admin/security/bindings')) {
                return { ok: true, status: 200, json: async () => ({ status: 'SUCCESS', bound_email: 'server@sa.local', bound_phone: '+919999888877', message: 'Bindings saved' }) };
            }
            return { ok: false, status: 404, json: async () => ({}) };
        });

        await handleDeleteCustomRole('EXISTING_CUSTOM');
        await updateGamerRole('u_t1', 'TargetUser');
        await executeUserRoleUpdate('u_t1', 'TargetUser', 'CO_ADMIN', 'Ops Director');
        await toggleUserAccountStatus('u_t1', 'TargetUser', 'ACTIVE');
        await saveAdminContactBindings(bindFormEv);

        const afterBindings = JSON.parse(localStorage.getItem('nexus_admin_security_bindings'));
        const afterRoles = JSON.parse(localStorage.getItem('nexus_custom_roles'));

        __emitResult({
            failureMatrix,
            nonSaFetchDelta,
            dupGuard: { concurrentCalls, btnDisabledInFlight, p2Null: p2Res === null, p1Ok: !!(p1Res && p1Res.role_key === 'NEW_TEST_ROLE'), btnRestored: createBtn.disabled === false },
            sentUrlsAndBodies,
            afterBindings,
            afterRoles,
            stateEmailAfter: state.user.email,
            tabReloads: { loadRolesCalls, loadUsersCalls, loadSecCalls },
        });
        """
    )

    assert len(result["failureMatrix"]) == 5
    for entry in result["failureMatrix"]:
        assert entry["anySuccessToast"] is False, entry
        assert entry["allErrorToasts"] is True, entry
        assert entry["rolesUnchanged"] is True, entry
        assert entry["gamersUnchanged"] is True, entry
        assert entry["bindingsUnchanged"] is True, entry
        assert entry["stateEmailUnchanged"] is True, entry
        assert entry["buttonsRestored"] is True, entry
        assert entry["zeroTabReloads"] is True, entry

    assert result["nonSaFetchDelta"] == 0
    assert result["dupGuard"]["concurrentCalls"] == 1
    assert result["dupGuard"]["btnDisabledInFlight"] is True
    assert result["dupGuard"]["p2Null"] is True
    assert result["dupGuard"]["p1Ok"] is True
    assert result["dupGuard"]["btnRestored"] is True

    # Delete passed reason query & body; reactivate passed mandatory reason
    del_call = next(c for c in result["sentUrlsAndBodies"] if c["method"] == "DELETE")
    assert "reason=" in del_call["url"]
    assert del_call["body"]["reason"]
    status_call = next(c for c in result["sentUrlsAndBodies"] if "/status" in c["url"])
    assert status_call["body"]["status"] == "ACTIVE"
    assert len(status_call["body"]["reason"]) >= 3

    assert all(c["auth"] == "Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJzYTEifQ.sig" for c in result["sentUrlsAndBodies"])
    assert result["afterBindings"]["bound_email"] == "server@sa.local"
    assert result["stateEmailAfter"] == "server@sa.local"
    assert [r["role_key"] for r in result["afterRoles"]] == ["NEW_TEST_ROLE"]
    assert result["tabReloads"]["loadRolesCalls"] >= 3
    assert result["tabReloads"]["loadUsersCalls"] >= 2
    assert result["tabReloads"]["loadSecCalls"] >= 1


def test_ux04_security_tab_states_no_secrets_and_authenticator_unavailable():
    """UX-04: loadAdminSecurityTab distinguishes loading/empty/loaded/error/unavailable cleanly without secrets; testAuthenticatorSync never fakes sync."""
    result = _run_node_harness(
        """
        const container = ensureEl('admin-tab-container', 'div');
        state.user = { id: 'sa1', username: 'canonical_sa', role: 'SUPERADMIN' };
        state.token = 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJzYTEifQ.sig';

        // Seed stale localStorage bindings to verify error/network never falls back to localStorage
        localStorage.setItem('nexus_admin_security_bindings', JSON.stringify({
            bound_email: 'stale_local@sa.local',
            bound_phone: '+910000000000',
            two_factor_enabled: true
        }));

        // 1) Loading state captured while fetch pending
        let releaseFirst = null;
        setFetch(() => new Promise(resolve => {
            releaseFirst = () => resolve({
                ok: true,
                status: 200,
                json: async () => ({
                    bound_email: '',
                    bound_phone: '',
                    two_factor_enabled: false,
                    totp_secret: 'SHOULD_NOT_APPEAR_IN_DOM',
                    qr_code: 'data:image/png;base64,abc',
                    recovery_codes: []
                })
            });
        }));
        const pendingLoad = loadAdminSecurityTab();
        const loadingHtml = container.innerHTML;
        releaseFirst();
        await pendingLoad;
        const emptyHtml = container.innerHTML;

        // 2) Loaded populated state (verifies 2FA enrolled badge, no plaintext secret exposed, no secret saved to localStorage)
        setFetch(async () => ({
            ok: true,
            status: 200,
            json: async () => ({
                bound_email: 'sec@nexus.local',
                bound_phone: '+919876543210',
                two_factor_enabled: true,
                totp_secret: 'SUPERSECRETBASE32KEY',
                qr_code: null,
                recovery_codes: []
            })
        }));
        await loadAdminSecurityTab();
        const loadedHtml = container.innerHTML;
        const storedAfterLoad = localStorage.getItem('nexus_admin_security_bindings');

        // 3) Test Authenticator Sync must show explicit UNAVAILABLE and never fake success
        const statusEl = ensureEl('test-authenticator-status', 'p');
        const toastStart = toasts.length;
        testAuthenticatorSync();
        const syncToasts = toasts.slice(toastStart);
        const syncStatusHtml = statusEl.innerHTML;

        // 4) Error states: 500, malformed JSON, network failure must never show 'None Configured' or stale localStorage
        setFetch(async () => ({ ok: false, status: 500, json: async () => ({ detail: 'Database error' }) }));
        await loadAdminSecurityTab();
        const html500 = container.innerHTML;

        setFetch(async () => ({ ok: true, status: 200, json: async () => { throw new SyntaxError('Bad JSON'); } }));
        await loadAdminSecurityTab();
        const htmlMalformed = container.innerHTML;

        setFetch(async () => { throw new Error('Connection reset'); });
        await loadAdminSecurityTab();
        const htmlNetwork = container.innerHTML;

        __emitResult({
            loadingHtml,
            emptyHtml,
            loadedHtml,
            storedAfterLoad,
            syncToasts,
            syncStatusHtml,
            html500,
            htmlMalformed,
            htmlNetwork,
        });
        """
    )

    assert 'data-security-state="loading"' in result["loadingHtml"]
    assert 'data-security-state="empty"' in result["emptyHtml"]
    assert "Not configured (Empty)" in result["emptyHtml"]
    assert "2FA NOT ENROLLED" in result["emptyHtml"]
    assert "ACTIVE &amp; SYNCED" not in result["emptyHtml"]
    assert "SHOULD_NOT_APPEAR_IN_DOM" not in result["emptyHtml"]

    assert 'data-security-state="loaded"' in result["loadedHtml"]
    assert "sec@nexus.local" in result["loadedHtml"]
    assert "SERVER 2FA ENROLLED" in result["loadedHtml"]
    assert "UNAVAILABLE" in result["loadedHtml"]
    assert "SUPERSECRETBASE32KEY" not in result["loadedHtml"]
    stored_obj = json.loads(result["storedAfterLoad"])
    assert "totp_secret" not in stored_obj
    assert "two_factor_secret" not in stored_obj
    assert "qr_code" not in stored_obj
    assert "recovery_codes" not in stored_obj

    assert len(result["syncToasts"]) == 1
    assert result["syncToasts"][0]["type"] == "warning"
    assert "unavailable" in result["syncToasts"][0]["msg"].lower()
    assert "verified" not in result["syncToasts"][0]["msg"].lower()
    assert "Unavailable:" in result["syncStatusHtml"]

    for err_html in (result["html500"], result["htmlMalformed"], result["htmlNetwork"]):
        assert "stale_local@sa.local" not in err_html
        assert "Retry Loading" in err_html
    assert 'data-security-state="error"' in result["html500"]
    assert 'data-security-state="error"' in result["htmlMalformed"]
    assert 'data-security-state="unavailable"' in result["htmlNetwork"]


def test_ux04_admin_password_policy_alignment_and_zero_plaintext_storage():
    """UX-04: Admin password policy enforces >=15 chars + diversity matching app/security.py and stores zero plaintext passwords."""
    result = _run_node_harness(
        """
        state.user = { id: 'sa1', username: 'canonical_sa', role: 'SUPERADMIN' };
        state.token = 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJzYTEifQ.sig';
        updateHeaderProfile = () => {};

        localStorage.setItem('nexus_registered_gamers', JSON.stringify([
            { id: 'sa1', username: 'canonical_sa', role: 'ADMIN' }
        ]));

        const checks = {
            short12: validateAdminPasswordPolicy('ShortPass!99'),
            dictTerm: validateAdminPasswordPolicy('Admin1234567890!'),
            lowUnique: validateAdminPasswordPolicy('aaaaaaaaaaaaaaa'),
            seqPattern: validateAdminPasswordPolicy('1234567890abcde'),
            oneClass15: validateAdminPasswordPolicy('abcdefghijklmno'),
            valid15: validateAdminPasswordPolicy('HighEntropy!2026'),
            validLong24: validateAdminPasswordPolicy('abcdefghijklmnpqrstuvwxy'),
        };

        ensureEl('admin-change-username', 'input').value = 'canonical_sa_renamed';
        const curEl = ensureEl('admin-change-current-pw', 'input');
        const newEl = ensureEl('admin-change-new-pw', 'input');
        const confEl = ensureEl('admin-change-confirm-pw', 'input');
        const c2faEl = ensureEl('admin-change-2fa', 'input');
        const btn = ensureEl('btn-save-admin-cred', 'button');

        curEl.value = 'CurrentHighEntropy!2026';
        newEl.value = 'TwelveChars1!'; // < 15 chars -> must fail client-side without fetch
        confEl.value = 'TwelveChars1!';
        c2faEl.value = '123456';

        const fetchBeforeInvalid = fetchLog.length;
        await handleUpdateAdminCredentials({ preventDefault() {} });
        const fetchDeltaInvalid = fetchLog.length - fetchBeforeInvalid;

        // Server rejection (400 / 503) must fail closed and not update state
        setFetch(async () => ({ ok: false, status: 503, json: async () => ({ detail: 'Service locked' }) }));
        newEl.value = 'NewHighEntropy!Admin2026';
        confEl.value = 'NewHighEntropy!Admin2026';
        await handleUpdateAdminCredentials({ preventDefault() {} });
        const usernameAfter503 = state.user.username;

        // Server confirmed update clears password inputs and NEVER stores plaintext password in storage
        let concurrentCalls = 0;
        let releaseCredFetch = null;
        setFetch(async () => {
            concurrentCalls++;
            await new Promise(resolve => { releaseCredFetch = resolve; });
            return {
                ok: true,
                status: 200,
                json: async () => ({
                    status: 'SUCCESS',
                    message: 'Admin credentials updated successfully!',
                    token: 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJuZXdzYSJ9.sig',
                    user: { id: 'sa1', username: 'canonical_sa_renamed', role: 'SUPERADMIN' }
                })
            };
        });
        const p1 = handleUpdateAdminCredentials({ preventDefault() {} });
        const p2 = handleUpdateAdminCredentials({ preventDefault() {} });
        const p2Res = await p2;
        releaseCredFetch();
        await p1;

        __emitResult({
            checks,
            fetchDeltaInvalid,
            usernameAfter503,
            concurrentCalls,
            dupReturnedNull: p2Res === null,
            btnRestored: btn.disabled === false,
            updatedUsername: state.user.username,
            updatedToken: state.token,
            clearedFields: [curEl.value, newEl.value, confEl.value, c2faEl.value],
            localStorageDump: localStorage.getItem('nexus_registered_gamers'),
            sessionUserDump: localStorage.getItem('nexus_user'),
        });
        """
    )

    assert result["checks"]["short12"]["valid"] is False
    assert result["checks"]["dictTerm"]["valid"] is False
    assert result["checks"]["lowUnique"]["valid"] is False
    assert result["checks"]["seqPattern"]["valid"] is False
    assert result["checks"]["oneClass15"]["valid"] is False
    assert result["checks"]["valid15"]["valid"] is True
    assert result["checks"]["validLong24"]["valid"] is True

    assert result["fetchDeltaInvalid"] == 0
    assert result["usernameAfter503"] == "canonical_sa"
    assert result["concurrentCalls"] == 1
    assert result["dupReturnedNull"] is True
    assert result["btnRestored"] is True
    assert result["updatedUsername"] == "canonical_sa_renamed"
    assert result["clearedFields"] == ["", "", "", ""]
    assert "NewHighEntropy!Admin2026" not in result["localStorageDump"]
    assert "NewHighEntropy!Admin2026" not in result["sessionUserDump"]


def test_r5966_financial_lock_and_mirror_parity():
    """Confirm FINANCIAL_TRANSACTIONS_ACTIVE=False, source/dist parity, and canonical DB isolation."""
    assert config.FINANCIAL_TRANSACTIONS_ACTIVE is False
    assert config.DB_PATH.resolve() != CANONICAL_DB_PATH
    src_js = (REPO_ROOT / "static" / "js" / "app.js").read_bytes()
    dist_js = (REPO_ROOT / "dist" / "static" / "js" / "app.js").read_bytes()
    assert hashlib.sha256(src_js).hexdigest() == hashlib.sha256(dist_js).hexdigest()
