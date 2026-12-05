"""Generate realistic multi-page Indian Rate Contract PDFs + 1,200-line & 300-line billing CSVs with ground truth."""
import csv
import math
import os
import random
import sys
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP


def _r2(val: float) -> float:
    return float(Decimal(str(val)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

ZONES = {
    "A": {"base": 36.0, "addl": 24.0},
    "B": {"base": 44.0, "addl": 30.0},
    "C": {"base": 58.0, "addl": 38.0},
    "D": {"base": 72.0, "addl": 48.0},
    "E": {"base": 88.0, "addl": 56.0},
}
METRO_PINS = ["110001", "400001", "560001", "600001", "700001", "500001", "380001", "302001"]
ODA_PINS = ["793001", "194101", "744101", "834009", "682601"]
STD_PINS = ["201301", "141001", "452001", "440001", "395001", "226001"]


def write_freight_contract_pdf(path: str):
    W, H = A4
    c = canvas.Canvas(path, pagesize=A4)

    # Page 1: Parties & General Governance
    c.setFont("Helvetica-Bold", 15)
    c.drawString(45, H - 55, "MASTER GTA ROAD FREIGHT RATE AGREEMENT")
    c.setFont("Helvetica", 10)
    c.drawString(45, H - 78, "Contract ID: MSA-DEL-2026-09  |  Effective: 2026-04-01 to 2027-03-31")
    c.drawString(45, H - 96, "Transport Agency: SwiftHaul Roadways & GTA Pvt Ltd")
    c.drawString(45, H - 112, "Vendor GSTIN: 27AABCS8412L1Z4  |  Billing: billing@swifthaul.in  |  +91 9820011223")
    c.drawString(45, H - 128, "Client: Vedic Naturals D2C Pvt Ltd (GSTIN: 08AABCV2910M1Z4)")
    c.line(45, H - 142, W - 45, H - 142)
    c.setFont("Helvetica-Bold", 11)
    c.drawString(45, H - 168, "Clause 2.1 Single Billing Integrity & Audit Right")
    c.setFont("Helvetica", 10)
    c.drawString(45, H - 186, "Each unique Air Waybill (AWB) shall be invoiced strictly once. Duplicate AWB entries are void.")
    c.drawString(45, H - 204, "All overcharges violating contracted slabs or surcharge caps shall be credited via Credit Note.")
    c.showPage()

    # Page 2: Zone Matrix, Volumetric & Fuel
    c.setFont("Helvetica-Bold", 12)
    c.drawString(45, H - 55, "Clause 3.1 Zone Slab Tariff Matrix (INR, Excl. Fuel & GST)")
    c.setFont("Helvetica", 10)
    y = H - 80
    for z, r in ZONES.items():
        c.drawString(55, y, f"Zone {z}: Base 500g = Rs. {r['base']:.2f}  |  Additional 500g = Rs. {r['addl']:.2f}")
        y -= 18

    c.setFont("Helvetica-Bold", 11)
    c.drawString(45, y - 18, "Clause 4.2 Volumetric Weight & Slab Rounding Formula")
    c.setFont("Helvetica", 10)
    c.drawString(45, y - 36, "Volumetric Divisor: 5000 (Volumetric kg = Length x Width x Height cm / 5000).")
    c.drawString(45, y - 52, "Base Weight Slab: 0.5 kg increments. Chargeable weight = max(Dead Weight, Volumetric Weight).")

    c.setFont("Helvetica-Bold", 11)
    c.drawString(45, y - 82, "Clause 5.1 Fuel Surcharge Hard Cap")
    c.setFont("Helvetica", 10)
    c.drawString(45, y - 100, "Fuel Surcharge Cap: 14.0% of Base Forward Freight. Carrier diesel index spikes are absorbed.")

    c.setFont("Helvetica-Bold", 11)
    c.drawString(45, y - 128, "Clause 5.3 Out-of-Delivery-Area (ODA) & Metro Exemptions")
    c.setFont("Helvetica", 10)
    c.drawString(45, y - 146, "ODA Surcharge: Rs. 150.00 flat only on designated remote pincodes.")
    c.drawString(45, y - 162, "Exempt Metro Prefixes: 11, 40, 56, 60, 70, 50, 38, 302 (Zero ODA permitted).")
    c.showPage()

    # Page 3: RTO, COD, Statutory GST
    c.setFont("Helvetica-Bold", 11)
    c.drawString(45, H - 55, "Clause 6.1 Return-to-Origin (RTO) & Cash-on-Delivery (COD) Fee Caps")
    c.setFont("Helvetica", 10)
    c.drawString(45, H - 75, "RTO freight is capped at 50.0% of Forward Freight. COD Fee is waived in full on RTO shipments.")
    c.drawString(45, H - 93, "COD Fee: 1.5% of COD order value or minimum Rs. 35.00 per delivered COD shipment.")

    c.setFont("Helvetica-Bold", 11)
    c.drawString(45, H - 125, "Clause 7.2 Statutory GST & SAC Classification")
    c.setFont("Helvetica", 10)
    c.drawString(45, H - 145, "GTA Services under SAC 996511 shall be billed at GST @ 5.0% without ITC (post 2025-09-22 CBIC rules).")
    c.save()


def build_freight_dataset(out_dir: str, n: int = 1200, seed: int = 42):
    os.makedirs(out_dir, exist_ok=True)
    write_freight_contract_pdf(os.path.join(out_dir, "rate_contract.pdf"))

    rng = random.Random(seed)
    start = date(2026, 11, 1)
    zone_keys = list(ZONES.keys())
    next_z = {"A": "B", "B": "C", "C": "D", "D": "E", "E": "E"}

    # Plant ~9% realistic Indian courier overcharges
    plant_plan = (
        ["VOLUMETRIC_DIVISOR_INFLATION"] * round(n * 0.022)
        + ["ZONE_MISMATCH"] * round(n * 0.015)
        + ["FUEL_SURCHARGE_BREACH"] * round(n * 0.015)
        + ["BOGUS_ODA_SURCHARGE"] * round(n * 0.012)
        + ["RTO_OVERCHARGE"] * round(n * 0.010)
        + ["GST_RATE_OVERCHARGE"] * round(n * 0.008)
        + ["WEIGHT_SLAB_OVERCHARGE"] * round(n * 0.008)
        + ["DUPLICATE_LINE"] * max(4, round(n * 0.005))
    )
    plant_plan += ["CLEAN"] * max(0, n - len(plant_plan))
    rng.shuffle(plant_plan)

    rows, truth = [], []
    line_num = 0
    for kind in plant_plan:
        line_num += 1
        lid = f"L{line_num:04d}"
        awb = f"SH{700000 + line_num}"
        dt = (start + timedelta(days=rng.randint(0, 29))).isoformat()
        L, W, H = rng.choice([(18, 12, 8), (24, 18, 12), (28, 22, 14), (15, 10, 8)])
        dead_kg = round(rng.uniform(0.35, 1.8), 2)
        exp_zone = rng.choice(zone_keys)
        pin = rng.choice(METRO_PINS if kind == "BOGUS_ODA_SURCHARGE" else (ODA_PINS if rng.random() < 0.04 else STD_PINS))
        is_oda_eligible = "Y" if pin in ODA_PINS else "N"
        is_rto = "Y" if (kind == "RTO_OVERCHARGE" or rng.random() < 0.08) else "N"
        cod_amt = round(rng.choice([0.0, 799.0, 1499.0, 2499.0]), 2)

        vol_5000 = round((L * W * H) / 5000.0, 3)
        chg_kg = max(dead_kg, vol_5000)
        exp_slabs = max(1, math.ceil(chg_kg / 0.5))
        exp_wt = round(exp_slabs * 0.5, 2)
        exp_fwd = round(ZONES[exp_zone]["base"] + max(0, exp_slabs - 1) * ZONES[exp_zone]["addl"], 2)
        exp_fuel = round(exp_fwd * 0.14, 2)
        exp_oda = 150.0 if is_oda_eligible == "Y" else 0.0
        exp_rto = round(exp_fwd * 0.50, 2) if is_rto == "Y" else 0.0
        exp_cod = 0.0 if (is_rto == "Y" or cod_amt <= 0) else max(35.0, round(cod_amt * 0.015, 2))
        exp_taxable = _r2(exp_fwd + exp_fuel + exp_oda + exp_rto + exp_cod)
        exp_total = _r2(exp_taxable * 1.05)

        # Apply planted trap
        b_wt, b_slabs = exp_wt, exp_slabs
        b_zone = exp_zone
        b_fuel_pct, b_oda, b_rto, b_cod, b_gst_pct = 14.0, exp_oda, exp_rto, exp_cod, 5.0

        if kind == "VOLUMETRIC_DIVISOR_INFLATION":
            # Force dimensions large enough that /4000 jumps a weight slab
            L, W, H = 26, 20, 12
            dead_kg = 0.45
            vol_5000 = round((L * W * H) / 5000.0, 3)  # 1.248 -> 1.5kg
            exp_slabs = max(1, math.ceil(max(dead_kg, vol_5000) / 0.5))
            exp_wt = round(exp_slabs * 0.5, 2)
            exp_fwd = round(ZONES[exp_zone]["base"] + max(0, exp_slabs - 1) * ZONES[exp_zone]["addl"], 2)
            exp_fuel = round(exp_fwd * 0.14, 2)
            exp_rto = round(exp_fwd * 0.50, 2) if is_rto == "Y" else 0.0
            exp_total = round((exp_fwd + exp_fuel + exp_oda + exp_rto + exp_cod) * 1.05, 2)

            vol_4000 = round((L * W * H) / 4000.0, 3)  # 1.56 -> 2.0kg
            b_slabs = max(1, math.ceil(max(dead_kg, vol_4000) / 0.5))
            b_wt = round(b_slabs * 0.5, 2)
        elif kind == "WEIGHT_SLAB_OVERCHARGE":
            b_slabs = exp_slabs + 2
            b_wt = round(b_slabs * 0.5, 2)
        elif kind == "ZONE_MISMATCH":
            if exp_zone == "E":
                exp_zone = "B"
                exp_fwd = round(ZONES[exp_zone]["base"] + max(0, exp_slabs - 1) * ZONES[exp_zone]["addl"], 2)
                exp_fuel = round(exp_fwd * 0.14, 2)
                exp_rto = round(exp_fwd * 0.50, 2) if is_rto == "Y" else 0.0
                exp_total = round((exp_fwd + exp_fuel + exp_oda + exp_rto + exp_cod) * 1.05, 2)
            b_zone = next_z[exp_zone]
        elif kind == "FUEL_SURCHARGE_BREACH":
            b_fuel_pct = 21.0
        elif kind == "BOGUS_ODA_SURCHARGE":
            b_oda = 150.0
        elif kind == "RTO_OVERCHARGE":
            b_rto = exp_fwd  # billed 100% instead of 50%
            if cod_amt > 0:
                b_cod = max(35.0, round(cod_amt * 0.015, 2))
        elif kind == "GST_RATE_OVERCHARGE":
            b_gst_pct = rng.choice([18.0, 12.0])  # unauthorized 18% with-ITC FCM or discontinued 12% post-2025-09-22 slab

        b_fwd = round(ZONES[b_zone]["base"] + max(0, b_slabs - 1) * ZONES[b_zone]["addl"], 2)
        b_fuel = round(b_fwd * (b_fuel_pct / 100.0), 2)
        if kind == "RTO_OVERCHARGE":
            b_rto = b_fwd
        b_taxable = _r2(b_fwd + b_fuel + b_oda + b_rto + b_cod)
        b_total = _r2(b_taxable * (1.0 + b_gst_pct / 100.0))

        row = {
            "line_id": lid, "awb": awb, "date": dt,
            "length_cm": L, "width_cm": W, "height_cm": H, "dead_weight_kg": dead_kg,
            "billed_weight_kg": b_wt, "expected_zone": exp_zone, "billed_zone": b_zone,
            "pincode": pin, "is_oda_eligible": is_oda_eligible, "is_rto": is_rto, "cod_amount": cod_amt,
            "billed_forward_freight": b_fwd, "billed_fuel_pct": b_fuel_pct, "billed_fuel": b_fuel,
            "billed_oda": b_oda, "billed_rto": b_rto, "billed_cod_fee": b_cod,
            "billed_gst_pct": b_gst_pct, "total_billed": b_total,
        }
        rows.append(row)
        expected_status = "CLEAN" if kind == "DUPLICATE_LINE" else kind
        overcharge = 0.0 if expected_status == "CLEAN" else round(max(0.0, b_total - exp_total), 2)
        truth.append({"line_id": lid, "expected_status": expected_status, "expected_overcharge": overcharge})

        if kind == "DUPLICATE_LINE":
            line_num += 1
            dup_id = f"L{line_num:04d}"
            rows.append(dict(row, line_id=dup_id))
            truth.append({"line_id": dup_id, "expected_status": "DUPLICATE_LINE", "expected_overcharge": b_total})

    with open(os.path.join(out_dir, "billing.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    with open(os.path.join(out_dir, "ground_truth.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["line_id", "expected_status", "expected_overcharge"])
        w.writeheader()
        w.writerows(truth)


def write_supply_contract_pdf(path: str):
    W, H = A4
    c = canvas.Canvas(path, pagesize=A4)
    c.setFont("Helvetica-Bold", 15)
    c.drawString(45, H - 55, "MASTER RAW MATERIAL & PACKAGING SUPPLY AGREEMENT")
    c.setFont("Helvetica", 10)
    c.drawString(45, H - 78, "Contract ID: MSA-BP-2026-04  |  Effective: 2026-04-01 to 2027-03-31")
    c.drawString(45, H - 96, "Supplier: BharatPack Industrial Supplies LLP")
    c.drawString(45, H - 112, "Vendor GSTIN: 24AABCB5120Q1Z8  |  accounts@bharatpack.in  |  +91 9825044110")
    c.line(45, H - 128, W - 45, H - 128)

    c.setFont("Helvetica-Bold", 11)
    c.drawString(45, H - 155, "Clause 3.1 Contracted Unit Rates & HSN Tax Schedule")
    c.setFont("Helvetica", 10)
    c.drawString(55, H - 175, "SKU-KRAFT-5PLY | 5-Ply Corrugated Box (18x14x10) | Rs. 42.00 | HSN 4819 | 18.0%")
    c.drawString(55, H - 193, "SKU-STEEL-CR | CR Steel Coil Sheet (per kg) | Rs. 68.50 | HSN 7209 | 18.0%")
    c.drawString(55, H - 211, "SKU-STRETCH-FILM | Industrial Stretch Wrap Roll | Rs. 310.00 | HSN 3920 | 18.0%")
    c.drawString(55, H - 227, "Standard GST @ 18.0% across HSN 4819/7209/3920 under B2B Forward Charge with ITC.")

    c.setFont("Helvetica-Bold", 11)
    c.drawString(45, H - 245, "Clause 4.1 Monthly Volume Rebate Slabs")
    c.setFont("Helvetica", 10)
    c.drawString(55, H - 265, "Tier 1: >= 5,000 units -> 4.0% rebate on monthly SKU total")
    c.drawString(55, H - 283, "Tier 2: >= 12,000 units -> 7.0% rebate on monthly SKU total")

    c.setFont("Helvetica-Bold", 11)
    c.drawString(45, H - 315, "Clause 4.3 Trade Free-Goods Scheme")
    c.setFont("Helvetica", 10)
    c.drawString(55, H - 335, "Buy 10 Get 1 Free on every invoice batch of 11 units per SKU.")

    c.setFont("Helvetica-Bold", 11)
    c.drawString(45, H - 365, "Clause 5.2 Freight Allowance Threshold")
    c.setFont("Helvetica", 10)
    c.drawString(55, H - 385, "Freight free above Rs. 50,000 per single order.")
    c.save()


def build_supply_dataset(out_dir: str, n: int = 300, seed: int = 99):
    os.makedirs(out_dir, exist_ok=True)
    write_supply_contract_pdf(os.path.join(out_dir, "rate_contract.pdf"))
    rng = random.Random(seed)
    skus = [
        ("SKU-KRAFT-5PLY", 42.0, 18.0, 14000),  # crosses Tier 2 (7%)
        ("SKU-STEEL-CR", 68.5, 18.0, 6500),     # crosses Tier 1 (4%)
        ("SKU-STRETCH-FILM", 310.0, 18.0, 1200),  # < 5000 (0%)
    ]
    rows, truth = [], []
    per_sku = n // len(skus)
    idx = 0
    start = date(2026, 11, 1)

    for sku, rate, gst_pct, target_qty in skus:
        avg_q = max(22, target_qty // per_sku)
        for j in range(per_sku):
            idx += 1
            lid = f"S{idx:04d}"
            inv = f"BP/26-27/{1000 + idx}"
            dt = (start + timedelta(days=rng.randint(0, 27))).isoformat()
            qty = rng.randint(max(11, avg_q - 8), avg_q + 8)
            free_exp = (qty // 11) * 1
            paid_q = qty - free_exp
            rebate_exp = 7.0 if target_qty >= 12000 else (4.0 if target_qty >= 5000 else 0.0)
            exp_taxable = round(paid_q * rate * (1.0 - rebate_exp / 100.0), 2)
            exp_fr = 1200.0 if exp_taxable < 50000 and rng.random() < 0.3 else 0.0
            exp_total = round((exp_taxable + exp_fr) * (1.0 + gst_pct / 100.0), 2)

            kind = "CLEAN"
            b_rate, b_free, b_rebate, b_fr, b_gst = rate, free_exp, rebate_exp, exp_fr, gst_pct
            if j == 5:
                kind = "UNIT_RATE_OVERCHARGE"
                b_rate = round(rate * 1.12, 2)
            elif j == 12 and free_exp > 0:
                kind = "SCHEME_UNAPPLIED"
                b_free = 0
            elif j == 20 and rebate_exp > 0:
                kind = "VOLUME_REBATE_MISSED"
                b_rebate = 0.0
            elif j == 28 and exp_taxable >= 50000:
                kind = "FREIGHT_OVERCHARGE"
                b_fr = 1850.0
            elif j == 35:
                kind = "GST_RATE_OVERCHARGE"
                b_gst = 28.0

            b_paid = qty - b_free
            b_taxable = round(b_paid * b_rate * (1.0 - b_rebate / 100.0), 2)
            b_total = round((b_taxable + b_fr) * (1.0 + b_gst / 100.0), 2)

            rows.append({
                "line_id": lid, "invoice_no": inv, "date": dt, "sku": sku,
                "qty": qty, "billed_unit_rate": b_rate, "billed_free_units": b_free,
                "billed_rebate_pct": b_rebate, "billed_freight": b_fr,
                "billed_gst_pct": b_gst, "total_billed": b_total,
            })
            truth.append({
                "line_id": lid,
                "expected_status": kind,
                "expected_overcharge": 0.0 if kind == "CLEAN" else round(max(0.0, b_total - exp_total), 2),
            })

    with open(os.path.join(out_dir, "billing.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    with open(os.path.join(out_dir, "ground_truth.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["line_id", "expected_status", "expected_overcharge"])
        w.writeheader()
        w.writerows(truth)


def main():
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    build_freight_dataset(os.path.join(root, "data", "freight_pack"), n=1200, seed=42)
    build_supply_dataset(os.path.join(root, "data", "supply_pack"), n=300, seed=99)
    print("Generated freight_pack (1200+ lines) and supply_pack (300 lines).")


if __name__ == "__main__":
    main()
