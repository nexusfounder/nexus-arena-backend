import hashlib
import re
from pathlib import Path

from tests.test_r5918b_qr_and_locked_ux import _run_node_harness

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_r5952_modal_and_ui_copy_cleanup():
    for rel in ("templates/index.html", "nexus_gaming_arena.html", "dist/index.html"):
        html = (REPO_ROOT / rel).read_text(encoding="utf-8")

        for forbidden in (
            "RECHARGE ACCOUNT",
            "CASHIER &amp; VAULT",
            "Verify &amp; Unlock Withdrawals",
            "Verify & Unlock Withdrawals",
            "Prize Pool (₹)",
            "VAULT PAYOUT / WITHDRAW",
            "UPI / QR Top-Up Status",
            "Payouts &amp; Withdrawals",
            "Earn Daily Coins",
            "tournament buy-ins",
        ):
            assert forbidden not in html, f"Forbidden R59.52 copy '{forbidden}' still in {rel}"

        # No enabled "Top-up" / "Payout" buttons in ledger or wallet modal
        assert not re.search(r">\s*(?:<i[^>]*></i>\s*)?(Top-up|Payout)\s*<", html), (
            f"Legacy Top-up/Payout label still in {rel}"
        )

        assert "COMPLIANCE VAULT" in html
        assert "Financial Features Disabled" in html
        assert "Withdrawals Unavailable" in html
        assert "Tournament Preview — No Entry Fee" in html

        # Financial action controls inside #modal-otp, #section-my-transactions, and #nav-accordion-cashier-vault must be disabled
        tx_idx = html.index('id="section-my-transactions"')
        tx_end = html.index('<!-- Quick Balances Strip -->', tx_idx)
        tx_header = html[tx_idx:tx_end]
        assert "disabled aria-disabled=\"true\"" in tx_header

        otp_idx = html.index('id="modal-otp"')
        otp_end = html.index('id="modal-create-tournament"', otp_idx)
        otp_sec = html[otp_idx:otp_end]
        assert "verifyOTPComplete()" not in otp_sec
        assert "disabled aria-disabled=\"true\"" in otp_sec

    js = (REPO_ROOT / "static" / "js" / "app.js").read_text(encoding="utf-8")
    assert "GAMERFLICK COIN HUB" not in js
    assert "NEXUS GAMING ARENA QUEST HUB CONTROLLER" in js
    assert "entry_fee: 300" not in js
    assert "+50 Nexus Coins credited!" not in js
    assert "+150 Nexus Coins added." not in js


def test_r5952_six_legacy_helpers_and_feedback_referral_fail_closed():
    res = _run_node_harness(
        """
        state.user = { id: 'u1', username: 'AuditSimUser', role: 'PLAYER', isGuest: false };
        state.token = 'sim_tok_123';
        state.walletBalance = 0;
        state.nexusCoins = 120;

        let fetchCount = 0;
        const origFetch = setFetch(async (url, opts) => {
            fetchCount++;
            return { ok: true, status: 200, headers: new Headers({ 'content-type': 'application/json' }), json: async () => ({}) };
        });

        ensureEl('stripe-custom-amount', 'input').value = '25';
        ensureEl('stripe-card-number', 'input').value = '4111111111111111';
        ensureEl('stripe-card-exp', 'input').value = '12/30';
        ensureEl('stripe-card-cvc', 'input').value = '123';
        ensureEl('stripe-customer-badge', 'span').textContent = 'NONE';
        ensureEl('input-friend-referral', 'input').value = 'TESTCODE';
        ensureEl('feedback-description-input', 'textarea').value = 'UI check feedback';
        ensureEl('modal-feedback', 'div');
        ensureEl('modal-wallet', 'div');
        ensureEl('modal-moogold-receipt', 'div');
        ensureEl('new-t-title', 'input').value = 'Preview Cup';
        ensureEl('new-t-game', 'select').value = 'Valorant';
        ensureEl('new-t-prize', 'input').value = '9999';

        await redeemReward('WALLET_INR');
        await completePaymentSuccess(500, 'test');
        await processNetBankingDeposit();
        await processCryptoDeposit();
        await loadStripeProfile();
        await processStripeTokenizedDeposit();
        const paymentFetchCount = fetchCount;

        await applyFriendReferralCode();
        const referralFetchCount = fetchCount - paymentFetchCount;

        await submitUserFeedback();

        // Admin tournament preview create request must pass entry_fee=0 and prize_pool=0
        let capturedTournBody = null;
        state.user.role = 'ADMIN';
        setFetch(async (url, opts) => {
            if (String(url).includes('/api/tournaments') && opts && opts.method === 'POST') {
                capturedTournBody = JSON.parse(opts.body);
                return { ok: false, status: 400, headers: new Headers({ 'content-type': 'application/json' }), json: async () => ({ detail: 'blocked' }) };
            }
            return { ok: false, status: 404, headers: new Headers({ 'content-type': 'application/json' }), json: async () => ({}) };
        });
        window.alert = () => {};
        await handleCreateTournament({ preventDefault() {} });

        __emitResult({
            paymentFetchCount,
            referralFetchCount,
            walletBalance: state.walletBalance,
            nexusCoins: state.nexusCoins,
            stripeBadge: document.getElementById('stripe-customer-badge').textContent,
            capturedTournBody,
            toasts,
        });
        """,
        hostname="localhost",
    )

    assert res["paymentFetchCount"] == 0
    assert res["referralFetchCount"] == 0
    assert res["walletBalance"] == 0
    assert res["nexusCoins"] == 120
    assert res["stripeBadge"] == "NONE"
    assert res["capturedTournBody"]["entry_fee"] == 0
    assert res["capturedTournBody"]["prize_pool"] == 0

    toast_msgs = [t["msg"] for t in res["toasts"]]
    assert any("Feedback submitted successfully." in m for m in toast_msgs)
    assert any("Referral feature is currently unavailable." in m for m in toast_msgs)
    for m in toast_msgs:
        assert "Nexus Coins credited" not in m
        assert "Nexus Coins added" not in m
        assert "successfully verified & credited" not in m


def test_r5952_source_mirror_sha256_parity():
    def sha256(path: Path) -> str:
        return hashlib.sha256(path.read_bytes()).hexdigest()

    assert (
        sha256(REPO_ROOT / "templates" / "index.html")
        == sha256(REPO_ROOT / "nexus_gaming_arena.html")
        == sha256(REPO_ROOT / "dist" / "index.html")
    )
    assert sha256(REPO_ROOT / "static" / "js" / "app.js") == sha256(REPO_ROOT / "dist" / "static" / "js" / "app.js")
    assert sha256(REPO_ROOT / "static" / "css" / "style.css") == sha256(REPO_ROOT / "dist" / "static" / "css" / "style.css")
