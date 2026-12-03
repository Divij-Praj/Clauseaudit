"""Comprehensive unit, invariant, API, Excel, and MCP verification tests for ClauseAudit."""
from dataclasses import asdict
import csv
import io
import json
import os
import sys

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
from clauseaudit.store import AuditStore  # noqa: E402
from clauseaudit.verifier import verify_compiled_ast  # noqa: E402


def _read_pack(pack: str):
    pdir = os.path.join(ROOT, "data", pack)
    pdf = open(os.path.join(pdir, "rate_contract.pdf"), "rb").read()
    csv_bytes = open(os.path.join(pdir, "billing.csv"), "rb").read()
    truth = {
        r["line_id"]: r
        for r in csv.DictReader(open(os.path.join(pdir, "ground_truth.csv"), encoding="utf-8"))
    }
    return pdf, csv_bytes, truth


def test_compile_and_verify_freight_and_supply():
    for pack in ("freight_pack", "supply_pack"):
        pdf, _, _ = _read_pack(pack)
        ast, meta = compile_contract(pdf, use_llm=False)
        assert ast.compiler_method == "offline_compiler"
        assert meta["cache_hit"] is False
        ver = verify_compiled_ast(ast)
        assert ver["all_passed"] is True, f"{pack} failed verification: {ver}"
        code = generate_executable_rules_code(ast)
        assert code.strip()
        compile(code, f"<{pack}_rules>", "exec")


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
        assert pred[lid].status == t["expected_status"], f"{pack} {lid}: got {pred[lid].status}, expected {t['expected_status']}"
        assert abs(pred[lid].overcharge - float(t["expected_overcharge"])) < 0.02

    false_alarms = sum(1 for lid, t in truth.items() if t["expected_status"] == "CLEAN" and pred[lid].status != "CLEAN")
    assert false_alarms == 0


def test_cbic_verification_and_agent_investigation():
    sac = verify_external_rule("SAC 996511 freight GST 12% vs 5%")
    assert sac["citations"] and sac["citations"][0]["source"] == "local_reference_cache"
    pin = verify_external_rule("India Post metro pincode 400001 Mumbai")
    assert "40 (Mumbai)" in pin["citations"][0]["snippet"]

    pdf, csv_bytes, _ = _read_pack("freight_pack")
    ast, _ = compile_contract(pdf, use_llm=False)
    findings = audit_billing(ast, parse_billing_csv(csv_bytes))
    flagged = next(f for f in findings if f.status != "CLEAN")
    inv, tel = investigate_finding(asdict(flagged), ast.to_dict(), use_llm=False)
    assert inv["summary"]
    assert inv["steps"]
    assert inv["citations"]
    assert tel["llm_calls"] == 0


def test_dispute_pack_and_hinglish_credit_note_parser():
    pdf, csv_bytes, _ = _read_pack("freight_pack")
    ast, _ = compile_contract(pdf, use_llm=False)
    findings = audit_billing(ast, parse_billing_csv(csv_bytes))
    dp = build_dispute_pack(ast, findings, client_name="Vedic Naturals D2C Pvt Ltd")
    assert dp is not None
    assert round(dp["firm_fee_20pct"] + dp["client_net_80pct"], 2) == dp["total_overcharge"]
    assert dp["whatsapp"] and dp["whatsapp_hi"]

    hinglish = read_dispute_reply("Namaste ji, CN-2026-441 issue kar diya hai Rs 7685.35 settle kar rahe hain", use_llm=False)
    assert hinglish["class"] == "CN_ISSUED"
    assert hinglish["cn_no"] == "CN-2026-441"
    assert hinglish["recovered_amount"] == pytest.approx(7685.35, rel=1e-2)

    rej = read_dispute_reply("We disagree, cannot approve credit note.", use_llm=False)
    assert rej["class"] == "CONTESTED"


def test_fastapi_endpoints_excel_and_closed_loop(tmp_path, monkeypatch):
    import api as api_mod
    test_db = str(tmp_path / "test_clauseaudit.db")
    monkeypatch.setattr(api_mod, "store", AuditStore(test_db))
    client = TestClient(api_mod.app)

    h = client.get("/v1/health")
    assert h.status_code == 200 and h.json()["ok"] is True

    # Run freight demo audit
    r1 = client.post("/v1/demo/audit", json={"pack": "freight_pack", "client_id": "vedic-naturals", "use_llm": False})
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["idempotent_hit"] is False
    assert d1["verification"]["all_passed"] is True
    assert d1["counts"]["flagged_lines"] == 114
    assert d1["economics"]["total_overcharge_caught"] == pytest.approx(7685.35, abs=0.05)

    # Second identical call hits idempotency + contract cache
    r2 = client.post("/v1/demo/audit", json={"pack": "freight_pack", "client_id": "vedic-naturals", "use_llm": False})
    assert r2.status_code == 200
    assert r2.json()["idempotent_hit"] is True

    # Custom upload endpoint via POST /v1/audit with supply_pack
    pdf, csv_bytes, _ = _read_pack("supply_pack")
    up = client.post(
        "/v1/audit",
        data={"client_id": "bharat-auto", "use_llm": "false", "high_value_threshold": "1000"},
        files={
            "contract_pdf": ("rate_contract.pdf", pdf, "application/pdf"),
            "billing_csv": ("billing.csv", csv_bytes, "text/csv"),
        },
    )
    assert up.status_code == 200
    up_data = up.json()
    assert up_data["counts"]["flagged_lines"] == 11
    assert up_data["economics"]["total_overcharge_caught"] == pytest.approx(6048.95, abs=0.05)

    # Human decision + investigation
    fid = next(f["finding_id"] for f in up_data["findings"] if f["status"] != "CLEAN")
    dec = client.post(f"/v1/findings/{fid}/decision", json={"decision": "APPROVED_DISPUTE"})
    assert dec.status_code == 200 and dec.json()["human_decision"] == "APPROVED_DISPUTE"

    inv = client.post(f"/v1/findings/{fid}/investigate", json={"use_llm": False})
    assert inv.status_code == 200 and inv.json()["investigation"]["summary"]

    # Dispute dispatch + Hinglish Credit Note reply closes the loop
    run_id = up_data["run_id"]
    disp = client.post("/v1/disputes/dispatch", json={"run_id": run_id, "channel": "whatsapp"})
    assert disp.status_code == 200 and "whatsapp" in disp.json()["dispatch_status"].lower()

    rep = client.post(
        "/v1/webhooks/vendor-reply",
        json={"run_id": run_id, "text": "CN-AUTO-998 issued for INR 6048.95 next cycle me adjust", "use_llm": False},
    )
    assert rep.status_code == 200
    latest = client.get("/v1/runs/latest?client_id=bharat-auto").json()
    assert latest["economics"]["recovered_amount"] == pytest.approx(6048.95, abs=0.05)
    assert latest["economics"]["firm_contingency_earned"] == pytest.approx(6048.95 * 0.20, abs=0.05)

    # 5-sheet Excel export
    xl = client.get(f"/v1/runs/{run_id}/export.xlsx")
    assert xl.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(xl.content))
    assert set(wb.sheetnames) == {
        "Firm Economics",
        "Category Breakdown",
        "Dispute Schedule",
        "Compiled Clauses",
        "Audit Trace",
    }


def test_mcp_server_tools(tmp_path, monkeypatch):
    import mcp_server
    monkeypatch.setattr(mcp_server, "store", AuditStore(str(tmp_path / "mcp_test.db")))
    out = json.loads(mcp_server.audit_contract_pack(pack="supply_pack", client_id="bharat-auto"))
    assert out["counts"]["flagged_lines"] == 11
    reply = json.loads(mcp_server.classify_vendor_dispute_reply("Credit Note CN-771 for Rs 4200 issued"))
    assert reply["class"] == "CN_ISSUED"
    rule = json.loads(mcp_server.lookup_gst_or_pincode_rule("PPAC diesel fuel"))
    assert rule["citations"]
