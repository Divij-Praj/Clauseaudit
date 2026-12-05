"""Deterministic Forensic Line-Item Audit Engine using Decimal arithmetic & strict RuleIR/GST abstention."""
import csv
import io
import math
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from .ast_schema import ContractRuleAST, RuleIR
from .gst_engine import evaluate_gst_rule
from .security import MAX_CELL_CHARS, MAX_CSV_COLS, MAX_CSV_ROWS

VIOLATION_LABELS = {
    "CLEAN": "Verified Clean",
    "UNABLE_TO_ESTABLISH": "Unable to Establish (Ambiguous / Missing Facts)",
    "DUPLICATE_LINE": "Duplicate AWB / Line Billed",
    "VOLUMETRIC_DIVISOR_INFLATION": "Volumetric Divisor Inflation",
    "WEIGHT_SLAB_OVERCHARGE": "Weight Slab Over-Rounding",
    "ZONE_MISMATCH": "Wrong Tariff Zone Applied",
    "FUEL_SURCHARGE_BREACH": "Fuel Surcharge Exceeds Cap",
    "BOGUS_ODA_SURCHARGE": "Bogus ODA on Metro Pincode",
    "RTO_OVERCHARGE": "RTO / COD Return Overcharge",
    "COD_FEE_INFLATION": "COD Fee Exceeds Contract",
    "GST_RATE_OVERCHARGE": "Wrong SAC / HSN GST Rate",
    "UNIT_RATE_OVERCHARGE": "Unit Rate Exceeds Contract",
    "VOLUME_REBATE_MISSED": "Contracted Volume Rebate Omitted",
    "SCHEME_UNAPPLIED": "Free-Goods Scheme Unapplied",
    "FREIGHT_OVERCHARGE": "Uncontracted Freight Charge",
}

ZERO = Decimal("0.00")
TOLERANCE = Decimal("1.00")


def _d(x, default: str = "0") -> Decimal:
    try:
        cleaned = str(x).replace(",", "").strip()
        if not cleaned:
            return Decimal(default)
        return Decimal(cleaned)
    except (InvalidOperation, TypeError, ValueError):
        return Decimal(default)


def q2(d: Decimal | float) -> Decimal:
    val = d if isinstance(d, Decimal) else Decimal(str(d))
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


@dataclass
class AuditFinding:
    line_id: str
    ref_no: str
    line_date: str
    status: str  # "CLEAN", "UNABLE_TO_ESTABLISH", or primary violation code
    violations: list[str] = field(default_factory=list)
    billed_total: float = 0.0
    expected_total: float = 0.0
    overcharge: float = 0.0
    commercial_overcharge: float = 0.0
    tax_overcharge: float = 0.0
    confidence: float = 0.99
    below_min_threshold: bool = False
    needs_human_review: bool = False
    review_reason: str = ""
    clause_id: str = ""
    clause_page: int = 1
    clause_quote: str = ""
    math_proof: str = ""
    metadata: dict = field(default_factory=dict)


def _clause_for(ast: ContractRuleAST, rule_type: str, fallback_id: str = "Clause 3.1") -> tuple[str, int, str]:
    for c in ast.clauses:
        if c.rule_type == rule_type:
            return c.clause_id, c.page, c.quote
    return fallback_id, 1, "Contract Rate Schedule"


def _rule_ir_for(ast: ContractRuleAST, rule_type: str) -> RuleIR | None:
    for r in ast.rule_ir:
        if r.rule_type == rule_type:
            return r
    return None


def _is_rule_blocked(ir: RuleIR | None) -> bool:
    return bool(ir and ir.approval_status in ("PENDING_APPROVAL", "REJECTED"))


def _audit_freight_lines(ast: ContractRuleAST, rows: list[dict], high_value_threshold: float) -> list[AuditFinding]:
    seen_awb: dict[str, str] = {}
    findings: list[AuditFinding] = []
    hv_thresh = q2(high_value_threshold)
    min_thresh = q2(ast.min_claim_threshold)

    zone_ir = _rule_ir_for(ast, "zone_matrix")
    vol_ir = _rule_ir_for(ast, "volumetric")
    fuel_ir = _rule_ir_for(ast, "fuel")
    oda_ir = _rule_ir_for(ast, "oda")
    rto_ir = _rule_ir_for(ast, "rto")
    gst_ir = _rule_ir_for(ast, "gst")

    zone_blocked = _is_rule_blocked(zone_ir) or len(ast.zone_rates) < 1
    vol_blocked = _is_rule_blocked(vol_ir) or ast.volumetric_divisor is None or ast.weight_slab_kg is None
    fuel_blocked = _is_rule_blocked(fuel_ir) or ast.fuel_cap_pct is None
    oda_blocked = _is_rule_blocked(oda_ir) or ast.oda_fee is None or ast.oda_excluded_metro_prefixes is None
    rto_blocked = _is_rule_blocked(rto_ir) or ast.rto_pct_of_forward is None
    eff_missing = not (ast.effective_from and ast.effective_to)

    for idx, r in enumerate(rows, start=1):
        line_id = str(r.get("line_id") or f"L{idx:04d}")
        awb = str(r.get("awb") or r.get("ref_no") or line_id).strip()
        line_date = str(r.get("date") or r.get("ship_date") or "").strip()[:10]
        svc_date = str(r.get("service_date") or "").strip()[:10] or None
        pay_date = str(r.get("payment_date") or "").strip()[:10] or None
        billed_total_d = q2(_d(r.get("total_billed")))

        if awb in seen_awb:
            cid, pg, qt = "Clause 2.1", 1, "Single-billing guarantee per unique AWB/Waybill."
            findings.append(AuditFinding(
                line_id=line_id, ref_no=awb, line_date=line_date, status="DUPLICATE_LINE",
                violations=["DUPLICATE_LINE"], billed_total=float(billed_total_d), expected_total=0.0,
                overcharge=float(billed_total_d), commercial_overcharge=float(billed_total_d), tax_overcharge=0.0,
                confidence=1.0, below_min_threshold=billed_total_d < min_thresh, needs_human_review=True,
                review_reason=f"Duplicate AWB already billed on {seen_awb[awb]}",
                clause_id=cid, clause_page=pg, clause_quote=qt,
                math_proof=f"AWB {awb} billed twice ({seen_awb[awb]} & {line_id}): expected Rs 0.00 vs billed Rs {float(billed_total_d):,.2f}",
                metadata={"duplicate_of": seen_awb[awb], "pincode": str(r.get("pincode", ""))},
            ))
            continue
        seen_awb[awb] = line_id

        # Require valid contract effective window coverage unless overridden by approved zone rule
        if eff_missing or (line_date and ast.effective_from and ast.effective_to and not (ast.effective_from <= line_date <= ast.effective_to)):
            reason = (
                "Contract effective dates missing — cannot validate invoice applicability."
                if eff_missing
                else f"Invoice date {line_date} is outside contract term ({ast.effective_from} to {ast.effective_to})."
            )
            findings.append(AuditFinding(
                line_id=line_id, ref_no=awb, line_date=line_date, status="UNABLE_TO_ESTABLISH",
                violations=[], billed_total=float(billed_total_d), expected_total=float(billed_total_d),
                overcharge=0.0, confidence=0.0, needs_human_review=True, review_reason=reason,
                clause_id="Clause 1.1", clause_page=1, clause_quote="Contract Effective Term",
                math_proof=f"ABSTAIN: {reason}", metadata={"pincode": str(r.get("pincode", ""))},
            ))
            continue

        expected_zone = str(r.get("expected_zone") or r.get("zone") or "").strip().upper()
        billed_zone = str(r.get("billed_zone") or expected_zone).strip().upper()

        if zone_blocked or vol_blocked or expected_zone not in ast.zone_rates:
            reason = (
                (vol_ir.ambiguity_reason if vol_ir and vol_ir.ambiguity_reason else "")
                or (zone_ir.ambiguity_reason if zone_ir and zone_ir.ambiguity_reason else "")
                or f"Unapproved or missing tariff/volumetric schedule for Zone '{expected_zone}'."
            )
            findings.append(AuditFinding(
                line_id=line_id, ref_no=awb, line_date=line_date, status="UNABLE_TO_ESTABLISH",
                violations=[], billed_total=float(billed_total_d), expected_total=float(billed_total_d),
                overcharge=0.0, confidence=0.35, needs_human_review=True, review_reason=reason,
                clause_id="Clause 3.1", clause_page=1, clause_quote="Tariff / Volumetric Schedule",
                math_proof=f"ABSTAIN: {reason}", metadata={"pincode": str(r.get("pincode", ""))},
            ))
            continue

        L, W, H = _d(r.get("length_cm")), _d(r.get("width_cm")), _d(r.get("height_cm"))
        dead_kg = _d(r.get("dead_weight_kg"))
        billed_wt = _d(r.get("billed_weight_kg"))
        pincode = str(r.get("pincode") or "").strip()
        is_rto = str(r.get("is_rto") or "N").strip().upper() in ("Y", "YES", "1", "TRUE")
        is_oda_claimed = str(r.get("is_oda_eligible") or "N").strip().upper() in ("Y", "YES", "1", "TRUE")
        cod_amt = _d(r.get("cod_amount"))

        billed_forward = q2(_d(r.get("billed_forward_freight")))
        billed_fuel_pct = _d(r.get("billed_fuel_pct"))
        billed_fuel = q2(_d(r.get("billed_fuel")))
        billed_oda = q2(_d(r.get("billed_oda")))
        billed_rto = q2(_d(r.get("billed_rto")))
        billed_cod = q2(_d(r.get("billed_cod_fee")))
        billed_gst_pct = _d(r.get("billed_gst_pct"))
        line_sac = str(r.get("sac_code") or ast.sac_hsn_code or "").strip()

        divisor_d = Decimal(str(ast.volumetric_divisor))
        slab_d = Decimal(str(ast.weight_slab_kg))
        vol_kg = ((L * W * H) / divisor_d).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP) if (L > 0 and W > 0 and H > 0) else Decimal("0")
        chg_kg = max(dead_kg, vol_kg)
        slabs = max(1, math.ceil(float(chg_kg / slab_d))) if chg_kg > 0 else 1
        expected_wt = q2(Decimal(slabs) * slab_d)

        zr = ast.zone_rates[expected_zone]
        exp_forward = q2(Decimal(str(zr["base"])) + Decimal(max(0, slabs - 1)) * Decimal(str(zr["addl"])))

        if fuel_blocked:
            exp_fuel = billed_fuel
        else:
            exp_fuel = q2(exp_forward * (Decimal(str(ast.fuel_cap_pct)) / Decimal("100")))

        if oda_blocked:
            exp_oda = billed_oda
        else:
            is_metro_exempt = any(pincode.startswith(p) for p in (ast.oda_excluded_metro_prefixes or []))
            exp_oda = ZERO if (is_metro_exempt or not is_oda_claimed) else q2(Decimal(str(ast.oda_fee)))

        if rto_blocked:
            exp_rto = billed_rto
            exp_cod = billed_cod
        else:
            exp_rto = q2(exp_forward * (Decimal(str(ast.rto_pct_of_forward)) / Decimal("100"))) if is_rto else ZERO
            if is_rto and ast.cod_waived_on_rto:
                exp_cod = ZERO
            elif cod_amt > 0 and ast.cod_pct is not None and ast.cod_min_fee is not None:
                exp_cod = max(q2(ast.cod_min_fee), q2(cod_amt * (Decimal(str(ast.cod_pct)) / Decimal("100"))))
            else:
                exp_cod = ZERO

        exp_taxable = q2(exp_forward + exp_fuel + exp_oda + exp_rto + exp_cod)

        gst_det = evaluate_gst_rule(
            sac_hsn_code=line_sac,
            contracted_gst_pct=ast.gst_rate_pct,
            billed_gst_pct=float(billed_gst_pct),
            invoice_date=line_date,
            service_category=ast.service_category if line_sac == ast.sac_hsn_code else None,
            forward_charge_with_itc=ast.forward_charge_with_itc,
            reverse_charge_applicable=ast.reverse_charge_applicable,
            recipient_gst_registered=ast.recipient_gst_registered,
            service_date=svc_date,
            payment_date=pay_date,
        )

        # If GST determination abstains (e.g., CGST Sec. 14 boundary lacking dates or unapproved GST_006),
        # never compute tax overcharge cleanly — abstain if billed_gst_pct differs or hold billed tax as baseline.
        gst_abstained = gst_det.determination_status == "UNABLE_TO_ESTABLISH" or (
            gst_ir is not None and gst_ir.approval_status == "REJECTED"
        )
        exp_gst_pct_d = billed_gst_pct if gst_abstained else Decimal(str(gst_det.expected_gst_pct))
        exp_gst = q2(exp_taxable * (exp_gst_pct_d / Decimal("100")))
        expected_total_d = q2(exp_taxable + exp_gst)

        violations: list[str] = []
        vol_4000 = ((L * W * H) / Decimal("4000")).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP) if (L > 0 and W > 0 and H > 0) else Decimal("0")
        exp_4000_wt = Decimal(max(1, math.ceil(float(max(dead_kg, vol_4000) / slab_d)))) * slab_d
        if vol_kg > 0 and billed_wt > expected_wt + Decimal("0.01") and abs(billed_wt - exp_4000_wt) <= Decimal("0.1"):
            violations.append("VOLUMETRIC_DIVISOR_INFLATION")
        elif billed_wt > expected_wt + Decimal("0.01"):
            violations.append("WEIGHT_SLAB_OVERCHARGE")

        if billed_zone != expected_zone:
            violations.append("ZONE_MISMATCH")
        if not fuel_blocked and (billed_fuel_pct > Decimal(str(ast.fuel_cap_pct)) + Decimal("0.1") or billed_fuel > exp_fuel + TOLERANCE):
            violations.append("FUEL_SURCHARGE_BREACH")
        if not oda_blocked and billed_oda > exp_oda + TOLERANCE:
            violations.append("BOGUS_ODA_SURCHARGE")
        if not rto_blocked:
            if is_rto and (billed_rto > exp_rto + TOLERANCE or (ast.cod_waived_on_rto and billed_cod > TOLERANCE)):
                violations.append("RTO_OVERCHARGE")
            elif billed_cod > exp_cod + TOLERANCE:
                violations.append("COD_FEE_INFLATION")

        gst_over = False
        if not gst_abstained and billed_gst_pct > exp_gst_pct_d + Decimal("0.1"):
            violations.append("GST_RATE_OVERCHARGE")
            gst_over = True

        # Ambiguity / unresolved abstention check when no hard confirmed breach exists
        abstain_reasons: list[str] = []
        if oda_blocked and billed_oda > TOLERANCE:
            abstain_reasons.append(oda_ir.ambiguity_reason if oda_ir and oda_ir.ambiguity_reason else "ODA schedule unapproved/missing.")
        if fuel_blocked and billed_fuel > TOLERANCE:
            abstain_reasons.append(fuel_ir.ambiguity_reason if fuel_ir and fuel_ir.ambiguity_reason else "Fuel surcharge cap unapproved/missing.")
        if rto_blocked and is_rto and billed_rto > ZERO:
            abstain_reasons.append(rto_ir.ambiguity_reason if rto_ir and rto_ir.ambiguity_reason else "RTO rate unapproved/missing.")
        if gst_abstained and (billed_gst_pct > ZERO and (ast.gst_rate_pct is None or abs(float(billed_gst_pct) - (ast.gst_rate_pct or 0.0)) > 0.1 or gst_det.determination_status == "UNABLE_TO_ESTABLISH")):
            # If invoice fell inside transition window or lacked tax election while billing tax > 0 -> abstain!
            if "transition" in gst_det.reason.lower() or "option" in gst_det.reason.lower() or "missing" in gst_det.reason.lower() or "rcm" in gst_det.reason.lower():
                abstain_reasons.append(gst_det.reason)

        if not violations and abstain_reasons:
            reason_txt = " ".join(abstain_reasons)
            rtype_ab = "oda" if (oda_blocked and billed_oda > TOLERANCE) else ("fuel" if (fuel_blocked and billed_fuel > TOLERANCE) else ("rto" if rto_blocked else "gst"))
            cid, pg, qt = _clause_for(ast, rtype_ab)
            findings.append(AuditFinding(
                line_id=line_id, ref_no=awb, line_date=line_date, status="UNABLE_TO_ESTABLISH",
                violations=[], billed_total=float(billed_total_d), expected_total=float(billed_total_d),
                overcharge=0.0, commercial_overcharge=0.0, tax_overcharge=0.0,
                confidence=oda_ir.confidence if (rtype_ab == "oda" and oda_ir) else 0.45,
                needs_human_review=True, review_reason=reason_txt,
                clause_id=cid, clause_page=pg, clause_quote=qt,
                math_proof=f"ABSTAIN (Unapproved/Indeterminate): {reason_txt}",
                metadata={"pincode": pincode, "potential_disputed_oda": float(billed_oda), "gst_determination": gst_det.to_dict()},
            ))
            continue

        overcharge_d = q2(max(ZERO, billed_total_d - expected_total_d))
        if overcharge_d <= TOLERANCE or not violations:
            findings.append(AuditFinding(
                line_id=line_id, ref_no=awb, line_date=line_date, status="CLEAN",
                billed_total=float(billed_total_d), expected_total=float(expected_total_d),
                overcharge=0.0, confidence=0.99,
                math_proof=f"Agreed within Rs 1 tolerance (expected Rs {float(expected_total_d):,.2f}; {gst_det.rule_citation})",
                metadata={"pincode": pincode, "zone": expected_zone, "gst_determination": gst_det.to_dict()},
            ))
            continue

        billed_taxable_d = q2(billed_total_d / (Decimal("1") + billed_gst_pct / Decimal("100"))) if billed_gst_pct > 0 else billed_total_d
        comm_over_d = q2(max(ZERO, billed_taxable_d - exp_taxable))
        tax_over_d = q2(max(ZERO, overcharge_d - comm_over_d)) if gst_over else q2(max(ZERO, (billed_total_d - billed_taxable_d) - exp_gst))

        primary = violations[0]
        rule_map = {
            "VOLUMETRIC_DIVISOR_INFLATION": "volumetric",
            "WEIGHT_SLAB_OVERCHARGE": "volumetric",
            "ZONE_MISMATCH": "zone_matrix",
            "FUEL_SURCHARGE_BREACH": "fuel",
            "BOGUS_ODA_SURCHARGE": "oda",
            "RTO_OVERCHARGE": "rto",
            "COD_FEE_INFLATION": "rto",
            "GST_RATE_OVERCHARGE": "gst",
        }
        rtype = rule_map.get(primary, "zone_matrix")
        cid, pg, qt = _clause_for(ast, rtype)
        ir_node = _rule_ir_for(ast, rtype)
        conf = ir_node.confidence if ir_node else 0.98
        needs_human = overcharge_d >= hv_thresh or primary == "BOGUS_ODA_SURCHARGE"
        review_reason = (
            f"ODA dispute on pincode {pincode} — verify against Contract Clause 5.3 metro list"
            if primary == "BOGUS_ODA_SURCHARGE"
            else (f"High-value line overcharge (Rs {float(overcharge_d):,.2f})" if needs_human else "")
        )

        tax_note = f" [{gst_det.reason}]" if primary == "GST_RATE_OVERCHARGE" else ""
        proof = (
            f"Dim {L:g}x{W:g}x{H:g}/{float(divisor_d):g}={float(vol_kg):.2f}kg (dead {float(dead_kg):.2f}kg -> {float(expected_wt)}kg slab, "
            f"Zone {expected_zone}): Base Rs {float(exp_forward):.2f} + Fuel({ast.fuel_cap_pct:g}%) Rs {float(exp_fuel):.2f}"
            + (f" + RTO Rs {float(exp_rto):.2f}" if exp_rto > 0 else "")
            + (f" + COD Rs {float(exp_cod):.2f}" if exp_cod > 0 else "")
            + f" + GST({float(exp_gst_pct_d):g}% {line_sac}) Rs {float(exp_gst):.2f} = Expected Rs {float(expected_total_d):,.2f} vs Billed Rs {float(billed_total_d):,.2f}.{tax_note}"
        )

        findings.append(AuditFinding(
            line_id=line_id, ref_no=awb, line_date=line_date, status=primary,
            violations=violations, billed_total=float(billed_total_d), expected_total=float(expected_total_d),
            overcharge=float(overcharge_d), commercial_overcharge=float(comm_over_d), tax_overcharge=float(tax_over_d),
            confidence=conf, below_min_threshold=overcharge_d < min_thresh,
            needs_human_review=needs_human, review_reason=review_reason,
            clause_id=cid, clause_page=pg, clause_quote=qt, math_proof=proof,
            metadata={
                "pincode": pincode, "expected_zone": expected_zone, "billed_zone": billed_zone,
                "expected_wt": float(expected_wt), "billed_wt": float(billed_wt),
                "billed_fuel_pct": float(billed_fuel_pct), "billed_gst_pct": float(billed_gst_pct),
                "sac_code": line_sac, "gst_determination": gst_det.to_dict(),
                "billed_forward": float(billed_forward), "billed_oda": float(billed_oda),
            },
        ))

    return findings


def _audit_supply_lines(ast: ContractRuleAST, rows: list[dict], high_value_threshold: float) -> list[AuditFinding]:
    seen_inv: dict[tuple[str, str], str] = {}
    qty_by_sku: dict[str, Decimal] = {}
    hv_thresh = q2(high_value_threshold)
    min_thresh = q2(ast.min_claim_threshold)

    for r in rows:
        sku = str(r.get("sku") or "").strip().upper()
        qty_by_sku[sku] = qty_by_sku.get(sku, Decimal("0")) + _d(r.get("qty"))

    findings: list[AuditFinding] = []
    for idx, r in enumerate(rows, start=1):
        line_id = str(r.get("line_id") or f"S{idx:04d}")
        inv_no = str(r.get("invoice_no") or r.get("ref_no") or line_id).strip()
        sku = str(r.get("sku") or "").strip().upper()
        line_date = str(r.get("date") or "").strip()[:10]
        billed_total_d = q2(_d(r.get("total_billed")))

        key = (inv_no, sku)
        if key in seen_inv:
            findings.append(AuditFinding(
                line_id=line_id, ref_no=f"{inv_no} ({sku})", line_date=line_date,
                status="DUPLICATE_LINE", violations=["DUPLICATE_LINE"],
                billed_total=float(billed_total_d), expected_total=0.0, overcharge=float(billed_total_d),
                commercial_overcharge=float(billed_total_d), confidence=1.0,
                below_min_threshold=billed_total_d < min_thresh,
                needs_human_review=True, review_reason=f"Duplicate invoice line already billed at {seen_inv[key]}",
                clause_id="Clause 2.1", clause_page=1, clause_quote="Single invoice per physical GRN delivery.",
                math_proof=f"Duplicate billing of {inv_no} / {sku}: expected Rs 0.00 vs billed Rs {float(billed_total_d):,.2f}",
            ))
            continue
        seen_inv[key] = line_id

        if sku not in ast.sku_rates:
            findings.append(AuditFinding(
                line_id=line_id, ref_no=f"{inv_no} ({sku})", line_date=line_date,
                status="UNABLE_TO_ESTABLISH", billed_total=float(billed_total_d), expected_total=float(billed_total_d),
                overcharge=0.0, confidence=0.0, needs_human_review=True,
                review_reason=f"SKU '{sku}' missing from compiled ContractRuleAST — no rate fabricated.",
                clause_id="Clause 3.1", clause_page=1, clause_quote="SKU Schedule",
                math_proof=f"ABSTAIN: SKU '{sku}' not found in contract rate schedule.",
            ))
            continue

        spec = ast.sku_rates[sku]
        qty = _d(r.get("qty"))
        billed_unit = _d(r.get("billed_unit_rate"))
        billed_rebate = _d(r.get("billed_rebate_pct"))
        billed_freight = q2(_d(r.get("billed_freight")))
        billed_gst_pct = _d(r.get("billed_gst_pct"))

        buy_q = ast.scheme_buy_qty or 0
        free_q = ast.scheme_free_qty or 0
        bundle = buy_q + free_q
        free_units = (int(qty) // bundle) * free_q if buy_q > 0 and bundle > 0 else 0
        paid_qty = max(Decimal("0"), qty - Decimal(free_units))
        unit_rate_d = Decimal(str(spec["unit_rate"]))
        gross = q2(paid_qty * unit_rate_d)

        tot_sku_qty = qty_by_sku.get(sku, qty)
        exp_rebate = max((Decimal(str(t["discount_pct"])) for t in ast.volume_rebates if tot_sku_qty >= Decimal(str(t["min_qty"]))), default=Decimal("0"))
        exp_taxable = q2(gross * (Decimal("1") - exp_rebate / Decimal("100")))
        exp_freight = ZERO if (ast.freight_free_above is not None and exp_taxable >= Decimal(str(ast.freight_free_above))) else billed_freight

        gst_det = evaluate_gst_rule(
            sac_hsn_code=str(spec.get("hsn") or ast.sac_hsn_code or "4819"),
            contracted_gst_pct=float(spec.get("gst_pct") or ast.gst_rate_pct or 18.0),
            billed_gst_pct=float(billed_gst_pct),
            invoice_date=line_date,
            service_category="GOODS_SUPPLY",
        )
        exp_gst_pct_d = Decimal(str(gst_det.expected_gst_pct)) if gst_det.expected_gst_pct is not None else billed_gst_pct
        exp_gst = q2((exp_taxable + exp_freight) * (exp_gst_pct_d / Decimal("100")))
        expected_total_d = q2(exp_taxable + exp_freight + exp_gst)

        violations = []
        if billed_unit > unit_rate_d + Decimal("0.05"):
            violations.append("UNIT_RATE_OVERCHARGE")
        if free_units > 0 and _d(r.get("billed_free_units")) < Decimal(free_units):
            violations.append("SCHEME_UNAPPLIED")
        if exp_rebate > billed_rebate + Decimal("0.1"):
            violations.append("VOLUME_REBATE_MISSED")
        if billed_freight > exp_freight + TOLERANCE:
            violations.append("FREIGHT_OVERCHARGE")
        gst_over = False
        if gst_det.determination_status != "UNABLE_TO_ESTABLISH" and billed_gst_pct > exp_gst_pct_d + Decimal("0.1"):
            violations.append("GST_RATE_OVERCHARGE")
            gst_over = True

        overcharge_d = q2(max(ZERO, billed_total_d - expected_total_d))
        if overcharge_d <= TOLERANCE or not violations:
            findings.append(AuditFinding(
                line_id=line_id, ref_no=f"{inv_no} ({sku})", line_date=line_date, status="CLEAN",
                billed_total=float(billed_total_d), expected_total=float(expected_total_d), overcharge=0.0,
                confidence=0.99, math_proof=f"Agreed (expected Rs {float(expected_total_d):,.2f})",
            ))
            continue

        comm_over_d = q2(max(ZERO, q2(billed_total_d / (Decimal("1") + billed_gst_pct / Decimal("100"))) - (exp_taxable + exp_freight))) if billed_gst_pct > 0 else overcharge_d
        tax_over_d = q2(max(ZERO, overcharge_d - comm_over_d)) if gst_over else ZERO

        primary = violations[0]
        rmap = {
            "UNIT_RATE_OVERCHARGE": "sku_rates",
            "VOLUME_REBATE_MISSED": "volume_rebate",
            "SCHEME_UNAPPLIED": "scheme",
            "FREIGHT_OVERCHARGE": "freight",
            "GST_RATE_OVERCHARGE": "sku_rates",
        }
        cid, pg, qt = _clause_for(ast, rmap.get(primary, "sku_rates"))
        needs_human = overcharge_d >= hv_thresh or primary == "VOLUME_REBATE_MISSED"
        proof = (
            f"Qty {qty:g} (free {free_units}) x Rs {float(unit_rate_d):.2f} - {float(exp_rebate):g}% rebate = Rs {float(exp_taxable):,.2f} "
            f"+ freight Rs {float(exp_freight):,.2f} + GST({float(exp_gst_pct_d):g}%) Rs {float(exp_gst):,.2f} = Expected Rs {float(expected_total_d):,.2f} "
            f"vs Billed Rs {float(billed_total_d):,.2f}"
        )
        findings.append(AuditFinding(
            line_id=line_id, ref_no=f"{inv_no} ({sku})", line_date=line_date, status=primary,
            violations=violations, billed_total=float(billed_total_d), expected_total=float(expected_total_d),
            overcharge=float(overcharge_d), commercial_overcharge=float(comm_over_d), tax_overcharge=float(tax_over_d),
            confidence=0.98, below_min_threshold=overcharge_d < min_thresh,
            needs_human_review=needs_human,
            review_reason=f"High-value clause breach (Rs {float(overcharge_d):,.2f})" if needs_human else "",
            clause_id=cid, clause_page=pg, clause_quote=qt, math_proof=proof,
            metadata={"sku": sku, "qty": float(qty), "exp_rebate": float(exp_rebate), "billed_rebate": float(billed_rebate)},
        ))
    return findings


def parse_billing_csv(csv_bytes: bytes) -> list[dict]:
    text = csv_bytes.decode("utf-8", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames or len(reader.fieldnames) > MAX_CSV_COLS:
        raise ValueError(f"Invalid CSV headers or column count exceeds {MAX_CSV_COLS} limit.")
    rows: list[dict] = []
    for i, r in enumerate(reader, start=1):
        if i > MAX_CSV_ROWS:
            raise ValueError(f"Billing CSV exceeds {MAX_CSV_ROWS:,} row limit.")
        clean_row = {
            (k[:64] if k else f"col_{idx}"): (str(v)[:MAX_CELL_CHARS] if v is not None else "")
            for idx, (k, v) in enumerate(r.items())
        }
        rows.append(clean_row)
    return rows


def audit_billing(ast: ContractRuleAST, billing_rows: list[dict], high_value_threshold: float = 1500.0) -> list[AuditFinding]:
    """Run deterministic line-by-line audit across billing rows (Decimal arithmetic, zero eval/exec)."""
    if ast.contract_type == "supply_material":
        return _audit_supply_lines(ast, billing_rows, high_value_threshold)
    return _audit_freight_lines(ast, billing_rows, high_value_threshold)
