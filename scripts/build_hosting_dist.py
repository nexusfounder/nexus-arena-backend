#!/usr/bin/env python3
"""
Nexus Gaming Arena - Reproducible Hosting Build & Hygiene Pipeline
Builds a pristine static distribution in dist/ from remediated source assets,
synchronizes index, styles, scripts, and service workers, and enforces
artifact hygiene verification prior to any deployment.
"""

import sys
import shutil
import re
from pathlib import Path

# Centralized, case-insensitive policy for detecting backup, temporary, editor, or unapproved artifact names
PROHIBITED_FILENAME_PATTERNS = [
    # Backup, temporary, or historical segment markers (with optional numbers or suffixes like -copy, -archive)
    r"(^|[._-])(bak|backup|old|orig|tmp|temp|swp)(\d+|[-_][^.]*)?(\.|$)",
    # Source maps
    r"\.map(\.|$)",
    # Editor autosave and swap files
    r"~$",
    r"^#.*#$",
    r"^\.#",
    # Hidden files and directories
    r"^\.",
]

def is_prohibited_artifact_name(filename: str) -> bool:
    """Centralized, case-insensitive policy for detecting backup, temporary, editor,
    or unapproved artifact names across segments."""
    name = filename.strip().lower()
    return any(re.search(pat, name) for pat in PROHIBITED_FILENAME_PATTERNS)

def build_dist(project_root: Path) -> int:
    print("=" * 70)
    print(" NEXUS GAMING ARENA - REPRODUCIBLE HOSTING BUILD")
    print("=" * 70)

    dist_dir = project_root / "dist"
    static_dir = project_root / "static"
    source_html = project_root / "templates" / "index.html"
    mirror_html = project_root / "nexus_gaming_arena.html"

    if not source_html.exists():
        print(f"[X] FATAL: Canonical HTML not found: {source_html}")
        return 1

    # Keep root nexus_gaming_arena.html synchronized with canonical templates/index.html
    if not mirror_html.exists() or source_html.read_bytes() != mirror_html.read_bytes():
        shutil.copy2(source_html, mirror_html)
        print(f"[*] Synchronized: templates/{source_html.name} -> {mirror_html.name}")

    # 1. Clean existing dist directory
    if dist_dir.exists():
        print(f"[*] Purging stale distribution directory: {dist_dir}")
        shutil.rmtree(dist_dir)

    # 2. Re-create pristine directory structure
    dist_dir.mkdir(parents=True, exist_ok=True)
    dist_static = dist_dir / "static"
    dist_css = dist_static / "css"
    dist_js = dist_static / "js"
    dist_icons = dist_static / "icons"

    dist_css.mkdir(parents=True, exist_ok=True)
    dist_js.mkdir(parents=True, exist_ok=True)
    dist_icons.mkdir(parents=True, exist_ok=True)

    copied_count = 0

    # 3. Copy primary HTML entrypoint from canonical templates/index.html
    shutil.copy2(source_html, dist_dir / "index.html")
    copied_count += 1
    print(f"[*] Copied canonical HTML: templates/{source_html.name} -> dist/index.html")

    # 4. Copy CSS assets
    src_css = static_dir / "css"
    if src_css.exists():
        for f in src_css.glob("*.*"):
            if is_prohibited_artifact_name(f.name):
                continue
            shutil.copy2(f, dist_css / f.name)
            copied_count += 1
        print(f"[*] Copied CSS assets to dist/static/css/")

    # 5. Copy JS assets (Strict Production Whitelist)
    src_js = static_dir / "js"
    REQUIRED_JS_ASSETS = ["app.js", "login-wave.js", "three.min.js"]
    if not src_js.exists():
        print(f"[X] FATAL: JS source directory not found: {src_js}")
        return 1

    for js_filename in REQUIRED_JS_ASSETS:
        src_file = src_js / js_filename
        if not src_file.exists():
            print(f"[X] FATAL: Required JS asset not found: {src_file}")
            return 1
        
        if is_prohibited_artifact_name(js_filename):
            print(f"[X] FATAL: Prohibited backup/unapproved file in JS whitelist: {js_filename}")
            return 1

        shutil.copy2(src_file, dist_js / js_filename)
        copied_count += 1
    print(f"[*] Copied whitelisted JS assets ({len(REQUIRED_JS_ASSETS)}) to dist/static/js/")

    # 6. Copy Icon assets
    src_icons = static_dir / "icons"
    if src_icons.exists():
        for f in src_icons.glob("*.*"):
            if is_prohibited_artifact_name(f.name):
                continue
            shutil.copy2(f, dist_icons / f.name)
            copied_count += 1
        print(f"[*] Copied icon assets to dist/static/icons/")

    # 7. Copy PWA and root static assets
    for filename in ["manifest.json", "robots.txt", "sitemap.xml", "sw.js"]:
        src_file = static_dir / filename
        if src_file.exists():
            if is_prohibited_artifact_name(filename):
                continue
            # Copy to dist/
            shutil.copy2(src_file, dist_dir / filename)
            # Also copy to dist/static/
            shutil.copy2(src_file, dist_static / filename)
            copied_count += 2

    print(f"[OK] Pristine distribution built successfully ({copied_count} assets).")

    # 8. Run mandatory artifact hygiene check
    print("\n[*] Executing pre-deployment artifact hygiene gatekeeper...")
    scripts_dir = project_root / "scripts"
    sys.path.insert(0, str(scripts_dir))
    from check_artifact_hygiene import check_hygiene

    hygiene_exit_code = check_hygiene(project_root)
    if hygiene_exit_code != 0:
        print("\n[X] BUILD FAILED: Artifact hygiene verification failed!")
        return 1

    print("\n[OK] BUILD READY: Pristine distribution verified and safe for deployment.")
    return 0

if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    exit_code = build_dist(root)
    sys.exit(exit_code)
