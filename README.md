# ClauseAudit — Autonomous Contract-to-Code Forensic Cost-Recovery Firm

> **Built for Homingo Hackathon Edition 01 — Problem Statements A2 (*"The full-stack AI firm"*) & B1 (*"Replace a department, not a task"*)**

**ClauseAudit** is an AI-native vendor audit & cost-recovery firm for Indian D2C brands and mid-market manufacturers. Instead of feeding raw CSV invoices into an LLM prompt every billing cycle, ClauseAudit compiles signed Rate Contract PDFs **once** into clause-cited pricing ASTs + verified Python auditors, proves mathematical invariants in a verification sandbox, executes across **1,200+ billing lines in ~35 ms with zero arithmetic drift**, drafts English/Hinglish Debit Notes, and reconciles vendor Credit Note replies on a **20% contingency fee model**.

---

## Why Contract-to-Code?

Most invoice-auditing tools either wrap spreadsheet VLOOKUPs or shove CSV rows into an LLM context window—causing silent rounding errors, percentage-chain hallucinations, and linear token costs as shipment volume scales.

```mermaid
flowchart LR
    PDF["Signed Rate Contract PDF"] --> C["Contract Compiler<br/>(Claude Tool-Use / Deterministic AST)"]
    C --> V["RAME Safety Verifier<br/>(CBIC GST, Divisor Bounds, Monotonic Slabs)"]
    V -->|All Invariants Passed| PY["Generated Python Auditor<br/>(Cached by SHA-256)"]
    CSV["Monthly Billing CSV<br/>(1,200+ AWBs / POs)"] --> PY
    PY --> F["Forensic Overcharge Ledger<br/>(Clause + Math Proof per Line)"]
    F --> O["Olostep Statutory Grounding<br/>(CBIC SAC/HSN · India Post · PPAC)"]
    F --> D["Itemized Debit Note Pack<br/>(5-Sheet CA Excel · Email · Hinglish WhatsApp · n8n)"]
    D --> W["Vendor Reply Webhook<br/>(CN Extraction & 20% Contingency Ledger)"]
```

---

## Measured Benchmarks (Reproducible via `scripts/evaluate.py`)

Evaluated on synthetic Indian D2C freight (`freight_pack`), industrial packaging/steel procurement (`supply_pack`), and **10 held-out 1,000-line monthly cycles** (`seeds 101–110`, **10,050 records** total):

| Dataset / Benchmark | Records | Exceptions Caught | False Alarms | Status Accuracy | Rupee Recall | Audit Latency | Invariants Verified |
|---|---:|---:|---:|---:|---:|---:|---:|
| **3PL Freight Rate Audit** (`freight_pack`) | 1,206 | 114 / 114 | 0 | **100.0%** | **100.0%** (₹7,685.35) | ~35–38 ms | 5 / 5 |
| **Raw Material PO Audit** (`supply_pack`) | 300 | 11 / 11 | 0 | **100.0%** | **100.0%** (₹6,048.95) | ~4–7 ms | 4 / 4 |
| **Held-Out 10-Month Suite** (`seeds 101–110`) | 10,050 | 950 / 950 | 0 | **100.0%** | **100.0%** (₹66,934.52) | **~31.4 ms / 1k rows** | 5 / 5 |

### Compiled-Code vs. Direct-LLM Context Comparison
- **Compiled Code Engine (measured):** One-time contract AST compilation (~1,400 tokens once per contract), **0 LLM tokens per billing row**, `~31.4 ms` per 1,000 lines, zero arithmetic drift.
- **Naive Direct-LLM Context Baseline (analytical serialization estimate at ~4 bytes/token):** Re-sending 1,206 CSV rows + contract text consumes **~33,393 input tokens per run** ($O(N)$ scaling) with non-zero decimal/slab arithmetic error risk.

---

## What It Catches Out of the Box

### 1. 3PL Logistics & Courier Contracts (`freight_3pl`)
- **Volumetric Divisor Inflation:** Charging `L×B×H / 4000` instead of contracted `L×B×H / 5000`
- **Zone & Weight-Slab Overbilling:** Zone misclassification or rounding beyond contracted `0.5 kg` slabs
- **Fake ODA Surcharges:** Charging ₹650 Out-of-Delivery-Area fees on contract-exempt Tier-1 Metro pincodes (`11`, `40`, `56`, `60`, `70`, `50`, `38`, `302`)
- **RTO Multiplier Breaches:** Billing `100%` of forward freight instead of contracted `50%` Return-to-Origin cap
- **GST Slab Overbilling:** Charging `12%` instead of `5%` GTA forward-rate under CBIC SAC `996511`
- **Fuel Index Cap Breaches & Duplicate AWBs**

### 2. Raw-Material & Packaging Procurement (`supply_material`)
- **Base SKU Unit-Rate Creep:** Overbilling above contracted ₹/unit for corrugated cartons (`HSN 4819`), CR steel (`HSN 7209`), and stretch film (`HSN 3920`)
- **Missed Trade Schemes:** Omitting contracted `Buy 10 Get 1 Free` free-goods deductions
- **Volume Rebate Omissions:** Missing monthly `4%` (`>= 5,000 units`) and `7%` (`>= 12,000 units`) rebates
- **Uncontracted Freight Charges** on invoices exceeding the ₹50,000 freight-free threshold

---

## Quickstart (Local)

```bash
# 1. Backend & Synthetic Datasets
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python scripts/generate_contracts.py
python scripts/evaluate.py

# 2. Frontend React PWA Build
cd frontend
npm install
npm run build
cd ..

# 3. Run API + UI on http://127.0.0.1:8000
uvicorn api:app --host 127.0.0.1 --port 8000
```

Run tests & coverage:
```bash
pytest -v --cov=clauseaudit
```

Run Native MCP Server (for Claude Desktop / MCP clients):
```bash
python mcp_server.py
```

### Optional Live API Keys
ClauseAudit runs **100% deterministically offline** with zero keys needed. Supply keys via environment variables or the in-app **Engine & Proof** drawer for live LLM extraction & web verification:
- `ANTHROPIC_API_KEY` (`claude-haiku-5-5` via `LEDGERMIND_MODEL`) — live structured tool-use contract AST extraction + agentic dispute notes
- `OLOSTEP_API_KEY` — live statutory search across `cbic-gst.gov.in`, `indiapost.gov.in`, and `ppac.gov.in`

---

## Project Architecture

```text
clauseaudit/
├── api.py                        # FastAPI REST/webhook server + no-store PWA static host
├── mcp_server.py                 # Native MCPServer exposing 4 audit & dispute tools
├── clauseaudit/
│   ├── ast_schema.py             # Typed ContractRuleAST & ClauseRef schema
│   ├── compiler.py               # PDF parser, Anthropic tool-use + deterministic compiler, Python codegen
│   ├── verifier.py               # RAME-inspired invariant checker (GST slabs, bounds, monotonicity)
│   ├── auditor.py                # Deterministic sub-50ms billing engine (freight + supply contracts)
│   ├── cbic_verify.py            # Olostep statutory lookup + curated CBIC/India Post/PPAC cache
│   ├── agent.py                  # Tool-calling finding investigator + proof trace builder
│   ├── disputes.py               # Grouped Debit Note composer + English/Hinglish Credit Note parser
│   ├── pipeline.py               # End-to-end run orchestrator + 5-sheet CA Excel (.xlsx) generator
│   └── store.py                  # SQLite WAL store (idempotency, SHA-256 contract cache, traces)
├── frontend/                     # React 19 + TypeScript + Tailwind v4 + Vite PWA
├── scripts/
│   ├── generate_contracts.py     # ReportLab PDF + billing CSV + ground-truth pack generator
│   └── evaluate.py               # Held-out 10,050-row evaluator + benchmark_summary.json
├── tests/test_clauseaudit.py     # End-to-end unit, invariant, FastAPI, Excel, and MCP test suite
├── workflows/clauseaudit_n8n.json# n8n webhook automation for Debit Note Slack/Email dispatch
├── docs/SUBMISSION_RUNBOOK.md    # Homingo checklist + 2-minute judge demo script
├── Dockerfile                    # Multi-stage Node + Python production container
└── render.yaml                   # Render one-click Blueprint deployment
```

---

## AI Tools, Models & Open-Source Libraries Used (Transparency Disclosure)
- **LLM & Search APIs (optional BYO/env):** Anthropic Python SDK (`anthropic`, default model `claude-haiku-5-5`), Olostep Python SDK (`olostep`)
- **Backend & Data:** Python 3.12, `fastapi`, `uvicorn`, `pydantic`, `httpx`, `pdfplumber`, `pypdfium2`, `reportlab`, `pandas`, `openpyxl`, SQLite3, Official `mcp` SDK (`MCPServer`)
- **Frontend:** React 19, TypeScript, Vite 8, Tailwind CSS v4, `lucide-react`, `vite-plugin-pwa`
- **Workflow Automation:** n8n (`workflows/clauseaudit_n8n.json`)

## Data Privacy & Honest Scope
- **Zero Real PII:** All included rate contract PDFs, shipment AWBs, PO numbers, vendor contacts, and GSTINs under `data/` are 100% synthetic data generated by `scripts/generate_contracts.py` for benchmark reproducibility.
- **Deterministic Offline Guarantee vs Live Mode:** When `ANTHROPIC_API_KEY` or `OLOSTEP_API_KEY` is omitted, ClauseAudit uses its deterministic contract AST parser, local CBIC/India Post/PPAC reference cache, and rule-based Hinglish reply parser so judges can verify exact behavior offline; arbitrary unseen contract templates benefit from enabling live Claude AST extraction.
