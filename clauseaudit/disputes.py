"""Grouped Dispute Schedule builder, Credit Note tracker, and English/Hinglish vendor reply reader."""
import json
import os
import re
import urllib.parse
from collections import defaultdict

from .ast_schema import ContractRuleAST
from .auditor import VIOLATION_LABELS, AuditFinding

CN_ISSUED, ACCEPTED, CONTESTED, UNCLEAR = "CN_ISSUED", "ACCEPTED", "CONTESTED", "UNCLEAR"

CN_NO_RE = re.compile(r"\b(CN[-/ ]?[A-Z0-9/\-]{3,16})\b", re.I)
AMOUNT_RE = re.compile(r"(?:Rs\.?|₹|INR)\s*([\d,]+(?:\.\d{1,2})?)", re.I)


def build_dispute_pack(ast: ContractRuleAST, findings: list[AuditFinding], client_name: str) -> dict | None:
    """Group all overcharges into one formal clause-cited Debit Note / Dispute schedule."""
    flagged = [f for f in findings if f.status != "CLEAN" and f.overcharge > 0]
    if not flagged:
        return None

    by_cat = defaultdict(lambda: {"count": 0, "overcharge": 0.0, "clause_id": "", "clause_page": 1, "samples": []})
    total_overcharge = 0.0
    for f in flagged:
        total_overcharge += f.overcharge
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
    subject = f"Formal Billing Dispute & Debit Note: Rs {total_overcharge:,.2f} overcharge ({ast.contract_id})"
    email_body = (
        f"Dear {ast.vendor_name} billing team,\n\n"
        f"Our automated forensic audit of your monthly invoice against {ast.contract_title} ({ast.contract_id}) "
        f"identified Rs {total_overcharge:,.2f} in excess charges across {len(flagged)} line item(s):\n\n"
        + "\n".join(lines)
        + f"\n\nPlease find the line-by-line AWB/Invoice Excel proof attached and issue a Credit Note for "
          f"Rs {total_overcharge:,.2f} within 7 days (or adjust in the running settlement).\n\n"
          f"Audited on behalf of {client_name}\nClauseAudit Forensic Cost-Recovery Desk"
    )
    whatsapp = (
        f"Hello {ast.vendor_name}, auditing {client_name}'s bill against {ast.contract_id} caught "
        f"Rs {total_overcharge:,.0f} overbilling across {len(flagged)} lines ("
        + ", ".join(f"{VIOLATION_LABELS.get(k, k)}: Rs {v['overcharge']:,.0f}" for k, v in list(by_cat.items())[:3])
        + "). Itemized proof sent to email. Please share Credit Note no."
    )
    whatsapp_hi = (
        f"नमस्ते {ast.vendor_name}, {client_name} के बिल के ऑडिट में कॉन्ट्रैक्ट ({ast.contract_id}) के विरुद्ध "
        f"{len(flagged)} लाइनों में ₹{total_overcharge:,.0f} की अतिरिक्त बिलिंग मिली है। "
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
        "flagged_lines": len(flagged),
        "total_overcharge": total_overcharge,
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
        "dispatch_status": "Dispute Ready",
        "credit_note_recovered": 0.0,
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
            "summary": "Vendor contests the overcharge claim — requires human partner escalation.",
        }
    if cn_no or re.search(r"\b(credit note issued|issued cn|cn no|credited|credit note bhej|pass kar diya)\b", t, re.I):
        return {
            "class": CN_ISSUED,
            "cn_no": cn_no or "CN-PENDING-REF",
            "recovered_amount": amt,
            "method": "rules",
            "summary": f"Vendor issued Credit Note {cn_no or ''}".strip() + (f" for Rs {amt:,.2f}" if amt else ""),
        }
    if re.search(r"\b(accept|accepted|agree|agreed|rectif\w*|adjust\w*|next settlement|credit next|maan liya|kar denge)\b", t, re.I):
        return {
            "class": ACCEPTED,
            "cn_no": "",
            "recovered_amount": amt,
            "method": "rules",
            "summary": "Vendor accepts overcharge and commits to credit adjustment.",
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
                        "Classify this Indian vendor/courier dispute reply as JSON "
                        '{"class":"CN_ISSUED|ACCEPTED|CONTESTED|UNCLEAR","cn_no":"","recovered_amount":0,"summary":""}. '
                        f'Reply: """{text}"""'
                    ),
                }],
            )
            raw = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
            m = re.search(r"\{.*\}", raw, re.S)
            d = json.loads(m.group(0))
            cls = str(d.get("class", "UNCLEAR")).upper()
            if cls not in (CN_ISSUED, ACCEPTED, CONTESTED, UNCLEAR):
                cls = UNCLEAR
            return {
                "class": cls,
                "cn_no": str(d.get("cn_no", "")).upper(),
                "recovered_amount": float(d.get("recovered_amount", 0) or 0),
                "summary": str(d.get("summary", ""))[:180],
                "method": f"llm:{model}",
            }
        except Exception:
            out = classify_dispute_reply_rules(text)
            out["method"] = "rules (LLM fallback)"
            return out
    return classify_dispute_reply_rules(text)
