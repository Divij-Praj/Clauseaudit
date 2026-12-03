"""End-to-end ClauseAudit orchestrator: Compile PDF -> Verify Rules -> Audit Lines -> Build Debit Note & Excel."""
import csv
import hashlib
import io
import json
import os
import time
import uuid
from collections import defaultdict
from datetime import datetime, timezone

import pandas as pd

from .agent import investigate_finding
from .auditor import VIOLATION_LABELS, audit_billing, parse_billing_csv
from .compiler import compile_contract
from .disputes import build_dispute_pack
from .store import AuditStore
from .verifier import verify_compiled_ast


def _run_idemp(client_id: str, contract_bytes: bytes, billing_bytes: bytes, use_llm: bool) -> str:
    h = hashlib.sha256()
    h.update(f"{client_id}|{use_llm}".encode())
    h.update(hashlib.sha256(contract_bytes).digest())
    h.update(hashlib.sha256(billing_bytes).digest())
    return h.hexdigest()[:24]


def execute_audit(
    store: AuditStore,
    client_id: str,
    source_label: str,
    contract_pdf_bytes: bytes,
    billing_csv_bytes: bytes,
    use_llm: bool = False,
    api_key: str | None = None,
    olostep_key: str | None = None,
    idempotency_key: str | None = None,
    ground_truth_csv: str | None = None,
    high_value_threshold: float = 1500.0,
) -> dict:
    t0 = time.perf_counter()
    client = store.get_client(client_id)
    if not client:
        raise ValueError(f"Unknown client '{client_id}'")

    derived_idemp = idempotency_key or _run_idemp(client_id, contract_pdf_bytes, billing_csv_bytes, use_llm)
    existing = store.find_idempotent_run(client_id, derived_idemp)
    if existing:
        return existing

    run_id = f"aud_{uuid.uuid4().hex[:10]}"
    traces: list[dict] = [{
        "ref_id": "SYSTEM",
        "step": "IDEMPOTENCY_CHECK",
        "actor": "STORE",
        "status": "MISS_NEW_AUDIT",
        "latency_ms": 0.3,
        "tokens": 0,
        "detail": {"idempotency_key": derived_idemp},
    }]

    # 1. Propose: Compile Rate Contract PDF -> AST + Executable Python Code
    ast, comp_tel = compile_contract(contract_pdf_bytes, use_llm=use_llm, api_key=api_key, cache_store=store)
    traces.append({
        "ref_id": ast.contract_id,
        "step": "COMPILE_CONTRACT",
        "actor": "CLAUDE_AGENT" if ast.compiler_method.startswith("llm:") else "COMPILER",
        "status": "CACHE_HIT" if comp_tel.get("cache_hit") else "COMPILED",
        "latency_ms": comp_tel.get("latency_ms", 0.0),
        "tokens": comp_tel.get("tokens", 0),
        "detail": {"method": ast.compiler_method, "clauses": len(ast.clauses)},
    })

    # 2. Verify: Sandbox Invariant Verification (RAME pattern)
    t_ver = time.perf_counter()
    verification = verify_compiled_ast(ast)
    traces.append({
        "ref_id": ast.contract_id,
        "step": "SANDBOX_VERIFY",
        "actor": "VERIFIER",
        "status": f"PASS_{verification['passed']}/{verification['total']}" if verification["all_passed"] else "WARN",
        "latency_ms": round((time.perf_counter() - t_ver) * 1000, 2),
        "tokens": 0,
        "detail": {"all_passed": verification["all_passed"]},
    })

    # 3. Execute: Deterministic Line-by-Line Forensic Audit
    rows = parse_billing_csv(billing_csv_bytes)
    t_aud = time.perf_counter()
    raw_findings = audit_billing(ast, rows, high_value_threshold=high_value_threshold)
    audit_ms = round((time.perf_counter() - t_aud) * 1000, 2)
    traces.append({
        "ref_id": "BATCH",
        "step": "DETERMINISTIC_AUDIT",
        "actor": "AUDITOR",
        "status": f"SCANNED_{len(raw_findings)}_LINES",
        "latency_ms": audit_ms,
        "tokens": 0,
        "detail": {"contract_type": ast.contract_type, "ms_per_line": round(audit_ms / max(len(raw_findings), 1), 3)},
    })

    ast_dict = ast.to_dict()
    cat_acc = defaultdict(lambda: {"count": 0, "overcharge": 0.0})
    findings_json: list[dict] = []
    olostep_calls = 0
    llm_calls = 1 if (ast.compiler_method.startswith("llm:") and not comp_tel.get("cache_hit")) else 0

    investigated_count = 0
    for idx, f in enumerate(raw_findings):
        fdict = {
            "finding_id": f"{run_id}_{f.line_id}_{idx}",
            "line_id": f.line_id,
            "ref_no": f.ref_no,
            "line_date": f.line_date,
            "status": f.status,
            "status_label": VIOLATION_LABELS.get(f.status, f.status),
            "violations": f.violations,
            "billed_total": f.billed_total,
            "expected_total": f.expected_total,
            "overcharge": f.overcharge,
            "needs_human_review": f.needs_human_review,
            "review_reason": f.review_reason,
            "clause_id": f.clause_id,
            "clause_page": f.clause_page,
            "clause_quote": f.clause_quote,
            "math_proof": f.math_proof,
            "metadata": f.metadata,
            "human_decision": None,
            "investigation": None,
        }
        if f.status != "CLEAN":
            cat_acc[f.status]["count"] += 1
            cat_acc[f.status]["overcharge"] = round(cat_acc[f.status]["overcharge"] + f.overcharge, 2)
            # Auto-run tool investigation on top priority/review exceptions (bounded to 5 for speed)
            if (f.needs_human_review or investigated_count < 3) and investigated_count < 5:
                inv, itel = investigate_finding(fdict, ast_dict, use_llm=use_llm, api_key=api_key, olostep_key=olostep_key)
                fdict["investigation"] = inv
                olostep_calls += itel.get("olostep_calls", 0)
                llm_calls += itel.get("llm_calls", 0)
                investigated_count += 1
                for st in inv.get("steps", []):
                    traces.append({
                        "ref_id": f.line_id,
                        "step": f"TOOL:{st['tool']}",
                        "actor": "OLOSTEP" if "external" in st["tool"] and olostep_calls > 0 else "RULE",
                        "status": "OK",
                        "latency_ms": st["latency_ms"],
                        "tokens": 0,
                        "detail": {"summary": st["summary"]},
                    })
        findings_json.append(fdict)

    dispute_pack = build_dispute_pack(ast, raw_findings, client["name"])

    total_billed = round(sum(f.billed_total for f in raw_findings), 2)
    total_expected = round(sum(f.expected_total for f in raw_findings), 2)
    total_overcharge = round(sum(f.overcharge for f in raw_findings), 2)
    flagged_count = sum(1 for f in raw_findings if f.status != "CLEAN")
    needs_review_count = sum(1 for f in raw_findings if f.needs_human_review)

    # Answer key scoring when ground_truth_csv is present
    answer_key = {"available": False, "hit": 0, "total": 0, "status_accuracy": 0.0, "rupee_recall": 0.0, "false_alarms": 0}
    if ground_truth_csv and os.path.exists(ground_truth_csv):
        with open(ground_truth_csv, newline="", encoding="utf-8") as fh:
            truth = {row["line_id"]: row for row in csv.DictReader(fh)}
        pred = {f.line_id: f for f in raw_findings}
        hits = sum(1 for lid, trow in truth.items() if pred.get(lid) and pred[lid].status == trow["expected_status"])
        planted_over = sum(float(t["expected_overcharge"]) for t in truth.values())
        caught_over = sum(pred[lid].overcharge for lid, t in truth.items() if float(t["expected_overcharge"]) > 0 and lid in pred)
        fa = sum(1 for lid, t in truth.items() if t["expected_status"] == "CLEAN" and lid in pred and pred[lid].status != "CLEAN")
        answer_key = {
            "available": True,
            "hit": hits,
            "total": len(truth),
            "status_accuracy": round(hits / max(len(truth), 1), 4),
            "rupee_recall": round(caught_over / max(planted_over, 1.0), 4),
            "false_alarms": fa,
        }

    elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
    breakdown = [
        {
            "status": k,
            "label": VIOLATION_LABELS.get(k, k),
            "count": v["count"],
            "overcharge": v["overcharge"],
        }
        for k, v in sorted(cat_acc.items(), key=lambda kv: -kv[1]["overcharge"])
    ]

    payload = {
        "run_id": run_id,
        "idempotency_key": derived_idemp,
        "idempotent_hit": False,
        "client": client,
        "source_label": source_label,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "elapsed_ms": elapsed_ms,
        "audit_ms": audit_ms,
        "cache_hit_contract": bool(comp_tel.get("cache_hit")),
        "llm_calls": llm_calls,
        "olostep_calls": olostep_calls,
        "contract": ast_dict,
        "verification": verification,
        "counts": {
            "total_lines": len(raw_findings),
            "clean_lines": len(raw_findings) - flagged_count,
            "flagged_lines": flagged_count,
            "needs_review": needs_review_count,
        },
        "economics": {
            "total_billed": total_billed,
            "total_expected": total_expected,
            "total_overcharge_caught": total_overcharge,
            "leakage_pct": round((total_overcharge / max(total_billed, 1.0)) * 100, 2),
            "firm_contingency_20pct": round(total_overcharge * 0.20, 2),
            "client_net_savings_80pct": round(total_overcharge * 0.80, 2),
            "recovered_amount": 0.0,
            "firm_contingency_earned": 0.0,
        },
        "breakdown": breakdown,
        "findings": findings_json,
        "dispute_pack": dispute_pack,
        "traces": [],
        "answer_key": answer_key,
    }

    store.save_run(payload, traces)
    return store.load_run(run_id) or payload


def build_dispute_excel(run: dict) -> bytes:
    """Export 5-sheet Forensic Dispute & Credit Note Evidence Pack (.xlsx)."""
    buf = io.BytesIO()
    flagged = [f for f in run["findings"] if f["status"] != "CLEAN"]
    flagged_df = pd.DataFrame([
        {
            "Line ID": f["line_id"],
            "AWB / Invoice Ref": f["ref_no"],
            "Date": f["line_date"],
            "Violation Category": f["status_label"],
            "Billed (INR)": f["billed_total"],
            "Contract Expected (INR)": f["expected_total"],
            "Overcharge Claim (INR)": f["overcharge"],
            "Contract Clause": f"{f['clause_id']} (p.{f['clause_page']})",
            "Clause Quote": f["clause_quote"],
            "Deterministic Math Proof": f["math_proof"],
            "Human Decision": f.get("human_decision") or "",
        }
        for f in flagged
    ])
    summary_df = pd.DataFrame([
        {"Category": b["label"], "Flagged Lines": b["count"], "Overcharge (INR)": b["overcharge"]}
        for b in run.get("breakdown", [])
    ])
    clauses_df = pd.DataFrame(run["contract"].get("clauses", []))
    econ = run["economics"]
    econ_df = pd.DataFrame([
        {"Metric": "Total Spend Audited (INR)", "Value": econ["total_billed"]},
        {"Metric": "Contract Compliant Spend (INR)", "Value": econ["total_expected"]},
        {"Metric": "Total Overbilling Caught (INR)", "Value": econ["total_overcharge_caught"]},
        {"Metric": "Client Net Savings 80% (INR)", "Value": econ["client_net_savings_80pct"]},
        {"Metric": "Audit Firm Contingency Fee 20% (INR)", "Value": econ["firm_contingency_20pct"]},
    ])
    traces_df = pd.DataFrame([
        {
            "Trace ID": t["trace_id"],
            "Ref": t["ref_id"],
            "Step": t["step"],
            "Actor": t["actor"],
            "Status": t["status"],
            "Latency (ms)": t["latency_ms"],
        }
        for t in run.get("traces", [])
    ])

    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        flagged_df.to_excel(xw, sheet_name="Dispute Schedule", index=False)
        summary_df.to_excel(xw, sheet_name="Category Breakdown", index=False)
        clauses_df.to_excel(xw, sheet_name="Compiled Clauses", index=False)
        econ_df.to_excel(xw, sheet_name="Firm Economics", index=False)
        traces_df.to_excel(xw, sheet_name="Audit Trace", index=False)
    return buf.getvalue()
