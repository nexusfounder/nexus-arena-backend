import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_r5947_no_residual_gamerflick_or_fake_reward_claims():
    html = (REPO_ROOT / "templates" / "index.html").read_text(encoding="utf-8")
    for forbidden in (
        "gamerflick",
        "50K COIN POOL",
        "EARN 10X",
        "Lucky Spin",
        "+91 9876543210",
        "admin@nexusgamingarena.online",
        "MAIN ADMIN ACCOUNT DETECTED",
    ):
        assert forbidden.lower() not in html.lower(), f"Forbidden legacy/placeholder string still present: {forbidden}"

    assert "NEXUS ESPORTS SHOWCASE" in html
    assert "FREE COMMUNITY BRACKET" in html
    assert "Non-Monetary Community Pass" in html


def test_r5947_mobile_auth_modal_structure_and_admin_ux():
    html = (REPO_ROOT / "templates" / "index.html").read_text(encoding="utf-8")
    assert 'id="modal-login-scroll-body"' in html
    assert 'id="auth-inline-status" role="alert" aria-live="polite"' in html
    assert 'id="login-staff-note"' in html
    assert 'id="login-submit-btn"' in html
    assert "Players and authorized Arena Staff sign in here with account credentials." in html

    # Check deprecated metadata replaced and no idle src="" image attributes remain
    assert 'name="apple-mobile-web-app-capable"' not in html
    assert 'name="mobile-web-app-capable" content="yes"' in html
    assert re.search(r'<img\b[^>]*\bsrc=""', html) is None

    # Every password input must carry an autocomplete attribute
    pw_inputs = re.findall(r'<input\b[^>]*type="password"[^>]*>', html)
    assert len(pw_inputs) >= 10
    for tag in pw_inputs:
        assert 'autocomplete="' in tag, f"Missing autocomplete attribute on password input: {tag}"


def test_r5947_css_and_js_hygiene():
    css = (REPO_ROOT / "static" / "css" / "style.css").read_text(encoding="utf-8")
    assert "mask-image: linear-gradient" in css
    assert "padding-right: 2.5rem;" in css

    js = (REPO_ROOT / "static" / "js" / "app.js").read_text(encoding="utf-8")
    assert "let _audioUserActivated = false;" in js
    assert "navigator.userActivation.hasBeenActive" in js
    assert "CURRENT_ENV === 'LOCAL_DEV'" in js
    assert "isLocalHostEnv && isGuestSession" in js
    assert "function setAuthInlineStatus(" in js
