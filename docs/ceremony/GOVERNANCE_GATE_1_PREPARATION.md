# Nexus Gaming Arena — Genesis Governance Gate 1 Preparation (`B1`–`B3`)

**Document Scope:** Human Governance Gate 1 Decision Record (Non-Secret Pre-Ceremony Preparation)  
**Target Production Database:** `nexus-arena-production`  
**Financial Safety Invariant:** `FINANCIAL_TRANSACTIONS_ACTIVE = False` (Permanently Disabled)  
**Aligned With:** `docs/ceremony/GENESIS_IDENTITY_DECISION_SHEET.md`, `docs/ceremony/OFFLINE_CEREMONY_RUNBOOK.md`, `scripts/ceremony_provision_anchor.py`, `scripts/provision_turso_production.py`  
**Gate 1 Status:** **`PENDING`**

> **CONFIDENTIALITY & NON-SECRET RULE:** Record **ONLY non-secret human role assignments, independent contact-verification confirmations, and non-secret manifest field selections**. NEVER write or store passwords (`ADMIN_PASSWORD`), HMAC keys (`NEXUS_GOVERNANCE_ANCHOR_KEY`), application secrets (`NEXUS_SECRET_KEY`), Turso RW/RO tokens, Ed25519 private keys, passphrases, signatures, or live production PII/credentials in this document or in Git.

---

## Mandatory Gate 1 STOP Rule

- **All `B1`–`B3` items in this document MUST be completed and independently verified before Gate 1 can be marked complete.**
- While any field below remains `PENDING` or any readiness checkbox remains unchecked, **STOP**: no offline Ed25519 key generation, no manifest signing, no Turso provisioning, and no production deployment may begin.
- Gate 1 clearance authorizes **only** advancing to Gate 2 (finalizing `docs/ceremony/GENESIS_IDENTITY_DECISION_SHEET.md` and running the air-gapped System A ceremony under dual custody). It does **not** authorize provisioning, deployment, or financial activation (`FINANCIAL_TRANSACTIONS_ACTIVE = False`).
- No verbal override, urgency exception, or single-person approval may bypass this gate.

---

## 1. Gate `B1` — Three-Person Structure & Separation of Duties

Three distinct, mutually exclusive human individuals are strictly required:

1. **Custodian A (Primary Security Custodian)**
   - **Role:** Holds Passphrase Share A, operates air-gapped System A, drafts the canonical manifest, executes Ed25519 key generation and raw-byte signing, and co-secures encrypted cold-vault private-key media.
   - **Prohibition:** Must NOT access production Turso tokens, `ADMIN_PASSWORD`, `NEXUS_SECRET_KEY`, or `NEXUS_GOVERNANCE_ANCHOR_KEY`; cannot hold Custodian B or Deployment Operator responsibilities.
2. **Custodian B (Compliance / Verification Custodian)**
   - **Role:** Holds Passphrase Share B, operates an independent non-networked verification laptop, independently validates identity fields, UTF-8 no-BOM / Unicode NFC / raw 64-byte `.sig` compliance, computes/countersigns the 64-hex SPKI DER SHA-256 fingerprint, transmits the fingerprint via an independent out-of-band channel, and witnesses physical cold-vault sealing.
   - **Prohibition:** Must NOT be the same person as Custodian A or Deployment Operator.
3. **Deployment Operator (System B Provisioning Operator)**
   - **Role:** Operates online System B under witness observation, enforces `NEXUS_ENV="production"` environment isolation, verifies SHA-256 transfer digests and out-of-band fingerprint match, executes `scripts/provision_turso_production.py` (`--dry-run` then live atomic run), and verifies immediate temporary `TURSO_PROVISIONING_RW_TOKEN` revocation.
   - **Strict Governance Prohibition:** Deployment Operator **cannot hold more than one role**, **cannot act as Custodian A or Custodian B**, and **cannot approve, countersign, or substitute for any Custodian A or Custodian B decision**.

### `B1` Blank Assignment & Independent Contact Verification Table

| Role | Assigned Individual (Non-Secret Name / Handle) | Distinct-Person Verified (`!=` Others) | Independent Verification Channel & Confirmation | Custodian A Check | Custodian B Check |
|---|---|---|---|---|---|
| **Custodian A** | `PENDING` | `PENDING` | Out-of-band contact verified: `PENDING` | `PENDING` | `PENDING` |
| **Custodian B** | `PENDING` | `PENDING` | Out-of-band contact verified: `PENDING` | `PENDING` | `PENDING` |
| **Deployment Operator** | `PENDING` | `PENDING` | Out-of-band contact verified: `PENDING` | `PENDING` | `PENDING` |

---

## 2. Gate `B2` — Pending Non-Secret Genesis Identity Decisions

`genesis_role` (`SUPERADMIN`) and `environment` (`production`) are **FIXED** by code, SQLite triggers, and the Decision Sheet. All five pending decisions below remain unpopulated until jointly selected and verified:

| # | Field | Approved Value | Strict Executable Validation Rule (`scripts/ceremony_provision_anchor.py`) | Responsible Decider(s) | Independent Custodian Verification |
|---|---|---|---|---|---|
| **1** | `genesis_admin_id` | `PENDING` | Fresh lowercase RFC 4122 UUIDv4 matching `^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$`. Rejects uppercase, UUIDv1/v5, whitespace, and non-strings. Never reuse IDs from `data/nexus_arena.db`. | Custodian A proposes; Custodian B validates | `PENDING` |
| **2** | `genesis_username` | `PENDING` | Must match `^[a-zA-Z0-9_.-]{3,30}$` (3–30 ASCII chars, case preserved, zero whitespace). Case-insensitively excluded from `RESERVED_USERNAMES` (`admin`, `administrator`, `co_admin`, `coadmin`, `moderator`, `nexus`, `nexusarena`, `official`, `root`, `staff`, `superadmin`, `support`, `system`, `wolfy`). | Governance Owner / Custodian A proposes; Custodian B validates | `PENDING` |
| **3** | `genesis_email` | `PENDING` | Strictly lowercase trimmed (`email == email.strip().lower()`), zero whitespace, max `254` chars, valid ASCII local part (`1–64` chars, no leading/trailing/`..`), domain `<= 253` chars, `>= 2` labels matching `^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$`, alphabetic TLD `>= 2` chars. | Governance Owner / Custodian A proposes; Custodian B validates | `PENDING` |
| **4** | `genesis_created_at` | `PENDING` | Canonical UTC ISO-8601 `YYYY-MM-DDTHH:MM:SSZ` (`^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$`) passing `datetime.strptime(..., "%Y-%m-%dT%H:%M:%SZ")`. Set from UTC-synced System A at manifest authoring. Rejects naive/offset/fractional timestamps. | Set on UTC System A by Custodian A; verified by Custodian B | `PENDING` |
| **5** | `manifest_version` | `1.0.0` *(Sign-off: `PENDING`)* | Strict SemVer `MAJOR.MINOR.PATCH` matching `^(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)$` (no `"v"` prefix, no leading zeros, no pre-release suffix). | Custodians A & B confirm `1.0.0` at sign-off | `PENDING` |

---

## 3. Gate `B3` — Offline Ceremony & Infrastructure Pre-Readiness Checklist

- [ ] **Three-Person Separation Confirmed (`B1`):** Custodian A, Custodian B, and Deployment Operator are three separate individuals with verified independent contact channels; zero role overlap exists.
- [ ] **Non-Secret Identity Rules Verified (`B2`):** Candidate `genesis_username` and `genesis_email` comply with all executable regex and `RESERVED_USERNAMES` rules; `genesis_admin_id` and `genesis_created_at` are prepared for fresh generation on air-gapped System A (`manifest_version` confirmed `1.0.0`); `genesis_role = "SUPERADMIN"` and `environment = "production"` remain fixed.
- [ ] **Offline System A & Verification Laptop Ready:** Two clean non-networked laptops with Wi-Fi/Bluetooth hardware physically disabled/removed; System A read-only live Linux OS image prepared and UTC clock verification confirmed (`rfkill list` check planned).
- [ ] **Physical Cold-Vault Media Ready:** Two freshly formatted encrypted USB drives for split cold storage of `ed25519_genesis.sk` inside two separate fireproof safes, plus one write-blocked USB drive for binary-safe transfer of the three public files (`genesis_deployment_manifest.json`, `genesis_deployment_manifest.sig`, `ed25519_genesis.pub.pem`).
- [ ] **Independent Out-of-Band Fingerprint Channel Ready:** Distinct verification channel confirmed between Custodian B and Deployment Operator for transferring the 64-lowercase-hex SPKI DER SHA-256 fingerprint separately from the write-blocked USB media.
- [ ] **System B Pre-Conditions & Financial Invariant Confirmed:** System B host verified free of forbidden overrides (`NEXUS_DEBUG`, `NEXUS_ISOLATED_TEST_MODE`, `NEXUS_TEST_MODE`, `NEXUS_TEST_DB_PATH`, `TEST_DATABASE_ENGINE`), canonical `data/nexus_arena.db` excluded, and `FINANCIAL_TRANSACTIONS_ACTIVE = False` preserved.
- [ ] **Open Key-Rotation Blocker Acknowledged:** Custodians acknowledge that `scripts/governance_hmac_recovery.py` remains `[UNRESOLVED / NOT IMPLEMENTED]` (`B13`–`B14`) and does not block initial provisioning, while any future `NEXUS_GOVERNANCE_ANCHOR_KEY` rotation requires separate implementation and authorization.
- [ ] **Two-Custodian Independent Gate 1 Sign-Off Ready:** Both Custodian A and Custodian B independently sign below (Deployment Operator cannot sign, approve, or countersign for either custodian).

---

## 4. Gate 1 Two-Custodian Sign-Off Block (Non-Secret)

```text
Gate 1 Target                  : Genesis Governance B1-B3 Readiness Only
Custodian A Name / Handle      : PENDING
Custodian A Verification Date  : PENDING (UTC ISO-8601)
Custodian A Independent Sign   : PENDING
Custodian B Name / Handle      : PENDING
Custodian B Verification Date  : PENDING (UTC ISO-8601)
Custodian B Independent Sign   : PENDING
Deployment Operator (Witness)  : PENDING (Cannot approve/countersign Custodian A or B)
Gate 1 Completion Status       : PENDING
```
