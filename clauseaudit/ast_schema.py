"""Typed Contract Rule AST & Inspectable Intermediate Representation (Rule IR) schemas."""
from dataclasses import asdict, dataclass, field


@dataclass
class ClauseRef:
    clause_id: str
    page: int
    title: str
    quote: str
    rule_type: str


@dataclass
class RuleIR:
    """Formal Intermediate Representation separating PDF interpretation from deterministic execution."""

    rule_id: str
    rule_type: str
    title: str
    clause_id: str
    page: int
    quote: str
    normalized_spec: dict = field(default_factory=dict)
    effective_from: str = "2026-04-01"
    effective_to: str = "2027-03-31"
    confidence: float = 0.99
    ambiguous: bool = False
    ambiguity_reason: str = ""
    approval_status: str = "AUTO_VERIFIED"  # "AUTO_VERIFIED" | "PENDING_APPROVAL" | "APPROVED" | "REJECTED"


@dataclass
class ContractRuleAST:
    contract_id: str
    contract_title: str
    vendor_name: str
    vendor_gstin: str
    vendor_email: str
    vendor_phone: str
    contract_type: str  # "freight_3pl" | "supply_material"
    effective_from: str = "2026-04-01"
    effective_to: str = "2027-03-31"
    gst_rate_pct: float = 5.0
    sac_hsn_code: str = "996511"
    service_category: str = "GTA_ROAD_FREIGHT"  # "GTA_ROAD_FREIGHT" | "COURIER_EXPRESS" | "GOODS_SUPPLY"
    forward_charge_with_itc: bool = False
    min_claim_threshold: float = 10.0

    # Freight / GTA parameters
    volumetric_divisor: float = 5000.0
    weight_slab_kg: float = 0.5
    zone_rates: dict = field(default_factory=dict)
    fuel_cap_pct: float = 14.0
    cod_min_fee: float = 35.0
    cod_pct: float = 1.5
    cod_waived_on_rto: bool = True
    rto_pct_of_forward: float = 50.0
    oda_fee: float = 150.0
    oda_excluded_metro_prefixes: list = field(default_factory=list)

    # Raw-material / Supply parameters
    sku_rates: dict = field(default_factory=dict)
    volume_rebates: list = field(default_factory=list)
    scheme_buy_qty: int = 0
    scheme_free_qty: int = 0
    freight_free_above: float = 50000.0

    clauses: list[ClauseRef] = field(default_factory=list)
    rule_ir: list[RuleIR] = field(default_factory=list)
    compiler_method: str = "offline_compiler"
    ast_version: str = "2.0-ir-whitelisted"
    compiled_code: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "ContractRuleAST":
        clauses = [ClauseRef(**c) if isinstance(c, dict) else c for c in d.get("clauses", [])]
        rule_ir = [RuleIR(**r) if isinstance(r, dict) else r for r in d.get("rule_ir", [])]
        valid_fields = {f for f in cls.__dataclass_fields__ if f not in {"clauses", "rule_ir"}}
        data = {k: v for k, v in d.items() if k in valid_fields}
        return cls(**data, clauses=clauses, rule_ir=rule_ir)
