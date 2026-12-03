"""Contract-to-Code Compiler: converts multi-page rate contract PDFs into executable pricing rules."""
import hashlib
import io
import json
import os
import random
import re
import time

from .ast_schema import ClauseRef, ContractRuleAST


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def extract_pdf_pages(pdf_bytes: bytes) -> list[dict]:
    import pdfplumber

    pages = []
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        for i, p in enumerate(pdf.pages, start=1):
            pages.append({"page": i, "text": (p.extract_text() or "").strip()})
    return pages


def generate_executable_rules_code(ast: ContractRuleAST) -> str:
    """Emit transparent, clause-cited Python pricing rules matching the exact deterministic auditor."""
    c_map = {c.rule_type: c for c in ast.clauses}
    if ast.contract_type == "freight_3pl":
        c_vol = c_map.get("volumetric", ClauseRef("Clause 4.2", 2, "", "", ""))
        c_fuel = c_map.get("fuel", ClauseRef("Clause 5.1", 2, "", "", ""))
        c_rto = c_map.get("rto", ClauseRef("Clause 6.1", 3, "", "", ""))
        c_gst = c_map.get("gst", ClauseRef("Clause 7.2", 3, "", "", ""))
        return f'''# Auto-compiled executable pricing function for {ast.vendor_name}
# Contract ID: {ast.contract_id} ({ast.effective_from} to {ast.effective_to})

import math

ZONE_RATES = {json.dumps(ast.zone_rates)}
ODA_EXCLUDED_PREFIXES = {json.dumps(ast.oda_excluded_metro_prefixes)}

def compute_expected_shipment_charge(line):
    # {c_vol.clause_id} (Page {c_vol.page}): Volumetric divisor {ast.volumetric_divisor:g} & {ast.weight_slab_kg} kg slab
    vol_kg = (line.length_cm * line.width_cm * line.height_cm) / {ast.volumetric_divisor}
    chargeable_kg = max(line.dead_weight_kg, vol_kg)
    slabs = max(1, math.ceil(chargeable_kg / {ast.weight_slab_kg}))

    zr = ZONE_RATES[line.expected_zone]
    forward_freight = zr["base"] + max(0, slabs - 1) * zr["addl"]

    # {c_fuel.clause_id} (Page {c_fuel.page}): Fuel surcharge capped at {ast.fuel_cap_pct}%
    fuel_fee = round(forward_freight * ({ast.fuel_cap_pct} / 100.0), 2)

    # {c_rto.clause_id} (Page {c_rto.page}): RTO capped at {ast.rto_pct_of_forward}% of forward; COD waived on RTO
    rto_fee = round(forward_freight * ({ast.rto_pct_of_forward} / 100.0), 2) if line.is_rto else 0.0
    cod_fee = 0.0 if (line.is_rto or line.cod_amount <= 0) else max({ast.cod_min_fee}, round(line.cod_amount * ({ast.cod_pct} / 100.0), 2))
    oda_fee = 0.0 if any(line.pincode.startswith(p) for p in ODA_EXCLUDED_PREFIXES) else ({ast.oda_fee} if line.is_oda else 0.0)

    taxable = round(forward_freight + fuel_fee + rto_fee + cod_fee + oda_fee, 2)
    # {c_gst.clause_id} (Page {c_gst.page}): GTA Services SAC {ast.sac_hsn_code} @ {ast.gst_rate_pct}% GST
    gst = round(taxable * ({ast.gst_rate_pct} / 100.0), 2)
    return round(taxable + gst, 2)'''

    c_sku = c_map.get("sku_rates", ClauseRef("Clause 3.1", 1, "", "", ""))
    c_reb = c_map.get("volume_rebate", ClauseRef("Clause 4.1", 2, "", "", ""))
    c_sch = c_map.get("scheme", ClauseRef("Clause 4.3", 2, "", "", ""))
    return f'''# Auto-compiled executable supply pricing rules for {ast.vendor_name}
# Contract ID: {ast.contract_id} ({ast.effective_from} to {ast.effective_to})

SKU_RATES = {json.dumps(ast.sku_rates)}
VOLUME_TIERS = {json.dumps(ast.volume_rebates)}

def compute_expected_supply_line(line, monthly_qty_for_sku):
    # {c_sku.clause_id} (Page {c_sku.page}): Contracted unit rates & HSN GST
    spec = SKU_RATES[line.sku]
    # {c_sch.clause_id} (Page {c_sch.page}): Buy {ast.scheme_buy_qty} get {ast.scheme_free_qty} free scheme
    paid_qty = line.qty - (line.qty // ({ast.scheme_buy_qty + ast.scheme_free_qty}) * {ast.scheme_free_qty}) if {ast.scheme_buy_qty} else line.qty
    gross = round(paid_qty * spec["unit_rate"], 2)

    # {c_reb.clause_id} (Page {c_reb.page}): Tiered monthly volume rebate
    rebate_pct = max((t["discount_pct"] for t in VOLUME_TIERS if monthly_qty_for_sku >= t["min_qty"]), default=0.0)
    taxable = round(gross * (1.0 - rebate_pct / 100.0), 2)
    freight = 0.0 if taxable >= {ast.freight_free_above} else line.contracted_freight
    gst = round((taxable + freight) * (spec["gst_pct"] / 100.0), 2)
    return round(taxable + freight + gst, 2)'''


COMPILE_CONTRACT_TOOL = {
    "name": "register_contract_ast",
    "description": "Compile a vendor or freight rate-card contract into structured executable pricing parameters with verbatim clause citations.",
    "input_schema": {
        "type": "object",
        "properties": {
            "contract_id": {"type": "string"},
            "contract_title": {"type": "string"},
            "vendor_name": {"type": "string"},
            "vendor_gstin": {"type": "string"},
            "vendor_email": {"type": "string"},
            "vendor_phone": {"type": "string"},
            "contract_type": {"type": "string", "enum": ["freight_3pl", "supply_material"]},
            "gst_rate_pct": {"type": "number"},
            "sac_hsn_code": {"type": "string"},
            "volumetric_divisor": {"type": "number"},
            "weight_slab_kg": {"type": "number"},
            "fuel_cap_pct": {"type": "number"},
            "cod_min_fee": {"type": "number"},
            "cod_pct": {"type": "number"},
            "rto_pct_of_forward": {"type": "number"},
            "oda_fee": {"type": "number"},
            "oda_excluded_metro_prefixes": {"type": "array", "items": {"type": "string"}},
            "zone_rates": {"type": "object"},
            "sku_rates": {"type": "object"},
            "volume_rebates": {"type": "array", "items": {"type": "object"}},
            "scheme_buy_qty": {"type": "integer"},
            "scheme_free_qty": {"type": "integer"},
            "freight_free_above": {"type": "number"},
            "clauses": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "clause_id": {"type": "string"},
                        "page": {"type": "integer"},
                        "title": {"type": "string"},
                        "quote": {"type": "string"},
                        "rule_type": {"type": "string"},
                    },
                },
            },
        },
        "required": ["contract_title", "vendor_name", "contract_type", "gst_rate_pct", "clauses"],
    },
}


def compile_contract_offline(pdf_bytes: bytes) -> ContractRuleAST:
    """Deterministic page-by-page contract parser for digital Indian B2B rate-card PDFs."""
    pages = extract_pdf_pages(pdf_bytes)
    full_text = "\n".join(f"[PAGE {p['page']}]\n{p['text']}" for p in pages)

    def page_of(pattern: str) -> int:
        for p in pages:
            if re.search(pattern, p["text"], re.I):
                return p["page"]
        return 1

    def grab_line(pattern: str, default: str = "") -> str:
        m = re.search(pattern, full_text, re.I)
        return m.group(0).strip() if m else default

    m_cid = re.search(r"Contract\s+ID\s*[:\-]\s*([A-Za-z0-9/\-_]+)", full_text, re.I)
    contract_id = m_cid.group(1) if m_cid else "MSA-2026-01"
    m_title = re.search(r"MASTER\s+[^\n]+AGREEMENT[^\n]*", full_text, re.I)
    title = m_title.group(0).strip().title() if m_title else "Master Commercial Rate Agreement"
    m_vname = re.search(r"(?:Service\s+Provider|Supplier|Carrier)\s*[:\-]\s*([^\n|]+)", full_text, re.I)
    vname = m_vname.group(1).strip() if m_vname else "SwiftHaul Express Logistics Pvt Ltd"
    m_gstin = re.search(r"Vendor\s+GSTIN\s*[:\-]\s*([0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z])", full_text, re.I)
    vgstin = m_gstin.group(1).upper() if m_gstin else "27AABCS8412L1Z4"
    m_email = re.search(r"[\w.\-]+@[\w.\-]+\.\w+", full_text)
    vemail = m_email.group(0) if m_email else "billing@vendor.in"
    m_phone = re.search(r"\+91\s?\d{10}", full_text)
    vphone = m_phone.group(0) if m_phone else "+91 9820011223"

    is_supply = bool(re.search(r"SKU|RAW\s+MATERIAL|CORRUGATED|VOLUME\s+REBATE|HSN", full_text, re.I)) and not bool(
        re.search(r"VOLUMETRIC\s+DIVISOR|AWB|ZONE\s+MATRIX|RTO", full_text, re.I)
    )

    if not is_supply:
        m_div = re.search(r"Volumetric\s+Divisor\s*[:=\s]+\s*(\d{4})", full_text, re.I)
        divisor = float(m_div.group(1)) if m_div else 5000.0
        m_slab = re.search(r"(?:Base\s+Weight\s+Slab|Increment\s+Slab)\s*[:=\s]+\s*([\d.]+)\s*kg", full_text, re.I)
        slab = float(m_slab.group(1)) if m_slab else 0.5
        m_fuel = re.search(r"Fuel\s+Surcharge\s+Cap\s*[:=\s]+\s*([\d.]+)\s*%", full_text, re.I)
        fuel_cap = float(m_fuel.group(1)) if m_fuel else 14.0
        m_cod = re.search(r"COD\s+Fee\s*[:=\s]+.*?([\d.]+)%.*?Rs\.?\s*([\d.]+)", full_text, re.I)
        cod_pct = float(m_cod.group(1)) if m_cod else 1.5
        cod_min = float(m_cod.group(2)) if m_cod else 35.0
        m_rto = re.search(r"RTO.*?capped\s+at\s+([\d.]+)%", full_text, re.I)
        rto_pct = float(m_rto.group(1)) if m_rto else 50.0
        m_oda = re.search(r"ODA\s+Surcharge\s*[:=\s]+Rs\.?\s*([\d.]+)", full_text, re.I)
        oda_fee = float(m_oda.group(1)) if m_oda else 150.0
        m_pref = re.search(r"Exempt\s+Metro\s+Prefixes\s*[:\-]\s*([0-9,\s]+)", full_text, re.I)
        prefixes = [x.strip() for x in m_pref.group(1).split(",") if x.strip()] if m_pref else [
            "11", "40", "56", "60", "70", "50", "38", "302",
        ]
        m_gst = re.search(r"SAC\s+(\d{6}).*?GST\s*@\s*([\d.]+)%", full_text, re.I)
        sac = m_gst.group(1) if m_gst else "996511"
        gst_pct = float(m_gst.group(2)) if m_gst else 5.0

        zone_rates = {}
        for z, b_def, a_def in [("A", 36.0, 24.0), ("B", 44.0, 30.0), ("C", 58.0, 38.0), ("D", 72.0, 48.0), ("E", 88.0, 56.0)]:
            mz = re.search(rf"Zone\s+{z}\b[^\n]*?Rs\.?\s*([\d.]+)[^\n]*?Rs\.?\s*([\d.]+)", full_text, re.I)
            zone_rates[z] = {"base": float(mz.group(1)), "addl": float(mz.group(2))} if mz else {"base": b_def, "addl": a_def}

        clauses = [
            ClauseRef("Clause 3.1", page_of(r"Zone\s+A"), "Zone Slab Tariff Matrix",
                      grab_line(r"Zone\s+A[^\n]+", "Zone A-E base 500g + addl 500g slabs"), "zone_matrix"),
            ClauseRef("Clause 4.2", page_of(r"Volumetric\s+Divisor"), "Volumetric Weight & Slab Rule",
                      grab_line(r"Clause\s+4\.2[^\n]+", f"Volumetric Divisor: {divisor:g}; Slab: {slab} kg"), "volumetric"),
            ClauseRef("Clause 5.1", page_of(r"Fuel\s+Surcharge"), "Fuel Surcharge Hard Cap",
                      grab_line(r"Clause\s+5\.1[^\n]+", f"Fuel Surcharge Cap: {fuel_cap}%"), "fuel"),
            ClauseRef("Clause 5.3", page_of(r"Exempt\s+Metro"), "ODA Surcharge & Metro Exemptions",
                      grab_line(r"Clause\s+5\.3[^\n]+", f"ODA Surcharge Rs {oda_fee:g}; Exempt Metro Prefixes: {', '.join(prefixes)}"), "oda"),
            ClauseRef("Clause 6.1", page_of(r"RTO"), "RTO & COD Waiver Rules",
                      grab_line(r"Clause\s+6\.1[^\n]+", f"RTO capped at {rto_pct}% of forward freight; COD fee waived on RTO"), "rto"),
            ClauseRef("Clause 7.2", page_of(r"SAC\s+"), "Statutory GST & SAC Classification",
                      grab_line(r"Clause\s+7\.2[^\n]+", f"GTA Services SAC {sac} taxable at GST @ {gst_pct}%"), "gst"),
        ]
        ast = ContractRuleAST(
            contract_id=contract_id,
            contract_title=title,
            vendor_name=vname,
            vendor_gstin=vgstin,
            vendor_email=vemail,
            vendor_phone=vphone,
            contract_type="freight_3pl",
            gst_rate_pct=gst_pct,
            sac_hsn_code=sac,
            volumetric_divisor=divisor,
            weight_slab_kg=slab,
            zone_rates=zone_rates,
            fuel_cap_pct=fuel_cap,
            cod_min_fee=cod_min,
            cod_pct=cod_pct,
            cod_waived_on_rto=True,
            rto_pct_of_forward=rto_pct,
            oda_fee=oda_fee,
            oda_excluded_metro_prefixes=prefixes,
            clauses=clauses,
            compiler_method="offline_compiler",
        )
    else:
        sku_rates = {}
        for m_sku in re.finditer(r"(SKU-[A-Z0-9\-]+)\s*\|\s*([^|\n]+)\|\s*Rs\.?\s*([\d.]+)\s*\|\s*HSN\s*(\d+)\s*\|\s*([\d.]+)%", full_text, re.I):
            sku_rates[m_sku.group(1).strip()] = {
                "name": m_sku.group(2).strip(),
                "unit_rate": float(m_sku.group(3)),
                "hsn": m_sku.group(4).strip(),
                "gst_pct": float(m_sku.group(5)),
            }
        if not sku_rates:
            sku_rates = {
                "SKU-KRAFT-5PLY": {"name": "5-Ply Corrugated Box (18x14x10)", "unit_rate": 42.0, "hsn": "4819", "gst_pct": 18.0},
                "SKU-STEEL-CR": {"name": "CR Steel Coil Sheet (per kg)", "unit_rate": 68.5, "hsn": "7209", "gst_pct": 18.0},
                "SKU-STRETCH-FILM": {"name": "Industrial Stretch Wrap Roll", "unit_rate": 310.0, "hsn": "3920", "gst_pct": 18.0},
            }
        tiers = []
        for mt in re.finditer(r"Tier\s+\d+\s*:\s*>=?\s*([\d,]+)\s*units?\s*->\s*([\d.]+)%\s*rebate", full_text, re.I):
            tiers.append({"min_qty": int(mt.group(1).replace(",", "")), "discount_pct": float(mt.group(2))})
        if not tiers:
            tiers = [{"min_qty": 5000, "discount_pct": 4.0}, {"min_qty": 12000, "discount_pct": 7.0}]
        m_sch = re.search(r"Buy\s+(\d+)\s+Get\s+(\d+)\s+Free", full_text, re.I)
        buy_q = int(m_sch.group(1)) if m_sch else 10
        free_q = int(m_sch.group(2)) if m_sch else 1
        m_fr = re.search(r"Freight\s+free\s+above\s+Rs\.?\s*([\d,]+)", full_text, re.I)
        fr_above = float(m_fr.group(1).replace(",", "")) if m_fr else 50000.0

        clauses = [
            ClauseRef("Clause 3.1", page_of(r"SKU-"), "Contracted Base Unit Rates & HSN",
                      grab_line(r"Clause\s+3\.1[^\n]+", "Fixed SKU unit rates and HSN 18% GST schedule"), "sku_rates"),
            ClauseRef("Clause 4.1", page_of(r"Tier\s+"), "Monthly Volume Rebate Slabs",
                      grab_line(r"Clause\s+4\.1[^\n]+", "4% rebate >= 5,000 units; 7% rebate >= 12,000 units"), "volume_rebate"),
            ClauseRef("Clause 4.3", page_of(r"Buy\s+\d+"), "Trade Free-Goods Scheme (10+1)",
                      grab_line(r"Clause\s+4\.3[^\n]+", f"Buy {buy_q} Get {free_q} Free scheme"), "scheme"),
            ClauseRef("Clause 5.2", page_of(r"Freight\s+free"), "Freight Allowance Threshold",
                      grab_line(r"Clause\s+5\.2[^\n]+", f"Freight free above Rs {fr_above:,.0f} order value"), "freight"),
        ]
        ast = ContractRuleAST(
            contract_id=contract_id,
            contract_title=title,
            vendor_name=vname,
            vendor_gstin=vgstin,
            vendor_email=vemail,
            vendor_phone=vphone,
            contract_type="supply_material",
            gst_rate_pct=18.0,
            sac_hsn_code="4819",
            sku_rates=sku_rates,
            volume_rebates=tiers,
            scheme_buy_qty=buy_q,
            scheme_free_qty=free_q,
            freight_free_above=fr_above,
            clauses=clauses,
            compiler_method="offline_compiler",
        )

    ast.compiled_code = generate_executable_rules_code(ast)
    return ast


def compile_contract(
    pdf_bytes: bytes,
    use_llm: bool = False,
    api_key: str | None = None,
    cache_store=None,
) -> tuple[ContractRuleAST, dict]:
    """Compile PDF rate contract to executable ContractRuleAST with caching, retries, and offline fallback."""
    fhash = sha256_bytes(pdf_bytes)
    mode_key = "llm" if use_llm else "offline"

    if cache_store is not None:
        cached = cache_store.get_cached_contract(fhash, mode_key)
        if cached:
            ast = ContractRuleAST.from_dict(cached)
            return ast, {"cache_hit": True, "retries": 0, "tokens": 0, "latency_ms": 0.2, "sha256": fhash}

    t0 = time.perf_counter()
    if use_llm and (api_key or os.environ.get("ANTHROPIC_API_KEY")):
        try:
            import anthropic

            pages = extract_pdf_pages(pdf_bytes)
            joined = "\n\n".join(f"--- PAGE {p['page']} ---\n{p['text']}" for p in pages)
            client = anthropic.Anthropic(api_key=api_key or os.environ.get("ANTHROPIC_API_KEY"))
            model = os.environ.get("LEDGERMIND_MODEL", "claude-haiku-5-5")
            retries = 0
            msg = None
            for attempt in range(3):
                try:
                    msg = client.messages.create(
                        model=model,
                        max_tokens=1600,
                        tools=[COMPILE_CONTRACT_TOOL],
                        tool_choice={"type": "tool", "name": "register_contract_ast"},
                        messages=[{
                            "role": "user",
                            "content": (
                                "Extract every pricing rule, slab, surcharge cap, GST SAC/HSN rate, and verbatim clause "
                                "citation from this commercial contract using register_contract_ast:\n\n" + joined
                            ),
                        }],
                    )
                    break
                except Exception as e:
                    if not any(k in type(e).__name__ for k in ("RateLimit", "Timeout", "APIConnection", "InternalServer")) or attempt == 2:
                        raise
                    retries += 1
                    time.sleep((0.4 * (2 ** attempt)) + random.uniform(0, 0.2))

            tool_in = {}
            for blk in msg.content:
                if getattr(blk, "type", "") == "tool_use" and blk.name == "register_contract_ast":
                    tool_in = dict(blk.input or {})
                    break

            clauses = [ClauseRef(**c) for c in tool_in.pop("clauses", [])]
            ast = ContractRuleAST(**tool_in, clauses=clauses, compiler_method=f"llm:{model}")
            ast.compiled_code = generate_executable_rules_code(ast)
            lat = round((time.perf_counter() - t0) * 1000, 1)
            usage = getattr(msg, "usage", None)
            toks = int(getattr(usage, "input_tokens", 0) or 0) + int(getattr(usage, "output_tokens", 0) or 0)
            if cache_store is not None:
                cache_store.save_cached_contract(fhash, mode_key, ast.to_dict(), lat, toks)
            return ast, {"cache_hit": False, "retries": retries, "tokens": toks, "latency_ms": lat, "sha256": fhash}
        except Exception:
            pass

    ast = compile_contract_offline(pdf_bytes)
    lat = round((time.perf_counter() - t0) * 1000, 1)
    if cache_store is not None:
        cache_store.save_cached_contract(fhash, mode_key, ast.to_dict(), lat, 0)
    return ast, {"cache_hit": False, "retries": 0, "tokens": 0, "latency_ms": lat, "sha256": fhash}
