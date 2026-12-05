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
  document_name?: string;
  amendment_id?: string | null;
}

export interface RuleIR {
  rule_id: string;
  rule_type: string;
  title: string;
  clause_id: string;
  page: number;
  quote: string;
  normalized_spec: Record<string, unknown>;
  effective_from: string | null;
  effective_to: string | null;
  confidence: number;
  ambiguous: boolean;
  ambiguity_reason: string;
  approval_status: 'AUTO_VERIFIED' | 'PENDING_APPROVAL' | 'APPROVED' | 'REJECTED';
  document_name?: string;
  amendment_id?: string | null;
  precedence?: number;
  conflict_detected?: boolean;
  missing_term?: boolean;
  explicit_zero_or_waived?: boolean;
  ocr_suspect?: boolean;
}

export interface ContractRuleAST {
  contract_id: string;
  contract_title: string;
  vendor_name: string;
  vendor_gstin: string | null;
  vendor_email: string | null;
  vendor_phone: string | null;
  contract_type: 'freight_3pl' | 'supply_material';
  effective_from: string | null;
  effective_to: string | null;
  gst_rate_pct: number | null;
  sac_hsn_code: string | null;
  service_category?: string | null;
  forward_charge_with_itc?: boolean | null;
  reverse_charge_applicable?: boolean | null;
  min_claim_threshold?: number;
  volumetric_divisor: number | null;
  weight_slab_kg: number | null;
  fuel_cap_pct: number | null;
  rto_pct_of_forward: number | null;
  oda_fee: number | null;
  oda_excluded_metro_prefixes: string[] | null;
  zone_rates: Record<string, { base: number; addl: number }>;
  sku_rates: Record<string, { name: string; unit_rate: number; hsn: string; gst_pct: number }>;
  volume_rebates: Array<{ min_qty: number; discount_pct: number }>;
  scheme_buy_qty: number | null;
  scheme_free_qty: number | null;
  freight_free_above: number | null;
  clauses: ClauseRef[];
  rule_ir?: RuleIR[];
  source_documents?: Array<{ filename: string; sha256: string; pages: number }>;
  prompt_injection_flags?: string[];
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
  authoritative_note?: string;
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

export interface RecoveryEvent {
  event_id: string;
  event_type: string;
  stage: string;
  amount: number;
  reference_no: string;
  note: string;
  created_at: string;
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
  fee_rate_pct?: number;
  fee_basis?: string;
  firm_fee_20pct: number;
  client_net_80pct: number;
  categories: DisputeCategory[];
  subject: string;
  email_body: string;
  whatsapp: string;
  whatsapp_hi: string;
  mailto_url: string;
  whatsapp_url: string;
  recovery_stage: string;
  dispatch_status: string;
  accepted_amount: number;
  cn_issued_amount: number;
  cn_utilized_amount: number;
  cash_refund_amount: number;
  realized_benefit_amount: number;
  outstanding_balance: number;
  reversed_amount: number;
  fee_invoiced_amount: number;
  fee_paid_amount: number;
  cash_realized_amount: number;
  firm_contingency_pending: number;
  firm_contingency_earned: number;
  credit_note_recovered: number;
  settlement_ref?: string;
  events: RecoveryEvent[];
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
  is_demo: boolean;
  data_origin: 'SYNTHETIC_DEMO' | 'CLIENT_UPLOAD';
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
    fee_rate_pct?: number;
    firm_contingency_20pct: number;
    client_net_savings_80pct: number;
    recovery_stage: string;
    accepted_amount?: number;
    cn_issued_amount: number;
    cn_utilized_amount?: number;
    cash_refund_amount?: number;
    realized_benefit_amount?: number;
    outstanding_balance?: number;
    reversed_amount?: number;
    fee_invoiced_amount?: number;
    fee_paid_amount?: number;
    cash_realized_amount: number;
    firm_contingency_pending: number;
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

export interface RunSummaryItem {
  run_id: string;
  source_label: string;
  is_demo: boolean;
  created_at: string;
  counts: AuditRun['counts'];
  economics: AuditRun['economics'];
}

export interface EvalMetricsBlock {
  benchmark_tier?: string;
  records: number;
  status_accuracy: number;
  conditional_accuracy_non_abstained?: number;
  abstention_coverage?: number;
  precision?: number;
  recall?: number;
  f1?: number;
  false_positive_rate?: number;
  false_negative_rate?: number;
  rupee_precision?: number;
  rupee_recall: number;
  monetary_mae_inr?: number;
  total_monetary_error_inr?: number;
  abstained?: number;
  exceptions_total?: number;
  exceptions_caught?: number;
  false_alarms?: number;
  planted_overcharge: number;
  caught_overcharge: number;
  avg_audit_ms_per_1k?: number;
  rule_extraction_accuracy?: number;
  verifier_blocked_courier_and_annexure?: boolean;
  pending_rule_approvals_a?: string[];
  adversarial_security_ocr_conflict_detected?: {
    prompt_injection_flagged: boolean;
    verifier_blocked: boolean;
    abstained_cleanly_on_tainted_contract: boolean;
  };
  description?: string;
}

export interface BenchmarkSummary {
  validation_disclosure?: string;
  baseline_preserved_at?: string;
  real_world_pilot?: {
    conducted: boolean;
    invoices_evaluated: number;
    verified_recovery_realization_rate: number | null;
    note: string;
  };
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
      execution_safety: string;
    };
    naive_direct_llm_context_baseline: {
      is_analytical_estimate: boolean;
      input_tokens_per_1k_lines: number;
      cost_driver: string;
    };
  };
}

export interface HealthStatus {
  ok: boolean;
  version?: string;
  has_anthropic: boolean;
  has_olostep: boolean;
  model: string;
  security?: {
    auth_enforced: boolean;
    mode: string;
    tenant_isolation_enforced: boolean;
  };
}
