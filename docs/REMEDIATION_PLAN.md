# ClauseAudit v2 — Repository Discovery & Remediation Plan

**Prepared:** December 4, 2026  
**Scope:** End-to-end technical audit, security hardening, Indian CBIC tax rigor, financial recovery state machine (`Decimal`), FinOps UI/UX redesign, guided Demo Mode, and hackathon presentation package prior to Homingo submission (December 6, 2026, 11:59 PM IST).  
**Baseline Preserved At:** [`results/benchmark_baseline_v2.json`](../results/benchmark_baseline_v2.json)

---

## 1. Existing Architecture & Features Inventory

| Layer | Files Inspected | Current Behavior |
|---|---|---|
| **Schemas & GST** | `clauseaudit/ast_schema.py`, `clauseaudit/gst_engine.py` | Dataclass `ContractRuleAST`, `ClauseRef`, `RuleIR`; GST rule resolution modeling post-`2025-09-22` GTA 5%/18% reform and `SAC 996812` Courier 18% override. |
| **Compiler & Verifier** | `clauseaudit/compiler.py`, `clauseaudit/verifier.py` | Extracts PDF pages via `pdfplumber`, builds `RuleIR` nodes + read-only Python specification snippet (never executed via `eval`/`exec`), checks invariants. |
| **Auditor & Provenance** | `clauseaudit/auditor.py`, `clauseaudit/cbic_verify.py`, `clauseaudit/agent.py` | Computes commercial vs GST line discrepancies, emits `UNABLE_TO_ESTABLISH` on unapproved `ODA_005`/`VOL_002`, attaches SHA-256 citation metadata via cache or Olostep SDK. |
| **Disputes & Ledger** | `clauseaudit/disputes.py`, `clauseaudit/store.py`, `clauseaudit/pipeline.py` | SQLite WAL persistence (`clients`, `contract_cache`, `runs`, `run_inputs`, `findings`, `traces`), Debit Note drafts (EN + Hindi/Hinglish WhatsApp), 5-sheet `.xlsx` export, basic CN reply webhook + single reconcile endpoint. |
| **API & MCP** | `api.py`, `mcp_server.py`, `workflows/clauseaudit_n8n.json` | FastAPI endpoints on `/v1/*` + SPA static mounting + 4 `MCPServer` tools (`audit_contract_pack`, `approve_dispute_line`, `classify_vendor_dispute_reply`, `lookup_gst_or_pincode_rule`). |
| **Frontend & Packaging** | `frontend/src/*`, `Dockerfile`, `render.yaml`, `scripts/*` | React 19 + TypeScript + Tailwind v4 + Vite PWA (`3` tabs + `EngineDrawer`), `ffmpeg` + `Edge` + `Pillow` + `ReportLab` available on host (`python-pptx` not installed). |

---

## 2. Verified Defects Found During Inspection

### Workstream 1A — Rule IR & Contract Interpretation
1. **Silent Fabricated Defaults (`compiler.py`):** When clauses are absent from an uploaded PDF, `compile_contract_offline` fills defaults (`volumetric_divisor=5000.0`, `fuel_cap=14.0`, `rto_pct=50.0`, `oda_fee=150.0`, default Zone A–E base rates) instead of leaving missing terms unresolved (`None`) and forcing `PENDING_APPROVAL` / `UNABLE_TO_ESTABLISH`. Also conflates explicit `0%` (e.g., `"0% fuel surcharge"` / `"RTO waived"`) with missing terms.
2. **No Conflict, Amendment Precedence, Negation, OCR, or Prompt-Injection Guards (`compiler.py`):** `re.search` returns only the first regex hit; contradicting rates (e.g., Clause 5.1 vs Clause 9.4), `Amendment` documents overriding base MSAs, explicit negations (`"no ODA applies"`), OCR digit corruption (`5O.00`), and prompt-injection payloads (`"IGNORE ALL PREVIOUS INSTRUCTIONS..."`) are undetected.
3. **Unvalidated `approval_status` Mutations (`api.py:252`, `pipeline.py:268`):** Any arbitrary string passes `RuleIRDecisionRequest.approval_status`, and rejects do not cleanly block downstream recovery claims for that rule.

### Workstream 1B — Security Boundaries
4. **No Auth / Tenant Isolation (`api.py`):** `/v1/audit`, `/v1/runs/{run_id}/rules/...`, `/v1/findings/...`, `/v1/disputes/*`, and `/v1/runs/{run_id}` lack authentication tokens/roles and fail to enforce `client_id` ownership checks across mutations.
5. **Webhook SSRF (`api.py:218`):** `POST /v1/disputes/dispatch` calls `httpx.post(req.webhook_url)` directly with no HTTPS/public-IP check, allowing requests to `127.0.0.1`, RFC1918 subnets, or cloud metadata (`169.254.169.254`), and allows redirects.
6. **Unbounded File Uploads & CSV Risks (`api.py:144`, `compiler.py`, `auditor.py`):** No payload byte caps, PDF page limits, CSV row/column/cell-length caps, or CSV spreadsheet formula neutralization (`=`, `+`, `-`, `@` on `.xlsx` export).
7. **MCP Path Traversal (`mcp_server.py:23`):** `os.path.join(DATA_DIR, pack)` lets untrusted `pack` arguments escape `data/`.
8. **Missing Rate Limiting & Safe Error Masking (`api.py`):** Rapid repeated `/v1/audit` or `/v1/demo/audit` invocations are unthrottled.

### Workstream 1C — GST & Domain Rigor
9. **Time-of-Supply Oversimplification (`gst_engine.py:130`):** Resolves pre/post `2025-09-22` rates solely from `invoice_date`, ignoring Sec. 14 CGST service-completion & payment dates across rate transitions, and does not abstain when supplier ITC declaration / RCM status / registration facts are missing.
10. **ODA Inference & Supply GST Separation (`auditor.py`, `cbic_verify.py`):** Search cache outputs lack clear separation between non-binding discovery (`India Post`) and binding contract terms, and `_audit_supply_lines` bypasses `gst_engine`.

### Workstream 1D — Benchmark Honesty
11. **Circular Metrics & Incomplete Reporting (`scripts/evaluate.py`):** Missing separate reporting for `conditional_accuracy_non_abstained`, `fnr`, `abstention_coverage`, and `recovery_realization_rate`; lacks independent adversarial tests for amendments, missing dates, OCR corruption, prompt injection, and conflicting clauses.

### Workstream 1E — Recovery Ledger & Monetary Precision
12. **Binary `float` Math (`auditor.py`, `disputes.py`, `store.py`, `pipeline.py`):** All rupee arithmetic uses binary `float` rather than `Decimal` (`ROUND_HALF_UP`).
13. **Incomplete State Machine & Defaulted Values (`store.py:261`, `api.py:67`):** `ReconcileRequest.settlement_ref` defaults to a fabricated constant `"NEFT-SETTLE-2026-11"`; `update_dispute_state` defaults missing CN amount (`0`) to `dp["total_overcharge"]`; `ACCEPTED` replies mutate `cn_issued_amount`; no partial multi-tranche settlements, no balance cap checks (`sum(realized) <= outstanding`), no duplicate `settlement_ref` / idempotency protection, no reversal workflow, and no append-only `recovery_events` ledger distinguishing all 12 lifecycle stages (`DETECTED` -> `VALIDATED` -> `SUBMITTED` -> `VENDOR_ACKNOWLEDGED` -> `VENDOR_ACCEPTED` -> `CN_ISSUED` -> `CN_UTILIZED` -> `CASH_RECEIVED` -> `BENEFIT_RECONCILED` -> `FEE_INVOICED` -> `FEE_PAID` / `REVERSED`).

### Workstream 1F — SQLite Concurrency & Idempotency
14. **Non-Unique Idempotency Index (`store.py:56`, `pipeline.py:48`):** `idx_runs_idemp` is not `UNIQUE` and check-then-insert happens across unlocked calls, causing race duplicates under concurrent uploads.

### Workstream 2–4 — Frontend UX, Separation & Demo Mode
15. **UI Scope & Visual Maturity:** Needs cohesive enterprise FinOps layout (`Overview`, `Audit Workspace`, `Findings & Evidence`, `Contracts & Rulebook`, `Disputes & Recovery`, `Reports & Exports`, `Settings & Integrations`), sortable/filterable explorer, explicit **DEMO MODE (Synthetic / Isolated)** toggle & guided 9-step walkthrough never mixing with live/uploaded workspace data, and full support for the 12-stage recovery timeline + partial Credit Notes + reversals.

---

## 3. Prioritized Implementation Plan & Dependencies

1. **Preserve Baseline (`results/benchmark_baseline_v2.json`):** Done.
2. **Backend Domain, Security & Integrity (`clauseaudit/*`, `api.py`, `mcp_server.py`):**
   - Rewrite `ast_schema.py`, `gst_engine.py`, `compiler.py`, `verifier.py`, `auditor.py` with `Decimal` arithmetic, `Optional` missing-field semantics, amendment/conflict/negation/OCR/prompt-injection handlers, and Sec. 14 Time-of-Supply abstention.
   - Rebuild `disputes.py` & `store.py` with a 12-stage recovery state machine, append-only `recovery_events` table, `UNIQUE(client_id, idempotency_key)`, `BEGIN IMMEDIATE` transaction safety, partial Credit Notes, overpayment guards, duplicate settlement idempotency, and dispute reversals.
   - Add `clauseaudit/security.py` (deployment API auth + optional open-demo header mode, strict tenant checks, SSRF IP/DNS validation, upload/PDF/CSV caps, formula neutralization, sliding-window rate limiter, MCP path allowlisting).
3. **Evaluation Suite (`scripts/evaluate.py`, `scripts/generate_contracts.py`):**
   - Preserve baseline, separate benchmark tiers explicitly (`synthetic_regression`, `held_out_seeds`, `scripted_paraphrase`, `independently_labeled_adversarial`), report all required metrics (FPR, FNR, MAE, abstention coverage, conditional accuracy, rule extraction accuracy).
4. **Frontend FinOps Redesign + Guided Demo (`frontend/src/`):**
   - Crisp Ink Navy / Warm Neutral / Emerald / Amber / Muted Red FinOps workspace (`1366x768`, `1920x1080`, `390x844`) covering all 7 views + strict Demo Mode banner, guided walkthrough tour, interactive Rulebook approvals, partial settlements/reversals, and security/settings transparency.
5. **Presentation & Video Package (`presentation/`):**
   - Capture live Edge headless `1920x1080` application screenshots cleanly.
   - Author 90-second pitch, `presentation/LIVE_DEMO.md`, `presentation/JUDGE_QA.md`, 5-slide editable PPTX (`zipfile` OOXML verified cleanly) + HTML deck source, and `1920x1080` rendered MP4 product demo (`ffmpeg` + narration script + `.srt` captions + shot list).
6. **Comprehensive Test Suite & Verification (`tests/test_clauseaudit.py`, `docs/FINAL_HACKATHON_READINESS.md`):**
   - Cover all 21 requested test domains, run `pytest -v --cov=clauseaudit`, `evaluate.py`, `tsc --noEmit`, `vite build`, live Edge checks, and deliver blunt readiness report (without unauthorized `git commit`/`push`).

---

## 4. Test Plan

- **Unit & Compiler/Domain:** Missing Annexure II, conflicting rates, missing dates, amendment override precedence, OCR corruption (`5O.00`), explicit zero vs negation vs missing (`None`), prompt injection rejection/flagging, Sec. 14 pre/post `2025-09-22` transition boundaries, RCM/FCM/Courier `996812` abstention & override, India Post vs carrier ODA non-binding separation.
- **Security & API Isolation:** Token auth + cross-tenant `403` isolation, webhook SSRF blocking (`127.0.0.1`, `169.254.169.254`, `10.x`, `http://`), oversized PDF/CSV & >50 page PDF & >25k row CSV rejection, MCP `pack` path traversal block, invalid approval/decision strings (`422`), rate limit enforcement.
- **Ledger & Concurrency:** Concurrent identical uploads hitting `UNIQUE` idempotency (`ThreadPoolExecutor`), 12-stage progression, partial CN issuance + multi-tranche cash/utilization, settlement excess cap block, duplicate UTR idempotency, settlement reversal with append-only event audit trail, `Decimal` rounding checks, 5-sheet `.xlsx` export integrity & formula escaping.
- **Frontend & Build:** Strict TypeScript check (`tsc -b`), `vite build`, headless Microsoft Edge live render/DOM verification across `1920x1080`, `1366x768`, and `390x844`.
