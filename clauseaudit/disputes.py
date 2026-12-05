"""Grouped Dispute Schedule, 12-Stage Decimal Recovery State Machine & Vendor Reply Classifier."""
import json
import os
import re
import urllib.parse
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP

from .ast_schema import ContractRuleAST
from .auditor import VIOLATION_LABELS, AuditFinding

CN_ISSUED, ACCEPTED, ACKNOWLEDGED, CONTESTED, UNCLEAR = (
    "CN_ISSUED",
    "ACCEPTED",
    "ACKNOWLEDGED",
    "CONTESTED",
    "UNCLEAR",
)

RECOVERY_STAGES = [
    "CLAIM_DETECTED",
    "CLAIM_VALIDATED",
    "SUBMITTED",
    "VENDOR_ACKNOWLEDGED",
    "VENDOR_ACCEPTED",
    "CN_ISSUED",
    "CN_UTILIZED",
    "CASH_REFUND_RECEIVED",
    "BENEFIT_RECONCILED",
    "FEE_INVOICED",
    "FEE_PAID",
    "REVERSED",
]

CN_NO_RE = re.compile(r"\b(CN[-/ ]?[A-Z0-9/\-]{3,16})\b", re.I)
AMOUNT_RE = re.compile(r"(?:Rs\.?|₹|INR)\s*([\d,]+(?:\.\d{1,2})?)", re.I)
SETTLEMENT_REF_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9\-_/]{3,47}$")


def _d(val: float | str | Decimal) -> Decimal:
    cleaned = str(val if val is not None else 0).replace(",", "").strip() or "0"
    return Decimal(cleaned).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def validate_settlement_ref(ref: str) -> str:
    clean = (ref or "").strip()
    if not SETTLEMENT_REF_RE.fullmatch(clean):
        raise ValueError(
            "Valid settlement/CN reference required (4-48 alphanumeric chars, hyphens, slashes, or underscores)."
        )
    return clean


def build_dispute_pack(
    ast: ContractRuleAST,
    findings: list[AuditFinding],
    client_name: str,
    fee_rate_pct: float = 20.0,
) -> dict | None:
    """Group verified claimable findings into an itemized Debit Note with strict 12-stage Decimal ledger."""
    flagged = [f for f in findings if f.status not in ("CLEAN", "UNABLE_TO_ESTABLISH") and f.overcharge > 0]
    if not flagged:
        return None

    claim_eligible = [f for f in flagged if not f.below_min_threshold]
    below_threshold = [f for f in flagged if f.below_min_threshold]
    active_claims = claim_eligible or flagged

    by_cat = defaultdict(lambda: {"count": 0, "overcharge": Decimal("0.00"), "clause_id": "", "clause_page": 1, "samples": []})
    total_over_d = Decimal("0.00")
    comm_d = Decimal("0.00")
    tax_d = Decimal("0.00")

    for f in active_claims:
        ov = _d(f.overcharge)
        total_over_d += ov
        comm_d += _d(f.commercial_overcharge)
        tax_d += _d(f.tax_overcharge)
        b = by_cat[f.status]
        b["count"] += 1
        b["overcharge"] += ov
        b["clause_id"] = f.clause_id
        b["clause_page"] = f.clause_page
        if len(b["samples"]) < 4:
            b["samples"].append(f.ref_no)

    total_over = float(total_over_d)
    comm_total = float(comm_d)
    tax_total = float(tax_d)
    fee_pct_d = Decimal(str(fee_rate_pct))
    fee_est_d = (total_over_d * fee_pct_d / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    net_est_d = total_over_d - fee_est_d

    lines = []
    categories_out = []
    for cat, st in sorted(by_cat.items(), key=lambda kv: -kv[1]["overcharge"]):
        lbl = VIOLATION_LABELS.get(cat, cat)
        cat_ov = float(st["overcharge"])
        lines.append(
            f"- {lbl} ({st['count']} line(s), ref {', '.join(st['samples'])}): "
            f"Overcharge Rs {cat_ov:,.2f} — violates {st['clause_id']} (Page {st['clause_page']})"
        )
        categories_out.append({
            "category": cat,
            "label": lbl,
            "count": st["count"],
            "overcharge": cat_ov,
            "clause_id": st["clause_id"],
            "clause_page": st["clause_page"],
            "samples": st["samples"],
        })

    subject = f"Formal Billing Dispute & Debit Note: Rs {total_over:,.2f} overcharge ({ast.contract_id})"
    vendor_email = ast.vendor_email or ""
    vendor_phone = ast.vendor_phone or ""
    email_body = (
        f"Dear {ast.vendor_name} billing team,\n\n"
        f"Our forensic audit of your invoice ledger against {ast.contract_title} ({ast.contract_id}) "
        f"identified Rs {total_over:,.2f} in verified overcharges across {len(active_claims)} line item(s) "
        f"(Commercial Rate Errors: Rs {comm_total:,.2f} | Statutory GST Mismatches: Rs {tax_total:,.2f}):\n\n"
        + "\n".join(lines)
        + f"\n\nPlease review the attached Excel calculation schedule and issue a Credit Note for "
          f"Rs {total_over:,.2f} within 7 days.\n\n"
          f"Audited on behalf of {client_name}\nClauseAudit Forensic Cost-Recovery Desk"
    )
    whatsapp = (
        f"Hello {ast.vendor_name}, auditing {client_name}'s bill against {ast.contract_id} caught "
        f"Rs {total_over:,.0f} overbilling across {len(active_claims)} lines ("
        + ", ".join(f"{c['label']}: Rs {c['overcharge']:,.0f}" for c in categories_out[:3])
        + "). Itemized proof sent to email. Please share Credit Note reference."
    )
    whatsapp_hi = (
        f"नमस्ते {ast.vendor_name}, {client_name} के बिल के ऑडिट में कॉन्ट्रैक्ट ({ast.contract_id}) के विरुद्ध "
        f"{len(active_claims)} लाइनों में ₹{total_over:,.0f} की अतिरिक्त बिलिंग मिली है। "
        f"विस्तृत प्रमाण ईमेल कर दिया गया है, कृपया Credit Note नंबर साझा करें।"
    )
    digits = "".join(ch for ch in vendor_phone if ch.isdigit())
    if len(digits) == 10:
        digits = "91" + digits

    initial_stage = "CLAIM_VALIDATED" if any(f.overcharge >= ast.min_claim_threshold for f in active_claims) else "CLAIM_DETECTED"
    return {
        "dispute_id": f"DN-{ast.contract_id}",
        "vendor_name": ast.vendor_name,
        "vendor_gstin": ast.vendor_gstin or "UNSPECIFIED",
        "vendor_email": vendor_email,
        "vendor_phone": vendor_phone,
        "flagged_lines": len(active_claims),
        "below_threshold_skipped": len(below_threshold),
        "min_claim_threshold": ast.min_claim_threshold,
        "total_overcharge": total_over,
        "commercial_overcharge": comm_total,
        "tax_overcharge": tax_total,
        "fee_rate_pct": float(fee_rate_pct),
        "fee_basis": "VERIFIED_RECOVERED_BENEFIT",
        "firm_fee_20pct": float(fee_est_d),
        "client_net_80pct": float(net_est_d),
        "categories": categories_out,
        "subject": subject,
        "email_body": email_body,
        "whatsapp": whatsapp,
        "whatsapp_hi": whatsapp_hi,
        "mailto_url": f"mailto:{urllib.parse.quote(vendor_email)}?subject={urllib.parse.quote(subject)}&body={urllib.parse.quote(email_body)}" if vendor_email else "",
        "whatsapp_url": f"https://wa.me/{digits}?text={urllib.parse.quote(whatsapp)}" if digits else "",
        "recovery_stage": initial_stage,
        "dispatch_status": "Claim Validated (Awaiting Dispatch)",
        "accepted_amount": 0.0,
        "cn_issued_amount": 0.0,
        "cn_utilized_amount": 0.0,
        "cash_refund_amount": 0.0,
        "realized_benefit_amount": 0.0,
        "outstanding_balance": total_over,
        "reversed_amount": 0.0,
        "fee_invoiced_amount": 0.0,
        "fee_paid_amount": 0.0,
        "cash_realized_amount": 0.0,
        "firm_contingency_pending": 0.0,
        "firm_contingency_earned": 0.0,
        "credit_note_recovered": 0.0,
        "settlement_ref": "",
        "events": [],
        "reply": None,
    }


def classify_dispute_reply_rules(text: str) -> dict:
    """Classify vendor reply strictly without fabricating missing rupee amounts."""
    t = " ".join(str(text).split())
    cn_m = CN_NO_RE.search(t)
    amt_m = AMOUNT_RE.search(t)
    amt = float(_d(amt_m.group(1))) if amt_m else 0.0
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
            "summary": "Vendor contests the overcharge claim — requires human escalation.",
        }
    if cn_no or re.search(r"\b(credit note issued|issued cn|cn no|credited|credit note bhej|pass kar diya)\b", t, re.I):
        summary = f"Vendor referenced Credit Note {cn_no or 'PENDING_REF'}".strip()
        if amt > 0:
            summary += f" for Rs {amt:,.2f} (awaiting utilization/reconciliation)."
        else:
            summary += " — exact CN amount omitted; finance review required before booking balance."
        return {
            "class": CN_ISSUED,
            "cn_no": cn_no or "",
            "recovered_amount": amt,
            "method": "rules",
            "summary": summary,
        }
    if re.search(r"\b(accept|accepted|agree|agreed|rectif\w*|adjust\w*|next settlement|credit next|maan liya|kar denge)\b", t, re.I):
        return {
            "class": ACCEPTED,
            "cn_no": "",
            "recovered_amount": amt,
            "method": "rules",
            "summary": (
                f"Vendor accepted claim for Rs {amt:,.2f} (Credit Note pending issuance)."
                if amt > 0
                else "Vendor agreed in principle — no rupee amount stated; manual confirmation needed."
            ),
        }
    if re.search(r"\b(acknowledge|received|checking|reviewing|ticket|under review|dekh rahe)\b", t, re.I):
        return {
            "class": ACKNOWLEDGED,
            "cn_no": "",
            "recovered_amount": 0.0,
            "method": "rules",
            "summary": "Vendor acknowledged receipt and placed dispute under review.",
        }
    return {
        "class": UNCLEAR,
        "cn_no": "",
        "recovered_amount": 0.0,
        "method": "rules",
        "summary": "Reply ambiguous/non-committal — no acceptance assumed; partner review required.",
    }


def read_dispute_reply(text: str, use_llm: bool = False, api_key: str | None = None) -> dict:
    if not text or not text.strip():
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
                        "Classify this Indian vendor dispute reply (Hinglish/English) into JSON with keys: "
                        'class ("CN_ISSUED"|"ACCEPTED"|"ACKNOWLEDGED"|"CONTESTED"|"UNCLEAR"), '
                        "cn_no (empty string if absent), recovered_amount (0.0 if absent, never guess full claim), summary.\nReply: " + text
                    ),
                }],
            )
            raw = msg.content[0].text
            m = re.search(r"\{.*\}", raw, re.S)
            if m:
                parsed = json.loads(m.group(0))
                cls = parsed.get("class", UNCLEAR)
                if cls not in {CN_ISSUED, ACCEPTED, ACKNOWLEDGED, CONTESTED, UNCLEAR}:
                    cls = UNCLEAR
                return {
                    "class": cls,
                    "cn_no": str(parsed.get("cn_no") or ""),
                    "recovered_amount": max(0.0, float(_d(parsed.get("recovered_amount") or 0.0))),
                    "method": f"llm:{model}",
                    "summary": str(parsed.get("summary") or ""),
                }
        except Exception:
            pass
    return classify_dispute_reply_rules(text)
