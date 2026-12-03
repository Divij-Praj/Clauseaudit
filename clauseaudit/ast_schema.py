"""Typed Contract Rule AST schema for compiling Indian B2B freight and supply rate contracts."""
from dataclasses import asdict, dataclass, field


@dataclass
class ClauseRef:
    clause_id: str
    page: int
    title: str
    quote: str
    rule_type: str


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

    # Freight / 3PL parameters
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
    compiler_method: str = "offline_parser"
    compiled_code: str = ""

    def to_dict(self) -> dict:
        d = asdict(self)
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "ContractRuleAST":
        clauses = [ClauseRef(**c) if isinstance(c, dict) else c for c in d.get("clauses", [])]
        data = {k: v for k, v in d.items() if k != "clauses"}
        return cls(**data, clauses=clauses)
