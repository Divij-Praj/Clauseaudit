"""Grouped Dispute Schedule builder, 8-Stage Recovery Realization Ledger & Hinglish reply classifier."""
import json
import os
import re
import urllib.parse
from collections import defaultdict

from .ast_schema import ContractRuleAST
from .auditor import VIOLATION_LABELS, AuditFinding

CN_ISSUED, ACCEPTED, CONTESTED, UNCLEAR = "CN_ISSUED", "ACCEPTED", "CONTESTED", "UNCLEAR"

RECOVERY_STAGES = [
    "DETECTED",
    "VALIDATED",
    "SUBMITTED",
    "VENDOR_ACCEPTED",
    "CN_ISSUED",
    "CN_UTILIZED",
    "CASH_REALIZED",
    "FEE_EARNED",
]

CN_NO_RE = re.compile(r"\b(CN[-/ ]?[A-Z0-9/\-]{3,16})\b", re.I)
AMOUNT_RE = re.compile(r"(?:Rs\.?|₹|INR)\s*([\d,]+(?:\.\d{1,2})?)", re.I)


def build_dispute_pack(ast: ContractRuleAST, findings: list[AuditFinding], client_name: str) -> dict | None:
    """Group overcharges into an itemized Debit Note schedule, filtering out UNABLE_TO_ESTABLISH & micro-claims."""
    flagged = [f for f in findings if f.status not in ("CLEAN", "UNABLE_TO_ESTABLISH") and f.overcharge > 0]
    if not flagged:
        return None

    claim_eligible = [f for f in flagged if not f.below_min_threshold]
    below_threshold = [f for f in flagged if f.below_min_threshold]
    active_claims = claim_eligible or flagged

    by_cat = defaultdict(lambda: {"count": 0, "overcharge": 0.0, "clause_id": "", "clause_page": 1, "samples": []})
    total_overcharge = 0.0
    commercial_total = 0.0
    tax_total = 0.0
    for f in active_claims:
        total_overcharge += f.overcharge
        commercial_total += f.commercial_overcharge
        tax_total += f.tax_overcharge
        b = by_cat[f.status]
        b["count"] += 1
        b["overcharge"] = round(b["overcharge"] + f.overcharge, 2)
        b["clause_id"] = f.clause_id
        b["clause_page"] = f.clause_page
        if len(b["samples"]) < 4:
            b["samples"].append(f.ref_no)

    lines = []
    for cat, st in sorted(by_cat.items(), key=lambda kv: -kv[1]["overcharge"]):
        lbl = VIOLATION_LABELS.get(cat, cat)
        lines.append(
            f"- {lbl} ({st['count']} line(s), ref {', '.join(st['samples'])}): "
            f"Overcharge Rs {st['overcharge']:,.2f} — violates {st['clause_id']} (Page {st['clause_page']})"
        )

    total_overcharge = round(total_overcharge, 2)
    commercial_total = round(commercial_total, 2)
    tax_total = round(tax_total, 2)
    subject = f"Formal Billing Dispute & Debit Note: Rs {total_overcharge:,.2f} overcharge ({ast.contract_id})"
    email_body = (
        f"Dear {ast.vendor_name} billing team,\n\n"
        f"Our forensic audit of your monthly invoice against {ast.contract_title} ({ast.contract_id}) "
        f"identified Rs {total_overcharge:,.2f} in verified excess charges across {len(active_claims)} line item(s) "
        f"(Commercial Rate Errors: Rs {commercial_total:,.2f} | Statutory GST Mismatches: Rs {tax_total:,.2f}):\n\n"
        + "\n".join(lines)
        + f"\n\nPlease find the line-by-line Excel proof attached and issue a Credit Note for "
          f"Rs {total_overcharge:,.2f} within 7 days (or adjust against next settlement).\n\n"
          f"Audited on behalf of {client_name}\nClauseAudit Forensic Cost-Recovery Desk"
    )
    whatsapp = (
        f"Hello {ast.vendor_name}, auditing {client_name}'s bill against {ast.contract_id} caught "
        f"Rs {total_overcharge:,.0f} overbilling across {len(active_claims)} lines ("
        + ", ".join(f"{VIOLATION_LABELS.get(k, k)}: Rs {v['overcharge']:,.0f}" for k, v in list(by_cat.items())[:3])
        + "). Itemized proof sent to email. Please share Credit Note no."
    )
    whatsapp_hi = (
        f"नमस्ते {ast.vendor_name}, {client_name} के बिल के ऑडिट में कॉन्ट्रैक्ट ({ast.contract_id}) के विरुद्ध "
        f"{len(active_claims)} लाइनों में ₹{total_overcharge:,.0f} की अतिरिक्त बिलिंग मिली है। "
        f"विस्तृत प्रमाण ईमेल कर दिया गया है, कृपया Credit Note नंबर साझा करें।"
    )
    digits = "".join(ch for ch in (ast.vendor_phone or "") if ch.isdigit())
    if len(digits) == 10:
        digits = "91" + digits

    return {
        "dispute_id": f"DN-{ast.contract_id}",
        "vendor_name": ast.vendor_name,
        "vendor_gstin": ast.vendor_gstin,
        "vendor_email": ast.vendor_email,
        "vendor_phone": ast.vendor_phone,
        "flagged_lines": len(active_claims),
        "below_threshold_skipped": len(below_threshold),
        "min_claim_threshold": ast.min_claim_threshold,
        "total_overcharge": total_overcharge,
        "commercial_overcharge": commercial_total,
        "tax_overcharge": tax_total,
        "firm_fee_20pct": round(total_overcharge * 0.20, 2),
        "client_net_80pct": round(total_overcharge * 0.80, 2),
        "categories": [
            {"category": k, "label": VIOLATION_LABELS.get(k, k), **v}
            for k, v in sorted(by_cat.items(), key=lambda kv: -kv[1]["overcharge"])
        ],
        "subject": subject,
        "email_body": email_body,
        "whatsapp": whatsapp,
        "whatsapp_hi": whatsapp_hi,
        "mailto_url": f"mailto:{urllib.parse.quote(ast.vendor_email)}?subject={urllib.parse.quote(subject)}&body={urllib.parse.quote(email_body)}",
        "whatsapp_url": f"https://wa.me/{digits}?text={urllib.parse.quote(whatsapp)}" if digits else "",
        "recovery_stage": "VALIDATED" if any(f.overcharge >= ast.min_claim_threshold for f in active_claims) else "DETECTED",
        "dispatch_status": "Dispute Validated (Ready)",
        "cn_issued_amount": 0.0,
        "cash_realized_amount": 0.0,
        "firm_contingency_pending": 0.0,
        "firm_contingency_earned": 0.0,
        "credit_note_recovered": 0.0,
        "settlement_ref": "",
        "reply": None,
    }


def classify_dispute_reply_rules(text: str) -> dict:
    t = " ".join(str(text).split())
    cn_m = CN_NO_RE.search(t)
    amt_m = AMOUNT_RE.search(t)
    amt = float(amt_m.group(1).replace(",", "")) if amt_m else 0.0
    cn_no = cn_m.group(1).upper() if cn_m else ""

    if re.search(
        r"\b(dispute|disagree|reject|decline|refuse|deny|valid charge|per circular|oda applies|cannot\s+(?:issue|approve|credit)|wrong claim|not\s+valid|nahi manenge|nahi denge|galat hai)\b",
        t,
        re.I,
    ):
        return {
            "class": CONTESTED,
            "cn_no": "",
            "recovered_amount": 0.0,
            "method": "rules",
            "summary": "Vendor contests the overcharge claim — escalated for human partner review.",
        }
    if cn_no or re.search(r"\b(credit note issued|issued cn|cn no|credited|credit note bhej|pass kar diya)\b", t, re.I):
        return {
            "class": CN_ISSUED,
            "cn_no": cn_no or "CN-PENDING-REF",
            "recovered_amount": amt,
            "method": "rules",
            "summary": f"Vendor issued Credit Note {cn_no or ''}".strip()
            + (f" for Rs {amt:,.2f} (awaiting settlement utilization)" if amt else " (awaiting utilization)"),
        }
    if re.search(r"\b(accept|accepted|agree|agreed|rectif\w*|adjust\w*|next settlement|credit next|maan liya|kar denge)\b", t, re.I):
        return {
            "class": ACCEPTED,
            "cn_no": "",
            "recovered_amount": amt,
            "method": "rules",
            "summary": "Vendor accepts overcharge and commits to settlement adjustment.",
        }
    return {
        "class": UNCLEAR,
        "cn_no": "",
        "recovered_amount": 0.0,
        "method": "rules",
        "summary": "Reply unclear — human audit partner should review.",
    }


def read_dispute_reply(text: str, use_llm: bool = False, api_key: str | None = None) -> dict:
    if not text.strip():
        return {"class": UNCLEAR, "cn_no": "", "recovered_amount": 0.0, "method": "none", "summary": "Empty reply"}
    if use_llm and (api_key or os.environ.get("ANTHROPIC_API_KEY")):
        try:
            import anthropic

            client = anthropic.Anthropic(api_key=api_key or os.environ.get("ANTHROPIC_API_KEY"))
            model = os.environ.get("LEDGERMIND_MODEL", "claude-haiku-5-5")
            msg = client.messages.create(
                model=model,
                max_tokens=220,
                messages=[{
                    "role": "user",
                    "content": (
                        "Classify this Indian vendor dispute reply (may be Hinglish/English) into JSON with keys: "
                        'class ("CN_ISSUED"|"ACCEPTED"|"CONTESTED"|"UNCLEAR"), cn_no, recovered_amount (float), summary.\nReply: ' + text
                    ),
                }],
            )
            raw = msg.content[0].text
            m = re.search(r"\{.*\}", raw, re.S)
            if m:
                parsed = json.loads(m.group(0))
                return {
                    "class": parsed.get("class", UNCLEAR),
                    "cn_no": str(parsed.get("cn_no") or ""),
                    "recovered_amount": float(parsed.get("recovered_amount") or 0.0),
                    "method": f"llm:{model}",
                    "summary": str(parsed.get("summary") or ""),
                }
        except Exception:
            pass
    return classify_dispute_reply_rules(text)
