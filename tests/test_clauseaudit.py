"""Comprehensive unit, statutory GST, Rule IR, API, Excel, and MCP verification tests for ClauseAudit."""
import csv
import io
import json
import os
import sys
from dataclasses import asdict

import openpyxl
import pytest
from fastapi.testclient import TestClient

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

from clauseaudit.agent import investigate_finding  # noqa: E402
from clauseaudit.auditor import audit_billing, parse_billing_csv  # noqa: E402
from clauseaudit.cbic_verify import verify_external_rule  # noqa: E402
from clauseaudit.compiler import compile_contract, generate_executable_rules_code  # noqa: E402
from clauseaudit.disputes import build_dispute_pack, read_dispute_reply  # noqa: E402
from clauseaudit.gst_engine import evaluate_gst_rule, validate_contract_gst_spec  # noqa: E402
from clauseaudit.store import AuditStore  # noqa: E402
from clauseaudit.verifier import verify_compiled_ast  # noqa: E402
from scripts.evaluate import _make_pdf_bytes  # noqa: E402


def _read_pack(pack: str):
    pdir = os.path.join(ROOT, "data", pack)
    pdf = open(os.path.join(pdir, "rate_contract.pdf"), "rb").read()
    csv_bytes = open(os.path.join(pdir, "billing.csv"), "rb").read()
    truth = {
        r["line_id"]: r
        for r in csv.DictReader(open(os.path.join(pdir, "ground_truth.csv"), encoding="utf-8"))
    }
    return pdf, csv_bytes, truth


def test_compile_verify_rule_ir_and_zero_exec():
    for pack in ("freight_pack", "supply_pack"):
        pdf, _, _ = _read_pack(pack)
        ast, meta = compile_contract(pdf, use_llm=False)
        assert ast.compiler_method == "offline_compiler"
        assert ast.ast_version == "2.0-ir-whitelisted"
        assert len(ast.rule_ir) >= 4
        assert meta["cache_hit"] is False
        ver = verify_compiled_ast(ast)
        assert ver["all_passed"] is True, f"{pack} failed verification: {ver}"
        code = generate_executable_rules_code(ast)
        assert "zero eval/exec" in code.lower()
        compile(code, f"<{pack}_spec>", "exec")


def test_date_aware_gst_engine_and_courier_override():
    # Post 2025-09-22: legacy 12% GTA is illegal
    bad_gta = validate_contract_gst_spec("996511", 12.0, "GTA_ROAD_FREIGHT", True, "2026-04-01")
    assert bad_gta["legal_valid"] is False and bad_gta["statutory_gst_pct"] == 18.0

    # Pre 2025-09-22: 12% GTA forward charge with ITC was valid
    pre_det = evaluate_gst_rule("996511", 12.0, 12.0, "2025-08-15", "GTA_ROAD_FREIGHT", True)
    assert pre_det.expected_gst_pct == 12.0 and pre_det.determination_status == "VERIFIED_STATUTORY"

    # Express Courier 996812 MUST override bad 5% contract language to statutory 18%
    courier_det = evaluate_gst_rule("996812", 5.0, 18.0, "2026-11-10", "COURIER_EXPRESS", False)
    assert courier_det.expected_gst_pct == 18.0 and courier_det.determination_status == "STATUTORY_OVERRIDE"


def test_ambiguous_rule_ir_abstains_then_re_audits_after_approval(tmp_path, monkeypatch):
    import api as api_mod

    monkeypatch.setattr(api_mod, "store", AuditStore(str(tmp_path / "ir_test.db")))
    client = TestClient(api_mod.app)

    amb_pdf = _make_pdf_bytes([
        "MASTER GTA ROAD FREIGHT AGREEMENT",
        "Contract ID: MSA-AMB-2026  |  Effective: 2026-04-01 to 2027-03-31",
        "Zone A: Rs. 50.00 | Additional Rs. 30.00",
        "Volumetric Divisor: 5000 | Weight Slab: 0.5 kg",
        "Fuel Surcharge Cap: 14.0%",
        "Clause 5.3 ODA Surcharge: Rs. 150.00 subject to Annexure II (Annexure II not attached)",
        "Exempt Metro Prefixes: 11, 40, 56",
        "Clause 7.2 GTA Services SAC 996511 GST @ 5.0% without ITC",
    ])
    csv_buf = (
        "line_id,awb,date,length_cm,width_cm,height_cm,dead_weight_kg,billed_weight_kg,expected_zone,billed_zone,pincode,is_oda_eligible,is_rto,cod_amount,billed_forward_freight,billed_fuel_pct,billed_fuel,billed_oda,billed_rto,billed_cod_fee,billed_gst_pct,total_billed\n"
        "L0001,AWB1,2026-11-10,15,10,8,0.4,0.5,A,A,400001,N,N,0,50,14,7,150,0,0,5,217.35\n"
    ).encode("utf-8")

    res = client.post(
        "/v1/audit",
        data={"client_id": "vedic-naturals", "use_llm": "false"},
        files={"contract_pdf": ("amb.pdf", amb_pdf, "application/pdf"), "billing_csv": ("b.csv", csv_buf, "text/csv")},
    ).json()
    assert res["counts"]["abstained_lines"] == 1
    assert res["economics"]["total_overcharge_caught"] == 0.0
    assert "ODA_005" in res["verification"]["pending_rule_approvals"]

    # Now approve ODA_005 Rule IR -> deterministic re-audit catches the Rs 157.50 overcharge!
    upd = client.post(f"/v1/runs/{res['run_id']}/rules/ODA_005/decision", json={"approval_status": "APPROVED"}).json()
    run2 = upd["run"]
    assert run2["counts"]["abstained_lines"] == 0
    assert run2["counts"]["flagged_lines"] == 1
    assert run2["economics"]["total_overcharge_caught"] == pytest.approx(157.50, abs=0.05)


def test_verifier_catches_invalid_ast_mutations():
    pdf, _, _ = _read_pack("freight_pack")
    ast, _ = compile_contract(pdf, use_llm=False)
    ast.gst_rate_pct = 99.0
    ast.volumetric_divisor = -10
    ver = verify_compiled_ast(ast)
    assert ver["all_passed"] is False
    failed = {c["name"] for c in ver["checks"] if not c["passed"]}
    assert "GST slab legality (CBIC valid slab)" in failed
    assert "Volumetric divisor bounds (3000–6000)" in failed


@pytest.mark.parametrize("pack", ["freight_pack", "supply_pack"])
def test_auditor_exact_rupee_recall_zero_false_alarms(pack):
    pdf, csv_bytes, truth = _read_pack(pack)
    ast, _ = compile_contract(pdf, use_llm=False)
    rows = parse_billing_csv(csv_bytes)
    findings = audit_billing(ast, rows)
    pred = {f.line_id: f for f in findings}

    assert len(pred) == len(truth)
    for lid, t in truth.items():
        assert pred[lid].status == t["expected_status"]
        assert abs(pred[lid].overcharge - float(t["expected_overcharge"])) < 0.02


def test_dated_cbic_provenance_and_unverified_abstain():
    post = verify_external_rule("SAC 996511 freight GST 18% vs 5%", invoice_date="2026-11-10")
    assert post["determination"] == "VERIFIED"
    assert post["citations"][0]["doc_id"] == "CBIC-56TH-COUNCIL-2025-09-22"

    pre = verify_external_rule("SAC 996511 freight GST 12% vs 5%", invoice_date="2025-08-15")
    assert pre["determination"] == "VERIFIED"
    assert pre["citations"][0]["doc_id"] == "CBIC-11-2017-CTR-GTA-PRE2025"

    unknown = verify_external_rule("obscure unmapped surcharge xyz", invoice_date="2026-11-10")
    assert unknown["determination"] == "UNABLE_TO_ESTABLISH" and unknown["citations"] == []

    pdf, csv_bytes, _ = _read_pack("freight_pack")
    ast, _ = compile_contract(pdf, use_llm=False)
    flagged = next(f for f in audit_billing(ast, parse_billing_csv(csv_bytes)) if f.status != "CLEAN")
    inv, tel = investigate_finding(asdict(flagged), ast.to_dict(), use_llm=False)
    assert inv["summary"] and inv["citations"] and inv["citations"][0]["content_hash"]


def test_dispute_pack_and_hinglish_credit_note_parser():
    pdf, csv_bytes, _ = _read_pack("freight_pack")
    ast, _ = compile_contract(pdf, use_llm=False)
    findings = audit_billing(ast, parse_billing_csv(csv_bytes))
    dp = build_dispute_pack(ast, findings, client_name="Vedic Naturals D2C Pvt Ltd")
    assert dp is not None and dp["recovery_stage"] in ("VALIDATED", "DETECTED")
    assert round(dp["firm_fee_20pct"] + dp["client_net_80pct"], 2) == dp["total_overcharge"]

    hinglish = read_dispute_reply("Namaste ji, CN-2026-441 issue kar diya hai Rs 7697.90 settle kar rahe hain", use_llm=False)
    assert hinglish["class"] == "CN_ISSUED" and hinglish["cn_no"] == "CN-2026-441"

    rej = read_dispute_reply("We disagree, cannot approve credit note.", use_llm=False)
    assert rej["class"] == "CONTESTED"


def test_fastapi_endpoints_excel_and_8_stage_recovery_ledger(tmp_path, monkeypatch):
    import api as api_mod

    monkeypatch.setattr(api_mod, "store", AuditStore(str(tmp_path / "test_clauseaudit.db")))
    client = TestClient(api_mod.app)

    assert client.get("/v1/health").json()["ok"] is True

    r1 = client.post("/v1/demo/audit", json={"pack": "freight_pack", "client_id": "vedic-naturals", "use_llm": False})
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["verification"]["all_passed"] is True and d1["counts"]["flagged_lines"] == 114
    assert client.post("/v1/demo/audit", json={"pack": "freight_pack", "client_id": "vedic-naturals", "use_llm": False}).json()["idempotent_hit"] is True

    pdf, csv_bytes, _ = _read_pack("supply_pack")
    up_data = client.post(
        "/v1/audit",
        data={"client_id": "bharat-auto", "use_llm": "false", "high_value_threshold": "1000"},
        files={"contract_pdf": ("rate_contract.pdf", pdf, "application/pdf"), "billing_csv": ("billing.csv", csv_bytes, "text/csv")},
    ).json()
    assert up_data["counts"]["flagged_lines"] == 11

    fid = next(f["finding_id"] for f in up_data["findings"] if f["status"] != "CLEAN")
    assert client.post(f"/v1/findings/{fid}/decision", json={"decision": "APPROVED_DISPUTE"}).json()["human_decision"] == "APPROVED_DISPUTE"
    assert client.post(f"/v1/findings/{fid}/investigate", json={"use_llm": False}).json()["investigation"]["summary"]

    run_id = up_data["run_id"]
    assert "whatsapp" in client.post("/v1/disputes/dispatch", json={"run_id": run_id, "channel": "whatsapp"}).json()["dispatch_status"].lower()

    # Step 1: CN Issued -> pending utilization (cash_realized & firm_contingency_earned remain 0.0!)
    client.post("/v1/webhooks/vendor-reply", json={"run_id": run_id, "text": "CN-AUTO-998 issued for INR 6048.95 next cycle me adjust", "use_llm": False})
    mid = client.get("/v1/runs/latest?client_id=bharat-auto").json()
    assert mid["economics"]["recovery_stage"] == "CN_ISSUED"
    assert mid["economics"]["cn_issued_amount"] == pytest.approx(6048.95, abs=0.05)
    assert mid["economics"]["cash_realized_amount"] == 0.0
    assert mid["economics"]["firm_contingency_earned"] == 0.0

    # Step 2: Settlement Reconciliation -> FEE_EARNED!
    rec = client.post("/v1/disputes/reconcile", json={"run_id": run_id, "settlement_ref": "NEFT-2026-991"}).json()
    assert rec["economics"]["recovery_stage"] == "FEE_EARNED"
    assert rec["economics"]["cash_realized_amount"] == pytest.approx(6048.95, abs=0.05)
    assert rec["economics"]["firm_contingency_earned"] == pytest.approx(6048.95 * 0.20, abs=0.05)

    wb = openpyxl.load_workbook(io.BytesIO(client.get(f"/v1/runs/{run_id}/export.xlsx").content))
    assert set(wb.sheetnames) == {"Firm Economics", "Category Breakdown", "Dispute Schedule", "Compiled Clauses", "Audit Trace"}


def test_mcp_server_tools(tmp_path, monkeypatch):
    import mcp_server

    monkeypatch.setattr(mcp_server, "store", AuditStore(str(tmp_path / "mcp_test.db")))
    out = json.loads(mcp_server.audit_contract_pack(pack="supply_pack", client_id="bharat-auto"))
    assert out["counts"]["flagged_lines"] == 11
    reply = json.loads(mcp_server.classify_vendor_dispute_reply("Credit Note CN-771 for Rs 4200 issued"))
    assert reply["class"] == "CN_ISSUED"
    rule = json.loads(mcp_server.lookup_gst_or_pincode_rule("PPAC diesel fuel"))
    assert rule["citations"]


def test_chatgpt_critic_packet_and_bundle_builder(tmp_path):
    import zipfile
    from scripts.build_chatgpt_bundle import build_zip_bundle, export_openapi_schema
    from scripts.critic_review import build_critic_packet

    pkt = build_critic_packet(ROOT)
    assert "clauseaudit/gst_engine.py" in pkt and "SAC 996511" in pkt

    openapi_out = str(tmp_path / "openapi.json")
    zip_out = str(tmp_path / "bundle.zip")
    schema = export_openapi_schema(openapi_out)
    assert "/v1/demo/audit" in schema["paths"] and "/v1/disputes/reconcile" in schema["paths"]

    info = build_zip_bundle(zip_out, openapi_out)
    assert info["files_count"] >= 20
    with zipfile.ZipFile(zip_out) as zf:
        names = set(zf.namelist())
        assert "clauseaudit/clauseaudit/gst_engine.py" in names
        assert "clauseaudit/exports/openapi.json" in names
        assert all(".venv/" not in n and "node_modules/" not in n and not n.endswith(".db") for n in names)
