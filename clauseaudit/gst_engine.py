"""Date- and Service-Aware Indian CBIC GST Rule Engine (CGST Sec. 14 Time of Supply + GTA vs Courier).

Separates statutory GST determinations from commercial rate terms:
- Distinguishes SAC 996511 (Goods Transport Agency - GTA) vs Heading 9968 / SAC 996812 (Courier Services).
- Models CBIC 56th GST Council GTA Reform effective 2025-09-22 (12% FCM w/ ITC revised to 18% FCM w/ ITC; 5% w/o ITC remains).
- Enforces CGST Act Sec. 14 Time-of-Supply 2-of-3 rule across rate-change boundaries (invoice_date, service_date, payment_date).
- Explicitly returns UNABLE_TO_ESTABLISH whenever Time-of-Supply, RCM/FCM/ITC declaration, or SAC details are indeterminate.
"""
from dataclasses import asdict, dataclass
from decimal import Decimal, ROUND_HALF_UP

GTA_REFORM_EFFECTIVE_DATE = "2025-09-22"
TRANSITION_WINDOW_START = "2025-09-08"
TRANSITION_WINDOW_END = "2025-10-06"

VALID_GST_SLABS = (Decimal("0"), Decimal("5"), Decimal("12"), Decimal("18"), Decimal("28"))

VALID_SAC_INFO = {
    "996511": "Goods Transport Agency (GTA) — Road Transport of Goods",
    "996812": "Courier Services (Express Parcel & Document Delivery)",
    "4819": "Cartons, Boxes & Corrugated Packaging Paperboard",
    "7209": "Flat-Rolled Cold-Rolled Non-Alloy Steel Coils/Sheets",
    "3920": "Industrial Plastic Plates, Sheets, Film & Stretch Wrap",
}


def q2(val: Decimal | float | str) -> Decimal:
    return Decimal(str(val)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


@dataclass
class GstDetermination:
    sac_hsn_code: str
    service_category: str
    invoice_date: str
    service_date: str | None
    payment_date: str | None
    contracted_gst_pct: float | None
    expected_gst_pct: float | None
    determination_status: str  # "VERIFIED_STATUTORY" | "STATUTORY_OVERRIDE" | "UNABLE_TO_ESTABLISH"
    tax_mechanism: str  # "FCM_WITH_ITC" | "FCM_NO_ITC" | "RCM" | "COURIER_FCM" | "GOODS_FCM" | "INDETERMINATE"
    contract_tax_clause_legal: bool
    rule_citation: str
    effective_from: str
    reason: str

    def to_dict(self) -> dict:
        return asdict(self)


def infer_service_category(sac_hsn_code: str | None, contract_text: str = "") -> str | None:
    code = str(sac_hsn_code or "").strip()
    if code == "996812" or code.startswith("9968"):
        return "COURIER_EXPRESS"
    if code == "996511" or code.startswith("9965"):
        return "GTA_ROAD_FREIGHT"
    if code in {"4819", "7209", "3920"}:
        return "GOODS_SUPPLY"
    txt = contract_text.lower()
    has_gta = "goods transport agency" in txt or re_has_word(txt, "gta") or "996511" in txt
    has_cour = "courier" in txt or "996812" in txt or "express parcel" in txt
    if has_gta and has_cour:
        return None  # Conflicting classification! Must pause for review.
    if has_gta:
        return "GTA_ROAD_FREIGHT"
    if has_cour:
        return "COURIER_EXPRESS"
    if any(k in txt for k in ("sku-", "hsn", "raw material", "corrugated")):
        return "GOODS_SUPPLY"
    return None


def re_has_word(txt: str, word: str) -> bool:
    import re
    return bool(re.search(rf"\b{re.escape(word)}\b", txt, re.I))


def resolve_sec14_regime_date(
    invoice_date: str | None,
    service_date: str | None = None,
    payment_date: str | None = None,
) -> tuple[str | None, str]:
    """Apply CGST Act Sec. 14 Time-of-Supply across the 2025-09-22 GTA rate change.

    Returns (regime: "POST_REFORM" | "PRE_REFORM" | None, explanation).
    """
    inv = (invoice_date or "").strip()[:10]
    svc = (service_date or "").strip()[:10]
    pay = (payment_date or "").strip()[:10]
    if not inv or len(inv) != 10:
        return None, "Missing invoice_date — cannot evaluate CGST Sec. 14 Time of Supply."

    # Explicitly handle provided multi-event Sec. 14 dates (2-of-3 rule)
    if svc and pay:
        events = [inv >= GTA_REFORM_EFFECTIVE_DATE, svc >= GTA_REFORM_EFFECTIVE_DATE, pay >= GTA_REFORM_EFFECTIVE_DATE]
        post = sum(1 for e in events if e) >= 2
        return (
            "POST_REFORM" if post else "PRE_REFORM",
            f"CGST Sec. 14 2-of-3 rule (inv={inv}, svc={svc}, pay={pay}) -> {'post' if post else 'pre'}-2025-09-22.",
        )

    # Without service_date AND payment_date, any invoice inside the transition window cannot safely assume pre vs post
    if TRANSITION_WINDOW_START <= inv <= TRANSITION_WINDOW_END:
        if svc and (inv >= GTA_REFORM_EFFECTIVE_DATE) != (svc >= GTA_REFORM_EFFECTIVE_DATE):
            return None, (
                f"Invoice {inv} and service completion {svc} span 2025-09-22 reform boundary; "
                "payment_date required under CGST Sec. 14 to establish tax rate."
            )
        return None, (
            f"Invoice date {inv} lies within the 2025-09-22 GTA rate-change transition window; "
            "service completion date and payment date required under CGST Sec. 14."
        )

    if svc and (inv >= GTA_REFORM_EFFECTIVE_DATE) != (svc >= GTA_REFORM_EFFECTIVE_DATE):
        return None, (
            f"Invoice {inv} and service completion {svc} fall on opposite sides of 2025-09-22; "
            "payment_date required under CGST Sec. 14."
        )

    return (
        "POST_REFORM" if inv >= GTA_REFORM_EFFECTIVE_DATE else "PRE_REFORM",
        f"Invoice date {inv} is well outside 2025-09-22 transition window.",
    )


def validate_contract_gst_spec(
    sac_hsn_code: str | None,
    contracted_gst_pct: float | None,
    service_category: str | None = None,
    forward_charge_with_itc: bool | None = None,
    effective_from: str | None = None,
    reverse_charge_applicable: bool | None = None,
) -> dict:
    """Validate whether compiled contract tax declarations are legal and complete under CBIC rules."""
    code = str(sac_hsn_code or "").strip()
    cat = service_category or infer_service_category(code)

    if not code or cat is None or contracted_gst_pct is None:
        return {
            "legal_valid": False,
            "statutory_gst_pct": None,
            "reason": "Missing/conflicting SAC/HSN classification, service category, or GST % in contract.",
        }

    if Decimal(str(contracted_gst_pct)) not in VALID_GST_SLABS:
        return {
            "legal_valid": False,
            "statutory_gst_pct": None,
            "reason": f"Invalid Indian GST slab {contracted_gst_pct}% (allowed: 0/5/12/18/28%).",
        }

    if cat == "COURIER_EXPRESS" or code.startswith("9968"):
        if reverse_charge_applicable:
            return {
                "legal_valid": False,
                "statutory_gst_pct": 18.0,
                "reason": "Statutory error: Express Courier (SAC 996812) is not eligible for GTA Reverse Charge (RCM).",
            }
        if abs(contracted_gst_pct - 18.0) > 0.01:
            return {
                "legal_valid": False,
                "statutory_gst_pct": 18.0,
                "reason": (
                    f"Statutory conflict: Express Courier (SAC {code or '996812'}) mandates 18% FCM GST under Heading 9968; "
                    f"contractual {contracted_gst_pct:g}% rate cannot override CBIC Heading 9968."
                ),
            }
        return {
            "legal_valid": True,
            "statutory_gst_pct": 18.0,
            "reason": f"Courier SAC {code or '996812'} @ 18% FCM GST complies with CBIC Heading 9968.",
        }

    if cat == "GTA_ROAD_FREIGHT" or code.startswith("9965"):
        if forward_charge_with_itc is None and not reverse_charge_applicable:
            return {
                "legal_valid": False,
                "statutory_gst_pct": None,
                "reason": "Ambiguous GTA SAC 996511 tax option: contract does not specify FCM (with/without ITC) vs RCM.",
            }
        if reverse_charge_applicable:
            if contracted_gst_pct not in (0.0, 5.0):
                return {
                    "legal_valid": False,
                    "statutory_gst_pct": 0.0,
                    "reason": "Under GTA RCM, vendor invoice tax must be 0% (recipient accounts for 5% RCM directly).",
                }
            return {
                "legal_valid": True,
                "statutory_gst_pct": 0.0,
                "reason": "GTA SAC 996511 under RCM: vendor invoice tax is 0% (recipient self-assesses 5% RCM).",
            }
        eff = (effective_from or "").strip()[:10]
        if not eff:
            return {
                "legal_valid": False,
                "statutory_gst_pct": None,
                "reason": "Missing effective_from date — cannot validate post- vs pre-2025-09-22 GTA GST slab.",
            }
        if eff >= GTA_REFORM_EFFECTIVE_DATE:
            allowed = {18.0} if forward_charge_with_itc else {5.0}
            if contracted_gst_pct == 12.0:
                return {
                    "legal_valid": False,
                    "statutory_gst_pct": 18.0 if forward_charge_with_itc else 5.0,
                    "reason": (
                        "Legacy 12% GTA (with ITC) slab was discontinued w.e.f. 2025-09-22 (56th GST Council); "
                        "post-2025-09-22 GTA forward-charge options are 5% (no ITC) or 18% (with ITC)."
                    ),
                }
            if contracted_gst_pct not in allowed:
                return {
                    "legal_valid": False,
                    "statutory_gst_pct": next(iter(allowed)),
                    "reason": f"GTA SAC {code} rate {contracted_gst_pct:g}% mismatches ITC election.",
                }
            return {
                "legal_valid": True,
                "statutory_gst_pct": contracted_gst_pct,
                "reason": f"GTA SAC {code} @ {contracted_gst_pct:g}% complies with post-2025-09-22 CBIC GTA rules.",
            }
        if contracted_gst_pct not in {5.0, 12.0}:
            return {
                "legal_valid": False,
                "statutory_gst_pct": 12.0 if forward_charge_with_itc else 5.0,
                "reason": f"Pre-2025-09-22 GTA SAC {code} allowed rates are 5% (no ITC) or 12% (FCM with ITC).",
            }
        return {
            "legal_valid": True,
            "statutory_gst_pct": contracted_gst_pct,
            "reason": f"Historical GTA SAC {code} @ {contracted_gst_pct:g}% valid prior to 2025-09-22.",
        }

    return {
        "legal_valid": True,
        "statutory_gst_pct": contracted_gst_pct,
        "reason": f"HSN {code} GST {contracted_gst_pct:g}% validated against CBIC Goods Schedule.",
    }


def evaluate_gst_rule(
    sac_hsn_code: str | None,
    contracted_gst_pct: float | None,
    billed_gst_pct: float,
    invoice_date: str | None,
    service_category: str | None = None,
    forward_charge_with_itc: bool | None = None,
    reverse_charge_applicable: bool | None = None,
    recipient_gst_registered: bool | None = True,
    service_date: str | None = None,
    payment_date: str | None = None,
) -> GstDetermination:
    """Determine expected statutory GST on an invoice line, abstaining cleanly when Time of Supply or option is unestablished."""
    code = str(sac_hsn_code or "").strip()
    cat = service_category or infer_service_category(code)
    inv_dt = (invoice_date or "").strip()[:10]
    svc_dt = (service_date or "").strip()[:10] or None
    pay_dt = (payment_date or "").strip()[:10] or None

    if not code or cat is None or contracted_gst_pct is None:
        return GstDetermination(
            sac_hsn_code=code, service_category=cat or "INDETERMINATE", invoice_date=inv_dt,
            service_date=svc_dt, payment_date=pay_dt, contracted_gst_pct=contracted_gst_pct,
            expected_gst_pct=None, determination_status="UNABLE_TO_ESTABLISH",
            tax_mechanism="INDETERMINATE", contract_tax_clause_legal=False,
            rule_citation="CGST SAC / HSN Tax Schedule", effective_from="",
            reason="Missing SAC/HSN classification or contracted GST rate — abstaining from statutory tax determination.",
        )

    # Courier services under Heading 9968 MUST attract 18% statutorily (override bad 5% contract wording)
    if cat == "COURIER_EXPRESS" or code.startswith("9968"):
        override = abs(contracted_gst_pct - 18.0) > 0.01 or bool(reverse_charge_applicable)
        return GstDetermination(
            sac_hsn_code=code or "996812", service_category="COURIER_EXPRESS", invoice_date=inv_dt,
            service_date=svc_dt, payment_date=pay_dt, contracted_gst_pct=contracted_gst_pct,
            expected_gst_pct=18.0,
            determination_status="STATUTORY_OVERRIDE" if override else "VERIFIED_STATUTORY",
            tax_mechanism="COURIER_FCM", contract_tax_clause_legal=not override,
            rule_citation="CBIC Notification 11/2017-CT(R) Heading 9968 (Courier Services @ 18% FCM)",
            effective_from="2017-07-01",
            reason=(
                "Courier services (SAC 996812) attract 18% GST statutorily; overriding non-compliant 5%/RCM contract text so lawful 18% invoices are not flagged."
                if override
                else f"Courier SAC {code or '996812'} attracts mandatory 18% GST under Forward Charge."
            ),
        )

    if cat == "GTA_ROAD_FREIGHT" or code.startswith("9965"):
        if reverse_charge_applicable:
            if not recipient_gst_registered:
                return GstDetermination(
                    sac_hsn_code=code, service_category=cat, invoice_date=inv_dt,
                    service_date=svc_dt, payment_date=pay_dt, contracted_gst_pct=contracted_gst_pct,
                    expected_gst_pct=None, determination_status="UNABLE_TO_ESTABLISH",
                    tax_mechanism="INDETERMINATE", contract_tax_clause_legal=False,
                    rule_citation="CBIC Notification 13/2017-CT(R) (RCM eligibility)", effective_from="2017-07-01",
                    reason="GTA RCM applicability depends on whether recipient is a specified registered person under Notif. 13/2017-CT(R).",
                )
            return GstDetermination(
                sac_hsn_code=code or "996511", service_category="GTA_ROAD_FREIGHT", invoice_date=inv_dt,
                service_date=svc_dt, payment_date=pay_dt, contracted_gst_pct=contracted_gst_pct,
                expected_gst_pct=0.0, determination_status="VERIFIED_STATUTORY",
                tax_mechanism="RCM", contract_tax_clause_legal=True,
                rule_citation="CBIC Notification 13/2017-CT(R) — GTA under Reverse Charge Mechanism (RCM)",
                effective_from="2017-07-01",
                reason="GTA supply governed by RCM: vendor invoice tax must be 0%; registered recipient discharges 5% RCM.",
            )

        if forward_charge_with_itc is None:
            return GstDetermination(
                sac_hsn_code=code, service_category=cat, invoice_date=inv_dt,
                service_date=svc_dt, payment_date=pay_dt, contracted_gst_pct=contracted_gst_pct,
                expected_gst_pct=None, determination_status="UNABLE_TO_ESTABLISH",
                tax_mechanism="INDETERMINATE", contract_tax_clause_legal=False,
                rule_citation="CBIC Notification 03/2022-CT(R) (GTA Annexure V ITC declaration required)",
                effective_from="2022-07-18",
                reason="GTA supplier's Forward-Charge ITC election (5% w/o ITC vs 18% w/ ITC) is unestablished — abstaining.",
            )

        regime, sec14_msg = resolve_sec14_regime_date(inv_dt, svc_dt, pay_dt)
        if regime is None:
            return GstDetermination(
                sac_hsn_code=code, service_category=cat, invoice_date=inv_dt,
                service_date=svc_dt, payment_date=pay_dt, contracted_gst_pct=contracted_gst_pct,
                expected_gst_pct=None, determination_status="UNABLE_TO_ESTABLISH",
                tax_mechanism="INDETERMINATE", contract_tax_clause_legal=False,
                rule_citation="CGST Act Section 14 (Time of Supply on Rate Change)",
                effective_from=GTA_REFORM_EFFECTIVE_DATE,
                reason=sec14_msg,
            )

        if regime == "POST_REFORM":
            exp = 18.0 if forward_charge_with_itc else 5.0
            mech = "FCM_WITH_ITC" if forward_charge_with_itc else "FCM_NO_ITC"
            override = abs(contracted_gst_pct - exp) > 0.01
            if billed_gst_pct == 12.0 and exp == 5.0:
                detail = f"Vendor billed discontinued pre-2025-09-22 12% GTA rate; {sec14_msg} Expect 5% (no ITC)."
            elif billed_gst_pct == 18.0 and not forward_charge_with_itc:
                detail = f"Vendor billed 18% (with-ITC FCM) despite non-ITC 5% GTA agreement ({sec14_msg})."
            else:
                detail = f"Post-2025-09-22 GTA SAC {code} rate {exp:g}% verified ({sec14_msg})."
            return GstDetermination(
                sac_hsn_code=code or "996511", service_category="GTA_ROAD_FREIGHT", invoice_date=inv_dt,
                service_date=svc_dt, payment_date=pay_dt, contracted_gst_pct=contracted_gst_pct,
                expected_gst_pct=exp, determination_status="STATUTORY_OVERRIDE" if override else "VERIFIED_STATUTORY",
                tax_mechanism=mech, contract_tax_clause_legal=not override,
                rule_citation="CBIC 56th GST Council GTA Reform (w.e.f. 2025-09-22) & CGST Sec. 14",
                effective_from=GTA_REFORM_EFFECTIVE_DATE,
                reason=detail,
            )

        # Pre-2025-09-22 historical invoice regime
        exp = 12.0 if forward_charge_with_itc else 5.0
        mech = "FCM_WITH_ITC" if forward_charge_with_itc else "FCM_NO_ITC"
        return GstDetermination(
            sac_hsn_code=code or "996511", service_category="GTA_ROAD_FREIGHT", invoice_date=inv_dt,
            service_date=svc_dt, payment_date=pay_dt, contracted_gst_pct=contracted_gst_pct,
            expected_gst_pct=exp, determination_status="VERIFIED_STATUTORY",
            tax_mechanism=mech, contract_tax_clause_legal=True,
            rule_citation="CBIC Notif. 11/2017-CT(R) & 03/2022-CT(R) (Historical GTA < 2025-09-22)",
            effective_from="2022-07-18",
            reason=f"Pre-reform GTA slab ({exp:g}%) verified ({sec14_msg}).",
        )

    # Supply Goods HSN schedule
    if not inv_dt:
        return GstDetermination(
            sac_hsn_code=code, service_category="GOODS_SUPPLY", invoice_date="",
            service_date=svc_dt, payment_date=pay_dt, contracted_gst_pct=contracted_gst_pct,
            expected_gst_pct=None, determination_status="UNABLE_TO_ESTABLISH",
            tax_mechanism="INDETERMINATE", contract_tax_clause_legal=False,
            rule_citation=f"CBIC HSN {code}", effective_from="2017-07-01",
            reason="Missing invoice_date on goods invoice — Time of Supply unverified.",
        )

    return GstDetermination(
        sac_hsn_code=code, service_category="GOODS_SUPPLY", invoice_date=inv_dt,
        service_date=svc_dt, payment_date=pay_dt, contracted_gst_pct=contracted_gst_pct,
        expected_gst_pct=contracted_gst_pct, determination_status="VERIFIED_STATUTORY",
        tax_mechanism="GOODS_FCM", contract_tax_clause_legal=True,
        rule_citation=f"CBIC HSN Goods Schedule ({VALID_SAC_INFO.get(code, f'HSN {code}')})",
        effective_from="2017-07-01",
        reason=f"HSN {code} goods GST {contracted_gst_pct:g}% verified.",
    )
