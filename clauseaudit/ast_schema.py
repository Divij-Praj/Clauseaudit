"""Typed Contract Rule AST & Strictly Validated Intermediate Representation (Rule IR v2.1)."""
from dataclasses import asdict, dataclass, field
from typing import Any

import jsonschema

VALID_APPROVAL_STATES = {"AUTO_VERIFIED", "PENDING_APPROVAL", "APPROVED", "REJECTED"}
VALID_CONTRACT_TYPES = {"freight_3pl", "supply_material"}

RULE_IR_JSON_SCHEMA = {
    "type": "object",
    "required": [
        "rule_id",
        "rule_type",
        "title",
        "clause_id",
        "page",
        "quote",
        "normalized_spec",
        "confidence",
        "ambiguous",
        "approval_status",
    ],
    "properties": {
        "rule_id": {"type": "string", "minLength": 2, "maxLength": 48},
        "rule_type": {"type": "string", "minLength": 2, "maxLength": 48},
        "title": {"type": "string"},
        "clause_id": {"type": "string"},
        "page": {"type": "integer", "minimum": 1},
        "quote": {"type": "string"},
        "normalized_spec": {"type": "object"},
        "effective_from": {"type": ["string", "null"]},
        "effective_to": {"type": ["string", "null"]},
        "confidence": {"type": "number", "minimum": 0.0, "maximum": 1.0},
        "ambiguous": {"type": "boolean"},
        "ambiguity_reason": {"type": "string"},
        "approval_status": {"type": "string", "enum": sorted(VALID_APPROVAL_STATES)},
        "document_name": {"type": "string"},
        "amendment_id": {"type": ["string", "null"]},
        "precedence": {"type": "integer", "minimum": 1},
        "conflict_detected": {"type": "boolean"},
        "missing_term": {"type": "boolean"},
        "explicit_zero_or_waived": {"type": "boolean"},
        "ocr_suspect": {"type": "boolean"},
    },
    "additionalProperties": False,
}


@dataclass
class ClauseRef:
    clause_id: str
    page: int
    title: str
    quote: str
    rule_type: str
    document_name: str = "rate_contract.pdf"
    amendment_id: str | None = None


@dataclass
class RuleIR:
    """Formal Intermediate Representation separating PDF interpretation from deterministic computation."""

    rule_id: str
    rule_type: str
    title: str
    clause_id: str
    page: int
    quote: str
    normalized_spec: dict[str, Any] = field(default_factory=dict)
    effective_from: str | None = None
    effective_to: str | None = None
    confidence: float = 0.0
    ambiguous: bool = True
    ambiguity_reason: str = ""
    approval_status: str = "PENDING_APPROVAL"
    document_name: str = "rate_contract.pdf"
    amendment_id: str | None = None
    precedence: int = 1
    conflict_detected: bool = False
    missing_term: bool = False
    explicit_zero_or_waived: bool = False
    ocr_suspect: bool = False

    def validate(self) -> None:
        if self.approval_status not in VALID_APPROVAL_STATES:
            raise ValueError(f"Invalid RuleIR approval_status '{self.approval_status}'")
        jsonschema.validate(instance=asdict(self), schema=RULE_IR_JSON_SCHEMA)


@dataclass
class ContractRuleAST:
    """Strictly typed commercial + tax rule AST. Unextracted terms stay None rather than fabricated."""

    contract_id: str
    contract_title: str
    vendor_name: str
    vendor_gstin: str | None = None
    vendor_email: str | None = None
    vendor_phone: str | None = None
    contract_type: str = "freight_3pl"
    effective_from: str | None = None
    effective_to: str | None = None

    # Statutory / Tax metadata (nullable when unstated)
    gst_rate_pct: float | None = None
    sac_hsn_code: str | None = None
    service_category: str | None = None  # "GTA_ROAD_FREIGHT" | "COURIER_EXPRESS" | "GOODS_SUPPLY"
    forward_charge_with_itc: bool | None = None
    reverse_charge_applicable: bool | None = None
    recipient_gst_registered: bool | None = True
    min_claim_threshold: float = 10.0

    # Freight / GTA parameters (None = missing/unresolved; 0.0 = explicitly waived/zero)
    volumetric_divisor: float | None = None
    weight_slab_kg: float | None = None
    zone_rates: dict = field(default_factory=dict)
    fuel_cap_pct: float | None = None
    cod_min_fee: float | None = None
    cod_pct: float | None = None
    cod_waived_on_rto: bool | None = None
    rto_pct_of_forward: float | None = None
    oda_fee: float | None = None
    oda_excluded_metro_prefixes: list[str] | None = None

    # Raw-material / Supply parameters
    sku_rates: dict = field(default_factory=dict)
    volume_rebates: list = field(default_factory=list)
    scheme_buy_qty: int | None = None
    scheme_free_qty: int | None = None
    freight_free_above: float | None = None

    clauses: list[ClauseRef] = field(default_factory=list)
    rule_ir: list[RuleIR] = field(default_factory=list)
    source_documents: list[dict] = field(default_factory=list)
    prompt_injection_flags: list[str] = field(default_factory=list)
    compiler_method: str = "offline_compiler"
    ast_version: str = "2.1-strict-dsl-no-exec"
    compiled_code: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "ContractRuleAST":
        clauses = [ClauseRef(**{k: v for k, v in c.items() if k in ClauseRef.__dataclass_fields__}) if isinstance(c, dict) else c for c in d.get("clauses", [])]
        rule_ir = [RuleIR(**{k: v for k, v in r.items() if k in RuleIR.__dataclass_fields__}) if isinstance(r, dict) else r for r in d.get("rule_ir", [])]
        valid_fields = {f for f in cls.__dataclass_fields__ if f not in {"clauses", "rule_ir"}}
        data = {k: v for k, v in d.items() if k in valid_fields}
        return cls(**data, clauses=clauses, rule_ir=rule_ir)
