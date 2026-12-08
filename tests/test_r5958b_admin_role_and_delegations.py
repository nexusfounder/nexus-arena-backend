import hashlib
import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tests.test_r5918b_qr_and_locked_ux import _run_node_harness


def test_r5958b_js_mirror_parity_and_master_role_source_alignment():
    src_js = REPO_ROOT / "static" / "js" / "app.js"
    dist_js = REPO_ROOT / "dist" / "static" / "js" / "app.js"
    assert src_js.exists() and dist_js.exists()
    assert src_js.read_bytes() == dist_js.read_bytes()
    assert hashlib.sha256(src_js.read_bytes()).hexdigest() == hashlib.sha256(dist_js.read_bytes()).hexdigest()

    js_text = src_js.read_text(encoding="utf-8")
    # Ensure no 2-role Master Admin check ('ADMIN' || 'SUPERADMIN' without 'CO_ADMIN') remains anywhere in app.js
    stale_pattern = re.compile(
        r"role[^;\n]{0,30}===\s*['\"]ADMIN['\"]\s*\|\|\s*[^;\n]{0,30}role[^;\n]{0,30}===\s*['\"]SUPERADMIN['\"](?!\s*\|\|)"
    )
    matches = stale_pattern.findall(js_text)
    assert not matches, f"Found stale non-canonical Master Admin role checks: {matches}"


def test_r5958b_canonical_master_admin_role_boundaries():
    res = _run_node_harness(
        """
        const adminBtn = ensureEl('header-admin-btn', 'button');
        const drawerAdminBtn = ensureEl('drawer-admin-btn', 'button');
        const drawerAdminSec = ensureEl('drawer-admin-section', 'div');
        const sidebarAdmin = ensureEl('sidebar-nav-admin', 'button');
        const dockAdmin = ensureEl('bottom-dock-admin', 'button');
        const mobileAdmin = ensureEl('mobile-nav-admin', 'button');
        const secBtn = ensureEl('admin-btn-security', 'button');
        const rolesBtn = ensureEl('admin-btn-roles', 'button');
        const roleBadge = ensureEl('admin-user-role-badge', 'span');
        const container = ensureEl('admin-tab-container', 'div');
        ensureEl('auth-actions', 'div');
        ensureEl('user-profile', 'div');
        ensureEl('header-username', 'span');
        ensureEl('header-role-badge', 'span');
        ensureEl('header-balance', 'span');
        ensureEl('header-coins', 'span');

        function snapshotFor(userObj) {
            state.user = userObj;
            state.token = userObj ? 'tok_sim' : null;
            updateHeaderProfile();
            updateAdminNavVisibility();
            return {
                isMain: isMainAdminUser(),
                isAdmin: isAdminUser(),
                secDisplay: secBtn.style.display,
                rolesDisplay: rolesBtn.style.display,
                sidebarDisplay: sidebarAdmin.style.display,
                adminBtnDisplay: adminBtn.style.display,
                adminBtnHtml: adminBtn.innerHTML,
                dockDisplay: dockAdmin.style.display,
                mobileDisplay: mobileAdmin.style.display,
                badgeText: roleBadge.textContent,
            };
        }

        const guest = snapshotFor(null);
        const player = snapshotFor({ id: 'p1', username: 'player1', role: 'PLAYER' });
        const coadmin = snapshotFor({ id: 'ca1', username: 'coadmin1', role: 'CO_ADMIN' });
        const admin = snapshotFor({ id: 'a1', username: 'admin1', role: 'ADMIN' });
        const superadmin = snapshotFor({ id: 'sa1', username: 'wolfy', role: 'SUPERADMIN' });

        // Test switchAdminTab gating
        setFetch(async (url) => ({
            ok: false,
            status: 403,
            headers: new Headers({ 'content-type': 'application/json' }),
            json: async () => ({ detail: 'Canonical Master Admin (SUPERADMIN) required' }),
        }));

        state.user = { id: 'a1', username: 'admin1', role: 'ADMIN' };
        state.token = 'tok_admin';
        toasts.length = 0;
        switchAdminTab('security');
        const adminSecurityBlockedToasts = [...toasts];
        toasts.length = 0;
        switchAdminTab('roles');
        const adminRolesBlockedToasts = [...toasts];

        // Directory row protection badge check: ADMIN must NOT show MASTER ADMIN badge
        const dirHtml = renderAdminUsersDirectoryRows([
            { id: 'u_sa', username: 'canonical_sa', role: 'SUPERADMIN', status: 'ACTIVE', wallet_balance: 0, nexus_coins: 10 },
            { id: 'u_ad', username: 'bare_admin', role: 'ADMIN', status: 'ACTIVE', wallet_balance: 0, nexus_coins: 10 },
            { id: 'u_co', username: 'mod_co', role: 'CO_ADMIN', status: 'ACTIVE', wallet_balance: 0, nexus_coins: 10 },
        ]);

        // Load roles tab as SUPERADMIN and check protection badge only for SUPERADMIN
        state.user = { id: 'sa1', username: 'wolfy', role: 'SUPERADMIN' };
        state.token = 'tok_sa';
        setFetch(async (url) => {
            if (url.includes('/api/admin/users')) {
                return {
                    ok: true,
                    status: 200,
                    headers: new Headers({ 'content-type': 'application/json' }),
                    json: async () => ([
                        { id: 'u_sa', username: 'canonical_sa', role: 'SUPERADMIN', email: 'sa@test.local', nexus_coins: 0 },
                        { id: 'u_ad', username: 'bare_admin', role: 'ADMIN', email: 'ad@test.local', nexus_coins: 0 },
                    ])
                };
            }
            if (url.includes('/api/admin/roles')) {
                return { ok: true, status: 200, headers: new Headers({ 'content-type': 'application/json' }), json: async () => ({ custom_roles: [] }) };
            }
            return { ok: true, status: 200, headers: new Headers({ 'content-type': 'application/json' }), json: async () => ({}) };
        });
        await loadAdminRolesTab();
        const rolesTabHtml = container.innerHTML;

        __emitResult({
            guest,
            player,
            coadmin,
            admin,
            superadmin,
            adminSecurityBlockedToasts,
            adminRolesBlockedToasts,
            dirHtml,
            rolesTabHtml,
        });
        """
    )

    assert res["guest"]["isMain"] is False and res["guest"]["isAdmin"] is False
    assert res["player"]["isMain"] is False and res["player"]["isAdmin"] is False

    # CO_ADMIN: operational admin console visible, Master Admin UI hidden
    co = res["coadmin"]
    assert co["isMain"] is False and co["isAdmin"] is True
    assert co["secDisplay"] == "none"
    assert co["rolesDisplay"] == "none"
    assert co["sidebarDisplay"] == "none"
    assert co["adminBtnDisplay"] == "flex"
    assert "Co-Admin" in co["adminBtnHtml"]
    assert "Master Admin" not in co["adminBtnHtml"]
    assert co["badgeText"] == "ROLE: CO_ADMIN"

    # Bare ADMIN: operational admin console visible, Master Admin UI hidden
    ad = res["admin"]
    assert ad["isMain"] is False and ad["isAdmin"] is True
    assert ad["secDisplay"] == "none"
    assert ad["rolesDisplay"] == "none"
    assert ad["sidebarDisplay"] == "none"
    assert ad["adminBtnDisplay"] == "flex"
    assert ad["dockDisplay"] == "flex"
    assert ad["mobileDisplay"] == "flex"
    assert "Admin" in ad["adminBtnHtml"]
    assert "Master Admin" not in ad["adminBtnHtml"]
    assert ad["badgeText"] == "ROLE: ADMIN"

    # Canonical SUPERADMIN: full Master Admin visibility
    sa = res["superadmin"]
    assert sa["isMain"] is True and sa["isAdmin"] is True
    assert sa["secDisplay"] == "inline-flex"
    assert sa["rolesDisplay"] == "inline-flex"
    assert sa["sidebarDisplay"] == "flex"
    assert "Master Admin" in sa["adminBtnHtml"]
    assert "fa-crown" in sa["adminBtnHtml"]
    assert sa["badgeText"] == "ROLE: SUPERADMIN (MASTER)"

    assert any("Master Administrator privileges required" in t["msg"] for t in res["adminSecurityBlockedToasts"])
    assert any("Master Administrator privileges required" in t["msg"] for t in res["adminRolesBlockedToasts"])

    # MASTER ADMIN / Master Admin (Protected) only attaches to SUPERADMIN, not bare ADMIN
    assert res["dirHtml"].count("MASTER ADMIN") == 1
    assert res["rolesTabHtml"].count("Master Admin (Protected)") == 1


def test_r5958b_delegations_fail_closed_states_and_mutation_guards():
    res = _run_node_harness(
        """
        const container = ensureEl('admin-tab-container', 'div');
        ensureEl('admin-btn-security', 'button');
        ensureEl('admin-btn-roles', 'button');
        ensureEl('admin-user-role-badge', 'span');

        // Seed poisoned localStorage entries to prove ZERO fallback masking occurs
        const canaryPayload = JSON.stringify({
            status: 'SUCCESS',
            sections: [{
                section_key: 'CANARY_SEC',
                section_number: 9,
                section_name: 'CANARY_LOCAL_DIVISION',
                description: 'Fake cached division',
                assigned_username: 'CANARY_LOCAL_MANAGER',
                assigned_manager_title: 'Fake Cached Lead',
                responsibilities: 'Should never render',
                status: 'ACTIVE',
                updated_at: '2026-01-01T00:00:00Z'
            }],
            candidate_managers: []
        });
        localStorage.setItem('nexus_delegations', canaryPayload);
        localStorage.setItem('nexus_admin_delegations', canaryPayload);

        state.user = { id: 'sa1', username: 'wolfy', role: 'SUPERADMIN' };
        state.token = 'tok_sa';

        // 1) HTTP 401, 403, 503 fail closed with renderAdminAuthErrorPanel
        const httpPanels = {};
        for (const code of [401, 403, 503]) {
            setFetch(async () => ({
                ok: false,
                status: code,
                headers: new Headers({ 'content-type': 'application/json' }),
                json: async () => ({ detail: 'Simulated HTTP ' + code }),
            }));
            await loadAdminDelegationsTab();
            httpPanels[String(code)] = container.innerHTML;
        }

        // 2) Network failure renders distinct network error panel (NOT empty state, NOT fallback)
        setFetch(async () => { throw new Error('ECONNRESET'); });
        await loadAdminDelegationsTab();
        const networkErrorHtml = container.innerHTML;

        // 3) Legitimate empty server response renders distinct empty state
        setFetch(async () => ({
            ok: true,
            status: 200,
            headers: new Headers({ 'content-type': 'application/json' }),
            json: async () => ({ status: 'SUCCESS', sections: [], candidate_managers: [] }),
        }));
        await loadAdminDelegationsTab();
        const emptyStateHtml = container.innerHTML;

        // 4) Populated server response under SUPERADMIN vs ADMIN
        const livePayload = {
            status: 'SUCCESS',
            sections: [{
                section_key: 'LIVE_OPS_SEC',
                section_number: 1,
                section_name: 'LIVE_SECTION_ALPHA',
                description: 'Live tournament division from API',
                assigned_username: 'LiveSecAlpha',
                assigned_manager_title: 'Live Lead',
                responsibilities: 'Server-backed SOP',
                status: 'ACTIVE',
                updated_at: '2026-12-07T00:00:00Z'
            }],
            candidate_managers: [
                { id: 'c1', username: 'LiveSecAlpha', role: 'CO_ADMIN' }
            ]
        };
        setFetch(async () => ({
            ok: true,
            status: 200,
            headers: new Headers({ 'content-type': 'application/json' }),
            json: async () => livePayload,
        }));
        await loadAdminDelegationsTab();
        const liveSuperadminHtml = container.innerHTML;

        state.user = { id: 'a1', username: 'admin1', role: 'ADMIN' };
        await loadAdminDelegationsTab();
        const liveAdminReadOnlyHtml = container.innerHTML;

        // 5) ADMIN cannot invoke saveSectionDelegation or toggleSectionStatus (0 fetch calls)
        ensureEl('assign-user-LIVE_OPS_SEC', 'select').value = 'LiveSecAlpha';
        ensureEl('assign-title-LIVE_OPS_SEC', 'input').value = 'Tamper Title';
        ensureEl('assign-resp-LIVE_OPS_SEC', 'input').value = 'Tamper SOP';
        fetchLog.length = 0;
        toasts.length = 0;
        await saveSectionDelegation('LIVE_OPS_SEC');
        await toggleSectionStatus('LIVE_OPS_SEC');
        const adminMutationFetchCount = fetchLog.length;
        const adminMutationToasts = [...toasts];

        // 6) SUPERADMIN save/toggle on 403/network failure MUST fail closed and NOT overwrite localStorage
        state.user = { id: 'sa1', username: 'wolfy', role: 'SUPERADMIN' };
        setFetch(async () => ({
            ok: false,
            status: 503,
            headers: new Headers({ 'content-type': 'application/json' }),
            json: async () => ({ detail: 'DB unavailable' }),
        }));
        toasts.length = 0;
        await saveSectionDelegation('LIVE_OPS_SEC');
        await toggleSectionStatus('LIVE_OPS_SEC');
        const saFailedMutationToasts = [...toasts];

        setFetch(async () => { throw new Error('Network down'); });
        toasts.length = 0;
        await saveSectionDelegation('LIVE_OPS_SEC');
        await toggleSectionStatus('LIVE_OPS_SEC');
        const saNetworkMutationToasts = [...toasts];

        // 7) SUPERADMIN save on 200 OK posts to backend and refreshes
        let assignPosted = false;
        setFetch(async (url, opts) => {
            if (url.includes('/api/admin/delegations/assign')) {
                assignPosted = true;
                return { ok: true, status: 200, headers: new Headers({ 'content-type': 'application/json' }), json: async () => ({ status: 'SUCCESS' }) };
            }
            return { ok: true, status: 200, headers: new Headers({ 'content-type': 'application/json' }), json: async () => livePayload };
        });
        toasts.length = 0;
        await saveSectionDelegation('LIVE_OPS_SEC');
        const saSuccessToasts = [...toasts];

        // 8) loadAdminUsersTab must NOT render CANARY_LOCAL_MANAGER or DEFAULT_SECTIONS_DELEGATION when /api/admin/delegations fails
        setFetch(async (url) => {
            if (url.includes('/api/admin/delegations')) {
                return { ok: false, status: 503, headers: new Headers({ 'content-type': 'application/json' }), json: async () => ({ detail: 'Unavailable' }) };
            }
            if (url.includes('/api/admin/users/growth')) {
                return {
                    ok: true,
                    status: 200,
                    headers: new Headers({ 'content-type': 'application/json' }),
                    json: async () => ({ total_users: 0, new_today: 0, new_this_week: 0, new_this_month: 0, active_coadmins: 0, two_factor_ratio: 0, timeline: [], recent_signups: [] })
                };
            }
            if (url.includes('/api/admin/users')) {
                return { ok: true, status: 200, headers: new Headers({ 'content-type': 'application/json' }), json: async () => ([]) };
            }
            return { ok: true, status: 200, headers: new Headers({ 'content-type': 'application/json' }), json: async () => ({}) };
        });
        await loadAdminUsersTab();
        const usersTabHtml = container.innerHTML;

        __emitResult({
            httpPanels,
            networkErrorHtml,
            emptyStateHtml,
            liveSuperadminHtml,
            liveAdminReadOnlyHtml,
            adminMutationFetchCount,
            adminMutationToasts,
            saFailedMutationToasts,
            saNetworkMutationToasts,
            assignPosted,
            saSuccessToasts,
            usersTabHtml,
            canaryUntouched: localStorage.getItem('nexus_delegations') === canaryPayload,
        });
        """
    )

    for code, status_word in (("401", "HTTP 401"), ("403", "HTTP 403"), ("503", "HTTP 503")):
        panel = res["httpPanels"][code]
        assert status_word in panel
        assert "Section Delegations" in panel
        assert "CANARY_LOCAL_MANAGER" not in panel
        assert "Platform Hero & Carousel" not in panel
        assert "delegations-empty-state" not in panel

    net_html = res["networkErrorHtml"]
    assert "delegations-network-error" in net_html
    assert "Delegations Service Unavailable" in net_html
    assert "delegations-empty-state" not in net_html
    assert "CANARY_LOCAL_MANAGER" not in net_html
    assert "Platform Hero & Carousel" not in net_html

    empty_html = res["emptyStateHtml"]
    assert "delegations-empty-state" in empty_html
    assert "No Section Delegations Configured" in empty_html
    assert "delegations-network-error" not in empty_html
    assert "CANARY_LOCAL_MANAGER" not in empty_html
    assert "Platform Hero & Carousel" not in empty_html

    sa_html = res["liveSuperadminHtml"]
    assert "LIVE_SECTION_ALPHA" in sa_html
    assert "LiveSecAlpha" in sa_html
    assert "saveSectionDelegation(" in sa_html
    assert "toggleSectionStatus(" in sa_html

    admin_html = res["liveAdminReadOnlyHtml"]
    assert "LIVE_SECTION_ALPHA" in admin_html
    assert "LiveSecAlpha" in admin_html
    assert "saveSectionDelegation(" not in admin_html
    assert "toggleSectionStatus(" not in admin_html
    assert "Master Admin (SUPERADMIN)" in admin_html

    assert res["adminMutationFetchCount"] == 0
    assert all(t["type"] == "error" for t in res["adminMutationToasts"])
    assert len(res["saFailedMutationToasts"]) == 2 and all(t["type"] == "error" for t in res["saFailedMutationToasts"])
    assert len(res["saNetworkMutationToasts"]) == 2 and all(t["type"] == "error" for t in res["saNetworkMutationToasts"])
    assert res["assignPosted"] is True
    assert any(t["type"] == "success" for t in res["saSuccessToasts"])
    assert res["canaryUntouched"] is True

    assert "CANARY_LOCAL_MANAGER" not in res["usersTabHtml"]
    assert "Platform Hero & Carousel" not in res["usersTabHtml"]
