"""ClauseAudit Model Context Protocol (MCP) Server for Bitsbee Ops & Claude Desktop."""
import json
import os

from mcp.server.mcpserver import MCPServer

from clauseaudit.cbic_verify import verify_external_rule
from clauseaudit.disputes import read_dispute_reply
from clauseaudit.pipeline import execute_audit
from clauseaudit.store import AuditStore

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(ROOT, "data")
DB_PATH = os.environ.get("CLAUSEAUDIT_DB", os.path.join(DATA_DIR, "clauseaudit.db"))

store = AuditStore(DB_PATH)
mcp = MCPServer("ClauseAudit")


@mcp.tool()
def audit_contract_pack(pack: str = "freight_pack", client_id: str = "vedic-naturals") -> str:
    """Compile rate contract PDF -> verify pricing invariants -> audit 1,200+ lines -> return recovered INR summary."""
    pdir = os.path.join(DATA_DIR, pack)
    pdf_bytes = open(os.path.join(pdir, "rate_contract.pdf"), "rb").read()
    csv_bytes = open(os.path.join(pdir, "billing.csv"), "rb").read()
    run = execute_audit(
        store=store, client_id=client_id, source_label=f"MCP · {pack}",
        contract_pdf_bytes=pdf_bytes, billing_csv_bytes=csv_bytes,
    )
    return json.dumps({
        "run_id": run["run_id"],
        "contract": run["contract"]["contract_title"],
        "verification": run["verification"],
        "counts": run["counts"],
        "economics": run["economics"],
        "breakdown": run["breakdown"],
    }, indent=2)


@mcp.tool()
def approve_dispute_line(finding_id: str, decision: str = "APPROVED_DISPUTE") -> str:
    """Record human audit partner decision on a flagged invoice line."""
    return json.dumps(store.save_human_decision(finding_id, decision) or {"error": "Not found"}, indent=2)


@mcp.tool()
def classify_vendor_dispute_reply(text: str) -> str:
    """Classify an English or Hinglish carrier/supplier dispute reply and extract Credit Note info."""
    return json.dumps(read_dispute_reply(text, use_llm=False), indent=2)


@mcp.tool()
def lookup_gst_or_pincode_rule(query: str) -> str:
    """Verify Indian SAC/HSN GST slabs, India Post metro pincode rules, or PPAC fuel index via Olostep/cache."""
    return json.dumps(verify_external_rule(query), indent=2)


if __name__ == "__main__":
    mcp.run()
