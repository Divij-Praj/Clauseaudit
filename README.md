<div align="center">

# ClauseAudit `v2.1`

### Compile Commercial Contracts into Deterministic Rules Once. Audit Invoices at Scale Without LLM Guesswork.

**End-to-End B2B Freight & Procurement Billing Audit + 12-Stage Cost-Recovery Engine for Indian D2C & Mid-Market Enterprises**

*Built for **Homingo Hackathon Edition 01** · Aligned with **A2 (The full-stack AI firm)** & **B1 (Replace a department, not a task)***

![Python 3.12](https://img.shields.io/badge/Python-3.12-183320?style=flat-square&logo=python&logoColor=82C695)
![FastAPI](https://img.shields.io/badge/FastAPI-Backend-183320?style=flat-square&logo=fastapi&logoColor=82C695)
![React 19](https://img.shields.io/badge/React_19-TypeScript-183320?style=flat-square&logo=react&logoColor=82C695)
![Rule IR](https://img.shields.io/badge/Rule_IR-2.1_Zero_Exec-1F4D3F?style=flat-square)
![Audit Speed](https://img.shields.io/badge/Audit_Speed-~71ms%2F1k_rows-1F4D3F?style=flat-square)
![MCP Server](https://img.shields.io/badge/MCP-4_Tools-183320?style=flat-square)
![Synthetic Data](https://img.shields.io/badge/Data-100%25_Synthetic_%7C_Zero_PII-183320?style=flat-square)

[**Problem Statement Fit**](#homingo-edition-01-alignment) · [**Architecture**](#architecture) · [**Product Walkthrough**](#product-walkthrough) · [**Safety & Security**](#reliability--security-guarantees) · [**Benchmarks**](#evaluation--honest-validation-scope) · [**Quickstart**](#quickstart)

</div>

---

## Homingo Edition 01 Alignment

ClauseAudit is built directly around Homingo's core thesis—**real systems on real operational bottlenecks, with people only on the decisions that require human judgment**:

- **Agents Track — `A2. The full-stack AI firm`:** Instead of selling another PDF-chat wrapper to accountants, ClauseAudit operates as an automated commercial recovery firm—ingesting contracts, verifying statutory GST rules via external lookup tools (`MCPServer` + CBIC verification), drafting vendor Debit Notes (English email & Hindi WhatsApp), classifying vendor replies, and accruing a 20% contingency fee **only after verified Credit Note utilization or cash realization**.
- **Automation Track — `B1. Replace a department, not a task`:** Takes over the entire freight-audit & recovery function end-to-end—from raw carrier rate cards and 1,000+ row AWB billing CSVs to formula-safe 5-sheet CA workbooks (`.xlsx`), n8n webhook dispatch, and a 12-stage append-only recovery ledger—pausing cleanly for human sign-off whenever a clause is missing, conflicting, or OCR-corrupted.

### How ClauseAudit Maps to the 5 Judging Criteria

| Homingo Criterion | What ClauseAudit Delivers |
| :--- | :--- |
| **01. Problem Fit & Impact** | Eliminates the 2–3% silent billing drift across Indian 3PL/GTA invoices (volumetric divisor inflation, bogus metro ODA fees, uncapped fuel surcharges, duplicate AWBs, and Courier vs. GTA GST errors). |
| **02. Technical Depth** | Compiles PDFs once into a schema-validated **Rule IR (`2.1-strict-dsl-no-exec`)**, executes exact `Decimal` math with **zero LLM calls per billing row**, decouples Indian CBIC / CGST Sec. 14 tax logic, and exposes 4 tools over `MCPServer` + an n8n workflow. |
| **03. Reliability & Evaluation** | Evaluated across 5 synthetic, held-out-seed, paraphrase, and adversarial suites (`11,846` rows total). Enforces `10/10` pre-execution invariant checks, explicit `PENDING_APPROVAL` / `UNABLE_TO_ESTABLISH` abstentions, tenant isolation, SSRF guards, and atomic SQLite idempotency. |
| **04. Product & Experience** | 7-view enterprise FinOps PWA (Overview, Audit Workspace, Findings & Evidence, Contracts & Rulebook, Disputes & Recovery, Reports & Exports, Settings) with an isolated 9-step Guided Demo Mode and verbatim clause/page provenance. |
| **05. Demo & Communication** | Working local/Docker build requiring zero paid API keys, 5-slide pitch deck (`presentation/ClauseAudit_Deck.pptx`), screen demo (`presentation/clauseaudit_demo.mp4`), and full benchmark disclosure (`results/benchmark_summary.json`). |

---

## Why Naive LLM Invoice Auditing Fails in Production

Sending raw rate cards and multi-thousand-row billing CSVs directly into LLM prompts breaks on real finance operations:

1. **Hallucinated missing terms:** LLMs silently assume defaults (e.g., `5000` volumetric divisor) when an annexure is missing instead of abstaining.
2. **Untrusted code execution & prompt injection:** Malicious instructions embedded inside vendor PDFs can hijack LLM-generated `eval()`/`exec()` audit scripts.
3. **Tax vs. contract conflation:** Prompt wrappers routinely misclassify statutory **Courier Services (`SAC 996812`, mandatory `18%` GST)** against **GTA Road Freight (`SAC 996511`, post-`2025-09-22` `5%` w/o ITC vs. `18%` w/ ITC / RCM)**, generating invalid tax claims that damage vendor relationships.
4. **Paper credit confused with cash:** Treating vendor acknowledgment or paper Credit Note issuance as realized cash inflates financial reporting and contingency fees.

---

## Architecture

ClauseAudit strictly separates **one-time contract compilation** from **deterministic `Decimal` invoice auditing**—with **zero `eval()` / `exec()`** and **zero LLM tokens per billing row**.

```mermaid
flowchart TD
    classDef dark fill:#183320,stroke:#82C695,stroke-width:1.6px,color:#E8F1EB
    classDef mid fill:#1F4D3F,stroke:#82C695,stroke-width:1.2px,color:#F0F7F2
    classDef gate fill:#2A3F32,stroke:#D9A441,stroke-width:1.8px,color:#FFF6E0
    classDef pause fill:#3A2E1B,stroke:#E6B450,stroke-width:1.5px,color:#FDE68A
    classDef accent fill:#14281D,stroke:#61A674,stroke-width:1.8px,color:#82C695

    subgraph S1["1 · UNTRUSTED INTAKE & HARDENED BOUNDARY"]
        A["Signed Rate Card PDF + Billing CSV<br/>10 MB cap · 50 PDF pages · 25k CSV rows · Prompt-Injection & OCR Scan"]:::dark
    end

    subgraph S2["2 · RULE IR COMPILATION & HUMAN AMBIGUITY GATE"]
        B["Rule IR v2.1 Compiler<br/>Extracts Typed Clauses · Verbatim Quotes · Effective Dates · Amendment Precedence"]:::mid
        C{"Missing Annexure,<br/>Conflict, or OCR Defect?"}:::gate
        D["PENDING_APPROVAL Pause<br/>Emits UNABLE_TO_ESTABLISH · Zero Silent Defaults"]:::pause
        E["Pre-Execution Invariant Gate<br/>10/10 Schema & Monotonic Checks · Zero eval/exec"]:::mid
    end

    subgraph S3["3 · DETERMINISTIC EXECUTION & STATUTORY TAX ISOLATION"]
        F["Decimal Billing Auditor<br/>Commercial Rate Drift · 0 LLM Calls/Row · ~71 ms / 1k Rows"]:::mid
        G["Indian CBIC GST Engine<br/>CGST Sec. 14 Time-of-Supply · SAC 996511 vs. 996812"]:::mid
        H["Forensic Evidence & Provenance<br/>Clause & Page Citations · CBIC Circulars · Non-Binding Postal Tags"]:::mid
    end

    subgraph S4["4 · FINOPS RECOVERY LEDGER & INTEGRATIONS"]
        I["12-Stage Append-Only SQLite Ledger (WAL)<br/>Detected -> Submitted -> CN Issued -> CN Utilized / Cash -> Realized Fee"]:::accent
        J["Outputs & Connectors<br/>Formula-Safe 5-Sheet .xlsx · EN/Hindi Drafts · SSRF-Safe Webhook · n8n · MCP Server"]:::dark
    end

    A --> B --> C
    C -- "Ambiguous / Tainted" --> D
    D -- "Human Approval API" --> E
    C -- "Verified" --> E
    E --> F
    E --> G
    F --> H
    G --> H
    H --> I --> J
```

---

## Product Walkthrough

<table>
  <tr>
    <td width="50%">
      <strong>1. Executive FinOps Overview</strong><br/>
      <sub>Discrepancy breakdown, 10/10 verifier gate status, recovery progress bar, and explicit <code>DEMO MODE</code> isolation.</sub><br/><br/>
      <img src="presentation/screenshots/01_overview.png" alt="ClauseAudit Overview" width="100%"/>
    </td>
    <td width="50%">
      <strong>2. Contracts & Inspectable Rulebook</strong><br/>
      <sub>Schema-validated Rule IR v2.1 nodes, pre-execution invariants, and human sign-off controls for ambiguous clauses.</sub><br/><br/>
      <img src="presentation/screenshots/05_rulebook.png" alt="Contracts and Rulebook" width="100%"/>
    </td>
  </tr>
  <tr>
    <td width="50%">
      <strong>3. Forensic Findings & Evidence Workbench</strong><br/>
      <sub>Line-level calculation trace pinned to exact contract clause and page quotes, splitting Commercial vs. Statutory GST errors.</sub><br/><br/>
      <img src="presentation/screenshots/04_findings.png" alt="Findings Workbench" width="100%"/>
    </td>
    <td width="50%">
      <strong>4. 12-Stage Recovery Ledger & Dispute Composer</strong><br/>
      <sub>Tracks partial Credit Notes, utilization tranches, reversals, and EN Email / Hindi WhatsApp dispute drafts.</sub><br/><br/>
      <img src="presentation/screenshots/06_recovery.png" alt="Disputes and Recovery Ledger" width="100%"/>
    </td>
  </tr>
</table>

---

## Reliability & Security Guarantees

| Layer | Implemented Control |
| :--- | :--- |
| **Safe Abstention (No Silent Defaults)** | Omitted contract terms remain `None` (never defaulted to `5000` divisor or `14%` fuel); explicit `"Nil"` / `"waived"` stays `0.0`. Missing annexures, equal-precedence conflicts, OCR corruption (`5O.00`), and PDF prompt injections pause in `PENDING_APPROVAL` and output `UNABLE_TO_ESTABLISH`. |
| **Indian CBIC GST & CGST Sec. 14** | `clauseaudit/gst_engine.py` enforces **SAC 996812 Courier (`18%`)** override, models the **Sept 22, 2025 GTA reform** (`5%` w/o ITC vs. `18%` w/ ITC / RCM), applies **CGST Section 14** 2-of-3 time-of-supply checks (abstaining when service/payment dates are absent), and tags India Post lookups as `NON_BINDING`. |
| **12-Stage Financial Ledger (`Decimal`)** | `clauseaudit/store.py` uses `Decimal` (`ROUND_HALF_UP`) over an append-only `recovery_events` ledger (`DETECTED` → `VALIDATED` → `SUBMITTED` → `VENDOR_ACKNOWLEDGED` → `VENDOR_ACCEPTED` → `CN_ISSUED` → `CN_UTILIZED` → `CASH_RECEIVED` → `BENEFIT_RECONCILED` → `FEE_INVOICED` → `FEE_PAID` / `REVERSED`), enforcing overpayment caps, duplicate UTR idempotency, reversals, and 20% fee recognition **strictly on realized benefit**. |
| **API, Tenant & MCP Hardening** | `clauseaudit/security.py` enforces optional API-token auth with per-tenant `HTTP 403` isolation, SQLite `WAL` + `BEGIN IMMEDIATE` atomic `UNIQUE(client_id, idempotency_key)` uploads, HTTPS public-host **SSRF webhook guards** (blocking loopback, RFC1918, and cloud metadata IPs), upload bounds (`10 MB`, `50` PDF pages, `25k` CSV rows), Excel formula neutralization (`=`, `+`, `-`, `@`), sliding-window rate limits, and `ALLOWED_PACKS` + `os.path.realpath` containment in `mcp_server.py`. |

---

## Evaluation & Honest Validation Scope

> **Data & Privacy Compliance:** In line with Homingo Hackathon rules, **100% of datasets are synthetic or adversarial with zero real personal data (PII)**. **Zero live enterprise invoices have been audited yet.**
>
> **How It Connects to Real Data:** Enterprise teams upload signed carrier PDFs + monthly AWB CSV exports (or connect via `POST /v1/audit`, `workflows/clauseaudit_n8n.json`, or `mcp_server.py`) and export formula-safe 5-sheet `.xlsx` audit workbooks for CA review and Tally/SAP import. Next milestone: a 3-month shadowed pilot with 1–3 Indian D2C finance teams.

| Evaluation Suite (`scripts/evaluate.py`) | Rows | Precision | Recall | FPR / FNR | Abstain Cov. | Cond. Acc. | MAE | Key Result |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| **Synthetic Regression (`freight_pack`)** | 1,206 | 100.0% | 100.0% | 0.0% / 0.0% | 0.0% | 100.0% | ₹0.00 | `10/10` invariants · 114 breaches (`₹7,697.66`) · `~79–85 ms` |
| **Synthetic Expansion (`supply_pack`)** | 300 | 100.0% | 100.0% | 0.0% / 0.0% | 0.0% | 100.0% | ₹0.00 | Multi-vertical raw-material PO & GST audit validated |
| **Held-Out Synthetic Seeds (10 Months)** | 10,050 | 100.0% | 100.0% | 0.0% / 0.0% | 0.0% | 100.0% | — | Consistent recall across unseen monthly seeds (`~71 ms / 1k rows`) |
| **Scripted Paraphrase + Amendment + Sec. 14** | 250 | 100.0% | 100.0% | 0.0% / 0.0% | 4.0% | 100.0% | ₹0.00 | Amendment override precedence + `10` Sec. 14 transition abstains |
| **Adversarial Edge Suite (Courier / Inj / OCR)** | 40 | 100.0% | 100.0% | 0.0% / 0.0% | 25.0% | 100.0% | ₹0.00 | Prompt injection & `5O.00` OCR blocked · `0` false `18%` claims |

---

## Repository Structure

```text
Clauseaudit/
├── api.py                      # FastAPI server (/v1/* REST APIs + built React PWA)
├── mcp_server.py               # MCP server exposing 4 audit, approval & GST lookup tools
├── clauseaudit/                # Core engine (compiler, verifier, auditor, gst_engine, store, security)
├── frontend/                   # React 19 + TypeScript + Tailwind v4 + Vite PWA (7 FinOps views)
├── scripts/                    # Synthetic generator, multi-tier evaluator & presentation builder
├── tests/                      # Unit, security, GST Sec. 14, concurrency & 12-stage ledger tests
├── workflows/                  # Importable n8n dispute automation workflow (clauseaudit_n8n.json)
├── presentation/               # 5-slide pitch deck (.pptx), demo video (.mp4), screenshots & Judge Q&A
└── Dockerfile & render.yaml    # Single-container production build
```

---

## Quickstart

No paid API keys are required to run the deterministic audit engine, Demo Mode, benchmarks, or test suite.

### Option A — Local Setup (Windows PowerShell / macOS / Linux)

```powershell
# 1. Clone repository & create virtual environment
git clone https://github.com/divij-praj/Clauseaudit.git
cd Clauseaudit
python -m venv .venv
.\.venv\Scripts\Activate.ps1        # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

# 2. Generate synthetic packs, run evaluation suites & execute tests
python scripts/generate_contracts.py
python scripts/evaluate.py
python -m pytest -v --cov=clauseaudit

# 3. Build frontend & launch full-stack application
cd frontend && npm install && npm run build && cd ..
uvicorn api:app --host 127.0.0.1 --port 8010
```

Open **`http://127.0.0.1:8010`** and click **Start Guided Demo** in the left sidebar.

### Option B — Docker (One Command)

```bash
docker build -t clauseaudit .
docker run -p 8000:8000 clauseaudit
```

### Option C — MCP Server (4 Agent Tools)

```bash
python mcp_server.py
```

Exposes `audit_contract_pack`, `approve_dispute_line`, `classify_vendor_dispute_reply`, and `lookup_gst_or_pincode_rule` over stdio with `ALLOWED_PACKS` path containment.

---

## Disclosure of AI Tools, Models, APIs & Open-Source Libraries

In compliance with Homingo Hackathon Edition 01 transparency guidelines:

- **AI Coding Assistants Used During Development:** Claude / Antigravity (architecture iteration, refactoring, test generation, and UI styling—all logic verified and reviewed via local test suites and benchmarks).
- **Optional Pre-Trained Models & External APIs (BYO keys; not required for offline/demo execution):** Anthropic `claude-haiku-5-5` (`anthropic` SDK) for optional LLM-assisted clause parsing; Olostep (`olostep` SDK) for optional live statutory/postal discovery.
- **Open-Source Stack:** Python 3.12, FastAPI, Uvicorn, Pydantic, `pdfplumber`, ReportLab, Pandas, OpenPyXL, SQLite3 (`WAL`), Official `mcp` SDK (`MCPServer`), pytest, React 19, TypeScript, Tailwind CSS v4, Vite (`vite-plugin-pwa`), and n8n workflow template (`workflows/clauseaudit_n8n.json`).