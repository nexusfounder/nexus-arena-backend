# Nexus Gaming Arena — Genesis `SUPERADMIN` Identity Decision Sheet

**Document Scope:** Formal Operator Pre-Ceremony Approval Record (Non-Secret)  
**Target Production Database:** `nexus-arena-production`  
**Aligned With:** `docs/ceremony/OFFLINE_CEREMONY_RUNBOOK.md`, `scripts/ceremony_provision_anchor.py`, `scripts/provision_turso_production.py`  
**Financial Safety Invariant:** `FINANCIAL_TRANSACTIONS_ACTIVE = False` (Permanently Disabled)  
**Approval Status:** **`PENDING`**

> **CONFIDENTIALITY & SECURITY WARNING:** This decision sheet records **ONLY non-secret identity attributes, custodian roles, and public-key fingerprint verification**. NEVER write or record passwords (`ADMIN_PASSWORD`), HMAC keys (`NEXUS_GOVERNANCE_ANCHOR_KEY`), application secrets (`NEXUS_SECRET_KEY`), Turso RW/RO tokens, Ed25519 private keys, or key passphrases in this document or in Git.

---

## Mandatory STOP Gate (Zero-Bypass Pre-Condition)

**HALT ALL CEREMONY, PROVISIONING, AND DEPLOYMENT ACTIONS UNLESS EVERY CONDITION BELOW IS CLEARED:**

- **STOP — Pending Items:** Offline Ed25519 signing is strictly prohibited while any required identity field or governance gate (Items **1–12**) remains `PENDING`.
- **STOP — Unchecked Checklist:** Signing is strictly prohibited while any mandatory pre-signing checklist item (Section 3) remains unchecked.
- **STOP — Provisioning & Deployment Hold:** Production Turso provisioning (`nexus-arena-production`) and production deployment are strictly prohibited until all required approvals and independent out-of-band SPKI DER SHA-256 fingerprint verification are complete.
- **STOP — Zero Informal Bypass:** No exception, verbal approval, urgency override, or assumed consent can bypass this gate.
- **Gate Clearance Rule:** Only documented, independently verified approvals completed prior to ceremony execution can clear this gate.

---

## Mandatory Separation of Duties

Three mutually exclusive individuals are strictly required across all governance and execution steps:

- Custodian A and Custodian B **must be two different individuals**.
- Deployment Operator **must be a third, separate individual**.
- Deployment Operator **cannot act as Custodian A or Custodian B**.
- Deployment Operator **cannot approve, countersign, or substitute for either custodian**.
- Each custodian **must independently verify and sign their own approval**.
- **STOP Rule:** Any identity overlap across Custodian A, Custodian B, and Deployment Operator, or any missing independent approval, requires an immediate **STOP**.

---

## 1. Manifest Identity Fields (Explicit Pending Decisions)

All 7 fields below are validated strictly by `parse_strict_manifest()` and `validate_genesis_manifest_dict()` in `scripts/ceremony_provision_anchor.py` prior to database writes and across `scripts/provision_turso_production.py`. Because `canonical_governance_anchor (id = 1)` is write-once immutable, every value below must be finalized **before** the offline Ed25519 signing ceremony.

| # | Manifest Field | Status | Approved Value | Code-Enforced Rules & Constraints |
|---|---|---|---|---|
| **1** | `genesis_admin_id` | **`PENDING`** | `PENDING` | Must be a freshly generated **lowercase RFC 4122 UUIDv4** matching `^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$`. Rejects uppercase hex, UUIDv1/v5/other versions, invalid variant bits, whitespace, and non-strings. Never reuse dev/test IDs from `data/nexus_arena.db`. |
| **2** | `genesis_username` | **`PENDING`** | `PENDING` | Must match `^[a-zA-Z0-9_.-]{3,30}$` (3–30 ASCII chars, no whitespace, no non-ASCII). Case is preserved verbatim across `users`, `canonical_governance_anchor`, and runtime checks. Case-insensitively prohibited against `RESERVED_USERNAMES` (`admin`, `administrator`, `co_admin`, `coadmin`, `moderator`, `nexus`, `nexusarena`, `official`, `root`, `staff`, `superadmin`, `support`, `system`, `wolfy`). |
| **3** | `genesis_email` | **`PENDING`** | `PENDING` | Non-empty string strictly satisfying `email == email.strip().lower()`, zero internal whitespace, max length `254`, valid ASCII local part (`1–64` chars, no leading/trailing/consecutive dots), valid domain (`<= 253` chars, `>= 2` labels matching `^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$`, alphabetic TLD `>= 2` chars). Rejects uppercase, padding, or malformed syntax. |
| **4** | `genesis_created_at` | **`PENDING`** | `PENDING` | Canonical UTC ISO-8601 timestamp matching exact format `YYYY-MM-DDTHH:MM:SSZ` (`^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$`) and passing `datetime.strptime(..., "%Y-%m-%dT%H:%M:%SZ")` calendar validation. Rejects naive timestamps, non-UTC offsets (`+00:00`/`+05:30`), fractional seconds, whitespace, and invalid calendar dates. Must remain byte-identical across `users` and anchor checks. |
| **5** | `manifest_version` | **`PENDING`** | `1.0.0` *(Confirm at sign-off: `PENDING`)* | Strict semantic version format `MAJOR.MINOR.PATCH` (`^(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)$`). Rejects legacy `"v1"`, leading zeros, pre-release suffixes, empty strings, and non-strings. |
| **6** | `genesis_role` | **FIXED** | `SUPERADMIN` | Case-sensitive exact `"SUPERADMIN"` required by manifest parser, provisioning orchestrator, SQLite `CHECK (genesis_role = 'SUPERADMIN')`, and runtime `require_canonical_master_admin()`. |
| **7** | `environment` | **FIXED** | `production` | Exact `"production"` required for `nexus-arena-production`. System B provisioning must run with explicit `NEXUS_ENV="production"` and zero active test/debug overrides (`ENV_ISOLATION_VIOLATION`). |

---

## 2. Custodian Assignments, Verification & Approval Record

| # | Role / Gate | Status | Operator Record | Sign-Off / Verification Requirement |
|---|---|---|---|---|
| **8** | **Custodian A** (Primary Security Custodian) | **`PENDING`** | `PENDING` | Operates air-gapped System A, drafts canonical manifest, drives key generation/signing ceremony, co-secures encrypted private key vault media. Must NOT store private key material or passphrases in this document or online hosts. |
| **9** | **Custodian B** (Compliance / Verification Custodian) | **`PENDING`** | `PENDING` | Independently verifies identity tuple, strict JSON/Unicode NFC compliance, and raw-byte `.sig` validity; countersigns fingerprint and witnesses physical cold-vault sealing. |
| **10** | **Deployment Operator** (System B Provisioning Operator) | **`PENDING`** | `PENDING` | Executes `scripts/provision_turso_production.py` (`--dry-run` followed by production run) under witness observation, verifies out-of-band fingerprint match, confirms temporary RW token revocation afterward. |
| **11** | **Independent SPKI DER SHA-256 Fingerprint Countersignature** | **`PENDING`** | `PENDING` | Exact 64 lowercase hex characters of `SHA-256(SubjectPublicKeyInfo DER)` over `ed25519_genesis.pub.pem`. Computed offline during ceremony Step 3, countersigned by Custodian A & B, and delivered to System B via a channel **independent** of the public key file transfer. |
| **12** | **Approval Date & Final Decision Record** | **`PENDING`** | Date (UTC): `PENDING`<br>Decision: `PENDING` | Both Custodians sign off that items 1–11 are complete, canonical `data/nexus_arena.db` is untouched and excluded, financial transactions remain `False`, and `genesis_deployment_manifest.json` is UTF-8 without BOM with Unicode NFC strings only. |

---

## 3. Mandatory Pre-Signing Checklist

Before generating or applying any offline Ed25519 signature (`docs/ceremony/OFFLINE_CEREMONY_RUNBOOK.md`, Section 3):

- [ ] Items 1–5 above are finalized and cross-checked identically by Custodian A and Custodian B.
- [ ] Items 6–7 remain fixed as `genesis_role = "SUPERADMIN"` and `environment = "production"`.
- [ ] Items 8–10 assign distinct individuals for Custodian A, Custodian B, and Deployment Operator.
- [ ] Manifest JSON is encoded as **UTF-8 without BOM** (`0xEF 0xBB 0xBF` prohibited), uses canonical **Unicode NFC** only (any NFD input is rejected), has zero duplicate keys, zero control characters, and zero secrets/credentials.
- [ ] Detached signature (`genesis_deployment_manifest.sig`) is **raw 64-byte binary** computed over the untouched raw bytes of `genesis_deployment_manifest.json` (no CRLF/LF conversion or JSON reformatting after signing).
- [ ] Offline Ed25519 private key readiness and split physical cold-vault custody are confirmed prior to signing; private key never leaves System A.
- [ ] Out-of-band fingerprint transfer channel (Item 11) and System B provisioning environment isolation (`export NEXUS_ENV="production"` with `NEXUS_DEBUG`, `NEXUS_ISOLATED_TEST_MODE`, `NEXUS_TEST_MODE`, `NEXUS_TEST_DB_PATH`, and `TEST_DATABASE_ENGINE` unset) are ready.
- [ ] Operators acknowledge that post-provision HMAC rotation (`NEXUS_GOVERNANCE_ANCHOR_KEY`) remains an open pre-planned item (`scripts/governance_hmac_recovery.py` is currently `[UNRESOLVED / NOT IMPLEMENTED]`).

---

## 4. Non-Secret Sign-Off Block

```text
Custodian A Name / Identifier : PENDING
Custodian A Approval Status   : PENDING
Custodian B Name / Identifier : PENDING
Custodian B Approval Status   : PENDING
Deployment Operator           : PENDING
SPKI DER SHA-256 Fingerprint  : PENDING (record out-of-band; exact 64 lowercase hex)
Approval Date (UTC ISO-8601)  : PENDING
Decision                      : PENDING
```
