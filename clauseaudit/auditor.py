"""Deterministic Forensic Line-Item Audit Engine.

Executes compiled ContractRuleAST rules line-by-line across 1,000+ invoice/shipment rows in milliseconds
with zero arithmetic drift, decomposing exact rupee overcharges to their governing contract clauses.
"""
import csv
import io
import math
from dataclasses import dataclass, field

from .ast_schema import ContractRuleAST

VIOLATION_LABELS = {
    "CLEAN": "Verified Clean",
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


def _f(x, default: float = 0.0) -> float:
    try:
        return round(float(str(x).replace(",", "").strip()), 4)
    except (TypeError, ValueError):
        return default


@dataclass
class AuditFinding:
    line_id: str
    ref_no: str
    line_date: str
    status: str  # "CLEAN" or primary violation code
    violations: list[str] = field(default_factory=list)
    billed_total: float = 0.0
    expected_total: float = 0.0
    overcharge: float = 0.0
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
    return fallback_id, 1, "Master Commercial Rate Schedule"


def _audit_freight_lines(ast: ContractRuleAST, rows: list[dict], high_value_threshold: float) -> list[AuditFinding]:
    seen_awb: dict[str, str] = {}
    findings: list[AuditFinding] = []

    for idx, r in enumerate(rows, start=1):
        line_id = str(r.get("line_id") or f"L{idx:04d}")
        awb = str(r.get("awb") or r.get("ref_no") or line_id).strip()
        line_date = str(r.get("date") or r.get("ship_date") or "")
        billed_total = round(_f(r.get("total_billed")), 2)

        # 1. Duplicate AWB detection
        if awb in seen_awb:
            cid, pg, qt = "Clause 2.1", 1, "Single-billing guarantee per unique AWB/Waybill."
            findings.append(AuditFinding(
                line_id=line_id,
                ref_no=awb,
                line_date=line_date,
                status="DUPLICATE_LINE",
                violations=["DUPLICATE_LINE"],
                billed_total=billed_total,
                expected_total=0.0,
                overcharge=billed_total,
                needs_human_review=True,
                review_reason=f"Duplicate AWB already billed on {seen_awb[awb]}",
                clause_id=cid,
                clause_page=pg,
                clause_quote=qt,
                math_proof=f"AWB {awb} billed twice ({seen_awb[awb]} & {line_id}): expected Rs 0.00 vs billed Rs {billed_total:,.2f}",
                metadata={"duplicate_of": seen_awb[awb], "pincode": str(r.get("pincode", ""))},
            ))
            continue
        seen_awb[awb] = line_id

        L = _f(r.get("length_cm"))
        W = _f(r.get("width_cm"))
        H = _f(r.get("height_cm"))
        dead_kg = _f(r.get("dead_weight_kg"))
        billed_wt = _f(r.get("billed_weight_kg"))
        expected_zone = str(r.get("expected_zone") or r.get("zone") or "C").strip().upper()
        billed_zone = str(r.get("billed_zone") or expected_zone).strip().upper()
        pincode = str(r.get("pincode") or "").strip()
        is_rto = str(r.get("is_rto") or "N").strip().upper() in ("Y", "YES", "1", "TRUE")
        is_oda_claimed = str(r.get("is_oda_eligible") or "N").strip().upper() in ("Y", "YES", "1", "TRUE")
        cod_amt = _f(r.get("cod_amount"))

        billed_forward = _f(r.get("billed_forward_freight"))
        billed_fuel_pct = _f(r.get("billed_fuel_pct"))
        billed_fuel = _f(r.get("billed_fuel"))
        billed_oda = _f(r.get("billed_oda"))
        billed_rto = _f(r.get("billed_rto"))
        billed_cod = _f(r.get("billed_cod_fee"))
        billed_gst_pct = _f(r.get("billed_gst_pct"))

        # Exact contract computation
        vol_kg = round((L * W * H) / ast.volumetric_divisor, 3) if (L and W and H) else 0.0
        chargeable_kg = max(dead_kg, vol_kg)
        slabs = max(1, math.ceil(chargeable_kg / ast.weight_slab_kg)) if chargeable_kg > 0 else 1
        expected_wt = round(slabs * ast.weight_slab_kg, 2)

        zr = ast.zone_rates.get(expected_zone) or {"base": 58.0, "addl": 38.0}
        exp_forward = round(zr["base"] + max(0, slabs - 1) * zr["addl"], 2)
        exp_fuel = round(exp_forward * (ast.fuel_cap_pct / 100.0), 2)
        is_metro_exempt = any(pincode.startswith(p) for p in ast.oda_excluded_metro_prefixes)
        exp_oda = 0.0 if (is_metro_exempt or not is_oda_claimed) else round(ast.oda_fee, 2)
        exp_rto = round(exp_forward * (ast.rto_pct_of_forward / 100.0), 2) if is_rto else 0.0
        exp_cod = 0.0 if (is_rto and ast.cod_waived_on_rto) or cod_amt <= 0 else max(
            ast.cod_min_fee, round(cod_amt * (ast.cod_pct / 100.0), 2)
        )
        exp_taxable = round(exp_forward + exp_fuel + exp_oda + exp_rto + exp_cod, 2)
        exp_gst = round(exp_taxable * (ast.gst_rate_pct / 100.0), 2)
        expected_total = round(exp_taxable + exp_gst, 2)

        # Attribute root-cause violations deterministically
        violations: list[str] = []
        vol_4000 = round((L * W * H) / 4000.0, 3) if (L and W and H) else 0.0
        if vol_kg > 0 and billed_wt > expected_wt + 0.01 and abs(billed_wt - math.ceil(max(dead_kg, vol_4000) / ast.weight_slab_kg) * ast.weight_slab_kg) <= 0.1:
            violations.append("VOLUMETRIC_DIVISOR_INFLATION")
        elif billed_wt > expected_wt + 0.01:
            violations.append("WEIGHT_SLAB_OVERCHARGE")

        if billed_zone != expected_zone:
            violations.append("ZONE_MISMATCH")
        if billed_fuel_pct > ast.fuel_cap_pct + 0.1 or billed_fuel > exp_fuel + 1.0:
            violations.append("FUEL_SURCHARGE_BREACH")
        if billed_oda > exp_oda + 1.0:
            violations.append("BOGUS_ODA_SURCHARGE")
        if is_rto and (billed_rto > exp_rto + 1.0 or (ast.cod_waived_on_rto and billed_cod > 1.0)):
            violations.append("RTO_OVERCHARGE")
        elif billed_cod > exp_cod + 1.0:
            violations.append("COD_FEE_INFLATION")
        if billed_gst_pct > ast.gst_rate_pct + 0.1:
            violations.append("GST_RATE_OVERCHARGE")

        overcharge = round(max(0.0, billed_total - expected_total), 2)
        if overcharge <= 1.0 or not violations:
            findings.append(AuditFinding(
                line_id=line_id,
                ref_no=awb,
                line_date=line_date,
                status="CLEAN",
                billed_total=billed_total,
                expected_total=expected_total,
                overcharge=0.0,
                math_proof=f"Agreed within Rs 1 tolerance (expected Rs {expected_total:,.2f})",
                metadata={"pincode": pincode, "zone": expected_zone},
            ))
            continue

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
        cid, pg, qt = _clause_for(ast, rule_map.get(primary, "zone_matrix"))
        needs_human = overcharge >= high_value_threshold or primary == "BOGUS_ODA_SURCHARGE"
        review_reason = (
            f"ODA dispute on pincode {pincode} — verify metro exemption"
            if primary == "BOGUS_ODA_SURCHARGE"
            else (f"High-value line overcharge (Rs {overcharge:,.2f})" if needs_human else "")
        )

        proof = (
            f"Dim {L:g}x{W:g}x{H:g}/{ast.volumetric_divisor:g}={vol_kg:.2f}kg (dead {dead_kg:.2f}kg -> {expected_wt}kg slab, "
            f"Zone {expected_zone}): Base Rs {exp_forward:.2f} + Fuel({ast.fuel_cap_pct:g}%) Rs {exp_fuel:.2f}"
            + (f" + RTO Rs {exp_rto:.2f}" if exp_rto else "")
            + (f" + COD Rs {exp_cod:.2f}" if exp_cod else "")
            + f" + GST({ast.gst_rate_pct:g}%) Rs {exp_gst:.2f} = Expected Rs {expected_total:,.2f} vs Billed Rs {billed_total:,.2f}"
        )

        findings.append(AuditFinding(
            line_id=line_id,
            ref_no=awb,
            line_date=line_date,
            status=primary,
            violations=violations,
            billed_total=billed_total,
            expected_total=expected_total,
            overcharge=overcharge,
            needs_human_review=needs_human,
            review_reason=review_reason,
            clause_id=cid,
            clause_page=pg,
            clause_quote=qt,
            math_proof=proof,
            metadata={
                "pincode": pincode,
                "expected_zone": expected_zone,
                "billed_zone": billed_zone,
                "expected_wt": expected_wt,
                "billed_wt": billed_wt,
                "billed_fuel_pct": billed_fuel_pct,
                "billed_gst_pct": billed_gst_pct,
                "billed_forward": billed_forward,
                "billed_oda": billed_oda,
            },
        ))

    return findings


def _audit_supply_lines(ast: ContractRuleAST, rows: list[dict], high_value_threshold: float) -> list[AuditFinding]:
    seen_inv: dict[tuple[str, str], str] = {}
    qty_by_sku: dict[str, float] = {}
    for r in rows:
        sku = str(r.get("sku") or "").strip().upper()
        qty_by_sku[sku] = qty_by_sku.get(sku, 0.0) + _f(r.get("qty"))

    findings: list[AuditFinding] = []
    for idx, r in enumerate(rows, start=1):
        line_id = str(r.get("line_id") or f"S{idx:04d}")
        inv_no = str(r.get("invoice_no") or r.get("ref_no") or line_id).strip()
        sku = str(r.get("sku") or "").strip().upper()
        line_date = str(r.get("date") or "")
        billed_total = round(_f(r.get("total_billed")), 2)

        key = (inv_no, sku)
        if key in seen_inv:
            findings.append(AuditFinding(
                line_id=line_id, ref_no=f"{inv_no} ({sku})", line_date=line_date,
                status="DUPLICATE_LINE", violations=["DUPLICATE_LINE"],
                billed_total=billed_total, expected_total=0.0, overcharge=billed_total,
                needs_human_review=True, review_reason=f"Duplicate invoice line already billed at {seen_inv[key]}",
                clause_id="Clause 2.1", clause_page=1, clause_quote="Single invoice per physical GRN delivery.",
                math_proof=f"Duplicate billing of {inv_no} / {sku}: expected Rs 0.00 vs billed Rs {billed_total:,.2f}",
            ))
            continue
        seen_inv[key] = line_id

        spec = ast.sku_rates.get(sku) or {"name": sku, "unit_rate": _f(r.get("billed_unit_rate")), "gst_pct": ast.gst_rate_pct}
        qty = _f(r.get("qty"))
        billed_unit = _f(r.get("billed_unit_rate"))
        billed_rebate = _f(r.get("billed_rebate_pct"))
        billed_freight = _f(r.get("billed_freight"))
        billed_gst_pct = _f(r.get("billed_gst_pct"))

        bundle = ast.scheme_buy_qty + ast.scheme_free_qty
        free_units = (int(qty) // bundle) * ast.scheme_free_qty if ast.scheme_buy_qty > 0 and bundle > 0 else 0
        paid_qty = max(0.0, qty - free_units)
        gross = round(paid_qty * spec["unit_rate"], 2)

        tot_sku_qty = qty_by_sku.get(sku, qty)
        exp_rebate = max((t["discount_pct"] for t in ast.volume_rebates if tot_sku_qty >= t["min_qty"]), default=0.0)
        exp_taxable = round(gross * (1.0 - exp_rebate / 100.0), 2)
        exp_freight = 0.0 if exp_taxable >= ast.freight_free_above else billed_freight
        exp_gst_pct = spec.get("gst_pct", ast.gst_rate_pct)
        exp_gst = round((exp_taxable + exp_freight) * (exp_gst_pct / 100.0), 2)
        expected_total = round(exp_taxable + exp_freight + exp_gst, 2)

        violations = []
        if billed_unit > spec["unit_rate"] + 0.05:
            violations.append("UNIT_RATE_OVERCHARGE")
        if free_units > 0 and _f(r.get("billed_free_units")) < free_units:
            violations.append("SCHEME_UNAPPLIED")
        if exp_rebate > billed_rebate + 0.1:
            violations.append("VOLUME_REBATE_MISSED")
        if billed_freight > exp_freight + 1.0:
            violations.append("FREIGHT_OVERCHARGE")
        if billed_gst_pct > exp_gst_pct + 0.1:
            violations.append("GST_RATE_OVERCHARGE")

        overcharge = round(max(0.0, billed_total - expected_total), 2)
        if overcharge <= 1.0 or not violations:
            findings.append(AuditFinding(
                line_id=line_id, ref_no=f"{inv_no} ({sku})", line_date=line_date, status="CLEAN",
                billed_total=billed_total, expected_total=expected_total, overcharge=0.0,
                math_proof=f"Agreed (expected Rs {expected_total:,.2f})",
            ))
            continue

        primary = violations[0]
        rmap = {
            "UNIT_RATE_OVERCHARGE": "sku_rates",
            "VOLUME_REBATE_MISSED": "volume_rebate",
            "SCHEME_UNAPPLIED": "scheme",
            "FREIGHT_OVERCHARGE": "freight",
            "GST_RATE_OVERCHARGE": "sku_rates",
        }
        cid, pg, qt = _clause_for(ast, rmap.get(primary, "sku_rates"))
        needs_human = overcharge >= high_value_threshold or primary == "VOLUME_REBATE_MISSED"
        proof = (
            f"Qty {qty:g} (free {free_units}) x Rs {spec['unit_rate']:.2f} - {exp_rebate:g}% rebate = Rs {exp_taxable:,.2f} "
            f"+ freight Rs {exp_freight:,.2f} + GST({exp_gst_pct:g}%) Rs {exp_gst:,.2f} = Expected Rs {expected_total:,.2f} "
            f"vs Billed Rs {billed_total:,.2f}"
        )
        findings.append(AuditFinding(
            line_id=line_id, ref_no=f"{inv_no} ({sku})", line_date=line_date, status=primary,
            violations=violations, billed_total=billed_total, expected_total=expected_total,
            overcharge=overcharge, needs_human_review=needs_human,
            review_reason=f"High-value clause breach (Rs {overcharge:,.2f})" if needs_human else "",
            clause_id=cid, clause_page=pg, clause_quote=qt, math_proof=proof,
            metadata={"sku": sku, "qty": qty, "exp_rebate": exp_rebate, "billed_rebate": billed_rebate},
        ))
    return findings


def parse_billing_csv(csv_bytes: bytes) -> list[dict]:
    text = csv_bytes.decode("utf-8", errors="replace")
    return list(csv.DictReader(io.StringIO(text)))


def audit_billing(ast: ContractRuleAST, billing_rows: list[dict], high_value_threshold: float = 1500.0) -> list[AuditFinding]:
    """Run deterministic line-by-line contract audit across billing lines."""
    if ast.contract_type == "supply_material":
        return _audit_supply_lines(ast, billing_rows, high_value_threshold)
    return _audit_freight_lines(ast, billing_rows, high_value_threshold)
