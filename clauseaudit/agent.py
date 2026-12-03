"""Bounded Tool-Using Dispute Evidence Agent (diagnoses contested findings & verifies external citations)."""
import json
import os
import time

from .cbic_verify import verify_external_rule

AGENT_TOOLS = [
    {
        "name": "verify_contract_clause",
        "description": "Retrieve the exact compiled clause text, page number, and deterministic math proof for a line finding.",
        "input_schema": {
            "type": "object",
            "properties": {"line_id": {"type": "string"}},
            "required": ["line_id"],
        },
    },
    {
        "name": "lookup_external_evidence",
        "description": "Query Olostep / CBIC / India Post / PPAC reference rules to verify GST SAC rates, metro pincodes, or fuel caps.",
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        },
    },
    {
        "name": "submit_forensic_brief",
        "description": "Finalize structured forensic dispute brief and recovery confidence.",
        "input_schema": {
            "type": "object",
            "properties": {
                "summary": {"type": "string"},
                "dispute_strength": {"type": "string", "enum": ["IRONCLAD", "NEEDS_HUMAN_CHECK"]},
                "recommended_action": {"type": "string"},
            },
            "required": ["summary", "dispute_strength", "recommended_action"],
        },
    },
]


def investigate_finding(
    finding: dict,
    contract_ast: dict,
    use_llm: bool = False,
    api_key: str | None = None,
    olostep_key: str | None = None,
) -> tuple[dict, dict]:
    steps: list[dict] = []
    citations: list[dict] = []
    olostep_calls = 0
    llm_calls = 0

    def run_tool(name: str, args: dict):
        nonlocal olostep_calls
        if name == "verify_contract_clause":
            return {
                "clause_id": finding.get("clause_id"),
                "page": finding.get("clause_page"),
                "quote": finding.get("clause_quote"),
                "math_proof": finding.get("math_proof"),
                "overcharge_inr": finding.get("overcharge"),
            }
        if name == "lookup_external_evidence":
            res = verify_external_rule(args.get("query", ""), olostep_key=olostep_key)
            citations.extend(res["citations"])
            if res["used_olostep"]:
                olostep_calls += 1
            return res
        return {"ok": True}

    if use_llm and (api_key or os.environ.get("ANTHROPIC_API_KEY")):
        try:
            import anthropic

            client = anthropic.Anthropic(api_key=api_key or os.environ.get("ANTHROPIC_API_KEY"))
            model = os.environ.get("LEDGERMIND_MODEL", "claude-haiku-5-5")
            msgs = [{
                "role": "user",
                "content": (
                    f"Build a forensic dispute evidence brief for finding {finding['line_id']} "
                    f"({finding['status']}, overcharge Rs {finding['overcharge']}) under contract {contract_ast.get('contract_title')}. "
                    f"Call verify_contract_clause and lookup_external_evidence, then submit_forensic_brief."
                ),
            }]
            for _ in range(4):
                msg = client.messages.create(
                    model=model, max_tokens=600, tools=AGENT_TOOLS, messages=msgs
                )
                llm_calls += 1
                tool_results = []
                blocks = list(msg.content)
                brief = None
                for blk in blocks:
                    if getattr(blk, "type", "") == "tool_use":
                        t0 = time.perf_counter()
                        if blk.name == "submit_forensic_brief":
                            brief = dict(blk.input or {})
                            out = {"accepted": True}
                        else:
                            out = run_tool(blk.name, blk.input or {})
                        steps.append({
                            "tool": blk.name,
                            "summary": json.dumps(out)[:140],
                            "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
                        })
                        tool_results.append({"type": "tool_result", "tool_use_id": blk.id, "content": json.dumps(out)})
                msgs.append({"role": "assistant", "content": blocks})
                if brief:
                    return {
                        "summary": brief["summary"],
                        "dispute_strength": brief["dispute_strength"],
                        "recommended_action": brief["recommended_action"],
                        "mode": f"llm:{model}",
                        "steps": steps,
                        "citations": citations[:3],
                    }, {"olostep_calls": olostep_calls, "llm_calls": llm_calls}
                if not tool_results:
                    break
                msgs.append({"role": "user", "content": tool_results})
        except Exception:
            steps.clear()
            citations.clear()

    # Deterministic tool-chain fallback
    t0 = time.perf_counter()
    c_out = run_tool("verify_contract_clause", {"line_id": finding.get("line_id", "")})
    steps.append({
        "tool": "verify_contract_clause",
        "summary": f"{c_out['clause_id']} (p.{c_out['page']}): Overcharge Rs {c_out['overcharge_inr']:,.2f}",
        "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
    })

    t1 = time.perf_counter()
    q = f"{finding.get('status', '')} {finding.get('metadata', {}).get('pincode', '')} {contract_ast.get('sac_hsn_code', '')}"
    e_out = run_tool("lookup_external_evidence", {"query": q})
    steps.append({
        "tool": "lookup_external_evidence",
        "summary": f"{len(e_out['citations'])} external ref(s) via {'Olostep' if e_out['used_olostep'] else 'reference cache'}",
        "latency_ms": round((time.perf_counter() - t1) * 1000, 1),
    })

    return {
        "summary": f"Contract breach under {finding.get('clause_id')} (Page {finding.get('clause_page')}): {finding.get('math_proof')}",
        "dispute_strength": "NEEDS_HUMAN_CHECK" if finding.get("needs_human_review") else "IRONCLAD",
        "recommended_action": "Include in itemized Debit Note dispute pack and deduct from pending vendor settlement.",
        "mode": "deterministic_tools",
        "steps": steps,
        "citations": citations[:3],
    }, {"olostep_calls": olostep_calls, "llm_calls": llm_calls}
