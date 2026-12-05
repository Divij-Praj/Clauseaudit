"""ClauseAudit Model Context Protocol (MCP) Server with strict path-traversal allowlisting."""
import json
import os

from mcp.server.mcpserver import MCPServer

from clauseaudit.cbic_verify import verify_external_rule
from clauseaudit.disputes import read_dispute_reply
from clauseaudit.pipeline import execute_audit
from clauseaudit.security import ALLOWED_FINDING_DECISIONS, ALLOWED_PACKS
from clauseaudit.store import AuditStore

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.realpath(os.path.join(ROOT, "data"))
DB_PATH = os.environ.get("CLAUSEAUDIT_DB", os.path.join(DATA_DIR, "clauseaudit.db"))

store = AuditStore(DB_PATH)
mcp = MCPServer("ClauseAudit")


@mcp.tool()
def audit_contract_pack(pack: str = "freight_pack", client_id: str = "vedic-naturals") -> str:
    """Compile allowlisted demo pack PDF -> verify Rule IR -> audit billing lines -> return recovered INR summary."""
    clean_pack = (pack or "").strip()
    if clean_pack not in ALLOWED_PACKS:
        return json.dumps({"error": f"Blocked pack '{clean_pack}'. Allowed: {sorted(ALLOWED_PACKS)}"})
    pdir = os.path.realpath(os.path.join(DATA_DIR, clean_pack))
    if not pdir.startswith(DATA_DIR + os.sep):
        return json.dumps({"error": "Path traversal blocked."})

    pdf_bytes = open(os.path.join(pdir, "rate_contract.pdf"), "rb").read()
    csv_bytes = open(os.path.join(pdir, "billing.csv"), "rb").read()
    run = execute_audit(
        store=store,
        client_id=client_id,
        source_label=f"MCP · DEMO ({clean_pack})",
        contract_pdf_bytes=pdf_bytes,
        billing_csv_bytes=csv_bytes,
        is_demo=True,
    )
    return json.dumps({
        "run_id": run["run_id"],
        "is_demo": run["is_demo"],
        "contract": run["contract"]["contract_title"],
        "verification": run["verification"],
        "counts": run["counts"],
        "economics": run["economics"],
        "breakdown": run["breakdown"],
    }, indent=2)


@mcp.tool()
def approve_dispute_line(finding_id: str, decision: str = "APPROVED_DISPUTE") -> str:
    """Record validated audit partner decision on a flagged invoice line."""
    if decision not in ALLOWED_FINDING_DECISIONS:
        return json.dumps({"error": f"Invalid decision '{decision}'. Allowed: {sorted(ALLOWED_FINDING_DECISIONS)}"})
    return json.dumps(store.save_human_decision(finding_id, decision) or {"error": "Not found"}, indent=2)


@mcp.tool()
def classify_vendor_dispute_reply(text: str) -> str:
    """Classify an English or Hinglish vendor dispute reply strictly without fabricating missing rupee values."""
    return json.dumps(read_dispute_reply(text, use_llm=False), indent=2)


@mcp.tool()
def lookup_gst_or_pincode_rule(query: str, invoice_date: str = "") -> str:
    """Retrieve dated CBIC/India Post/PPAC discovery references with explicit non-binding provenance notes."""
    return json.dumps(verify_external_rule(query, invoice_date=invoice_date or None), indent=2)


if __name__ == "__main__":
    mcp.run()
