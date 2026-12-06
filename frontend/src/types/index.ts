export interface User { id: number; username: string; role: string; created_at: string }
export interface Fact {
  id: number; fact_id: string; document_id: number; filename: string; doc_type: string; fact_type: string; value: string; raw_text: string
  currency: string | null; source_ref: string; method: string; confidence: number; created_at: string
}
export type DocStatus = 'PROCESSED' | 'UNSUPPORTED' | 'FAILED'
export interface Doc {
  id: number; filename: string; extension: string; size_bytes: number; sha256: string
  status: DocStatus; status_message: string | null; page_count: number; doc_type: string
  doc_metadata: Record<string, unknown>; uploaded_by: number; created_at: string; fact_count: number
}
export interface DocDetail extends Doc { text_preview: string; facts: Fact[] }
export interface Paged<T> { items: T[]; total: number; page: number; page_size: number }
export interface Summary {
  documents_total: number; documents_by_status: Record<string, number>
  facts_total: number; facts_by_type: Record<string, number>
  decisions_total: number; decisions_by_outcome: Record<string, number>
  decisions_by_risk: Record<string, number>; pending_reviews: number; outcomes_total?: number
  conflicts_total?: number; missing_evidence_total?: number; decisions_with_conflicts?: number
  audit_integrity?: { valid: boolean; events_checked: number; head_seq: number; head_hash: string; issue_count: number }
}

export type Outcome = 'APPROVE' | 'REVIEW' | 'REJECT'
export type Severity = 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL'
export interface EvRef { fact_id: string; document_id: number; filename: string; fact_type: string; value: string; source_ref: string }
export interface Conflict {
  conflict_detected: boolean; conflict_type: string; evidence_a: EvRef; evidence_b: EvRef; severity: Severity; explanation: string
}
export interface PolicyResult {
  policy_id: number; key: string; name: string; rule_type: string; status: 'PASS' | 'FAIL' | 'INSUFFICIENT_EVIDENCE' | 'NOT_APPLICABLE'
  mandatory: boolean; severity: Severity; on_fail: string; message: string; evidence: EvRef[]
}
export interface MissingItem { item: string; document_type: string; reason: string; blocking: boolean; severity: string }
export interface Citation { citation_id: string; chunk_id: number; document_id: number; filename: string; doc_type: string; source_ref: string; text: string; purpose?: string; scores: { bm25: number; dense: number; hybrid: number } }
export interface Supporting extends EvRef { role: string; confidence: number; citation: string; chunk_id: number | null }
export interface DecisionSummary {
  id: number; decision_id: string; invoice_document_id: number; invoice_number: string | null; vendor_name: string | null
  amount: string | null; decision: Outcome; risk_level: string; risk_score: number; confidence: number
  human_review_required: boolean; ai_status: string; review_status?: string; created_at: string
}
export interface Decision {
  id: number; decision_id: string; decision: Outcome; deterministic_decision: Outcome; risk_level: string; risk_score: number
  confidence: number; invoice_document_id: number; supporting_evidence: Supporting[]; conflicting_evidence: Conflict[]
  missing_evidence: MissingItem[]; policy_results: PolicyResult[]; reason_codes: string[]; recommended_action: string
  human_review_required: boolean; risk_breakdown: { source: string; detail: string; points: number }[]
  confidence_breakdown: { value: number; evidence_coverage: number; extraction_reliability: number; rule_determinacy: number; ai_disagreement_penalty: number; calibration_version: string; weights: Record<string, number> }
  evidence_coverage: { required: number; present: number; items: { item: string; present: boolean }[] }
  explanation: { summary: string; supporting_evidence: string[]; conflicting_evidence: string[]; missing_information: string[]; confidence_factors: string[]; next_steps: string[]; notes: string[]; ai_rationale?: string; ai_additional_concerns?: string[] }
  notes: { kind: string; message: string }[]; citations: Citation[]
  retrieval: { mode: string; fallback_reason: string | null; vector_backend: string; queries: { purpose: string; query: string; hits: number }[] }
  ai: { status: string; model: string; reason: string | null; recommended_decision: Outcome | null; rationale: string | null; additional_concerns: string[]
        usage: { prompt_tokens: number; output_tokens: number; cost_usd: number } | null; verification: { actions: string[]; invalid_citations: string[]; agrees_with_rules: boolean | null; passed: boolean } }
  metric_definitions: Record<string, string>; created_at: string
  confidence_raw?: number; review_status?: string; review?: Review | null; outcome?: OutcomeRow | null
}
export interface ConflictRow extends Conflict { decision_id: string; decision_row_id: number; invoice_number: string | null; vendor_name: string | null }
export interface Policy {
  id: number; key: string; name: string; description: string; rule_type: string; params: Record<string, unknown>
  severity: Severity; mandatory: boolean; on_fail: 'REJECT' | 'REVIEW'; enabled: boolean
}
export interface SearchResult { query: string; mode: string; fallback_reason: string | null; vector_backend: string; hits: Citation[] }

export interface Review { id: number; action: 'APPROVE' | 'REJECT' | 'OVERRIDE'; final_decision: Outcome; system_decision: Outcome; ai_recommendation: Outcome | null; reason: string | null; reviewer: string | null; created_at: string }
export interface ReviewItem extends DecisionSummary { reason_codes: string[]; recommended_action: string | null; conflict_types: string[]; review: Review | null }
export type OutcomeType = 'PAID_SUCCESSFULLY' | 'FRAUD_DETECTED' | 'PAYMENT_REJECTED' | 'VENDOR_VERIFICATION_FAILED' | 'FALSE_POSITIVE' | 'FALSE_NEGATIVE'
export interface OutcomeRow {
  id: number; decision_id: string; invoice_number: string | null; vendor_name: string | null; outcome_type: OutcomeType; notes: string
  predicted_decision: Outcome; predicted_positive: boolean; actual_problem: boolean; correct: boolean
  confidence_shown: number; confidence_raw: number; recorded_by: string | null; created_at: string
}
export interface AuditEvent { id: number; seq: number; event_id: string; decision_id: string; event_type: string; actor: string; timestamp: string; data: Record<string, unknown>; prev_hash: string; hash: string; hash_ok: boolean }
export interface VerifyResult {
  valid: boolean; events_checked: number; head_seq: number; head_hash: string; verified_at: string; checks: string[]; trust_note: string
  issues: { type: string; seq: number | null; event_id: string | null; detail: string }[]
}
export interface GraphNode { id: string; type: string; label: string; data: Record<string, unknown> }
export interface GraphEdge { source: string; target: string; type: string; basis: string; source_detail: string; data: Record<string, unknown> }
export interface GraphData { nodes: GraphNode[]; edges: GraphEdge[]; relations: Record<string, string>; truncated: boolean; include_facts: boolean; stats: { nodes: number; edges: number; node_types: Record<string, number>; edge_types: Record<string, number>; connected_components: number; isolated_nodes: number }; note: string }
export interface CalBin { bin_low: number; bin_high: number; n: number; avg_confidence: number; accuracy: number }
export interface CalMetrics { n: number; brier: number | null; ece: number | null; bins: CalBin[] }
export interface CalModel { id: number; version: number | null; method: string; applied: boolean; n_samples: number; created_at: string
  metrics: { before: CalMetrics; after_cross_validated: CalMetrics; after_in_sample: CalMetrics; improved: boolean; criterion: string } }
export interface Calibration {
  status: 'INSUFFICIENT_DATA' | 'READY_TO_CALIBRATE' | 'CALIBRATED' | 'CALIBRATION_NOT_BENEFICIAL'; message: string; learning_claim: string
  n_outcomes: number; min_samples: number; min_per_class: number; sufficient_data: boolean
  classification: { n: number; tp: number; fp: number; fn: number; tn: number; accuracy: number | null; precision: number | null; recall: number | null; f1: number | null; false_positive_rate: number | null }
  calibration_shown: CalMetrics; calibration_raw: CalMetrics; active_calibration: CalModel | null; history: CalModel[]
  human_overrides: { reviews: number; overrides: number; override_rate: number | null }; definitions: Record<string, string>
}

export interface NameCount { name: string; count: number }
export interface DashboardAnalytics {
  days: number; generated_at: string; decisions_considered: number
  decisions_over_time: { date: string; APPROVE: number; REVIEW: number; REJECT: number; total: number }[]
  decision_breakdown: NameCount[]; final_breakdown: NameCount[]; risk_distribution: NameCount[]
  conflict_categories: NameCount[]; conflict_severities: NameCount[]; missing_evidence_categories: NameCount[]
  predicted_vs_actual: { n: number; matrix: { tp: number; fp: number; fn: number; tn: number }; by_prediction: { predicted: string; actual_problem: number; actual_fine: number }[] }
  confidence_calibration: { status: string; n_outcomes: number; min_samples: number; brier: number | null; ece: number | null; bins: CalBin[] }
}
export interface SystemInfo {
  app_version: string; database: string
  gemini: { configured: boolean; model: string; embedding_model: string; thinking_level: string; max_retries: number }
  retrieval: { vector_backend: string; mode_when_gemini_unavailable: string }
  limits: { max_upload_mb: number; allowed_extensions: string[]; token_minutes: number }
  calibration: { min_samples: number; min_per_class: number; cv_folds: number }
  policies: { total: number; enabled: number }
}
export interface GeminiTest { configured: boolean; ok: boolean; message: string; checks: { name: string; model: string; ok: boolean; latency_ms: number; error: string | null; tokens?: number; cost_usd?: number }[] }
