"""ClauseAudit FastAPI service: compiles contracts, audits bills, serves React PWA & REST/webhook APIs."""
import json
import os
from typing import Optional

import httpx
from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from clauseaudit.agent import investigate_finding
from clauseaudit.disputes import read_dispute_reply
from clauseaudit.pipeline import build_dispute_excel, execute_audit, reapply_rule_ir_decision
from clauseaudit.store import AuditStore

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(ROOT, "data")
RESULTS_DIR = os.path.join(ROOT, "results")
FRONTEND_DIST = os.path.join(ROOT, "frontend", "dist")
DB_PATH = os.environ.get("CLAUSEAUDIT_DB", os.path.join(DATA_DIR, "clauseaudit.db"))

store = AuditStore(DB_PATH)

app = FastAPI(
    title="ClauseAudit Forensic Audit Firm API",
    version="1.0.0",
    description="Contract-to-Code compiler, sandbox verifier, deterministic invoice auditor, and dispute recovery webhooks.",
)

app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def no_cache_html_sw(request, call_next):
    resp = await call_next(request)
    if request.url.path in ("/", "/index.html", "/sw.js", "/registerSW.js", "/manifest.webmanifest"):
        resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    return resp


class DemoAuditRequest(BaseModel):
    pack: str = "freight_pack"  # "freight_pack" | "supply_pack"
    client_id: str = "vedic-naturals"
    use_llm: bool = False
    high_value_threshold: float = 1500.0


class DecisionRequest(BaseModel):
    decision: str


class InvestigateRequest(BaseModel):
    use_llm: bool = False


class DisputeDispatchRequest(BaseModel):
    run_id: str
    channel: str = "Email + WhatsApp"
    webhook_url: str = ""


class VendorReplyWebhook(BaseModel):
    run_id: str
    text: str
    use_llm: bool = False


class RuleIRDecisionRequest(BaseModel):
    approval_status: str = "APPROVED"


class ReconcileRequest(BaseModel):
    run_id: str
    settlement_ref: str = "NEFT-SETTLE-2026-11"
    realized_amount: Optional[float] = None


@app.get("/v1/health")
def health():
    return {
        "ok": True,
        "has_anthropic": bool(os.environ.get("ANTHROPIC_API_KEY")),
        "has_olostep": bool(os.environ.get("OLOSTEP_API_KEY")),
        "model": os.environ.get("LEDGERMIND_MODEL", "claude-haiku-5-5"),
    }


@app.get("/v1/clients")
def list_clients():
    return {"clients": store.list_clients()}


@app.get("/v1/runs/latest")
def get_latest_run(client_id: str = "vedic-naturals"):
    return store.load_latest_run(client_id)


@app.get("/v1/runs/{run_id}")
def get_run(run_id: str):
    run = store.load_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Audit run not found")
    return run


@app.get("/v1/runs/{run_id}/export.xlsx")
def export_dispute_xlsx(run_id: str):
    run = store.load_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Audit run not found")
    xlsx = build_dispute_excel(run)
    return Response(
        content=xlsx,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="clauseaudit_dispute_{run_id}.xlsx"'},
    )


@app.post("/v1/demo/audit")
def run_demo_audit(
    req: DemoAuditRequest,
    x_anthropic_key: Optional[str] = Header(default=None),
    x_olostep_key: Optional[str] = Header(default=None),
):
    pack = "supply_pack" if req.pack == "supply_pack" else "freight_pack"
    pack_dir = os.path.join(DATA_DIR, pack)
    if not os.path.isdir(pack_dir):
        raise HTTPException(status_code=404, detail=f"Pack '{pack}' not found")

    pdf_bytes = open(os.path.join(pack_dir, "rate_contract.pdf"), "rb").read()
    csv_bytes = open(os.path.join(pack_dir, "billing.csv"), "rb").read()
    gt_path = os.path.join(pack_dir, "ground_truth.csv")
    label = (
        "BharatPack Supply Contract · 300 PO Lines (Expansion Vertical)"
        if pack == "supply_pack"
        else "SwiftHaul GTA Freight MSA · 1,200+ Consignments"
    )
    return execute_audit(
        store=store,
        client_id=req.client_id,
        source_label=label,
        contract_pdf_bytes=pdf_bytes,
        billing_csv_bytes=csv_bytes,
        use_llm=req.use_llm,
        api_key=x_anthropic_key,
        olostep_key=x_olostep_key,
        ground_truth_csv=gt_path if os.path.exists(gt_path) else None,
        high_value_threshold=req.high_value_threshold,
    )


@app.post("/v1/audit")
async def audit_upload(
    client_id: str = Form("vedic-naturals"),
    use_llm: bool = Form(False),
    high_value_threshold: float = Form(1500.0),
    contract_pdf: UploadFile = File(...),
    billing_csv: UploadFile = File(...),
    x_anthropic_key: Optional[str] = Header(default=None),
    x_olostep_key: Optional[str] = Header(default=None),
    idempotency_key: Optional[str] = Header(default=None),
):
    pdf_bytes = await contract_pdf.read()
    csv_bytes = await billing_csv.read()
    return execute_audit(
        store=store,
        client_id=client_id,
        source_label=f"Uploaded · {contract_pdf.filename} vs {billing_csv.filename}",
        contract_pdf_bytes=pdf_bytes,
        billing_csv_bytes=csv_bytes,
        use_llm=use_llm,
        api_key=x_anthropic_key,
        olostep_key=x_olostep_key,
        idempotency_key=idempotency_key,
        high_value_threshold=high_value_threshold,
    )


@app.post("/v1/findings/{finding_id}/decision")
def decide_finding(finding_id: str, req: DecisionRequest):
    out = store.save_human_decision(finding_id, req.decision)
    if not out:
        raise HTTPException(status_code=404, detail="Finding not found")
    return {"ok": True, **out}


@app.post("/v1/findings/{finding_id}/investigate")
def investigate(
    finding_id: str,
    req: InvestigateRequest,
    x_anthropic_key: Optional[str] = Header(default=None),
    x_olostep_key: Optional[str] = Header(default=None),
):
    found = store.get_finding(finding_id)
    if not found:
        raise HTTPException(status_code=404, detail="Finding not found")
    finding, run = found
    inv, tel = investigate_finding(
        finding,
        run["contract"],
        use_llm=req.use_llm,
        api_key=x_anthropic_key,
        olostep_key=x_olostep_key,
    )
    store.save_investigation(finding_id, inv, olostep_calls=tel["olostep_calls"], llm_calls=tel["llm_calls"])
    return {"ok": True, "investigation": inv}


@app.post("/v1/disputes/dispatch")
def dispatch_dispute(req: DisputeDispatchRequest):
    run = store.load_run(req.run_id)
    if not run or not run.get("dispute_pack"):
        raise HTTPException(status_code=404, detail="Dispute pack not found")
    dp = run["dispute_pack"]
    status = f"Dispute Queued ({req.channel})"
    if req.webhook_url.strip():
        try:
            r = httpx.post(req.webhook_url.strip(), json={"event": "clauseaudit.dispute_filed", "dispute": dp}, timeout=8.0)
            status = f"WEBHOOK_SENT ({r.status_code})"
        except Exception as e:
            status = f"WEBHOOK_ERROR ({type(e).__name__})"
    store.update_dispute_state(req.run_id, dispatch_status=status)
    return {"ok": True, "dispatch_status": status}


@app.post("/v1/webhooks/vendor-reply")
def webhook_vendor_reply(
    req: VendorReplyWebhook,
    x_anthropic_key: Optional[str] = Header(default=None),
):
    run = store.load_run(req.run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Audit run not found")
    reply = read_dispute_reply(req.text, use_llm=req.use_llm, api_key=x_anthropic_key)
    reply["text"] = req.text
    store.update_dispute_state(req.run_id, reply_obj=reply)
    return {"ok": True, "reply": reply}


@app.post("/v1/disputes/reconcile")
def reconcile_dispute(req: ReconcileRequest):
    updated = store.reconcile_credit_note(
        req.run_id, settlement_ref=req.settlement_ref, realized_amount=req.realized_amount
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Audit run or dispute pack not found")
    return {"ok": True, "economics": updated["economics"], "dispute_pack": updated["dispute_pack"]}


@app.post("/v1/runs/{run_id}/rules/{rule_id}/decision")
def decide_rule_ir(run_id: str, rule_id: str, req: RuleIRDecisionRequest):
    updated = reapply_rule_ir_decision(store, run_id, rule_id, req.approval_status)
    if not updated:
        raise HTTPException(status_code=404, detail="Run or Rule IR not found")
    return {"ok": True, "run": updated}


@app.get("/v1/benchmarks")
def get_benchmarks():
    p = os.path.join(RESULTS_DIR, "benchmark_summary.json")
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}


if os.path.isdir(FRONTEND_DIST):
    app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="frontend")

    @app.exception_handler(404)
    async def spa_fallback(request, exc):
        if request.url.path.startswith("/v1"):
            return JSONResponse({"detail": "Not found"}, status_code=404)
        idx = os.path.join(FRONTEND_DIST, "index.html")
        if os.path.exists(idx):
            return FileResponse(idx)
        return JSONResponse({"detail": "Not found"}, status_code=404)
