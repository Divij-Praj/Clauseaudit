# ClauseAudit — Autonomous Rule-IR Logistics & Freight Cost-Recovery Firm

> **Built for Homingo Hackathon Edition 01 — Problem Statements A2 (*"The full-stack AI firm"*) & B1 (*"Replace a department, not a task"*)**

**ClauseAudit** is an AI-native freight & logistics billing recovery firm (with raw-material procurement as a validated expansion vertical) for Indian D2C brands and mid-market enterprises. Rather than executing untrusted code or stuffing CSVs into LLM context windows, ClauseAudit compiles signed rate contracts **once** into an **inspectable Rule Intermediate Representation (`RuleIR`)**, pauses ambiguous clauses in `PENDING_APPROVAL`, verifies statutory CBIC tax rules separately from commercial rates (`gst_engine.py`), executes deterministically via whitelisted Python logic (**zero `eval()` / `exec()`**), and tracks **8-stage Credit Note utilization & cash realization**.

---

## Core Architecture (Interpretation -> Rule IR -> Approval -> Deterministic Execution)

```mermaid
flowchart LR
    PDF["Signed Rate Contract PDF"] --> IR["Rule IR Extraction<br/>(Clause ID · Page · Effective Date · Confidence)"]
    IR --> GATE{"Ambiguous / Missing Annexure?"}
    GATE -->|Confidence Low| PAUSE["PENDING_APPROVAL Gate<br/>(Abstain: UNABLE_TO_ESTABLISH)"]
    GATE -->|Verified| VAL["Invariant & Statutory Verifier<br/>(Zero eval/exec · CBIC SAC 996511 vs 996812)"]
    PAUSE -->|Human Partner Approved| VAL
    VAL --> EXEC["Deterministic Auditor Engine<br/>(Commercial vs Date-Aware GST Overcharges)"]
    EXEC --> PROV["Dated Provenance Grounding<br/>(CBIC 2025-09-22 · India Post · PPAC)"]
    PROV --> REC["8-Stage Recovery Realization Ledger<br/>(CN_ISSUED != CASH_REALIZED -> FEE_EARNED)"]
```

---

## Key Reliability Guarantees Built In

1. **Date-Aware Indian CBIC GST Engine (`clauseaudit/gst_engine.py`):**
   - Strictly separates **Commercial Overcharges** from **Statutory Tax Discrepancies**.
   - Models **56th GST Council Next-Gen GST Reform w.e.f. `2025-09-22`** (`CGST Sec. 14` Time of Supply): pre-`2025-09-22` GTA forward-charge allows `5%` / `12%`, whereas post-`2025-09-22` GTA (`SAC 996511`) discontinues `12%` (`5%` without ITC vs `18%` with ITC).
   - Enforces **Heading `9968` / `SAC 996812` Courier Services (`18%` GST mandatory)** — never lets contractual `5%` text trigger false claims against lawful `18%` courier invoices.
2. **Restricted Whitelisted Rule IR (`ast_version: 2.0-ir-whitelisted`) — Zero `exec()`:**
   - Untrusted contract PDFs NEVER execute dynamically generated Python (`eval`/`exec` prohibited). Python code views (`auditable_spec_*.py`) are generated solely as read-only inspection artifacts of typed `RuleIR` parameters.
3. **Explicit `"UNABLE_TO_ESTABLISH"` Abstain Path:**
   - Clauses referencing unattached Annexures (e.g. *"subject to Annexure II"*) or lacking invoice dates pause in `PENDING_APPROVAL` and yield `UNABLE_TO_ESTABLISH` instead of guessing an overcharge—until approved via `POST /v1/runs/{run_id}/rules/{rule_id}/decision`.
4. **8-Stage Recovery Realization Ledger (`DETECTED -> ... -> CN_ISSUED -> CASH_REALIZED -> FEE_EARNED`):**
   - Issuing a Credit Note moves funds to **`CN_ISSUED` (`firm_contingency_earned = ₹0.00`)**. Firm 20% fee becomes payable **only after reconciling CN utilization** (`POST /v1/disputes/reconcile`).

---

## Multi-Suite Evaluation (`scripts/evaluate.py` -> `results/benchmark_summary.json`)

> **Honest Validation Scope:** All suites below evaluate synthetic contracts, paraphrased unseen templates, and adversarial edge cases with zero real PII. Next commercial milestone: a 3-month real D2C shipper + signed carrier contract pilot with independent CA sign-off.

| Evaluation Suite | Records | Precision | Recall | FPR | Monetary MAE | Notes |
|---|---:|---:|---:|---:|---:|---|
| **GTA Road Freight (`freight_pack`)** | 1,206 | 100.0% | 100.0% | 0.0% | ₹0.00 | 8/8 invariants · 114 breaches (₹7,697.90) · 41.7 ms |
| **Supply Procurement Expansion (`supply_pack`)** | 300 | 100.0% | 100.0% | 0.0% | ₹0.00 | 7/7 invariants · 11 breaches (₹6,048.95) · 7.2 ms |
| **10-Month Held-Out GTA Suite (`seeds 101–110`)** | 10,050 | 100.0% | 100.0% | 0.0% | — | 950/950 caught (₹66,386.24) · 41.8 ms / 1k rows |
| **Unseen Paraphrased Template + Sept 22, 2025 GST Split** | 250 | 100.0% | 100.0% | 0.0% | ₹0.00 | 100% IR extraction accuracy (`divisor=4500`, `fuel=16%`, `±₹0.35` jitter) |
| **Adversarial Courier `996812` Override & Missing Annex Abstain** | 40 | 100.0% | 100.0% | 0.0% | ₹0.00 | **10/10** ambiguous Annexure II rows cleanly abstained (`UNABLE_TO_ESTABLISH`), `0` false GST claims on `18%` courier |

---

## Quickstart & Testing

```powershell
# Backend + Multi-Suite Evaluation
python scripts/generate_contracts.py
python scripts/evaluate.py
pytest -v --cov=clauseaudit

# Frontend Production Build
cd frontend && npm.cmd run build && cd ..

# Launch App at http://127.0.0.1:8010
uvicorn api:app --host 127.0.0.1 --port 8010
```

### AI Tools & Libraries Disclosure
- **Models & Search (optional BYO/env):** Anthropic `claude-haiku-5-5` (`anthropic`), Olostep (`olostep`)
- **Backend & Frontend:** Python 3.12, FastAPI, Uvicorn, Pydantic, pdfplumber, ReportLab, Pandas, OpenPyXL, SQLite3 WAL, Official `mcp` SDK (`MCPServer`), React 19, TypeScript, Tailwind CSS v4, Vite PWA, n8n workflow webhook ([workflows/clauseaudit_n8n.json](workflows/clauseaudit_n8n.json)).
