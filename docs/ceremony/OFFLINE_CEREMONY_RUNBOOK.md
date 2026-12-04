# Nexus Gaming Arena — Offline Genesis Manifest Ceremony Runbook

**Document Milestone:** UI-3A Stage 2A-P (Aligned with R59.32A / R59.32B.2)  
**Classification:** STRICT OPERATIONAL RUNBOOK — AIR-GAPPED CEREMONY PROTOCOL  
**Security Standard:** FIPS / NIST SP 800-57 Separation of Duties & Cryptographic Key Management  
**Financial Safety Invariant:** `FINANCIAL_TRANSACTIONS_ACTIVE = False` (Mandatory Platform Setting)  

---

## 1. Scope, Purpose, and Trust Boundaries

This runbook establishes the definitive, dual-custody procedure for establishing the Nexus Gaming Arena (NGA) Canonical Master Admin governance anchor (`canonical_governance_anchor`, singleton `id = 1`).

### 1.1 Strict Boundary Separation: System A vs. System B

```
┌──────────────────────────────────────────────────────────┐
│ SYSTEM A: AIR-GAPPED OFFLINE SIGNING AUTHORITY           │
│ • Physical environment: Secure room, no cameras/recording│
│ • Machine: Dedicated offline laptop, Wi-Fi/BT disabled   │
│ • OS: Read-only live Linux OS (Tails / Alpine Live)      │
│ • Holds: Ed25519 Private Key (ed25519_genesis.sk)        │
│ • Inputs: genesis_deployment_manifest.json (UTF-8 no-BOM)│
│ • Outputs: Raw 64-byte .sig + SPKI Public Key (.pem)     │
│ • STRICT BOUNDARY: Never connects to network, DB, or     │
│   production server. Never sees NEXUS_GOVERNANCE_ANCHOR_ │
│   KEY, ADMIN_PASSWORD, NEXUS_SECRET_KEY, or Turso tokens.│
└────────────────────────────┬─────────────────────────────┘
                             │
            Binary-Safe Transfer Media (e.g. Read-Only USB)
            (Carries Manifest + Raw .sig + SPKI Public Key PEM;
             64-hex Fingerprint transferred Out-of-Band)
                             │
                             ▼
┌──────────────────────────────────────────────────────────┐
│ SYSTEM B: ONLINE AUTHORIZED PROVISIONING WORKSTATION     │
│ • Target DB: Remote Turso 'nexus-arena-production'       │
│   (CANONICAL local 'data/nexus_arena.db' MUST NEVER be   │
│    used or modified for production Turso provisioning.)  │
│ • Holds: Temporary TURSO_PROVISIONING_RW_TOKEN, distinct │
│   TURSO_READONLY_AUTH_TOKEN, NEXUS_GOVERNANCE_ANCHOR_KEY,│
│   ADMIN_PASSWORD, NEXUS_SECRET_KEY                       │
│ • Holds: Out-of-band Pinned 64-hex SPKI DER Fingerprint   │
│ • Production Tool: scripts/provision_turso_production.py │
│   (Standalone Tool: scripts/ceremony_provision_anchor.py)│
│ • Action: Preflight, schema init (skip_admin_bootstrap), │
│   SUPERADMIN seed, Ed25519 verify, HMAC-SHA256 anchor    │
│   insert, RW close, and RO token post-provision check    │
│ • STRICT BOUNDARY: Never touches or sees Ed25519 SK.     │
└──────────────────────────────────────────────────────────┘
```

---

## 2. Roles, Custodians, and Equipment

### 2.1 Custodian Roles (Dual-Control M-of-N)
1. **Primary Security Custodian (Custodian A):** Holds Passphrase Share A; drives System A keyboard.
2. **Compliance / Verification Custodian (Custodian B):** Holds Passphrase Share B; drives independent verification laptop.
3. **Deployment Operator:** Operates System B (online provisioning host) under witness observation.

### 2.2 Hardware Requirements
- Two (2) clean, non-networked laptops with Wi-Fi/Bluetooth hardware physically disabled or removed.
- Two (2) freshly formatted, encrypted USB flash drives for key backups.
- One (1) write-blocked USB flash drive for in-band manifest transfer.

---

## 3. Step-by-Step Offline Signing Ceremony Protocol

### Step 1: Pre-Ceremony Identity Specification & Attestation
1. Custodians obtain two-person approval for the production genesis `SUPERADMIN` identity attributes (for fresh `nexus-arena-production`, `init_db(skip_admin_bootstrap=True)` creates zero pre-existing users; `scripts/provision_turso_production.py` inserts this exact user record from the signed manifest):
   - `genesis_admin_id`: Freshly generated **lowercase RFC 4122 UUIDv4** (`^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$`). Uppercase, UUIDv1/v5, or non-UUID values are rejected. Never reuse local/dev IDs from `data/nexus_arena.db`.
   - `genesis_username`: Exact `3–30` ASCII characters using `[a-zA-Z0-9_.-]` (`^[a-zA-Z0-9_.-]{3,30}$`), case preserved verbatim, and **not** in `RESERVED_USERNAMES` (checked case-insensitively against `app/cloud_sync.py:RESERVED_USERNAMES`).
   - `genesis_email`: Non-empty address strictly matching `email == email.strip().lower()`, zero internal whitespace, max length `254`, valid ASCII local part (`1–64` chars), valid domain (`<= 253` chars, `>= 2` DNS labels matching `^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$`, alphabetic TLD `>= 2` chars).
   - `genesis_role`: Exact literal `"SUPERADMIN"`.
   - `genesis_created_at`: Canonical UTC ISO-8601 timestamp matching exact format `YYYY-MM-DDTHH:MM:SSZ` (`^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$`) and a valid calendar date/time. Naive timestamps, non-UTC offsets (`+00:00`/`+05:30`), fractional seconds, and whitespace are rejected.
   - `manifest_version`: Strict SemVer `MAJOR.MINOR.PATCH` string (e.g. `"1.0.0"`; legacy `"v1"` is rejected).
   - `environment`: Exact literal `"production"`.
2. For local/isolated disposable SQLite recovery only (where an existing `users` table is already present), verify the target row (`role == 'SUPERADMIN'`, `status == 'ACTIVE'`, exact matching tuple) before running `scripts/ceremony_provision_anchor.py`. Never execute recovery or provisioning against canonical `data/nexus_arena.db` for Turso production.

### Step 2: System A Boot and Air-Gap Verification
1. Boot System A into live, volatile memory OS.
2. Execute `rfkill list` or physical check to verify zero network interfaces are active.
3. Verify system clock is synchronized to UTC.

### Step 3: Key Generation & Fingerprint Pinning
1. Generate an Ed25519 keypair on System A:
   ```bash
   python3 -c "
   from cryptography.hazmat.primitives.asymmetric import ed25519
   from cryptography.hazmat.primitives import serialization
   import hashlib

   sk = ed25519.Ed25519PrivateKey.generate()
   pk = sk.public_key()

   sk_pem = sk.private_bytes(
       encoding=serialization.Encoding.PEM,
       format=serialization.PrivateFormat.PKCS8,
       encryption_algorithm=serialization.BestAvailableEncryption(b'CUSTODIAN_PASSPHRASE')
   )
   pk_pem = pk.public_bytes(
       encoding=serialization.Encoding.PEM,
       format=serialization.PublicFormat.SubjectPublicKeyInfo
   )
   der_bytes = pk.public_bytes(
       encoding=serialization.Encoding.DER,
       format=serialization.PublicFormat.SubjectPublicKeyInfo
   )
   fp = hashlib.sha256(der_bytes).hexdigest().lower()

   open('ed25519_genesis.sk', 'wb').write(sk_pem)
   open('ed25519_genesis.pub.pem', 'wb').write(pk_pem)
   print(f'GENESIS_PUBKEY_FINGERPRINT: {fp}')
   "
   ```
2. Both Custodians record and countersign the `GENESIS_PUBKEY_FINGERPRINT` string.

### Step 4: Manifest Creation & Strict Encoding Rules
1. Construct the canonical JSON manifest `genesis_deployment_manifest.json` using **UTF-8 without BOM** (`LF` line endings preferred, zero duplicate keys, zero prohibited Unicode control characters):
   ```json
   {
     "manifest_version": "1.0.0",
     "environment": "production",
     "genesis_admin_id": "<lowercase-rfc4122-uuidv4>",
     "genesis_username": "<ascii-3-to-30-non-reserved-username>",
     "genesis_email": "<strictly-lowercase-trimmed-email>",
     "genesis_role": "SUPERADMIN",
     "genesis_created_at": "<YYYY-MM-DDTHH:MM:SSZ>"
   }
   ```
2. **Strict Unicode & Raw-Byte Rules (R59.32B.2):**
   - Author every key and string value in canonical **Unicode NFC** before writing bytes. Non-NFC (**NFD**) Unicode inputs are **rejected** by `parse_strict_manifest()` rather than silently normalized.
   - Files starting with a **UTF-8 BOM** (`0xEF 0xBB 0xBF` / `\ufeff`) are **rejected**.
   - **Zero secrets** (`ADMIN_PASSWORD`, `NEXUS_GOVERNANCE_ANCHOR_KEY`, `NEXUS_SECRET_KEY`, Turso tokens) may appear in the manifest.
   - Ed25519 signs and verifies the **exact raw bytes** of `genesis_deployment_manifest.json` without rewriting or reserializing; never reformat, re-save, or convert `LF` <-> `CRLF` after Step 5.

### Step 5: Offline Detached Signing
1. Sign the raw manifest bytes on System A:
   ```bash
   python3 -c "
   from pathlib import Path
   from cryptography.hazmat.primitives.serialization import load_pem_private_key
   manifest_bytes = Path('genesis_deployment_manifest.json').read_bytes()
   sk = load_pem_private_key(Path('ed25519_genesis.sk').read_bytes(), password=b'CUSTODIAN_PASSPHRASE')
   sig = sk.sign(manifest_bytes)
   Path('genesis_deployment_manifest.sig').write_bytes(sig)
   print('Manifest signed successfully. sig_bytes=', len(sig))
   "
   ```
2. Verify that `genesis_deployment_manifest.sig` is **exact raw 64-byte binary** (not hex or Base64) and record the SHA-256 digests of `genesis_deployment_manifest.json`, `genesis_deployment_manifest.sig`, and `ed25519_genesis.pub.pem`.

### Step 6: Backup Key Material to Physical Cold Vault
1. Write the encrypted `ed25519_genesis.sk` to two encrypted USB hardware keys.
2. Custodians lock the USB keys in separate fireproof safes.
3. System A is powered down, purging volatile memory.

### Step 7: Binary-Safe Transfer to System B
1. Package only the three public transfer files inside a binary-preserving archive (to prevent Windows `LF` -> `CRLF` or BOM mutations) onto write-blocked transfer media:
   - `genesis_deployment_manifest.json`
   - `genesis_deployment_manifest.sig`
   - `ed25519_genesis.pub.pem`
2. Connect transfer media to System B, verify artifact SHA-256 digests against the Step 5 log, and verify the countersigned 64-hex `NEXUS_EXPECTED_GENESIS_PUBKEY_FINGERPRINT` arrives via an **independent out-of-band channel**.

---

## 4. Provisioning Tooling & Protocols (System B)

### 4.1 Production Turso vs. Local Ceremony Tooling

| Workflow | Script | Target & Preconditions |
|---|---|---|
| **Production Turso One-Time Provisioning (Standard)** | `scripts/provision_turso_production.py` | Targets remote `nexus-arena-production` (`TURSO_DATABASE_URL`). Runs schema init (`skip_admin_bootstrap=True`, `suppress_credential_backup=True`), anchor schema migration, manifest-bound `SUPERADMIN` seed, genesis anchor ceremony, closes temporary RW handle, and verifies via `TURSO_READONLY_AUTH_TOKEN`. |
| **Low-Level Anchor Ceremony Tool (Standalone)** | `scripts/ceremony_provision_anchor.py` | Inserts `canonical_governance_anchor (id = 1)` against an **already-migrated** target DB whose matching `ACTIVE` `SUPERADMIN` row already exists (`--target-mode turso` or `--target-mode sqlite --db-path <disposable-path>`). Never runs schema init or `SUPERADMIN` seeding. |

> **Canonical SQLite Safety Invariant:** Local `data/nexus_arena.db` MUST **NEVER** be used, targeted, or modified for production Turso provisioning, and `data/.admin_credentials` must never be copied or synced to production.

### 4.2 Production Turso Pre-Flight & Dry-Run (`scripts/provision_turso_production.py`)
1. On System B, clear any local test/debug environment overrides first (provisioning fails closed and **must stop** with `ENV_ISOLATION_VIOLATION` if any forbidden override remains active), then export the explicit production environment variables (never log or commit secrets):
   ```bash
   unset NEXUS_DEBUG NEXUS_ISOLATED_TEST_MODE NEXUS_TEST_MODE NEXUS_TEST_DB_PATH TEST_DATABASE_ENGINE
   export NEXUS_ENV="production"
   export TURSO_DATABASE_URL="libsql://nexus-arena-production-<org>.turso.io"
   export TURSO_PROVISIONING_RW_TOKEN="<temporary-rw-provisioning-token>"
   export TURSO_READONLY_AUTH_TOKEN="<permanent-runtime-readonly-token>"
   export NEXUS_GOVERNANCE_ANCHOR_KEY="<64-lowercase-hex-high-entropy-secret>"
   export NEXUS_SECRET_KEY="<min-32-char-high-entropy-secret>"
   export ADMIN_PASSWORD="<high-entropy-genesis-superadmin-password>"
   export NEXUS_DISABLE_CLOUD_SYNC="true"
   export NEXUS_ENABLE_FINANCIAL_TRANSACTIONS="false"
   ```
   *(Token separation rule: `TURSO_READONLY_AUTH_TOKEN` is strictly prohibited as the provisioning RW credential and must remain distinct from `TURSO_PROVISIONING_RW_TOKEN`.)*
2. Execute the production provisioning orchestrator in `--dry-run` mode:
   ```bash
   python scripts/provision_turso_production.py \
     --target-db nexus-arena-production \
     --confirm-target-db nexus-arena-production \
     --manifest /path/to/genesis_deployment_manifest.json \
     --signature /path/to/genesis_deployment_manifest.sig \
     --pubkey /path/to/ed25519_genesis.pub.pem \
     --expected-pubkey-fingerprint "<countersigned_64_hex_fingerprint>" \
     --dry-run
   ```
3. Confirm exit code `0` and JSON output `"status": "dry_run_success"` with `"writes_executed": false`.

### 4.3 Atomic Production Turso Execution
1. Re-run `scripts/provision_turso_production.py` without `--dry-run` (using the same flags):
   ```bash
   python scripts/provision_turso_production.py \
     --target-db nexus-arena-production \
     --confirm-target-db nexus-arena-production \
     --manifest /path/to/genesis_deployment_manifest.json \
     --signature /path/to/genesis_deployment_manifest.sig \
     --pubkey /path/to/ed25519_genesis.pub.pem \
     --expected-pubkey-fingerprint "<countersigned_64_hex_fingerprint>"
   ```
2. Confirm exit code `0`, `"status": "provisioned"`, `"readonly_verification.anchor_hmac_verified": true`, and `"financial_transactions_active": false`.
3. Immediately **revoke/delete the temporary `TURSO_PROVISIONING_RW_TOKEN`** so runtime operates strictly with `TURSO_READONLY_AUTH_TOKEN`.

### 4.4 Standalone Local / Disposable Anchor Verification (`scripts/ceremony_provision_anchor.py`)
For isolated local rehearsals against a **disposable** SQLite database (with schema + `SUPERADMIN` already prepared — never canonical `data/nexus_arena.db`):
```bash
python scripts/ceremony_provision_anchor.py \
  --target-mode sqlite \
  --db-path /path/to/disposable_rehearsal.db \
  --manifest /path/to/genesis_deployment_manifest.json \
  --signature /path/to/genesis_deployment_manifest.sig \
  --pubkey /path/to/ed25519_genesis.pub.pem \
  --expected-pubkey-fingerprint "<countersigned_64_hex_fingerprint>" \
  --env production \
  --dry-run
```
*(In Turso mode, pass `--target-mode turso` and keep `--turso-rw-token-env TURSO_PROVISIONING_RW_TOKEN` distinct from `TURSO_READONLY_AUTH_TOKEN`.)*

### 4.5 Immutability Invariant Verification
After provisioning, database triggers block updates/deletes to row `id = 1`:
- `UPDATE canonical_governance_anchor ... WHERE id = 1;` -> `IMMUTABILITY VIOLATION: canonical_governance_anchor is write-once immutable`
- `DELETE FROM canonical_governance_anchor WHERE id = 1;` -> `IMMUTABILITY VIOLATION: canonical_governance_anchor cannot be deleted`
- `DELETE FROM users WHERE id = <genesis_admin_id>;` -> `IMMUTABILITY VIOLATION: Canonical genesis administrator cannot be deleted`

---

## 5. Disaster Recovery and Emergency Protocols

### Scenario 1: Restoring a Database Snapshot Without Anchor Row (Anchor Count = 0)
1. **Immediate System State:** The application runtime fails closed with **HTTP 503 Service Unavailable** on canonical admin actions and halts startup readiness (`verify_production_db_readiness()`).
2. **Zero Fallback Guarantee:** The system **never** falls back to legacy `ADMIN` or `SUPERADMIN` strings.
3. **Recovery Procedure:**
   - Retrieve archived `genesis_deployment_manifest.json`, `.sig`, `ed25519_genesis.pub.pem`, and the countersigned 64-hex fingerprint.
   - If recovering an isolated disposable SQLite target whose `users` table already contains the exact matching `ACTIVE` `SUPERADMIN` row, invoke `scripts/ceremony_provision_anchor.py --target-mode sqlite --db-path <restored-disposable-db> ...`. For a remote Turso snapshot recovery containing the matching `users` row, pass `--target-mode turso` with a temporary RW token (never `TURSO_READONLY_AUTH_TOKEN`). Never target canonical local `data/nexus_arena.db` when operating on production Turso.
   - Once verified, row `id = 1` is re-inserted atomically and verified read-only.

### Scenario 2: Secret Key Rotation (`NEXUS_GOVERNANCE_ANCHOR_KEY`) — `[UNRESOLVED / NOT IMPLEMENTED]`
1. Normal provisioning tooling **never** updates an existing `canonical_governance_anchor` row.
2. **OPEN BLOCKER:** Previous documentation referenced a dedicated rotation tool (`scripts/governance_hmac_recovery.py`), which **does not exist in `scripts/`** (`UNRESOLVED`).
3. Do not attempt ad-hoc SQL trigger removal or manual HMAC re-signing on production. Implementing and auditing a dedicated key-rotation protocol requires separate engineering design and explicit authorization before rotating `NEXUS_GOVERNANCE_ANCHOR_KEY`.

---

## 6. Security Non-Guarantees and Operational Invariants

1. **Host-Level Compromise:** If an attacker achieves root access to the production host, they can read memory and modify the database file directly. An offline ceremony protects initial identity attestation and deploy-time integrity; it does not protect against a root compromise of the production machine.
2. **Trigger Scope:** SQLite triggers operate inside the database engine. They do not prevent an attacker with raw disk access from modifying database bytes.
3. **Financial State:** The financial switch `FINANCIAL_TRANSACTIONS_ACTIVE = False` remains strictly enforced throughout all ceremony and provisioning operations.
