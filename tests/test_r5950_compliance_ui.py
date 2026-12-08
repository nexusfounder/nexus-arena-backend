import hashlib
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_r5950_store_locked_and_no_active_purchase_copy():
    html = (REPO_ROOT / "templates" / "index.html").read_text(encoding="utf-8")
    js = (REPO_ROOT / "static" / "js" / "app.js").read_text(encoding="utf-8")

    for forbidden in (
        "INSTANT DELIVERY",
        "OFFICIAL PARTNER",
        "RIOT APPROVED",
        "Recharge Vault",
        "In-Game Direct Delivery Ready",
        "100% Direct Delivery Match",
        "ProPlayer_9982",
        "Proceeding to BillDesk Secure Payment",
        "Daily Quests &amp; Rewards",
        "Daily Quests &amp; Free Coin Drops",
        "FREE ENTRY COINS",
    ):
        assert forbidden not in html, f"Forbidden Store/Copy claim still present in HTML: {forbidden}"
        assert forbidden not in js, f"Forbidden Store/Copy claim still present in JS: {forbidden}"

    assert "if (typeof isFrontendFinancialLocked === 'function' && isFrontendFinancialLocked())" in js
    assert "PURCHASES DISABLED" in js
    assert "Verification Unavailable" in html


def test_r5950_drawer_account_navigation_and_template_cleanup():
    html = (REPO_ROOT / "templates" / "index.html").read_text(encoding="utf-8")

    # Batch 2 & 3 checks
    assert ">Quest Hub<" in html or "Quest Hub\n" in html
    assert "Vault (Locked)" in html
    assert ">Cashier<" not in html and "Cashier\n" not in html
    assert "Live Linked" not in html
    assert "Daily Quests &amp; Challenges" in html
    assert 'id="mobile-nav-store"' in html
    assert 'id="mobile-nav-feedback"' in html
    assert 'class="flex flex-wrap items-center gap-2 pb-1" role="tablist"' in html

    # Batch 4 checks
    assert "Sign In to Track Check-In" in html
    assert "Illustrative Preview &bull; Sample UI Layout" in html
    assert 'href="javascript:void(0)"' not in html
    assert "Violence<br>Blood" not in html

    # Gallery & Archive lightbox buttons must carry aria-label
    lightbox_btns = re.findall(r'<button\b[^>]*onclick="openMediaLightbox\([^>]*>', html)
    assert len(lightbox_btns) == 12
    for btn in lightbox_btns:
        assert 'aria-label="' in btn, f"Missing aria-label on lightbox button: {btn}"


def test_r5950_source_mirror_sha256_parity():
    def sha256(path: Path) -> str:
        return hashlib.sha256(path.read_bytes()).hexdigest()

    assert (
        sha256(REPO_ROOT / "templates" / "index.html")
        == sha256(REPO_ROOT / "nexus_gaming_arena.html")
        == sha256(REPO_ROOT / "dist" / "index.html")
    )
    assert sha256(REPO_ROOT / "static" / "js" / "app.js") == sha256(REPO_ROOT / "dist" / "static" / "js" / "app.js")
    assert sha256(REPO_ROOT / "static" / "css" / "style.css") == sha256(REPO_ROOT / "dist" / "static" / "css" / "style.css")
