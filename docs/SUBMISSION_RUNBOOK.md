# ClauseAudit — Homingo Edition 01 Submission & Demo Runbook

**Deadline:** Sunday, **Dec 6, 2026, 11:59 PM IST** (Submissions open Dec 4–6 and stay editable until deadline; shortlisting runs Dec 7–12).

---

## 1. Pre-Submission Checklist (`hackathon.homingo.co.in/me`)

- [ ] **Problem Statements Mapped:** Highlight **A2 ("The full-stack AI firm")** and **B1 ("Replace a department, not a task")** in your Homingo submission form.
- [ ] **GitHub Repository (Public):** Push this repository clean with zero private/real customer PII (`data/` contains only synthetic rate cards and fictitious GSTINs).
- [ ] **AI Tools & Libraries Disclosure:** Included explicitly in [`README.md`](../README.md) as required by Homingo rules.
- [ ] **Keploy Partner Verify:** Star the Keploy repo and verify on your `/me` profile if claiming Keploy partner eligibility.
- [ ] **Olostep Partner Credits:** Redeem `HMNG5KL` (`OLOSTEP_API_KEY`) if adding live CBIC/India Post scraping in production (`render.yaml`).
- [ ] **n8n Partner Coupon Note:** Press **"Get Coupon" ONCE** if redeeming — do not double-click.
- [ ] **Optional Live Deployment:** Deploy `render.yaml` on Render (Singapore region, Docker runtime) or record from `http://127.0.0.1:8000`.
- [ ] **2-Minute Unlisted Demo Video:** Upload crisp 1080p screen recording to YouTube (Unlisted) or Loom before submitting.

---

## 2. Two-Minute Demo Script (Judges & Founders)

### `0:00 – 0:20` | The Thesis (Stop Building Wrappers)
> *"Indian D2C brands and mid-market manufacturers lose 2–4% of gross margin every month to 3PL courier overbilling and raw-material vendor rate slippage — fake ODA fees on Mumbai/Delhi metro pincodes, inflated L×B×H/4000 volumetric divisors, 12% vs 5% GTA GST errors, and missed 10+1 free schemes. Finance teams don't audit every line because auditing 1,200 AWBs manually takes days. Passing a CSV into an LLM fails too — LLMs hallucinate multi-slab freight math and cost tokens on every line."*
> *"ClauseAudit is an **autonomous Contract-to-Code Vendor Audit Firm** built on a **20% contingency fee**: zero upfront SaaS fee; we earn 20% only on Credit Notes recovered."*

### `0:20 – 0:55` | Signature Mechanism: Contract-to-Code + RAME Safety Verifier
- Show the **3PL Freight (1,206 AWBs)** run (`₹7,685.35` recoverable out of `₹260,409.49` billed — audited in ~35 ms).
- Click **`Compiled Rules (Contract-to-Code)`**:
  - Point to **Left (`Source PDF Clauses`)**: *Clause 2.1* (Zone rates), *Clause 3.2* (`L×B×H/5000`), *Clause 4.1* (`ODA excluded on 11/40/56 metro prefixes`), *Clause 5.1* (`SAC 996511 5% GST`).
  - Point to **Top Strip (`5/5 Safety Invariants Verified`)**: GST legality, monotonic zone pricing, volumetric divisor bounds — verified *before* touching a single rupee.
  - Point to **Right (`compiled_auditor_bluedart.py`)**: Compiled **once** into deterministic Python. Zero LLM calls during billing audit, zero arithmetic drift.

### `0:55 – 1:30` | Forensic Line Proof + Statutory Evidence + Partner Approval
- Switch to **`Overcharges & Proof (114)`**.
- Click a `Fake ODA on Metro Pincode` or `GST Slab Overbilling (12% vs 5%)` row.
- Show **Billed vs Contract Due vs Recoverable ₹** decomposition and exact verbatim clause quote.
- Click **`Verify Rule`** to pull statutory evidence (CBIC Notification 11/2017-CT(R) SAC 996511 / India Post Metro prefix 40 Mumbai) via Olostep/reference cache.
- Click **`Approve Dispute`** (`APPROVED_DISPUTE`) to log human partner sign-off in SQLite audit traces.

### `1:30 – 2:00` | Closed-Loop Credit Note Recovery & Multi-Vertical Generalization
- Switch to **`Debit Notes & Credit Recovery`**:
  - Show the `80% Client Savings / 20% ClauseAudit Contingency` split and toggle **English Formal Email** ↔ **Hindi/Hinglish WhatsApp Draft**.
  - Click **`Preset: Hinglish Credit Note`** (`"CN-2026-8842 issue kar diya hai for Rs 7685.35..."`) and hit **`Process Vendor Reply`** -> watch **`Credit Note Recovered ₹`** and **`Earned Firm Fee (20%)`** jump to **₹7,685.35 / ₹1,537.07** live!
  - Point out **`Download 5-Sheet CA Excel (.xlsx)`** ready for Tally/CA journal voucher import.
- Finish by clicking **`Raw Material (300 POs)`** (`Bharat Precision Auto`) to show the exact same engine generalizing to manufacturing BOM contracts (SKU rate hikes, missed `Buy 10 Get 1 Free` schemes, monthly volume rebate omissions, unagreed freight charges) + open **`Engine & Proof`** showing **10,050 held-out billing lines at 100.0% accuracy & 0 false alarms**.
