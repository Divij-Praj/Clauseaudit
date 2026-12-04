# ClauseAudit — Homingo Edition 01 Submission & 2-Minute Judge Demo Runbook

**Deadline:** Sunday, **Dec 6, 2026, 11:59 PM IST** (`hackathon.homingo.co.in/me`).

---

## 1. Pre-Submission Checklist

- [ ] Map clearly to **A2 ("The full-stack AI firm")** & **B1 ("Replace a department, not a task")** — positioned cleanly with **Logistics / GTA Freight Billing Audit** as the core wedge and **Procurement PO Audit** as expansion.
- [ ] Verify public GitHub repo has **zero real PII** (100% synthetic datasets in `data/`).
- [ ] Confirm Keploy repo star verify on `/me`, Olostep `HMNG5KL` if using live web search, and n8n coupon ("press once only").
- [ ] Highlight in submission notes: *Benchmarks are synthetic/unseen-template validated; immediate next milestone is a 3-month real D2C + GTA carrier pilot with CA sign-off.*

---

## 2. Two-Minute Live Demo Script

### `0:00 – 0:25` | Problem, Wedge & Contingency Firm Economics
- Show **GTA Freight (`1,206 AWBs`)**: `₹7,697.90` recoverable across `114` breached consignments out of `₹2,60,055.93` billed (`~2.96%` leakage, audited in `~41 ms`).
- Note the business model alignment: zero upfront retainer; client keeps **80%** and ClauseAudit recognizes **20%** **only after Credit Note utilization & cash realization**.

### `0:25 – 0:55` | Rule IR + Approval Gate + Zero-`exec()` Safety
- Open **`Compiled Rules (Contract-to-Code)`**:
  - Point to **`8/8 Invariants & Statutory Checks Passed`**: explicitly includes CBIC service classification (`SAC 996511` GTA vs `SAC 996812` Courier `18%`), post-`2025-09-22` GST reform compliance, and **Zero `eval()`/`exec()` Restricted Whitelisted DSL**.
  - Show the **`Rule IR & Approval Gate`** cards (`ZONE_001`, `VOL_002`, `ODA_005`, `GST_006`) with confidence scores, effective dates, and interactive `PENDING_APPROVAL -> Approve & Re-Audit` controls when clauses reference missing Annexures.

### `0:55 – 1:25` | Commercial vs Tax Decomposition + Dated Provenance
- On **`Overcharges & Proof`**, select a finding (`Bogus ODA on Metro Pincode` or `Wrong SAC / HSN GST Rate`):
  - Show **Commercial Rate Error ₹ vs Statutory Tax Mismatch ₹** separated cleanly.
  - Click **`Re-Verify (Olostep/CBIC)`** to show **dated citation provenance** (`doc_id`, `effective_from`, `source_tier`, `content_hash`).

### `1:25 – 2:00` | 8-Stage Recovery Realization & Expansion Proof
- Open **`Debit Notes & Credit Recovery`**:
  - Show the stage bar (`Validated -> Submitted -> Accepted -> CN Issued -> Cash Realized & Fee Earned`).
  - Click **`Process Vendor Reply`** with Hinglish Credit Note (`CN-2026-8842`) -> highlight **Credit Note Issued = ₹7,697.90** while **Cash Realized & Firm Fee Earned stay ₹0.00** (document $\neq$ cash!).
  - Click **`Reconcile Settlement & Earn Fee`** (`NEFT-SETTLE-2026-11`) -> watch **Cash Realized = ₹7,697.90** and **Firm Fee Earned (20%) = ₹1,539.58** unlock live!
- Close on **`Engine & Proof`** showing the unseen paraphrased template (`divisor=4500`, pre/post `2025-09-22` GST, `₹0.00` MAE) + **`Adversarial Abstain`** (`10` missing-Annexure lines safely output `UNABLE_TO_ESTABLISH` with `0` false claims) + **`Procurement Expansion (300 POs)`** button.
