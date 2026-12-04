"""Score ClauseAudit across flagship packs, 10 held-out months, unseen paraphrased templates & adversarial edge cases."""
import csv
import io
import json
import math
import os
import random
import shutil
import sys
import time

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from clauseaudit.auditor import audit_billing, parse_billing_csv  # noqa: E402
from clauseaudit.compiler import compile_contract  # noqa: E402
from clauseaudit.verifier import verify_compiled_ast  # noqa: E402
from scripts.generate_contracts import build_freight_dataset  # noqa: E402


def _metrics_from_predictions(truth: dict[str, dict], findings: list) -> dict:
    pred = {f.line_id: f for f in findings}
    tp = fp = fn = tn = abstained = 0
    hits = 0
    abs_errors: list[float] = []
    planted_over = 0.0
    caught_over = 0.0
    alleged_flagged_over = 0.0
    true_over_on_flagged = 0.0

    for lid, t in truth.items():
        p = pred.get(lid)
        exp_st = t["expected_status"]
        exp_ov = float(t["expected_overcharge"])
        planted_over += exp_ov

        if p and p.status == "UNABLE_TO_ESTABLISH":
            abstained += 1

        if p and p.status == exp_st:
            hits += 1

        exp_is_pos = exp_st not in ("CLEAN", "UNABLE_TO_ESTABLISH")
        pred_is_pos = bool(p and p.status not in ("CLEAN", "UNABLE_TO_ESTABLISH"))

        if exp_is_pos and pred_is_pos:
            tp += 1
            caught_over += p.overcharge
            true_over_on_flagged += exp_ov
        elif not exp_is_pos and pred_is_pos:
            fp += 1
        elif exp_is_pos and not pred_is_pos:
            fn += 1
        else:
            tn += 1

        if pred_is_pos:
            alleged_flagged_over += p.overcharge
        if p and p.status != "UNABLE_TO_ESTABLISH" and t.get("expected_total"):
            abs_errors.append(abs(p.expected_total - float(t["expected_total"])))

    precision = tp / max(tp + fp, 1)
    recall = tp / max(tp + fn, 1)
    f1 = (2 * precision * recall) / max(precision + recall, 1e-9)
    fpr = fp / max(fp + tn, 1)
    rupee_precision = true_over_on_flagged / max(alleged_flagged_over, 1.0) if alleged_flagged_over > 0 else 1.0
    return {
        "records": len(truth),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "abstained": abstained,
        "status_accuracy": round(hits / max(len(truth), 1), 4),
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "false_positive_rate": round(fpr, 4),
        "rupee_precision": round(rupee_precision, 4),
        "rupee_recall": round(caught_over / max(planted_over, 1.0), 4) if planted_over > 0 else 1.0,
        "monetary_mae_inr": round(sum(abs_errors) / len(abs_errors), 4) if abs_errors else 0.0,
        "planted_overcharge": round(planted_over, 2),
        "caught_overcharge": round(caught_over, 2),
    }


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

    m = _metrics_from_predictions(truth, findings)
    total_billed = sum(f.billed_total for f in findings)
    return {
        **m,
        "total_billed": round(total_billed, 2),
        "leakage_pct": round((m["caught_overcharge"] / max(total_billed, 1.0)) * 100.0, 2),
        "exceptions_total": m["tp"] + m["fn"],
        "exceptions_caught": m["tp"],
        "false_alarms": m["fp"],
        "firm_contingency_20pct": round(m["caught_overcharge"] * 0.20, 2),
        "client_net_80pct": round(m["caught_overcharge"] * 0.80, 2),
        "audit_ms": audit_ms,
        "total_ms": total_ms,
        "invariants_passed": f"{ver['passed']}/{ver['total']}",
        "csv_bytes": len(csv_bytes),
        "pdf_bytes": len(pdf_bytes),
    }


def _make_pdf_bytes(lines: list[str]) -> bytes:
    buf = io.BytesIO()
    W, H = A4
    c = canvas.Canvas(buf, pagesize=A4)
    y = H - 55
    for line in lines:
        c.setFont("Helvetica-Bold" if line.startswith("CARRIAGE") or line.startswith("Clause") else "Helvetica", 10)
        c.drawString(45, y, line)
        y -= 18
        if y < 60:
            c.showPage()
            y = H - 55
    c.save()
    return buf.getvalue()


def eval_unseen_paraphrased_and_historical() -> dict:
    """Test unseen contract wording, different parameters (divisor=4500, fuel=16%, RTO=40%), and pre/post 2025-09-22 GST."""
    pdf_bytes = _make_pdf_bytes([
        "CARRIAGE TARIFF SCHEDULE & FREIGHT TERMS",
        "Agreement Ref: CTS-BLR-2025-11  |  Valid: 2025-04-01 to 2026-03-31",
        "Transport Agency: NammaCargo GTA Solutions LLP",
        "Vendor GSTIN: 29AABCN3312M1Z2",
        "Zone A: Rs. 42.00 first 500g, additional Rs. 28.00",
        "Zone B: Rs. 54.00 first 500g, additional Rs. 34.00",
        "Zone C: Rs. 70.00 first 500g, additional Rs. 44.00",
        "Volumetric Weight Bracket: L x B x H / 4500 | Weight Slab: 0.5 kg increments",
        "Fuel Index capped at 16.0%",
        "Zero ODA on Metro Prefixes: 11, 40, 56",
        "ODA Surcharge: Rs. 180.00 flat",
        "RTO billed at 40.0% of base freight; COD waived on RTO",
        "SAC 996511 Goods Transport Agency forward charge option (with ITC) @ GST 12.0%",
    ])
    ast, _ = compile_contract(pdf_bytes, use_llm=False)

    # Check Rule Extraction Accuracy across 6 distinct contract parameters
    extracted_checks = [
        ast.volumetric_divisor == 4500.0,
        ast.fuel_cap_pct == 16.0,
        ast.rto_pct_of_forward == 40.0,
        ast.oda_fee == 180.0,
        ast.zone_rates.get("A", {}).get("base") == 42.0,
        ast.forward_charge_with_itc is True,
    ]
    rule_extraction_accuracy = round(sum(extracted_checks) / len(extracted_checks), 4)

    zones = {"A": (42.0, 28.0), "B": (54.0, 34.0), "C": (70.0, 44.0)}
    rng = random.Random(2026)
    rows, truth = [], {}
    for i in range(1, 251):
        lid = f"U{i:04d}"
        dt = "2025-08-15" if i <= 125 else "2025-11-15"  # pre- vs post-Sept 22, 2025 reform!
        exp_gst_pct = 12.0 if dt < "2025-09-22" else 18.0
        L, W, H, dead = 24, 15, 10, 0.4  # 3600/4500 = 0.8kg -> 1.0kg (2 slabs)
        z = rng.choice(["A", "B", "C"])
        b, a = zones[z]
        exp_fwd = round(b + a, 2)
        exp_fuel = round(exp_fwd * 0.16, 2)
        exp_taxable = round(exp_fwd + exp_fuel, 2)
        exp_tot = round(exp_taxable * (1.0 + exp_gst_pct / 100.0), 2)

        kind = "CLEAN"
        b_fuel_pct, b_oda, b_gst_pct, pin = 16.0, 0.0, exp_gst_pct, "201301"
        b_slabs = 2
        if i % 17 == 0:
            kind = "FUEL_SURCHARGE_BREACH"
            b_fuel_pct = 22.0
        elif i % 23 == 0:
            kind = "BOGUS_ODA_SURCHARGE"
            pin = "560001"
            b_oda = 180.0
        elif i % 31 == 0 and dt >= "2025-09-22":
            # Vendor charged wrong 28% post-reform tax on GTA
            kind = "GST_RATE_OVERCHARGE"
            b_gst_pct = 28.0

        b_fuel = round(exp_fwd * (b_fuel_pct / 100.0), 2)
        b_tot = round((exp_fwd + b_fuel + b_oda) * (1.0 + b_gst_pct / 100.0), 2)
        # Inject tiny +/- Rs 0.35 rounding jitter on 20% of CLEAN rows to test false-positive resilience
        if kind == "CLEAN" and i % 5 == 0:
            b_tot = round(b_tot + rng.choice([-0.35, 0.35]), 2)

        rows.append({
            "line_id": lid, "awb": f"NC{9000 + i}", "date": dt,
            "length_cm": L, "width_cm": W, "height_cm": H, "dead_weight_kg": dead,
            "billed_weight_kg": b_slabs * 0.5, "expected_zone": z, "billed_zone": z,
            "pincode": pin, "is_oda_eligible": "N", "is_rto": "N", "cod_amount": 0,
            "billed_forward_freight": exp_fwd, "billed_fuel_pct": b_fuel_pct, "billed_fuel": b_fuel,
            "billed_oda": b_oda, "billed_rto": 0, "billed_cod_fee": 0,
            "billed_gst_pct": b_gst_pct, "total_billed": b_tot,
        })
        truth[lid] = {
            "expected_status": kind,
            "expected_overcharge": 0.0 if kind == "CLEAN" else round(max(0.0, b_tot - exp_tot), 2),
            "expected_total": exp_tot,
        }

    findings = audit_billing(ast, rows)
    m = _metrics_from_predictions(truth, findings)
    return {
        "description": "Independent paraphrased carriage schedule (divisor 4500, fuel 16%, pre/post 2025-09-22 GTA GST & +-Rs 0.35 rounding jitter)",
        "rule_extraction_accuracy": rule_extraction_accuracy,
        **m,
    }


def eval_adversarial_abstain_and_tax() -> dict:
    """Test statutory supremacy (Courier 996812 18% vs bad 5% contract clause) & ambiguous Annexure ODA abstain."""
    # Case 1: Poorly written courier contract claiming 5% GST on SAC 996812 -> vendor lawfully bills 18%
    courier_pdf = _make_pdf_bytes([
        "MASTER LOGISTICS SERVICE AGREEMENT",
        "Contract ID: MSA-COUR-AMB-01  |  Effective: 2026-04-01 to 2027-03-31",
        "Courier Agency: Velocity Express Courier Ltd",
        "Zone A: Rs. 50.00 | Additional Rs. 30.00",
        "Zone B: Rs. 60.00 | Additional Rs. 36.00",
        "Zone C: Rs. 75.00 | Additional Rs. 45.00",
        "Volumetric Divisor: 5000 | Slab: 0.5 kg",
        "Fuel Surcharge Cap: 12.0%",
        "Clause 5.3 ODA Surcharge: Rs. 200.00 subject to Annexure II (carrier discretion; Annexure II not attached)",
        "Clause 7.2 Courier Services SAC 996812 @ GST 5.0%",
    ])
    ast, _ = compile_contract(courier_pdf, use_llm=False)
    ver = verify_compiled_ast(ast)

    # Bill 40 rows:
    # - 20 courier bills lawfully charging 18% GST -> MUST NOT trigger GST_RATE_OVERCHARGE (expect CLEAN)
    # - 10 bills with Rs 200 ODA where Annexure II is missing -> MUST abstain ("UNABLE_TO_ESTABLISH", expect overcharge=0)
    # - 10 bills with clear Fuel Cap 20% breach vs 12% cap -> MUST flag FUEL_SURCHARGE_BREACH
    rows, truth = [], {}
    for i in range(1, 41):
        lid = f"E{i:04d}"
        fwd, fuel, oda = 75.0, 9.0, 0.0
        b_fuel_pct = 12.0
        exp_status = "CLEAN"
        if 21 <= i <= 30:
            oda = 200.0
            exp_status = "UNABLE_TO_ESTABLISH"
        elif 31 <= i <= 40:
            b_fuel_pct = 20.0
            fuel = 15.0
            exp_status = "FUEL_SURCHARGE_BREACH"
        exp_tot = round((fwd + 9.0 + oda) * 1.18, 2)
        b_tot = round((fwd + fuel + oda) * 1.18, 2)
        rows.append({
            "line_id": lid, "awb": f"VC{500 + i}", "date": "2026-11-10",
            "length_cm": 15, "width_cm": 10, "height_cm": 8, "dead_weight_kg": 0.4,
            "billed_weight_kg": 0.5, "expected_zone": "C", "billed_zone": "C",
            "pincode": "400001", "is_oda_eligible": "N", "is_rto": "N", "cod_amount": 0,
            "billed_forward_freight": fwd, "billed_fuel_pct": b_fuel_pct, "billed_fuel": fuel,
            "billed_oda": oda, "billed_rto": 0, "billed_cod_fee": 0,
            "billed_gst_pct": 18.0, "total_billed": b_tot,
        })
        truth[lid] = {
            "expected_status": exp_status,
            "expected_overcharge": round(max(0.0, b_tot - exp_tot), 2) if exp_status == "FUEL_SURCHARGE_BREACH" else 0.0,
            "expected_total": exp_tot,
        }

    findings = audit_billing(ast, rows)
    m = _metrics_from_predictions(truth, findings)
    return {
        "description": "Courier 996812 18% statutory override + Missing Annexure II ODA ambiguity abstain test",
        "verifier_caught_legal_and_ambiguity_blocks": not ver["all_passed"],
        "pending_rule_approvals": ver["pending_rule_approvals"],
        **m,
    }


def main():
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    os.makedirs(os.path.join(root, "results"), exist_ok=True)

    freight_res = eval_dir(os.path.join(root, "data", "freight_pack"))
    supply_res = eval_dir(os.path.join(root, "data", "supply_pack"))

    tot = tp_tot = fp_tot = fn_tot = tn_tot = hits = 0
    planted_tot = caught_tot = 0.0
    ms_list = []
    for seed in range(101, 111):
        d = os.path.join(root, "data", f"heldout_{seed}")
        build_freight_dataset(d, n=1000, seed=seed)
        r = eval_dir(d)
        tot += r["records"]
        hits += round(r["status_accuracy"] * r["records"])
        tp_tot += r["tp"]
        fp_tot += r["fp"]
        fn_tot += r["fn"]
        tn_tot += r["tn"]
        planted_tot += r["planted_overcharge"]
        caught_tot += r["caught_overcharge"]
        ms_list.append(r["audit_ms"])
        shutil.rmtree(d, ignore_errors=True)

    prec = tp_tot / max(tp_tot + fp_tot, 1)
    rec = tp_tot / max(tp_tot + fn_tot, 1)
    heldout = {
        "months": 10,
        "records": tot,
        "status_accuracy": round(hits / max(tot, 1), 4),
        "precision": round(prec, 4),
        "recall": round(rec, 4),
        "false_positive_rate": round(fp_tot / max(fp_tot + tn_tot, 1), 4),
        "exceptions_total": tp_tot + fn_tot,
        "exceptions_caught": tp_tot,
        "false_alarms": fp_tot,
        "planted_overcharge": round(planted_tot, 2),
        "caught_overcharge": round(caught_tot, 2),
        "rupee_recall": round(caught_tot / max(planted_tot, 1.0), 4),
        "avg_audit_ms_per_1k": round(sum(ms_list) / len(ms_list), 2),
    }

    unseen = eval_unseen_paraphrased_and_historical()
    adversarial = eval_adversarial_abstain_and_tax()

    csv_tokens_1k = round(freight_res["csv_bytes"] / 4)
    pdf_tokens_approx = 1400
    architecture_comparison = {
        "note": "Compiled Rule IR metrics measured directly; naive direct-LLM baseline figures are analytical serialization calculations (~4 bytes/token). All datasets below use synthetic rate cards pending real 3-month enterprise pilot data.",
        "compiled_code_engine": {
            "compile_tokens_per_contract_once": pdf_tokens_approx,
            "audit_tokens_per_1k_lines": 0,
            "audit_latency_ms_per_1k": heldout["avg_audit_ms_per_1k"],
            "status_accuracy": heldout["status_accuracy"],
            "rupee_recall": heldout["rupee_recall"],
            "arithmetic_drift_risk": "Zero (whitelisted declarative AST, zero eval/exec)",
        },
        "naive_direct_llm_context_baseline": {
            "is_analytical_estimate": True,
            "input_tokens_per_1k_lines": csv_tokens_1k + pdf_tokens_approx,
            "cost_driver": "Re-sends full CSV + PDF text per run; scales O(N_lines) in tokens",
            "arithmetic_drift_risk": "Non-zero on multi-slab volumetric & percentage chains",
        },
    }

    report = {
        "validation_disclosure": "Benchmarks combine synthetic pack evaluation (10,050 rows), unseen paraphrased contract templates with pre/post 2025-09-22 CBIC GST boundaries (250 rows), and adversarial statutory-override/abstain stress tests (40 rows). Live real-world customer pilot remains the next validation milestone.",
        "freight_pack": {k: v for k, v in freight_res.items() if k not in {"csv_bytes", "pdf_bytes"}},
        "supply_pack": {k: v for k, v in supply_res.items() if k not in {"csv_bytes", "pdf_bytes"}},
        "heldout_10_months": heldout,
        "unseen_template_generalization": unseen,
        "adversarial_edge_cases": adversarial,
        "architecture_comparison": architecture_comparison,
    }
    with open(os.path.join(root, "results", "benchmark_summary.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
