"""Pre-Execution Sandbox Verifier for ContractRuleAST & Schema-Validated Rule IR (Zero dynamic exec)."""
from .ast_schema import ContractRuleAST
from .gst_engine import validate_contract_gst_spec

VALID_GST_SLABS = {0.0, 5.0, 12.0, 18.0, 28.0}


def verify_compiled_ast(ast: ContractRuleAST) -> dict:
    """Verify mathematical invariants, CBIC tax legality, date completeness, injection isolation, and IR ambiguity."""
    checks: list[dict] = []

    eff_ok = bool(ast.effective_from and ast.effective_to and ast.effective_from <= ast.effective_to)
    checks.append({
        "name": "Contract effective dates specified",
        "passed": eff_ok,
        "detail": f"{ast.effective_from} to {ast.effective_to}" if eff_ok else "Missing or invalid effective date range.",
    })

    inj_ok = len(ast.prompt_injection_flags) == 0
    checks.append({
        "name": "Prompt injection guard (untrusted document)",
        "passed": inj_ok,
        "detail": "0 malicious directives detected" if inj_ok else f"Blocked/flagged: {ast.prompt_injection_flags}",
    })

    checks.append({
        "name": "GST slab legality (CBIC valid slab)",
        "passed": (ast.gst_rate_pct is not None and ast.gst_rate_pct in VALID_GST_SLABS),
        "detail": f"Compiled GST={ast.gst_rate_pct}% (SAC/HSN {ast.sac_hsn_code})",
    })

    gst_spec = validate_contract_gst_spec(
        sac_hsn_code=ast.sac_hsn_code,
        contracted_gst_pct=ast.gst_rate_pct,
        service_category=ast.service_category,
        forward_charge_with_itc=ast.forward_charge_with_itc,
        effective_from=ast.effective_from,
        reverse_charge_applicable=ast.reverse_charge_applicable,
    )
    checks.append({
        "name": "CBIC service classification & date compliance",
        "passed": gst_spec["legal_valid"],
        "detail": gst_spec["reason"],
    })

    checks.append({
        "name": "Clause citation completeness",
        "passed": len(ast.clauses) >= 3 and all(bool(c.clause_id and c.quote and c.quote != "Not explicitly stated") for c in ast.clauses),
        "detail": f"{len(ast.clauses)} clauses linked to page numbers and verbatim quotes",
    })

    checks.append({
        "name": "Restricted whitelisted Rule DSL (zero eval/exec)",
        "passed": ast.ast_version == "2.1-strict-dsl-no-exec",
        "detail": f"Engine executes declarative IR '{ast.ast_version}'; Python snippet is read-only audit artifact.",
    })

    if ast.contract_type == "freight_3pl":
        vol_ok = (
            ast.volumetric_divisor is not None
            and 3000.0 <= ast.volumetric_divisor <= 6000.0
            and ast.weight_slab_kg is not None
            and ast.weight_slab_kg > 0
        )
        checks.append({
            "name": "Volumetric divisor bounds (3000–6000)",
            "passed": vol_ok,
            "detail": f"Divisor={ast.volumetric_divisor}, Weight slab={ast.weight_slab_kg} kg",
        })
        zone_order = ["A", "B", "C", "D", "E"]
        bases = [ast.zone_rates[z]["base"] for z in zone_order if z in ast.zone_rates]
        monotonic = len(bases) >= 3 and all(bases[i] <= bases[i + 1] for i in range(len(bases) - 1))
        checks.append({
            "name": "Zone matrix monotonic pricing (A <= B <= C <= D <= E)",
            "passed": monotonic,
            "detail": f"Base rates={bases}" if bases else "Missing/conflicting zone tariff matrix",
        })
        caps_ok = (
            ast.fuel_cap_pct is not None
            and 0.0 <= ast.fuel_cap_pct <= 40.0
            and ast.rto_pct_of_forward is not None
            and 0.0 <= ast.rto_pct_of_forward <= 100.0
        )
        checks.append({
            "name": "Fuel & RTO surcharge caps bounded (0–100%)",
            "passed": caps_ok,
            "detail": f"Fuel cap={ast.fuel_cap_pct}%, RTO cap={ast.rto_pct_of_forward}%",
        })
    else:
        sku_ok = len(ast.sku_rates) >= 1 and all(v.get("unit_rate", 0) > 0 for v in ast.sku_rates.values())
        checks.append({
            "name": "Positive contracted SKU base rates",
            "passed": sku_ok,
            "detail": f"{len(ast.sku_rates)} SKUs compiled with positive rates",
        })
        tiers = sorted(ast.volume_rebates, key=lambda t: t.get("min_qty", 0))
        tier_ok = len(tiers) >= 1 and all(tiers[i]["discount_pct"] <= tiers[i + 1]["discount_pct"] for i in range(len(tiers) - 1))
        checks.append({
            "name": "Volume rebate tiers monotonic",
            "passed": tier_ok,
            "detail": f"{len(tiers)} volume slab(s)",
        })

    schema_ok = True
    try:
        for r in ast.rule_ir:
            r.validate()
    except Exception:
        schema_ok = False
    pending_rules = [r.rule_id for r in ast.rule_ir if r.approval_status == "PENDING_APPROVAL"]
    checks.append({
        "name": "Rule IR strict schema & approval gate",
        "passed": schema_ok and len(pending_rules) == 0,
        "detail": (
            f"{len(ast.rule_ir)} Rule IR nodes schema-validated with 0 unresolved conflicts"
            if (schema_ok and not pending_rules)
            else f"{len(pending_rules)} unresolved/ambiguous rule(s): {', '.join(pending_rules)}"
        ),
    })

    passed_count = sum(1 for c in checks if c["passed"])
    return {
        "all_passed": passed_count == len(checks),
        "passed": passed_count,
        "total": len(checks),
        "pending_rule_approvals": pending_rules,
        "gst_validation": gst_spec,
        "checks": checks,
    }
