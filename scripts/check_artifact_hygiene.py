#!/usr/bin/env python3
"""
Nexus Gaming Arena - Production & Hosting Artifact Hygiene Verifier
Audits static hosting artifacts (e.g. dist/) against source assets and
canonical baseline manifests (R19 immutable reference & R28 active baseline)
to prevent stale builds, exposed credentials, or unsafe deployment payloads.
"""

import os
import sys
import json
import hashlib
import re
from pathlib import Path

# Banned patterns that must NEVER exist in any hosting artifact
BANNED_SIGNATURES = [
    ("HARDCODED_TOTP_KEY", r"JBSWY3DPEHPK3PXP"),
    ("DEFAULT_ADMIN_PASSWORD", r"\badmin123\b"),
    ("MASTER_RECOVERY_PREFIX", r"NEXUS-RECOVERY-MASTER"),
    ("DEMO_OTP_INJECTION", r"\bdemo_otp\b"),
    ("AUTOFILL_OTP_TOKEN", r"\bautoFillLogin2FA\b"),
    ("EXPOSED_WEBHOOK_SECRET", r"\bwhsec_[A-Za-z0-9_]{16,}\b"),
]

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

def is_binary_file(filepath: Path) -> bool:
    """Safely detect binary files by inspecting for null bytes in initial chunk.
    Raises OSError/PermissionError if file cannot be opened or read."""
    with open(filepath, "rb") as f:
        chunk = f.read(8192)
        return b"\x00" in chunk

def hash_file(filepath: Path) -> str:
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()

def check_hygiene(base_dir: Path) -> int:
    print("=" * 70)
    print(" NEXUS GAMING ARENA - HOSTING ARTIFACT HYGIENE VERIFICATION")
    print("=" * 70)

    issues = []
    warnings = []

    # 1. Load and cross-verify baseline manifests (Fail-Closed)
    r19_manifest_path = base_dir / "scripts" / "r19_baseline_manifest.json"
    r28_manifest_path = base_dir / "scripts" / "r28_baseline_manifest.json"

    r19_data = None
    r28_data = None

    if not r19_manifest_path.exists():
        issues.append(f"MANIFEST MISSING: Reference R19 manifest not found: {r19_manifest_path}")
    else:
        try:
            with open(r19_manifest_path, "r", encoding="utf-8") as f:
                r19_data = json.load(f)
            if not isinstance(r19_data, dict) or "files" not in r19_data:
                issues.append("MANIFEST INVALID: R19 manifest format invalid or missing 'files' key.")
                r19_data = None
        except Exception as e:
            issues.append(f"MANIFEST CORRUPT: Failed to load R19 manifest: {e}")
            r19_data = None

    if not r28_manifest_path.exists():
        issues.append(f"MANIFEST MISSING: Active R28 manifest not found: {r28_manifest_path}")
    else:
        try:
            with open(r28_manifest_path, "r", encoding="utf-8") as f:
                r28_data = json.load(f)
            if not isinstance(r28_data, dict) or "files" not in r28_data:
                issues.append("MANIFEST INVALID: R28 manifest format invalid or missing 'files' key.")
                r28_data = None
        except Exception as e:
            issues.append(f"MANIFEST CORRUPT: Failed to load R28 manifest: {e}")
            r28_data = None

    # Cross-manifest verification: validate R28 integrity against R19 immutable assets
    SW_DIST_PATHS = {"sw.js", "static/sw.js"}
    APP_JS_PATH = "static/js/app.js"
    STYLE_CSS_PATH = "static/css/style.css"

    sw_source = base_dir / "static" / "sw.js"
    src_app_js = base_dir / "static" / "js" / "app.js"

    sw_source_hash = None
    sw_source_size = None
    if sw_source.exists():
        sw_source_size = sw_source.stat().st_size
        sw_source_hash = hash_file(sw_source)
    else:
        issues.append("MISSING SW SOURCE: Required source Service Worker missing: static/sw.js")

    src_app_hash = None
    src_app_size = None
    if src_app_js.exists():
        src_app_size = src_app_js.stat().st_size
        src_app_hash = hash_file(src_app_js)
    else:
        issues.append("MISSING APP.JS SOURCE: Required source script missing: static/js/app.js")

    if r19_data and r28_data:
        r19_files = r19_data.get("files", {})
        r28_files = r28_data.get("files", {})

        canonical_count = r28_data.get("canonical_count", 16)
        if len(r28_files) != canonical_count or canonical_count != 16:
            issues.append(f"R28 MANIFEST COUNT ERROR: Expected 16 canonical files, found {len(r28_files)}")

        # Verify the immutable non-app.js/non-style.css/non-SW/non-index assets retain their exact R19 hashes and sizes
        for path, meta in r19_files.items():
            if path != APP_JS_PATH and path != "index.html" and path != STYLE_CSS_PATH and path not in SW_DIST_PATHS:
                if path not in r28_files:
                    issues.append(f"R28 MANIFEST MISSING ASSET: Immutable asset {path} missing in R28 manifest.")
                else:
                    r28_entry = r28_files[path]
                    if r28_entry.get("sha256") != meta.get("sha256"):
                        issues.append(
                            f"R28 MANIFEST HASH DIVERGENCE: Immutable asset {path} has altered hash "
                            f"({r28_entry.get('sha256')} vs R19 {meta.get('sha256')})"
                        )
                    if r28_entry.get("size") != meta.get("size"):
                        issues.append(
                            f"R28 MANIFEST SIZE DIVERGENCE: Immutable asset {path} has altered size "
                            f"({r28_entry.get('size')} vs R19 {meta.get('size')})"
                        )

        # Verify app.js in R28 manifest matches current source
        if APP_JS_PATH in r28_files:
            r28_app = r28_files[APP_JS_PATH]
            if src_app_hash and r28_app.get("sha256") != src_app_hash:
                issues.append(
                    f"R28 MANIFEST APP.JS STALE: R28 manifest hash ({r28_app.get('sha256')}) "
                    f"does not match current source static/js/app.js ({src_app_hash})"
                )
            if src_app_size and r28_app.get("size") != src_app_size:
                issues.append(
                    f"R28 MANIFEST APP.JS SIZE MISMATCH: R28 manifest size ({r28_app.get('size')}) "
                    f"does not match current source static/js/app.js ({src_app_size})"
                )

        # Verify both SW copies in R28 manifest match current static/sw.js source
        for sw_p in SW_DIST_PATHS:
            if sw_p in r28_files:
                r28_sw = r28_files[sw_p]
                if sw_source_hash and r28_sw.get("sha256") != sw_source_hash:
                    issues.append(
                        f"R28 MANIFEST SW HASH MISMATCH: {sw_p} ({r28_sw.get('sha256')}) "
                        f"does not match current source static/sw.js ({sw_source_hash})"
                    )
                if sw_source_size is not None and r28_sw.get("size") != sw_source_size:
                    issues.append(
                        f"R28 MANIFEST SW SIZE MISMATCH: {sw_p} ({r28_sw.get('size')}) "
                        f"does not match current source static/sw.js ({sw_source_size})"
                    )

    # 2. Locate hosting directory from firebase.json
    firebase_json_path = base_dir / "firebase.json"
    hosting_dir = None
    if firebase_json_path.exists():
        try:
            with open(firebase_json_path, "r", encoding="utf-8") as f:
                fb_data = json.load(f)
                hosting_public = fb_data.get("hosting", {}).get("public")
                if hosting_public:
                    hosting_dir = base_dir / hosting_public
                    print(f"[*] firebase.json hosting target detected: '{hosting_public}' -> {hosting_dir}")
        except Exception as e:
            issues.append(f"Failed to parse firebase.json: {e}")
    else:
        warnings.append("No firebase.json found in project root.")

    if not hosting_dir or not hosting_dir.exists():
        issues.append(f"HOSTING DIRECTORY MISSING: Hosting directory '{hosting_dir}' does not exist.")
        print("\n--- AUDIT SUMMARY ---")
        for iss in issues:
            print(f"  - {iss}")
        return 1

    print(f"[*] Auditing hosting directory: {hosting_dir}")

    # 3. Inventory hosting directory
    def on_traversal_error(err: OSError):
        issues.append(f"TRAVERSAL ERROR: Cannot access directory {getattr(err, 'filename', str(err))}: {err}")

    dist_files = {}
    for root, _, files in os.walk(hosting_dir, onerror=on_traversal_error):
        for file in files:
            file_path = Path(root) / file
            rel_path_dist = file_path.relative_to(hosting_dir).as_posix()
            dist_files[rel_path_dist] = file_path

            # Prohibited artifact name check
            if is_prohibited_artifact_name(file):
                issues.append(
                    f"PROHIBITED ARTIFACT: Backup or temporary file detected in hosting directory: {rel_path_dist}"
                )

            # Inspect binary vs text safely
            try:
                binary = is_binary_file(file_path)
            except Exception as e:
                issues.append(f"READ ERROR: Failed to inspect file {rel_path_dist} for binary classification: {e}")
                continue

            # Audit non-binary files for banned signatures
            if not binary:
                try:
                    content = file_path.read_text(encoding="utf-8", errors="ignore")
                    for sig_name, sig_val in BANNED_SIGNATURES:
                        if re.search(sig_val, content):
                            issues.append(
                                f"CRITICAL: Banned signature '{sig_name}' detected in hosting asset: {rel_path_dist}"
                            )
                except Exception as e:
                    issues.append(f"READ ERROR: Failed to read text content from {rel_path_dist}: {e}")

    # 4. Manifest path set equality & count validation against active R28 manifest
    active_manifest = r28_data if r28_data else r19_data
    if active_manifest:
        manifest_files = active_manifest.get("files", {})
        canonical_count = active_manifest.get("canonical_count", 16)
        expected_paths = set(manifest_files.keys())
        actual_paths = set(dist_files.keys())

        # Exact count check
        if len(actual_paths) != canonical_count:
            issues.append(
                f"CANONICAL COUNT MISMATCH: Expected {canonical_count} files in dist/, found {len(actual_paths)}"
            )

        # Missing files
        missing_paths = expected_paths - actual_paths
        if missing_paths:
            for p in sorted(missing_paths):
                issues.append(f"MISSING CANONICAL FILE: Expected file missing from dist/: {p}")

        # Extra untracked files
        extra_paths = actual_paths - expected_paths
        if extra_paths:
            for p in sorted(extra_paths):
                issues.append(f"UNEXPECTED EXTRA FILE: Untracked file detected in dist/: {p}")

        # 5. Content hash and size validation against active manifest & source
        for rel_path, file_path in dist_files.items():
            if rel_path in expected_paths:
                expected_entry = manifest_files[rel_path]
                actual_size = file_path.stat().st_size
                actual_hash = hash_file(file_path)

                exp_size = expected_entry.get("size")
                exp_hash = expected_entry.get("sha256")
                if actual_size != exp_size:
                    issues.append(
                        f"SIZE MISMATCH: {rel_path} ({actual_size} B) does not match manifest ({exp_size} B)"
                    )
                if actual_hash != exp_hash:
                    issues.append(
                        f"HASH MISMATCH: {rel_path} ({actual_hash}) does not match manifest ({exp_hash})"
                    )

    # 6. Source-to-dist synchronization checks
    dst_app_js = hosting_dir / "static" / "js" / "app.js"
    if src_app_js.exists() and dst_app_js.exists():
        src_hash = hash_file(src_app_js)
        dst_hash = hash_file(dst_app_js)
        if src_hash != dst_hash:
            issues.append(
                f"STALE ARTIFACT: {dst_app_js.relative_to(base_dir)} is out of sync with source {src_app_js.relative_to(base_dir)}."
            )
    elif src_app_js.exists() and not dst_app_js.exists():
        issues.append(f"MISSING ARTIFACT: Source {src_app_js.relative_to(base_dir)} exists but dist copy does not.")

    src_index = base_dir / "nexus_gaming_arena.html"
    dst_index = hosting_dir / "index.html"
    if src_index.exists() and dst_index.exists():
        src_hash = hash_file(src_index)
        dst_hash = hash_file(dst_index)
        if src_hash != dst_hash:
            issues.append(
                f"OUT OF SYNC: {dst_index.relative_to(base_dir)} does not match source {src_index.relative_to(base_dir)}."
            )
    elif src_index.exists() and not dst_index.exists():
        issues.append(f"MISSING ENTRYPOINT: Source {src_index.relative_to(base_dir)} exists but dist index.html does not.")

    # 7. Audit Summary
    print("\n--- AUDIT SUMMARY ---")
    if warnings:
        print(f"\n[!] WARNINGS ({len(warnings)}):")
        for w in warnings:
            print(f"  - {w}")

    if issues:
        print(f"\n[X] HYGIENE FAILURES ({len(issues)}):")
        for iss in issues:
            print(f"  - {iss}")
        print("\nRESULT: DEPLOYMENT BLOCKED. Hosting directory is NOT safe to deploy.")
        return 1
    else:
        print(f"\n[V] HYGIENE PASSED: All {len(dist_files)} canonical artifacts verified against baseline manifest & source.")
        return 0

if __name__ == "__main__":
    project_root = Path(__file__).resolve().parent.parent
    exit_code = check_hygiene(project_root)
    sys.exit(exit_code)
