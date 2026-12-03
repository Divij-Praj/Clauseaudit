"""Score ClauseAudit across Freight Pack, Supply Pack, and 10 held-out 1,000-line months (10,000+ rows)."""
import csv
import json
import os
import shutil
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from clauseaudit.auditor import audit_billing, parse_billing_csv  # noqa: E402
from clauseaudit.compiler import compile_contract  # noqa: E402
from clauseaudit.verifier import verify_compiled_ast  # noqa: E402
from scripts.generate_contracts import build_freight_dataset  # noqa: E402


def eval_dir(data_dir: str) -> dict:
    pdf_bytes = open(os.path.join(data_dir, "rate_contract.pdf"), "rb").read()
    csv_bytes = open(os.path.join(data_dir, "billing.csv"), "rb").read()
    truth = {r["line_id"]: r for r in csv.DictReader(open(os.path.join(data_dir, "ground_truth.csv"), encoding="utf-8"))}

    t0 = time.perf_counter()
    ast, _ = compile_contract(pdf_bytes, use_llm=False)
    ver = verify_compiled_ast(ast)
    rows = parse_billing_csv(csv_bytes)
    t_aud = time.perf_counter()
    findings = audit_billing(ast, rows)
    audit_ms = round((time.perf_counter() - t_aud) * 1000, 2)
    total_ms = round((time.perf_counter() - t0) * 1000, 2)

    pred = {f.line_id: f for f in findings}
    hits = sum(1 for lid, t in truth.items() if pred.get(lid) and pred[lid].status == t["expected_status"])
    total_billed = sum(f.billed_total for f in findings)
    planted_over = sum(float(t["expected_overcharge"]) for t in truth.values())
    caught_over = sum(pred[lid].overcharge for lid, t in truth.items() if float(t["expected_overcharge"]) > 0 and lid in pred)
    fa = sum(1 for lid, t in truth.items() if t["expected_status"] == "CLEAN" and lid in pred and pred[lid].status != "CLEAN")
    exc_total = sum(1 for t in truth.values() if t["expected_status"] != "CLEAN")
    exc_caught = sum(1 for lid, t in truth.items() if t["expected_status"] != "CLEAN" and pred[lid].status != "CLEAN")

    return {
        "records": len(truth),
        "total_billed": round(total_billed, 2),
        "leakage_pct": round((caught_over / max(total_billed, 1.0)) * 100.0, 2),
        "status_accuracy": round(hits / max(len(truth), 1), 4),
        "exceptions_total": exc_total,
        "exceptions_caught": exc_caught,
        "false_alarms": fa,
        "planted_overcharge": round(planted_over, 2),
        "caught_overcharge": round(caught_over, 2),
        "rupee_recall": round(caught_over / max(planted_over, 1.0), 4),
        "firm_contingency_20pct": round(caught_over * 0.20, 2),
        "client_net_80pct": round(caught_over * 0.80, 2),
        "audit_ms": audit_ms,
        "total_ms": total_ms,
        "invariants_passed": f"{ver['passed']}/{ver['total']}",
        "csv_bytes": len(csv_bytes),
        "pdf_bytes": len(pdf_bytes),
    }


def main():
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    os.makedirs(os.path.join(root, "results"), exist_ok=True)

    freight_res = eval_dir(os.path.join(root, "data", "freight_pack"))
    supply_res = eval_dir(os.path.join(root, "data", "supply_pack"))

    # 10 held-out 1,000-line months (seeds 101..110)
    tot = hits = exc_tot = exc_hit = fa_tot = 0
    planted_tot = caught_tot = 0.0
    ms_list = []
    for seed in range(101, 111):
        d = os.path.join(root, "data", f"heldout_{seed}")
        build_freight_dataset(d, n=1000, seed=seed)
        r = eval_dir(d)
        tot += r["records"]
        hits += round(r["status_accuracy"] * r["records"])
        exc_tot += r["exceptions_total"]
        exc_hit += r["exceptions_caught"]
        fa_tot += r["false_alarms"]
        planted_tot += r["planted_overcharge"]
        caught_tot += r["caught_overcharge"]
        ms_list.append(r["audit_ms"])
        shutil.rmtree(d, ignore_errors=True)

    heldout = {
        "months": 10,
        "records": tot,
        "status_accuracy": round(hits / max(tot, 1), 4),
        "exceptions_total": exc_tot,
        "exceptions_caught": exc_hit,
        "false_alarms": fa_tot,
        "planted_overcharge": round(planted_tot, 2),
        "caught_overcharge": round(caught_tot, 2),
        "rupee_recall": round(caught_tot / max(planted_tot, 1.0), 4),
        "avg_audit_ms_per_1k": round(sum(ms_list) / len(ms_list), 2),
    }

    csv_tokens_1k = round(freight_res["csv_bytes"] / 4)
    pdf_tokens_approx = 1400
    architecture_comparison = {
        "note": "Compiled engine metrics measured directly on freight_pack & heldout_10_months; naive direct-LLM baseline figures are deterministic serialization token calculations (~4 bytes/token) illustrating why row-by-row LLM arithmetic does not scale.",
        "compiled_code_engine": {
            "compile_tokens_per_contract_once": pdf_tokens_approx,
            "audit_tokens_per_1k_lines": 0,
            "audit_latency_ms_per_1k": heldout["avg_audit_ms_per_1k"],
            "status_accuracy": heldout["status_accuracy"],
            "rupee_recall": heldout["rupee_recall"],
            "arithmetic_drift_risk": "Zero (deterministic Python decimals + verified AST bounds)",
        },
        "naive_direct_llm_context_baseline": {
            "is_analytical_estimate": True,
            "input_tokens_per_1k_lines": csv_tokens_1k + pdf_tokens_approx,
            "cost_driver": "Re-sends full CSV + PDF text per run; scales linearly O(N_lines) in tokens",
            "arithmetic_drift_risk": "Non-zero on multi-slab volumetric weight & percentage chains",
        },
    }

    report = {
        "freight_pack": {k: v for k, v in freight_res.items() if k not in {"csv_bytes", "pdf_bytes"}},
        "supply_pack": {k: v for k, v in supply_res.items() if k not in {"csv_bytes", "pdf_bytes"}},
        "heldout_10_months": heldout,
        "architecture_comparison": architecture_comparison,
    }
    with open(os.path.join(root, "results", "benchmark_summary.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
