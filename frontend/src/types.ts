export interface ClientInfo {
  client_id: string;
  name: string;
  gstin: string;
}

export interface ClauseRef {
  clause_id: string;
  page: number;
  title: string;
  quote: string;
  rule_type: string;
}

export interface RuleIR {
  rule_id: string;
  rule_type: string;
  title: string;
  clause_id: string;
  page: number;
  quote: string;
  normalized_spec: Record<string, unknown>;
  effective_from: string;
  effective_to: string;
  confidence: number;
  ambiguous: boolean;
  ambiguity_reason: string;
  approval_status: 'AUTO_VERIFIED' | 'PENDING_APPROVAL' | 'APPROVED' | 'REJECTED';
}

export interface ContractRuleAST {
  contract_id: string;
  contract_title: string;
  vendor_name: string;
  vendor_gstin: string;
  vendor_email: string;
  vendor_phone: string;
  contract_type: 'freight_3pl' | 'supply_material';
  effective_from: string;
  effective_to: string;
  gst_rate_pct: number;
  sac_hsn_code: string;
  service_category?: string;
  forward_charge_with_itc?: boolean;
  min_claim_threshold?: number;
  volumetric_divisor: number;
  weight_slab_kg: number;
  fuel_cap_pct: number;
  rto_pct_of_forward: number;
  oda_fee: number;
  oda_excluded_metro_prefixes: string[];
  zone_rates: Record<string, { base: number; addl: number }>;
  sku_rates: Record<string, { name: string; unit_rate: number; hsn: string; gst_pct: number }>;
  volume_rebates: Array<{ min_qty: number; discount_pct: number }>;
  scheme_buy_qty: number;
  scheme_free_qty: number;
  freight_free_above: number;
  clauses: ClauseRef[];
  rule_ir?: RuleIR[];
  ast_version?: string;
  compiler_method: string;
  compiled_code: string;
}

export interface InvariantCheck {
  name: string;
  passed: boolean;
  detail: string;
}

export interface VerificationResult {
  all_passed: boolean;
  passed: number;
  total: number;
  pending_rule_approvals?: string[];
  checks: InvariantCheck[];
}

export interface FindingCitation {
  doc_id?: string;
  title: string;
  url: string;
  snippet: string;
  published_date?: string;
  effective_from?: string;
  effective_to?: string;
  source_tier?: string;
  content_hash?: string;
  source: string;
}

export interface InvestigationStep {
  tool: string;
  summary: string;
  latency_ms: number;
}

export interface InvestigationResult {
  summary: string;
  dispute_strength: string;
  recommended_action: string;
  mode: string;
  steps: InvestigationStep[];
  citations: FindingCitation[];
}

export interface AuditFinding {
  finding_id: string;
  line_id: string;
  ref_no: string;
  line_date: string;
  status: string;
  status_label: string;
  violations: string[];
  billed_total: number;
  expected_total: number;
  overcharge: number;
  commercial_overcharge?: number;
  tax_overcharge?: number;
  confidence?: number;
  below_min_threshold?: boolean;
  needs_human_review: boolean;
  review_reason: string;
  clause_id: string;
  clause_page: number;
  clause_quote: string;
  math_proof: string;
  metadata: Record<string, unknown>;
  human_decision: string | null;
  investigation: InvestigationResult | null;
}

export interface DisputeCategory {
  category: string;
  label: string;
  count: number;
  overcharge: number;
  clause_id: string;
  clause_page: number;
  samples: string[];
}

export interface DisputeReply {
  class: string;
  cn_no: string;
  recovered_amount: number;
  method: string;
  summary: string;
  text: string;
}

export interface DisputePack {
  dispute_id: string;
  vendor_name: string;
  vendor_gstin: string;
  vendor_email: string;
  vendor_phone: string;
  flagged_lines: number;
  below_threshold_skipped?: number;
  min_claim_threshold?: number;
  total_overcharge: number;
  commercial_overcharge?: number;
  tax_overcharge?: number;
  firm_fee_20pct: number;
  client_net_80pct: number;
  categories: DisputeCategory[];
  subject: string;
  email_body: string;
  whatsapp: string;
  whatsapp_hi: string;
  mailto_url: string;
  whatsapp_url: string;
  recovery_stage?: string;
  dispatch_status: string;
  cn_issued_amount?: number;
  cash_realized_amount?: number;
  firm_contingency_pending?: number;
  firm_contingency_earned?: number;
  credit_note_recovered: number;
  settlement_ref?: string;
  reply: DisputeReply | null;
}

export interface ExecutionTrace {
  trace_id: number;
  run_id: string;
  ref_id: string;
  step: string;
  actor: string;
  status: string;
  latency_ms: number;
  tokens: number;
  detail: Record<string, unknown>;
  created_at: string;
}

export interface AuditRun {
  run_id: string;
  idempotency_key: string;
  idempotent_hit: boolean;
  client: ClientInfo;
  source_label: string;
  created_at: string;
  elapsed_ms: number;
  audit_ms: number;
  cache_hit_contract: boolean;
  llm_calls: number;
  olostep_calls: number;
  contract: ContractRuleAST;
  verification: VerificationResult;
  counts: {
    total_lines: number;
    clean_lines: number;
    flagged_lines: number;
    abstained_lines?: number;
    needs_review: number;
  };
  economics: {
    total_billed: number;
    total_expected: number;
    total_overcharge_caught: number;
    commercial_overcharge?: number;
    tax_overcharge?: number;
    leakage_pct: number;
    firm_contingency_20pct: number;
    client_net_savings_80pct: number;
    recovery_stage?: string;
    cn_issued_amount?: number;
    cash_realized_amount?: number;
    firm_contingency_pending?: number;
    recovered_amount: number;
    firm_contingency_earned: number;
  };
  breakdown: Array<{
    status: string;
    label: string;
    count: number;
    overcharge: number;
  }>;
  findings: AuditFinding[];
  dispute_pack: DisputePack | null;
  traces: ExecutionTrace[];
  answer_key: {
    available: boolean;
    hit: number;
    total: number;
    status_accuracy: number;
    rupee_recall: number;
    false_alarms: number;
  };
}

export interface EvalMetricsBlock {
  records: number;
  status_accuracy: number;
  precision?: number;
  recall?: number;
  f1?: number;
  false_positive_rate?: number;
  rupee_precision?: number;
  rupee_recall: number;
  monetary_mae_inr?: number;
  abstained?: number;
  exceptions_total?: number;
  exceptions_caught?: number;
  false_alarms?: number;
  planted_overcharge: number;
  caught_overcharge: number;
  avg_audit_ms_per_1k?: number;
  rule_extraction_accuracy?: number;
  verifier_caught_legal_and_ambiguity_blocks?: boolean;
  pending_rule_approvals?: string[];
  description?: string;
}

export interface BenchmarkSummary {
  validation_disclosure?: string;
  freight_pack?: EvalMetricsBlock & { total_billed: number; leakage_pct: number; audit_ms: number; invariants_passed: string };
  supply_pack?: EvalMetricsBlock & { total_billed: number; leakage_pct: number; audit_ms: number; invariants_passed: string };
  heldout_10_months?: EvalMetricsBlock & { months: number };
  unseen_template_generalization?: EvalMetricsBlock;
  adversarial_edge_cases?: EvalMetricsBlock;
  architecture_comparison?: {
    note: string;
    compiled_code_engine: {
      compile_tokens_per_contract_once: number;
      audit_tokens_per_1k_lines: number;
      audit_latency_ms_per_1k: number;
      status_accuracy: number;
      rupee_recall: number;
      arithmetic_drift_risk: string;
    };
    naive_direct_llm_context_baseline: {
      is_analytical_estimate: boolean;
      input_tokens_per_1k_lines: number;
      cost_driver: string;
      arithmetic_drift_risk: string;
    };
  };
}

export interface HealthStatus {
  ok: boolean;
  has_anthropic: boolean;
  has_olostep: boolean;
  model: string;
}
