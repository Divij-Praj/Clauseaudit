"""ClauseAudit FastAPI service: Rule-IR auditing, tenant/auth boundaries, SSRF guards & 12-stage recovery API."""
import hashlib
import hmac
import json
import os
from typing import Optional

import httpx
from fastapi import FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from clauseaudit.agent import investigate_finding
from clauseaudit.disputes import read_dispute_reply
from clauseaudit.pipeline import build_dispute_excel, execute_audit, reapply_rule_ir_decision
from clauseaudit.security import (
    ALLOWED_FINDING_DECISIONS,
    ALLOWED_RULE_APPROVALS,
    SlidingWindowRateLimiter,
    assert_run_tenant_access,
    auth_status,
    check_auth_and_tenant,
    validate_csv_upload,
    validate_pack_name,
    validate_pdf_upload,
    validate_webhook_url,
)
from clauseaudit.store import AuditStore

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(ROOT, "data")
RESULTS_DIR = os.path.join(ROOT, "results")
FRONTEND_DIST = os.path.join(ROOT, "frontend", "dist")
DB_PATH = os.environ.get("CLAUSEAUDIT_DB", os.path.join(DATA_DIR, "clauseaudit.db"))

store = AuditStore(DB_PATH)
rate_limiter = SlidingWindowRateLimiter(max_requests=180, window_seconds=60)

app = FastAPI(
    title="ClauseAudit Forensic Cost-Recovery API",
    version="2.1.0",
    description="Contract-to-IR verification, deterministic auditing, CBIC GST Sec. 14 resolution, and 12-stage recovery ledger.",
)

app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def security_and_pwa_headers(request: Request, call_next):
    if request.url.path.startswith("/v1/") and request.url.path != "/v1/health":
        ip = request.client.host if request.client else "unknown"
        rate_limiter.check(ip)
    resp = await call_next(request)
    if request.url.path in ("/", "/index.html", "/sw.js", "/registerSW.js", "/manifest.webmanifest"):
        resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    return resp


class DemoAuditRequest(BaseModel):
    pack: str = "freight_pack"
    client_id: str = "vedic-naturals"
    use_llm: bool = False
    high_value_threshold: float = Field(default=1500.0, ge=0.0, le=10000000.0)
    fee_rate_pct: float = Field(default=20.0, ge=0.0, le=50.0)


class DemoResetRequest(BaseModel):
    client_id: Optional[str] = None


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
    text: str = Field(min_length=1, max_length=4000)
    use_llm: bool = False
    idempotency_key: Optional[str] = Field(default=None, max_length=96)


class RecoveryEventRequest(BaseModel):
    run_id: str
    event_type: str
    amount: float = Field(gt=0.0)
    reference_no: str = Field(min_length=4, max_length=48)
    note: str = Field(default="", max_length=400)
    idempotency_key: Optional[str] = Field(default=None, max_length=96)


class ReconcileRequest(BaseModel):
    run_id: str
    settlement_ref: str = Field(min_length=4, max_length=48)
    realized_amount: float = Field(gt=0.0)
    note: str = Field(default="Verified settlement utilization", max_length=400)
    idempotency_key: Optional[str] = Field(default=None, max_length=96)


class RuleIRDecisionRequest(BaseModel):
    approval_status: str = "APPROVED"


@app.get("/v1/health")
def health():
    return {
        "ok": True,
        "version": "2.1.0",
        "has_anthropic": bool(os.environ.get("ANTHROPIC_API_KEY")),
        "has_olostep": bool(os.environ.get("OLOSTEP_API_KEY")),
        "model": os.environ.get("LEDGERMIND_MODEL", "claude-haiku-5-5"),
        "security": auth_status(),
    }


@app.get("/v1/clients")
def list_clients(
    x_api_token: Optional[str] = Header(default=None),
    authorization: Optional[str] = Header(default=None),
    x_client_id: Optional[str] = Header(default=None),
):
    scoped = check_auth_and_tenant(
        requested_client_id=x_client_id, x_api_token=x_api_token, authorization=authorization, x_client_id=x_client_id
    )
    clients = store.list_clients()
    if scoped:
        clients = [c for c in clients if c["client_id"] == scoped]
    return {"clients": clients}


@app.get("/v1/runs")
def list_runs(
    client_id: str = "vedic-naturals",
    include_demo: bool = True,
    x_api_token: Optional[str] = Header(default=None),
    authorization: Optional[str] = Header(default=None),
    x_client_id: Optional[str] = Header(default=None),
):
    cid = check_auth_and_tenant(
        requested_client_id=client_id, x_api_token=x_api_token, authorization=authorization, x_client_id=x_client_id
    ) or client_id
    return {"runs": store.list_runs(cid, include_demo=include_demo)}


@app.get("/v1/runs/latest")
def get_latest_run(
    client_id: str = "vedic-naturals",
    mode: Optional[str] = None,
    x_api_token: Optional[str] = Header(default=None),
    authorization: Optional[str] = Header(default=None),
    x_client_id: Optional[str] = Header(default=None),
):
    cid = check_auth_and_tenant(
        requested_client_id=client_id, x_api_token=x_api_token, authorization=authorization, x_client_id=x_client_id
    ) or client_id
    return store.load_latest_run(cid, mode=mode)


@app.get("/v1/runs/{run_id}")
def get_run(
    run_id: str,
    x_api_token: Optional[str] = Header(default=None),
    authorization: Optional[str] = Header(default=None),
    x_client_id: Optional[str] = Header(default=None),
):
    caller = check_auth_and_tenant(
        requested_client_id=None, x_api_token=x_api_token, authorization=authorization, x_client_id=x_client_id
    )
    run = store.load_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Audit run not found")
    assert_run_tenant_access(run, caller)
    return run


@app.get("/v1/runs/{run_id}/export.xlsx")
def export_dispute_xlsx(
    run_id: str,
    x_api_token: Optional[str] = Header(default=None),
    authorization: Optional[str] = Header(default=None),
    x_client_id: Optional[str] = Header(default=None),
):
    caller = check_auth_and_tenant(
        requested_client_id=None, x_api_token=x_api_token, authorization=authorization, x_client_id=x_client_id
    )
    run = store.load_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Audit run not found")
    assert_run_tenant_access(run, caller)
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
    x_api_token: Optional[str] = Header(default=None),
    authorization: Optional[str] = Header(default=None),
    x_client_id: Optional[str] = Header(default=None),
):
    cid = check_auth_and_tenant(
        requested_client_id=req.client_id, x_api_token=x_api_token, authorization=authorization, x_client_id=x_client_id
    ) or req.client_id
    pack = validate_pack_name(req.pack)
    pack_dir = os.path.join(DATA_DIR, pack)
    if not os.path.isdir(pack_dir):
        raise HTTPException(status_code=404, detail=f"Pack '{pack}' not found")

    pdf_bytes = open(os.path.join(pack_dir, "rate_contract.pdf"), "rb").read()
    csv_bytes = open(os.path.join(pack_dir, "billing.csv"), "rb").read()
    gt_path = os.path.join(pack_dir, "ground_truth.csv")
    label = (
        "DEMO (Synthetic) · BharatPack Supply POs"
        if pack == "supply_pack"
        else "DEMO (Synthetic) · SwiftHaul GTA Freight MSA"
    )
    return execute_audit(
        store=store,
        client_id=cid,
        source_label=label,
        contract_pdf_bytes=pdf_bytes,
        billing_csv_bytes=csv_bytes,
        use_llm=req.use_llm,
        api_key=x_anthropic_key,
        olostep_key=x_olostep_key,
        ground_truth_csv=gt_path if os.path.exists(gt_path) else None,
        high_value_threshold=req.high_value_threshold,
        is_demo=True,
        fee_rate_pct=req.fee_rate_pct,
        document_name=f"{pack}_rate_contract.pdf",
    )


@app.post("/v1/demo/reset")
def reset_demo(
    req: DemoResetRequest | None = None,
    x_api_token: Optional[str] = Header(default=None),
    authorization: Optional[str] = Header(default=None),
    x_client_id: Optional[str] = Header(default=None),
):
    req_cid = req.client_id if req else None
    scoped = check_auth_and_tenant(
        requested_client_id=req_cid, x_api_token=x_api_token, authorization=authorization, x_client_id=x_client_id
    )
    deleted = store.reset_demo_runs(scoped or req_cid)
    return {"ok": True, "deleted_demo_runs": deleted}


@app.post("/v1/audit")
async def audit_upload(
    client_id: str = Form("vedic-naturals"),
    use_llm: bool = Form(False),
    high_value_threshold: float = Form(1500.0),
    fee_rate_pct: float = Form(20.0),
    contract_pdf: UploadFile = File(...),
    billing_csv: UploadFile = File(...),
    x_anthropic_key: Optional[str] = Header(default=None),
    x_olostep_key: Optional[str] = Header(default=None),
    idempotency_key: Optional[str] = Header(default=None),
    x_api_token: Optional[str] = Header(default=None),
    authorization: Optional[str] = Header(default=None),
    x_client_id: Optional[str] = Header(default=None),
):
    cid = check_auth_and_tenant(
        requested_client_id=client_id, x_api_token=x_api_token, authorization=authorization, x_client_id=x_client_id
    ) or client_id
    pdf_bytes = await contract_pdf.read()
    csv_bytes = await billing_csv.read()
    validate_pdf_upload(pdf_bytes)
    validate_csv_upload(csv_bytes)
    doc_name = os.path.basename(contract_pdf.filename or "contract.pdf")[:120]
    csv_name = os.path.basename(billing_csv.filename or "billing.csv")[:120]
    try:
        return execute_audit(
            store=store,
            client_id=cid,
            source_label=f"Live Audit · {doc_name} vs {csv_name}",
            contract_pdf_bytes=pdf_bytes,
            billing_csv_bytes=csv_bytes,
            use_llm=use_llm,
            api_key=x_anthropic_key,
            olostep_key=x_olostep_key,
            idempotency_key=idempotency_key,
            high_value_threshold=max(0.0, high_value_threshold),
            is_demo=False,
            fee_rate_pct=min(50.0, max(0.0, fee_rate_pct)),
            document_name=doc_name,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@app.post("/v1/findings/{finding_id}/decision")
def decide_finding(
    finding_id: str,
    req: DecisionRequest,
    x_api_token: Optional[str] = Header(default=None),
    authorization: Optional[str] = Header(default=None),
    x_client_id: Optional[str] = Header(default=None),
):
    caller = check_auth_and_tenant(
        requested_client_id=None, x_api_token=x_api_token, authorization=authorization, x_client_id=x_client_id
    )
    if req.decision not in ALLOWED_FINDING_DECISIONS:
        raise HTTPException(status_code=422, detail=f"Invalid decision '{req.decision}'. Allowed: {sorted(ALLOWED_FINDING_DECISIONS)}")
    found = store.get_finding(finding_id)
    if not found:
        raise HTTPException(status_code=404, detail="Finding not found")
    _, run = found
    assert_run_tenant_access(run, caller)
    out = store.save_human_decision(finding_id, req.decision)
    return {"ok": True, **out}


@app.post("/v1/findings/{finding_id}/investigate")
def investigate(
    finding_id: str,
    req: InvestigateRequest,
    x_anthropic_key: Optional[str] = Header(default=None),
    x_olostep_key: Optional[str] = Header(default=None),
    x_api_token: Optional[str] = Header(default=None),
    authorization: Optional[str] = Header(default=None),
    x_client_id: Optional[str] = Header(default=None),
):
    caller = check_auth_and_tenant(
        requested_client_id=None, x_api_token=x_api_token, authorization=authorization, x_client_id=x_client_id
    )
    found = store.get_finding(finding_id)
    if not found:
        raise HTTPException(status_code=404, detail="Finding not found")
    finding, run = found
    assert_run_tenant_access(run, caller)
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
def dispatch_dispute(
    req: DisputeDispatchRequest,
    x_api_token: Optional[str] = Header(default=None),
    authorization: Optional[str] = Header(default=None),
    x_client_id: Optional[str] = Header(default=None),
):
    caller = check_auth_and_tenant(
        requested_client_id=None, x_api_token=x_api_token, authorization=authorization, x_client_id=x_client_id
    )
    run = store.load_run(req.run_id)
    if not run or not run.get("dispute_pack"):
        raise HTTPException(status_code=404, detail="Dispute pack not found")
    assert_run_tenant_access(run, caller)
    dp = run["dispute_pack"]
    status = f"Submitted ({req.channel})"
    signed = False
    if req.webhook_url.strip():
        safe_url = validate_webhook_url(req.webhook_url.strip())
        payload_obj = {
            "event": "clauseaudit.dispute_filed",
            "run_id": req.run_id,
            "client_id": run["client"]["client_id"],
            "dispute_id": dp["dispute_id"],
            "recovery_stage": dp.get("recovery_stage", "CLAIM_VALIDATED"),
            "export_path": f"/v1/runs/{req.run_id}/export.xlsx",
            "dispute": dp,
        }
        body_bytes = json.dumps(payload_obj, sort_keys=True, separators=(",", ":")).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "X-ClauseAudit-Event": "clauseaudit.dispute_filed",
            "X-ClauseAudit-Run-Id": req.run_id,
        }
        secret = os.environ.get("CLAUSEAUDIT_WEBHOOK_SECRET", "").strip()
        if secret:
            sig = hmac.new(secret.encode("utf-8"), body_bytes, hashlib.sha256).hexdigest()
            headers["X-ClauseAudit-Signature"] = f"sha256={sig}"
            signed = True
        try:
            r = httpx.post(
                safe_url,
                content=body_bytes,
                headers=headers,
                timeout=6.0,
                follow_redirects=False,
            )
            status = f"WEBHOOK_SENT ({r.status_code})"
        except Exception as e:
            status = f"WEBHOOK_ERROR ({type(e).__name__})"
    store.update_dispute_state(req.run_id, dispatch_status=status)
    return {"ok": True, "dispatch_status": status, "signed": signed}


@app.post("/v1/webhooks/vendor-reply")
def webhook_vendor_reply(
    req: VendorReplyWebhook,
    x_anthropic_key: Optional[str] = Header(default=None),
    x_api_token: Optional[str] = Header(default=None),
    authorization: Optional[str] = Header(default=None),
    x_client_id: Optional[str] = Header(default=None),
):
    caller = check_auth_and_tenant(
        requested_client_id=None, x_api_token=x_api_token, authorization=authorization, x_client_id=x_client_id
    )
    run = store.load_run(req.run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Audit run not found")
    assert_run_tenant_access(run, caller)
    reply = read_dispute_reply(req.text, use_llm=req.use_llm, api_key=x_anthropic_key)
    reply["text"] = req.text
    updated = store.update_dispute_state(req.run_id, reply_obj=reply)
    econ = updated["economics"] if updated else None
    recommended_next = None
    if reply.get("class") == "CN_ISSUED" and reply.get("cn_no") and float(reply.get("recovered_amount") or 0.0) > 0.0:
        recommended_next = {
            "event_type": "CN_UTILIZED",
            "reference_no": reply["cn_no"],
            "amount": float(reply["recovered_amount"]),
            "idempotency_key": req.idempotency_key or f"n8n-{req.run_id}-{reply['cn_no']}",
            "endpoint": "/v1/disputes/events",
        }
    return {"ok": True, "reply": reply, "economics": econ, "recommended_next_event": recommended_next}


@app.post("/v1/disputes/events")
def record_recovery_event(
    req: RecoveryEventRequest,
    x_api_token: Optional[str] = Header(default=None),
    authorization: Optional[str] = Header(default=None),
    x_client_id: Optional[str] = Header(default=None),
):
    caller = check_auth_and_tenant(
        requested_client_id=None, x_api_token=x_api_token, authorization=authorization, x_client_id=x_client_id
    )
    run = store.load_run(req.run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Audit run not found")
    assert_run_tenant_access(run, caller)
    try:
        res = store.apply_recovery_event(
            run_id=req.run_id,
            event_type=req.event_type,
            amount=req.amount,
            reference_no=req.reference_no,
            note=req.note,
            idempotency_key=req.idempotency_key,
        )
        return {
            "ok": True,
            "idempotent_hit": res["idempotent_hit"],
            "economics": res["run"]["economics"],
            "dispute_pack": res["run"]["dispute_pack"],
        }
    except KeyError:
        raise HTTPException(status_code=404, detail="Audit run not found")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@app.post("/v1/disputes/reconcile")
def reconcile_dispute(
    req: ReconcileRequest,
    x_api_token: Optional[str] = Header(default=None),
    authorization: Optional[str] = Header(default=None),
    x_client_id: Optional[str] = Header(default=None),
):
    caller = check_auth_and_tenant(
        requested_client_id=None, x_api_token=x_api_token, authorization=authorization, x_client_id=x_client_id
    )
    run = store.load_run(req.run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Audit run not found")
    assert_run_tenant_access(run, caller)
    try:
        res = store.apply_recovery_event(
            run_id=req.run_id,
            event_type="BENEFIT_RECONCILED",
            amount=req.realized_amount,
            reference_no=req.settlement_ref,
            note=req.note,
            idempotency_key=req.idempotency_key,
        )
        return {
            "ok": True,
            "idempotent_hit": res["idempotent_hit"],
            "economics": res["run"]["economics"],
            "dispute_pack": res["run"]["dispute_pack"],
        }
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@app.post("/v1/runs/{run_id}/rules/{rule_id}/decision")
def decide_rule_ir(
    run_id: str,
    rule_id: str,
    req: RuleIRDecisionRequest,
    x_api_token: Optional[str] = Header(default=None),
    authorization: Optional[str] = Header(default=None),
    x_client_id: Optional[str] = Header(default=None),
):
    caller = check_auth_and_tenant(
        requested_client_id=None, x_api_token=x_api_token, authorization=authorization, x_client_id=x_client_id
    )
    if req.approval_status not in ALLOWED_RULE_APPROVALS:
        raise HTTPException(status_code=422, detail=f"Invalid approval_status '{req.approval_status}'. Allowed: {sorted(ALLOWED_RULE_APPROVALS)}")
    run = store.load_run(run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Audit run not found")
    assert_run_tenant_access(run, caller)
    updated = reapply_rule_ir_decision(store, run_id, rule_id, req.approval_status)
    if not updated:
        raise HTTPException(status_code=404, detail="Rule IR not found")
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
