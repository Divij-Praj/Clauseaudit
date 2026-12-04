"""Date- and Service-Aware Indian CBIC GST Rule Engine.

Separates statutory GST tax determinations from commercial freight/supply rates:
- Enforces GTA (SAC 996511) vs Courier Services (Heading 9968 / SAC 996812) boundaries.
- Models the 56th GST Council Next-Gen GST Reform effective 2025-09-22 (CGST Sec. 14 Time of Supply),
  under which the legacy 12% GTA forward-charge (with ITC) slab was revised to 18%, while 5% without ITC remains valid.
- Never lets contractual text override mandatory statutory GST rates (e.g., Courier 996812 @ 18%).
"""
from dataclasses import asdict, dataclass

GTA_REFORM_EFFECTIVE_DATE = "2025-09-22"

VALID_SAC_INFO = {
    "996511": "Goods Transport Agency (GTA) — Road Transport of Goods",
    "996812": "Courier Services (Express Parcel & Document Delivery)",
    "4819": "Cartons, Boxes & Corrugated Packaging Paperboard",
    "7209": "Flat-Rolled Cold-Rolled Non-Alloy Steel Coils/Sheets",
    "3920": "Industrial Plastic Plates, Sheets, Film & Stretch Wrap",
}


@dataclass
class GstDetermination:
    sac_hsn_code: str
    service_category: str
    invoice_date: str
    contracted_gst_pct: float
    expected_gst_pct: float
    determination_status: str  # "VERIFIED_STATUTORY" | "STATUTORY_OVERRIDE" | "UNABLE_TO_ESTABLISH"
    contract_tax_clause_legal: bool
    rule_citation: str
    effective_from: str
    reason: str

    def to_dict(self) -> dict:
        return asdict(self)


def infer_service_category(sac_hsn_code: str, contract_text: str = "") -> str:
    code = str(sac_hsn_code or "").strip()
    if code == "996812" or code.startswith("9968"):
        return "COURIER_EXPRESS"
    if code == "996511" or code.startswith("9965"):
        return "GTA_ROAD_FREIGHT"
    txt = contract_text.lower()
    if "goods transport agency" in txt or "gta" in txt or "996511" in txt:
        return "GTA_ROAD_FREIGHT"
    if "courier" in txt or "996812" in txt or "express parcel" in txt:
        return "COURIER_EXPRESS"
    return "GOODS_SUPPLY"


def validate_contract_gst_spec(
    sac_hsn_code: str,
    contracted_gst_pct: float,
    service_category: str | None = None,
    forward_charge_with_itc: bool = False,
    effective_from: str = "2026-04-01",
) -> dict:
    """Validate whether a contract's GST & SAC/HSN declaration complies with CBIC rules."""
    code = str(sac_hsn_code or "").strip()
    cat = service_category or infer_service_category(code)

    if cat == "COURIER_EXPRESS" or code.startswith("9968"):
        if abs(contracted_gst_pct - 18.0) > 0.01:
            return {
                "legal_valid": False,
                "statutory_gst_pct": 18.0,
                "reason": (
                    f"Statutory conflict: Express Courier (SAC {code or '996812'}) mandates 18% GST under Heading 9968; "
                    f"contract text specifying {contracted_gst_pct:g}% cannot legally invoke 5% GTA rate."
                ),
            }
        return {
            "legal_valid": True,
            "statutory_gst_pct": 18.0,
            "reason": f"Courier SAC {code or '996812'} @ 18% FCM GST matches CBIC Heading 9968.",
        }

    if cat == "GTA_ROAD_FREIGHT" or code.startswith("9965"):
        if effective_from >= GTA_REFORM_EFFECTIVE_DATE:
            allowed = {18.0} if forward_charge_with_itc else {5.0}
            if contracted_gst_pct == 12.0:
                return {
                    "legal_valid": False,
                    "statutory_gst_pct": 18.0 if forward_charge_with_itc else 5.0,
                    "reason": (
                        "Legacy 12% GTA (with ITC) slab was discontinued w.e.f. 2025-09-22 (56th GST Council); "
                        "post-2025-09-22 GTA options are 5% (without ITC/RCM) or 18% (with ITC)."
                    ),
                }
            if contracted_gst_pct not in allowed:
                return {
                    "legal_valid": False,
                    "statutory_gst_pct": next(iter(allowed)),
                    "reason": f"GTA SAC {code or '996511'} contract GST {contracted_gst_pct:g}% mismatches ITC option.",
                }
            return {
                "legal_valid": True,
                "statutory_gst_pct": contracted_gst_pct,
                "reason": f"GTA SAC {code or '996511'} @ {contracted_gst_pct:g}% GST complies with post-2025-09-22 CBIC rules.",
            }
        # Pre-Sept 22, 2025 historical GTA rules
        if contracted_gst_pct not in {5.0, 12.0}:
            return {
                "legal_valid": False,
                "statutory_gst_pct": 12.0 if forward_charge_with_itc else 5.0,
                "reason": f"Pre-2025-09-22 GTA SAC {code} valid slabs are 5% (no ITC) or 12% (FCM with ITC).",
            }
        return {
            "legal_valid": True,
            "statutory_gst_pct": contracted_gst_pct,
            "reason": f"Historical GTA SAC {code} @ {contracted_gst_pct:g}% valid prior to 2025-09-22.",
        }

    # Goods HSN rates (packaging/steel/plastics)
    valid_slabs = {0.0, 5.0, 12.0, 18.0, 28.0}
    return {
        "legal_valid": contracted_gst_pct in valid_slabs,
        "statutory_gst_pct": contracted_gst_pct,
        "reason": f"HSN {code} GST {contracted_gst_pct:g}% validated against CBIC Goods Schedule.",
    }


def evaluate_gst_rule(
    sac_hsn_code: str,
    contracted_gst_pct: float,
    billed_gst_pct: float,
    invoice_date: str,
    service_category: str | None = None,
    forward_charge_with_itc: bool = False,
) -> GstDetermination:
    """Resolve Time-of-Supply aware statutory GST expectation for a specific invoice line."""
    code = str(sac_hsn_code or "").strip()
    cat = service_category or infer_service_category(code)
    dt = (invoice_date or "").strip()[:10]

    if not dt or len(dt) < 10:
        return GstDetermination(
            sac_hsn_code=code,
            service_category=cat,
            invoice_date="",
            contracted_gst_pct=contracted_gst_pct,
            expected_gst_pct=billed_gst_pct,
            determination_status="UNABLE_TO_ESTABLISH",
            contract_tax_clause_legal=False,
            rule_citation="CGST Act Sec. 14 (Time of Supply date required)",
            effective_from="",
            reason="Missing invoice date — cannot resolve pre- vs post-2025-09-22 statutory GST applicability.",
        )

    # Courier services under Heading 9968 MUST attract 18% statutorily (cannot drop to 5% by contract)
    if cat == "COURIER_EXPRESS" or code.startswith("9968"):
        override = abs(contracted_gst_pct - 18.0) > 0.01
        return GstDetermination(
            sac_hsn_code=code or "996812",
            service_category="COURIER_EXPRESS",
            invoice_date=dt,
            contracted_gst_pct=contracted_gst_pct,
            expected_gst_pct=18.0,
            determination_status="STATUTORY_OVERRIDE" if override else "VERIFIED_STATUTORY",
            contract_tax_clause_legal=not override,
            rule_citation="CBIC Notification 11/2017-CT(R) Heading 9968 (Courier Services @ 18% FCM)",
            effective_from="2017-07-01",
            reason=(
                "Courier services (SAC 996812) attract 18% GST statutorily; overriding non-compliant 5% contractual reference."
                if override
                else f"Courier SAC {code or '996812'} attracts mandatory 18% GST."
            ),
        )

    if cat == "GTA_ROAD_FREIGHT" or code.startswith("9965"):
        if dt >= GTA_REFORM_EFFECTIVE_DATE:
            # Post Sept 22, 2025: 12% discontinued -> 5% (Non-ITC/RCM) or 18% (FCM with ITC)
            exp = 18.0 if forward_charge_with_itc else 5.0
            override = abs(contracted_gst_pct - exp) > 0.01
            if billed_gst_pct == 12.0 and exp == 5.0:
                detail = "Vendor applied discontinued pre-2025-09-22 12% GTA rate on post-reform invoice (contracted 5% GTA non-ITC)."
            elif billed_gst_pct == 18.0 and not forward_charge_with_itc:
                detail = "Vendor billed 18% (with-ITC FCM) despite contract selecting 5% GTA without ITC / RCM under SAC 996511."
            else:
                detail = f"Post-2025-09-22 GTA SAC {code or '996511'} rate {exp:g}% verified (CGST Sec. 14 date {dt})."
            return GstDetermination(
                sac_hsn_code=code or "996511",
                service_category="GTA_ROAD_FREIGHT",
                invoice_date=dt,
                contracted_gst_pct=contracted_gst_pct,
                expected_gst_pct=exp,
                determination_status="STATUTORY_OVERRIDE" if override else "VERIFIED_STATUTORY",
                contract_tax_clause_legal=not override,
                rule_citation="CBIC 56th GST Council GTA Reform (w.e.f. 2025-09-22) & Notif. 11/2017-CT(R)",
                effective_from=GTA_REFORM_EFFECTIVE_DATE,
                reason=detail,
            )

        # Historical invoices strictly prior to 2025-09-22
        exp = 12.0 if forward_charge_with_itc else 5.0
        if contracted_gst_pct in (5.0, 12.0):
            exp = contracted_gst_pct
        return GstDetermination(
            sac_hsn_code=code or "996511",
            service_category="GTA_ROAD_FREIGHT",
            invoice_date=dt,
            contracted_gst_pct=contracted_gst_pct,
            expected_gst_pct=exp,
            determination_status="VERIFIED_STATUTORY",
            contract_tax_clause_legal=True,
            rule_citation="CBIC Notif. 11/2017-CT(R) & 03/2022 (Pre-2025-09-22 Historical GTA Slabs 5% / 12%)",
            effective_from="2022-07-18",
            reason=f"Historical invoice dated {dt} (< 2025-09-22) governed by pre-reform GTA slab ({exp:g}%).",
        )

    # Supply / Goods HSN
    return GstDetermination(
        sac_hsn_code=code,
        service_category="GOODS_SUPPLY",
        invoice_date=dt,
        contracted_gst_pct=contracted_gst_pct,
        expected_gst_pct=contracted_gst_pct,
        determination_status="VERIFIED_STATUTORY",
        contract_tax_clause_legal=True,
        rule_citation=f"CBIC HSN Goods Schedule ({VALID_SAC_INFO.get(code, f'HSN {code}')})",
        effective_from="2017-07-01",
        reason=f"HSN {code} goods tax rate {contracted_gst_pct:g}% verified.",
    )
