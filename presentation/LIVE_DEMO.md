# ClauseAudit v2.1 — Live Demo Operator Runbook

## 1. Pre-Demo Environment & Clean Reset
Start from the repository root (`clauseaudit/`):

```powershell
# Optional security env vars (omit for local open demo; set both for auth-enforced staging):
# $env:CLAUSEAUDIT_API_TOKEN = "demo-secret-token"
# $env:CLAUSEAUDIT_TENANT_TOKENS = "vedic-naturals:tok-vedic"

.\.venv\Scripts\python.exe -m uvicorn api:app --host 127.0.0.1 --port 8000
```

- Open `http://127.0.0.1:8000` in Microsoft Edge/Chrome in a fresh Incognito/InPrivate window (avoids stale service worker caches from prior builds).
- Before judges walk up: navigate to **Audit Workspace** -> click **Reset Demo Runs** (calls `POST /v1/demo/reset` and regenerates a clean synthetic run without partial CN events).
- Verify top header shows **`DEMO MODE · SYNTHETIC DATA`** and client selector shows **`Vedic Naturals D2C Pvt Ltd`**.

---

## 2. Primary Live Click Sequence (~2m 30s)

1. **[0:00–0:20] Overview (`Overview` tab)**
   - Point out top-left **`DEMO MODE · SYNTHETIC DATA`** banner (live client uploads are strictly separated in DB & UI).
   - Point to verified baseline metrics: **`₹2,60,055.93`** billed across **`1,206`** consignments, **`₹7,697.66`** (`114` lines, `2.96%`) confirmed overbilling, **`₹7,595.71`** disputed pool, **`0`** abstained lines, and **`10/10 Checks`** Verifier Gate.
   - Optional quick hook: click **Start Guided Demo** in bottom-left sidebar for 3 seconds to show the 9-step walkthrough strip, then close with `X`.

2. **[0:20–0:55] Contracts & Rulebook (`Contracts & Rulebook` tab)**
   - Show **`10/10 Verification Checks Passed`**, highlighting **`2.1-strict-dsl-no-exec`** (no dynamic `exec()`), **Prompt injection guard**, and **CBIC service classification & date compliance**.
   - Scroll slightly to the 6 **Compiled Rule IR** cards (`ZONE_001`..`GST_006`), pointing out clause ID, page number, effective term, `98%` confidence, and that ambiguous/missing rules pause as `PENDING_APPROVAL` instead of guessing defaults.
   - Toggle **View Read-Only Rule Spec** briefly if a technical judge asks to see what compiles.

3. **[0:55–1:30] Findings & Evidence (`Findings & Evidence` tab)**
   - Keep scope on **Discrepancies (114)** sorted by **Highest Overcharge**.
   - Click the first **Bogus ODA on Metro Pincode** row (e.g., `SH700013` or `SH700211`, `+₹157.50`).
   - Show the right-hand forensic evidence drawer: **Commercial Error** vs **Statutory Tax Error**, exact formula calculation trace, verbatim contract quote (`Clause 5.3 · Page 2`), **Approve Dispute / Escalate / Waive** buttons, and **Verify Evidence** button (dated CBIC notification citation + explicit non-binding separation for postal discovery).

4. **[1:30–2:10] Disputes & Recovery (`Disputes & Recovery` tab)**
   - Show the **12-Stage Recovery Lifecycle** bar (`1. Detected` through `12. Reversed`) and the 8-box balance ledger separating **Claimed (`₹7,595.71`)**, **Accepted**, **CN Issued**, **CN Utilized**, **Cash Refund**, **Realized Total**, **Outstanding**, and **Fee Earned / Paid**.
   - Enter a partial Credit Note event live to prove conservation/cap rules:
     - Event Type: `Credit Note Issued (Document Only)` | Ref: `CN-2026-441` | Amount: `3000` -> click **Append Ledger Event** -> point out **CN Issued = ₹3,000.00**, **Realized Total stays ₹0.00**, **Fee Earned stays ₹0.00**.
     - Next, change Event Type to `Credit Note Utilized / Adjusted` | Ref: `ADJ-OCT-01` | Amount: `1500` -> click **Append Ledger Event** -> **Realized Total = ₹1,500.00**, **Outstanding = ₹6,095.71**, **Fee Earned = ₹300.00**.
   - Click **Export Evidence Excel (.xlsx)** to mention the 5-sheet CA workbook with formula neutralization.

5. **[2:10–2:30] Reports & Exports (`Reports & Exports` tab)**
   - Show the **Honest Benchmark Tiers (Synthetic vs Real Pilot)** table: 5 synthetic/held-out/paraphrase/adversarial suites side-by-side with the amber callout stating **`Real Pilot: 0 Invoices Evaluated (Pending)`**.

---

## 3. Alternate Timed Versions
- **Strict 90-Second Pitch Demo:** Skip Steps 1 Tour & 5 Reports scroll; follow `PITCH_90S.md` directly while cycling **Overview -> Rulebook (`10/10`) -> Findings (`SH700013`) -> Recovery (`CN_ISSUED` -> `CN_UTILIZED`)**.
- **5-Minute Deep-Dive (Technical / FinOps Judges):** Add Step 2b: switch to **Audit Workspace**, upload an adversarial PDF missing Annexure II or upload via Swagger `/docs`, show **`UNABLE_TO_ESTABLISH`** abstention in **Findings**, approve `ODA_005` in **Contracts & Rulebook**, and show deterministic re-audit updating findings immediately; finish in **Settings** highlighting `CLAUSEAUDIT_TENANT_TOKENS`, webhook SSRF guard, and non-wired ERP disclosure.

---

## 4. Backup Route, Failure Recovery & What NOT to Click
- **Backup Route:** If Wi-Fi, browser, or uvicorn stalls, play **`presentation/clauseaudit_demo.mp4`** (`1920x1080`) or walk through **`presentation/ClauseAudit_Deck.pptx`** and **`presentation/screenshots/01_overview.png`..`08_settings.png`**.
- **Recovery Steps:** If ledger balance reaches full realization mid-Q&A and you want to re-demonstrate partial CNs, open **Audit Workspace -> Reset Demo Runs** (resets synthetic state in <1s without touching live runs).
- **What NOT to Click Live During Timed Pitch:**
  - Do NOT enable **Live LLM Extractor** unless `ANTHROPIC_API_KEY` is pre-tested on venue Wi-Fi right before going on stage (adds 3–8s external network latency).
  - Do NOT type arbitrary internal IP webhooks (our SSRF validator intentionally rejects loopback/private IPs with HTTP `422` unless demonstrating SSRF defense deliberately).
  - Do NOT click `ERP / Tally / n8n` expecting live Tally push — explicitly explain it is an export/JSON template, not bi-directional ERP sync yet.
