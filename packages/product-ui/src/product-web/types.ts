export type ExperienceSource = {
  source_id: string;
  content_type: "text" | "file" | "url";
  content: string;
  import_source: string | null;
};

export type ContextAssessmentSource = "default" | "user" | "ai_confirmed";

export type ContextAssessment = {
  time_pressure: number;
  resource_sufficiency: number;
  decision_autonomy: number;
  relationship_complexity: number;
  situation_intensity: number;
  context_assessment_source: ContextAssessmentSource;
};

export type ExperienceCard = {
  card_id: string;
  title: string;
  description: string | null;
  category: string | null;
  tags: string[];
  pattern: Record<string, unknown>;
  occurred_at: string;
  validated: boolean;
  confirmed_at: string | null;
  time_pressure: number;
  resource_sufficiency: number;
  decision_autonomy: number;
  relationship_complexity: number;
  situation_intensity: number;
  context_assessment_source: "default" | "user" | "ai_confirmed";
  role_context: { role_key?: string; label?: string; source?: string } | null;
  domain_keys: string[];
  outcome_summary: string | null;
  card_schema_version: string;
  extraction_version: string | null;
  quality_state: "current" | "needs_review" | "stale";
  quality_issues: string[];
  input_nature: "event" | "method" | "claim" | "mixed" | "unknown" | null;
  input_nature_source: "user" | "ai_confirmed" | "legacy_unknown" | null;
  affect_valence: "positive" | "negative" | "neutral" | null;
  affect_intensity: "low" | "medium" | "high" | null;
  user_importance: "low" | "medium" | "high" | null;
  classification_version: string | null;
};

export type Experience = {
  experience_asset_id: string;
  asset_id: string;
  asset_type: "experience";
  title: string;
  description: string | null;
  occurred_at: string;
  status: "draft" | "confirmed" | "updated" | "archived" | "deleted";
  version: number;
  created_at: string;
  updated_at: string | null;
  sources: ExperienceSource[];
  cards: ExperienceCard[];
};

export type ExperienceList = {
  data: Experience[];
  pagination: { page: number; limit: number; total: number; pages: number };
};

export type ExperienceDuplicateCandidate = {
  candidate_id: string;
  similarity_score: number;
  match_reasons: string[];
  algorithm_version: string;
  status: "pending" | "dismissed" | "merged" | "superseded";
  canonical: DuplicateMomentSummary;
  duplicate: DuplicateMomentSummary;
};

export type DuplicateMomentSummary = {
  experience_asset_id: string;
  asset_id: string;
  title: string;
  description: string | null;
  occurred_at: string | null;
  status: string;
  role_context: { role_key?: string; label?: string } | null;
  domain_keys: string[];
};

export type DiscoveryStatus = {
  confirmed_moment_count: number;
  latest_confirmed_moment_id: string | null;
  eligible_moment_count: number;
  needs_detail_count: number;
  target: number;
  progress_current: number;
  state: "collecting" | "ready";
  message: string;
  pattern_discovery_available: boolean;
  discovery_guaranteed: boolean;
  readiness_basis: string;
  recent_observations: Array<{
    moment_asset_id: string;
    title: string;
    description: string;
    evidence_level: "single";
  }>;
  patterns: Array<{ asset_id: string; title: string; status: string }>;
};

export type ExperienceCreateInput =
  | {
      title: string;
      description: string;
      // V2.1-D1: optional ISO date ("YYYY-MM-DD") when the episode time is known.
      occurred_at?: string;
    }
  | {
      occurred_at?: string;
      source: {
        content_type: "text";
        content: string;
        import_source: string;
      };
      card: {
        title: string;
        description: string;
        category: string | null;
        tags: string[];
        pattern: Record<string, unknown>;
        time_pressure?: number;
        resource_sufficiency?: number;
        decision_autonomy?: number;
        relationship_complexity?: number;
        situation_intensity?: number;
        context_assessment_source?: "default" | "user";
        role_context?: Record<string, unknown> | null;
        domain_keys?: string[];
        outcome_summary?: string | null;
        input_nature?: "event" | "method" | "claim" | "mixed" | "unknown";
        input_nature_source?: "user" | "ai_confirmed" | "legacy_unknown";
        affect_valence?: "positive" | "negative" | "neutral" | null;
        affect_intensity?: "low" | "medium" | "high" | null;
        user_importance?: "low" | "medium" | "high" | null;
        classification_version?: string;
      };
    };

export type AgentMetadata = {
  quality_score: number;
  ai_available: boolean;
  prompt_version: string;
  model_used: string;
  request_id: string;
  trace_id: string;
};

export type ExperienceAnalyzeResponse = AgentMetadata & {
  draft: {
    title: string;
    context: Record<string, unknown>;
    role: Record<string, unknown>;
    challenge: Record<string, unknown>;
    action: Record<string, unknown>;
    outcome: Record<string, unknown>;
    reflection: Record<string, unknown>;
  };
  confidence: number;
  completeness: "low" | "medium" | "high";
  evidence_strength: "weak" | "moderate" | "strong";
  reasoning_summary: string;
  input_analysis?: {
    input_nature: "event" | "method" | "claim" | "mixed" | "unknown";
    suggested_domain_keys: string[];
    missing_narrative_fields: string[];
    clarifying_questions: Array<{ key: string; question: string; targets: string[] }>;
    optional_suggestions: { affect_valence: "positive" | "negative" | "neutral" | null; affect_intensity: "low" | "medium" | "high" | null; user_importance: "low" | "medium" | "high" | null };
    needs_event_anchor: boolean;
    taxonomy_version: string;
  } | null;
};

export type PatternInterpretationState = "proposed" | "aligned" | "partial" | "rejected" | "edited";

export type PatternInterpretation = {
  id: string;
  kind: "decision_logic" | "value_tension" | "possible_driver";
  text: string;
  state: PatternInterpretationState;
  user_clarification?: string | null;
  user_text?: string | null;
  updated_at?: string | null;
};

// Slice B claim-level traceability: a repeated observable tendency (or a
// deeper system hypothesis) with generation-time Moment provenance and a
// per-Moment support rationale. Backward-compatible optional arrays on the
// V2.1 payload — legacy Patterns simply do not carry them.
export type RepeatedSignalSupport = {
  moment_asset_id: string;
  rationale: string;
};

export type RepeatedSignal = {
  statement: string;
  source_moment_ids: string[];
  support_rationales: RepeatedSignalSupport[];
};

export type PatternV21Analysis = {
  schema_version: "pattern-v2.1";
  core: {
    observation: string;
    recurring_contexts: string[];
    behavioral_tendency: string;
  };
  understanding: {
    decision_logic: string[];
    value_tensions: string[];
    possible_drivers: string[];
  };
  evolution: {
    observed_changes: string[];
    possible_changes: string[];
  };
  reasoning_summary: string[];
  source_episodes: Array<{
    // V2.1-D1: optional stable episode id and episode→Moment provenance
    // written back into ai_draft via the canonical Pattern PUT path.
    id?: string;
    created_moment_asset_id?: string | null;
    title: string;
    summary: string;
    recurring_context: string;
    recurring_behavior: string;
    difference_note: string;
  }>;
  future_questions: string[];
  narrative_episode_count: number;
  interpretations?: Record<string, PatternInterpretation> | null;
  repeated_signals?: RepeatedSignal[] | null;
  hypotheses?: RepeatedSignal[] | null;
};

export type PatternCandidate = {
  suggestion_id: string;
  name: string;
  behavior_description: string;
  decision_style: string;
  cognitive_characteristics: string;
  evidence_moment_ids: string[];
  confidence: number;
  reasoning_summary: string;
  pattern_family: Pattern["pattern_family"];
  family_reason: string;
  v21_analysis?: PatternV21Analysis | null;
};

export type PatternDiscoveryEligibility = {
  confirmed_total: number;
  explained_count: number;
  pending_covered_count: number;
  eligible_count: number;
  pending_pattern_suggestion_count: number;
  can_discover_new_pattern: boolean;
};

export type CommercialQuotaDimensionSummary = {
  dimension: string;
  plan: string;
  plan_tier: string;
  limit: number;
  used: number;
  remaining: number;
  period_started_at: string | null;
  reset_period: string;
};

export type CommercialQuotaSummary = {
  effective_plan: string;
  subscription_status: string | null;
  dimensions: Record<string, CommercialQuotaDimensionSummary>;
};

export type PatternDiscoverResponse = AgentMetadata & {
  candidates: PatternCandidate[];
  confidence: number;
  status: "candidates_ready" | "no_reliable_pattern" | "unavailable";
  message: string | null;
  // S4 staged discovery reasons: successful no-pattern (no_candidate_group /
  // candidate_groups_not_coherent), degraded provider (model_unavailable /
  // empty_pool), or the legacy selected-moments reason. The frontend never
  // infers user-visible state from `reason` alone; it uses `status` +
  // `ai_available`.
  reason:
    | "selected_moments_not_sufficiently_related"
    | "model_unavailable"
    | "no_candidate_group"
    | "candidate_groups_not_coherent"
    | "empty_pool"
    | null;
  next_actions: string[];
};

export type InputAnalyzeResponse = AgentMetadata & {
  intent: "record_experience" | "discover_pattern" | "ask_question" | "make_decision" | "update_asset" | "unclear";
  confidence: number;
  entities: Record<string, unknown>;
  clarification_needed: boolean;
  clarification_question: string | null;
  dispatch: { workflow: string; path: string | null };
};

export type CapabilityEvidence = {
  evidence_id: string;
  experience_card_id: string;
  pattern: Record<string, unknown>;
  strength: number;
  reasoning: string | null;
  validated: boolean;
};

export type Capability = {
  capability_entity_id: string;
  capability_asset_id: string;
  asset_id: string;
  name: string;
  description: string | null;
  layer: "core" | "domain" | "specialized";
  domain: string | null;
  level: "beginner" | "intermediate" | "advanced" | "expert";
  metadata: Record<string, unknown>;
  evidence: CapabilityEvidence[];
};

export type CapabilityUpdateInput = {
  name: string;
  description: string;
  metadata: Record<string, unknown>;
};

export type InsightExploreInput = {
  question: string;
  context?: string;
  pattern_ids?: string[];
};

export type InsightExploreResult = {
  question: string;
  context: string | null;
  source_patterns: Array<{
    pattern_asset_id?: string;
    capability_entity_id?: string;
    name: string;
    behavior_description: string | null;
    decision_style: string | null;
    cognitive_characteristics: string | null;
  }>;
  analysis: string;
  recommendation: string;
  confidence: number;
  quality_score: number;
  request_id?: string | null;
  ai_available?: boolean;
  prompt_version?: string | null;
  model_used?: string | null;
};

export type Pattern = {
  asset_id: string;
  pattern_asset_id: string;
  name: string;
  behavior_description: string | null;
  decision_style: string | null;
  cognitive_characteristics: string | null;
  confidence: number;
  evidence_count: number;
  trigger_signature: Record<string, number>;
  success_rate: number;
  total_decisions: number;
  successful_decisions: number;
  card_schema_version: string;
  generation_version: string | null;
  quality_state: "current" | "needs_review" | "stale";
  quality_issues: string[];
  pattern_kind: "personal_law" | "observed_pattern";
  pattern_origin: "user_initiated" | "system_suggested" | "system_legacy";
  maturity: "hypothesis" | "emerging" | "supported" | "challenged" | "legacy_unknown";
  user_statement: string | null;
  ai_draft: Record<string, unknown> | null;
  context_scope: Record<string, unknown>;
  failure_conditions: string[];
  maturity_reason: Record<string, unknown>;
  maturity_calculation_version: string | null;
  maturity_calculated_at: string | null;
  counter_evidence_count: number;
  language_risks: string[];
  pattern_family: "decision_heuristic" | "action_strategy" | "interaction_strategy" | "emotion_response" | "routine" | "value_signal" | "unclassified";
  pattern_family_source: "user" | "ai_confirmed" | "legacy_unknown";
  taxonomy_version: string | null;
  status: "draft" | "confirmed" | "updated" | "archived" | "deleted";
  version: number;
  created_at: string;
  updated_at: string | null;
  latest_evidence_at?: string | null;
};

export type PatternCreate = {
  name: string;
  behavior_description?: string;
  decision_style?: string;
  cognitive_characteristics?: string;
  source_moment_ids: string[];
  pattern_kind?: "personal_law" | "observed_pattern";
  pattern_origin?: "user_initiated" | "system_suggested" | "system_legacy";
  user_statement?: string;
  ai_draft?: Record<string, unknown>;
  context_scope?: Record<string, unknown>;
  failure_conditions?: string[];
  pattern_family?: Pattern["pattern_family"];
  pattern_family_source?: Pattern["pattern_family_source"];
  taxonomy_version?: string;
};

export type PersonalLawDraftResult = AgentMetadata & {
  law_draft: {
    statement: string;
    context_scope: Record<string, unknown>;
    observable_behavior: string;
    evidence_summary: string;
    failure_conditions: string[];
    v21_analysis?: PatternV21Analysis | null;
  } | null;
  related_moment_candidates: Array<{
    moment_asset_id: string;
    reason: string;
    similarity_score: number;
  }>;
  analysis_status: "draft_ready" | "no_reliable_commonality" | "insufficient_information" | "ai_unavailable";
};

export type PatternUpdate = Partial<
  Pick<
    Pattern,
    | "name"
    | "behavior_description"
    | "decision_style"
    | "cognitive_characteristics"
    | "user_statement"
    | "context_scope"
    | "failure_conditions"
    | "pattern_family"
    | "pattern_family_source"
    | "taxonomy_version"
  >
> & {
  // V2.1-D1: episode→Moment provenance write-back into the existing ai_draft
  // JSONB (canonical Pattern PUT path, no migration).
  ai_draft?: Record<string, unknown>;
};

export type PatternEvidence = {
  relationship_id: string;
  moment_asset_id: string;
  title: string;
  occurred_at: string | null;
  confidence: number;
};

export type PatternSuggestion = {
  suggestion_id: string;
  moment_asset_ids: string[];
  status: "pending" | "viewed" | "snoozed" | "accepted" | "dismissed" | "expired";
  similarity_score: number;
  suggestion_reason: {
    reasons?: string[];
    // S3 Candidate Discovery metadata (grouping rationale only — structural,
    // never a final Pattern statement).
    grouping_rationale?: string;
    candidate_kind?: string;
    explanation_version?: string;
    // S4 Selective Deep Reasoning proposal. When present, the user-facing
    // card should show this deep-reasoned proposal rather than raw grouping
    // rationale (Pattern Scalability V1 S5 §24).
    deep_reasoning?: Omit<PatternCandidate, "suggestion_id"> | null;
  };
  snooze_count: number;
  suggestion_type: "discover_pattern" | "link_evidence" | "link_counter_evidence";
  pattern_asset_id: string | null;
  relationship_kind: "evidence_for" | "counter_evidence_for" | null;
  next_visible_at: string | null;
  expires_at: string;
  pattern_name?: string | null;
  pattern_asset_asset_id?: string | null;
};

export type MomentPatternRelationship = {
  relationship_id: string;
  pattern_asset_id: string;
  pattern_name: string;
  relation_type: "evidence_for" | "counter_evidence_for";
  confidence: number;
};

export type MomentContinuation = {
  pattern_connections: PatternSuggestion[];
  new_pattern_candidates: PatternSuggestion[];
  confirmed_relationships: MomentPatternRelationship[];
};

export type DecisionContinuationContext = {
  moment_id: string;
  moment_title?: string;
  moment_description?: string;
};

export type EvidenceCreate = {
  moment_asset_id: string;
  confidence?: number;
};

export type PatternList = {
  data: Pattern[];
  pagination: { page: number; limit: number; total: number; pages: number };
};

export type CapabilityProfile = {
  capability: Capability;
  evidence_context: Array<{
    evidence: CapabilityEvidence;
    experience_card_id: string;
    experience_title: string;
  }>;
};

export type ExperienceCapability = {
  capability_entity_id: string;
  capability_asset_id: string;
  name: string;
  evidence: CapabilityEvidence;
};

export type CapabilityExperience = {
  experience_asset_id: string;
  experience_card_id: string;
  title: string;
  evidence: CapabilityEvidence;
};

export type AssetSummary = {
  experience_count: number;
  capability_count: number;
  insight_count: number;
  evidence_count: number;
};

export type DeleteMyDataResult = {
  deleted: boolean;
  account_preserved: boolean;
  counts: Record<string, number>;
};

export type WorkspaceData = {
  summary: AssetSummary;
  experiences: Experience[];
  patterns: Pattern[];
};

export type CapabilityVersion = {
  version_id: string;
  asset_id: string;
  capability_id: string;
  version_number: number;
  change_type: "created" | "updated" | "merged" | "migrated";
  snapshot: {
    name: string;
    description: string | null;
    layer: string;
    domain: string | null;
    level: string;
    metadata: Record<string, unknown>;
  };
  changed_fields: Record<string, { before: unknown; after: unknown }>;
  previous_state: Record<string, unknown>;
  user_id: string;
  change_description: string | null;
  created_by_actor: Record<string, unknown>;
  created_at: string;
};

export type CapabilityVersionDiff = {
  capability_id: string;
  version_id: string;
  previous_version_id: string | null;
  version_number: number;
  previous_version_number: number | null;
  previous_state: CapabilityVersion["snapshot"] | Record<string, never>;
  current_state: CapabilityVersion["snapshot"];
  changed_fields: Record<string, { before: unknown; after: unknown }>;
};

export type ExperimentStatus = "draft" | "running" | "completed" | "abandoned";

export type ExperimentResult = {
  result_id: string;
  experiment_id: string;
  moment_id: string;
  actual_outcome: string;
  analysis: string | null;
  user_id: string;
  created_at: string;
  ai_available?: boolean | null;
  quality_score?: number | null;
};

export type ExperimentMetric = {
  metric_id: string;
  experiment_id: string;
  metric_key: string;
  metric_value: number;
  recorded_at: string;
  user_id: string;
};

export type Experiment = {
  experiment_id: string;
  title: string;
  hypothesis: string;
  expected_outcome: string;
  status: ExperimentStatus;
  summary: string | null;
  user_id: string;
  created_at: string;
  updated_at: string;
  result_count: number;
  metric_count: number;
  results?: ExperimentResult[];
  metrics?: ExperimentMetric[];
  ai_available?: boolean | null;
  quality_score?: number | null;
};

export type ExperimentCreateInput = {
  title: string;
  hypothesis?: string;
  expected_outcome?: string;
  status?: ExperimentStatus;
  ai_assist?: boolean;
};

export type ExperimentUpdateInput = Partial<
  Pick<Experiment, "title" | "hypothesis" | "expected_outcome" | "status" | "summary">
> & { ai_assist?: boolean };

export type AIModelInfo = {
  model: string;
  input_price_per_million: string;
  output_price_per_million: string;
  suitable_for: string;
};

export type AIModelPreference = {
  agent_type: string;
  preferred_model: string;
  created_at: string;
  updated_at: string;
};

export type AIUsageSummary = {
  records: Array<{
    request_id: string;
    agent_type: string;
    model: string;
    input_tokens: number;
    output_tokens: number;
    estimated_cost: string;
    created_at: string;
  }>;
  total_input_tokens: number;
  total_output_tokens: number;
  total_estimated_cost: string;
};

export type DomainAgent = {
  agent_id: string;
  agent_key: string;
  name: string;
  description: string;
  domain: string;
  version: string;
  capabilities: string[];
  is_active: boolean;
  is_builtin: boolean;
  subscribed: boolean;
};

export type DomainAgentResult = {
  agent_id: string;
  agent_key: string;
  analysis: string;
  recommendations: string[];
  confidence: number;
  quality_score: number;
  request_id: string;
  model_used: string;
  prompt_version: string;
  ai_available: boolean;
};

export type DecisionOption = {
  id: string;
  title: string;
  description: string | null;
};

export type DecisionOptionAnalysis = DecisionOption & {
  analysis: string;
  pros: string[];
  cons: string[];
  risk_level: "low" | "medium" | "high";
  risk_description: string;
};

export type DecisionEvaluationRequest = {
  scenario: string;
  options: DecisionOption[];
  selected_pattern_ids?: string[];
  context?: string;
  current_fingerprint?: {
    time_pressure: number;
    resource_sufficiency: number;
    decision_autonomy: number;
    relationship_complexity: number;
    situation_intensity: number;
    role_keys?: string[];
    domain_keys?: string[];
  };
};

export type DecisionEvaluationResponse = {
  scenario: string;
  options: DecisionOptionAnalysis[];
  recommendation: string;
  confidence_score: number;
  quality_score: number;
  used_patterns: string[];
  used_moments: string[];
  source_pattern_ids: string[];
  source_moment_ids: string[];
  ai_available: boolean;
  request_id?: string | null;
  pattern_matches: Array<{
    rank: number;
    pattern_asset_id: string;
    asset_id: string;
    name: string;
    behavior_description: string | null;
    match_score: number;
    matched_dimensions: Record<string, number>;
    role_match?: string | null;
    domain_match?: string | null;
    compatibility_status?: string | null;
  }>;
};

export type DecisionMode = "quick_clarify" | "compare_options" | "deep_review";
export type PatternDecisionContext = {
  core: { observation: string; recurring_contexts: string[]; behavioral_tendency?: string | null };
  current_understanding: {
    decision_logic: Array<{ text: string; state: string; tentative: boolean; source: "user" | "pcos" }>;
    value_tensions: Array<{ text: string; state: string; tentative: boolean; source: "user" | "pcos" }>;
    possible_drivers: Array<{ text: string; state: string; tentative: boolean; source: "user" | "pcos" }>;
  };
  evidence_summary: { support_count: number; counter_count: number };
  boundaries: string[];
  evolution: { observed_changes: string[]; possible_changes: string[] };
  future_questions: string[];
  comparison: { same: string[]; different: string[]; difference_unknown: boolean };
  provenance: { confirmed_moment_ids: string[]; counter_moment_ids: string[] };
  epistemic_state: "still_testing" | "more_stable";
};
export type DecisionPreparation = {
  preparation_id: string; raw_input: string; decision_problem: string; decision_detected: boolean;
  recommended_mode: DecisionMode; route_reason: string; route_source: string; route_confidence: number;
  options: Array<DecisionOption & { source?: "user" | "inferred" | "system_suggested" }>;
  factors: Array<{ id: string; label: string; kind: "must" | "preference"; source?: "user" | "inferred" }>;
  constraints: string[];
  clarification_questions: Array<{ key: string; question: string; reason: string; required: boolean }>;
  evidence_suggestions: Array<{ pattern_id: string; name: string; relevance_score: number; reason_codes: string[]; reason_text: string; maturity: string; applicable_context: Record<string, unknown>; boundary: string[]; role_match: string; domain_match: string; selected: boolean; decision_context?: PatternDecisionContext }>;
  evidence_status: "available" | "no_reliable_match" | "unavailable";
  ai_available: boolean; request_id?: string | null; prompt_version?: string | null; model_used?: string | null;
};
export type DecisionDeliberationResult = {
  mode: DecisionMode; problem: string; options: DecisionOptionAnalysis[]; key_tradeoffs: string[];
  personal_evidence: Array<Record<string, unknown>>; risks_and_blind_spots: string[]; validation_actions: string[];
  confidence_score: number; quality_score: number; ai_available: boolean; request_id?: string | null;
  analysis_request_id?: string | null;
};
export type DecisionDeliberationTask = {
  analysis_request_id: string;
  status: "queued" | "running" | "completed" | "failed" | "cancelled";
  progress: number;
  result: DecisionDeliberationResult | null;
  error: string | null;
  updated_at: string;
};
export type DecisionSummary = {
  total: number;
  draft: number;
  evaluating: number;
  decided: number;
};

export type DecisionCriterion = {
  id: string;
  label: string;
  kind: "must" | "prefer";
  weight: number;
};

export type DecisionCriterionScore = {
  option_id: string;
  criterion_id: string;
  value: number;
};

export type DecisionComparisonRequest = {
  options: DecisionOption[];
  criteria: DecisionCriterion[];
  scores: DecisionCriterionScore[];
  pre_mortem?: string;
};

export type DecisionComparisonResponse = {
  weight_total: number;
  results: Array<{
    option_id: string;
    title: string;
    qualified: boolean;
    failed_required_criterion_ids: string[];
    total_score: number;
    score_breakdown: Array<{
      criterion_id: string;
      value: number;
      weighted_contribution: number;
    }>;
    rank: number | null;
  }>;
  calculated_order: string[];
  sensitivity: { status: "stable" | "fragile"; top_gap: number | null; message: string };
  deliberation_checks: Array<{ code: string; message: string }>;
};

export type DecisionRecord = {
  decision_id: string;
  goal: string;
  scenario: string;
  constraints: Record<string, unknown>;
  options: DecisionOptionAnalysis[];
  recommendation: string | null;
  final_decision: string | null;
  decision_note: string | null;
  evaluation_result: Record<string, unknown> | null;
  outcome: Record<string, unknown> | null;
  confidence_score: number;
  quality_score: number;
  status: "draft" | "evaluating" | "decided";
  created_at: string;
  updated_at: string;
};

export type DecisionCreateRequest = {
  goal?: string;
  scenario?: string;
  constraints?: Record<string, unknown>;
  options: DecisionOptionAnalysis[];
  recommendation?: string | null;
  final_decision?: string | null;
  decision_note?: string | null;
  evaluation_result?: Record<string, unknown> | null;
  outcome?: Record<string, unknown> | null;
  confidence_score?: number;
  quality_score?: number;
  status?: "draft" | "evaluating" | "decided";
};

export type ApiErrorEnvelope = {
  error?: { code?: string; message?: string; retryable?: boolean; details?: unknown };
};

export type PromptTemplate = {
  prompt_id: string; prompt_key: string; version: string;
  status: "draft" | "active" | "archived"; template: string;
  variables: Record<string, unknown>; description: string | null;
  model_hint: string | null; created_at: string; updated_at: string;
};
export type PromptTemplateUpdate = Partial<Pick<PromptTemplate, "template" | "variables" | "description" | "model_hint" | "status">> & {
  expected_updated_at?: string;
};
export type EvaluationCase = {
  case_id?: string; case_key: string; input_json: Record<string, unknown>;
  expected_json: Record<string, unknown>; position?: number;
};
export type EvaluationDatasetSummary = {
  dataset_id: string; agent_type: string; version: string;
  status: "draft" | "published" | "archived"; source: "builtin" | "managed";
  contract_version: string; fingerprint: string | null; case_count: number;
  is_builtin: boolean; created_at: string; updated_at: string;
};
export type EvaluationDatasetDetail = EvaluationDatasetSummary & { cases: EvaluationCase[] };
export type RegressionJob = { job_id: string; user_id: string; prompt_key: string; baseline_version: string; candidate_version: string; dataset_id: string; dataset_version: string; dataset_fingerprint: string; model: string; judge_model: string | null; max_cases: number; status: "queued" | "running" | "completed" | "failed" | "cancelled" | "interrupted"; progress_completed: number; planned_requests: number; api_requests: number; cache_hits: number; estimated_cost: number; actual_cost: number; cost_limit: number; error_code: string | null; retry_of: string | null; run_id: string | null; created_at: string; started_at: string | null; finished_at: string | null; updated_at: string };
export type PromptOverview = {
  prompt_key: string; active_version: string | null; active_status: string | null;
  version_count: number; updated_at: string | null;
};
export type PromptFeedbackStats = {
  prompt_key: string; prompt_version: string; model: string | null;
  total_feedback: number; positive: number; negative: number;
  satisfaction_rate: number; average_quality_score: number | null;
};
export type AdminUsageRow = {
  label: string; calls: number; successful: number; input_tokens: number;
  output_tokens: number; estimated_cost: number; average_quality_score: number | null;
};
export type AdminAnalytics = {
  calls: number; successful: number; degraded: number; input_tokens: number;
  output_tokens: number; estimated_cost: number; by_agent: AdminUsageRow[];
  by_model: AdminUsageRow[]; trend: Array<{ date: string; calls: number;
  successful: number; estimated_cost: number; average_quality_score: number | null }>;
};
export type RegressionRun = {
  run_id: string; dataset_id: string | null; prompt_key: string; baseline_version: string;
  candidate_version: string; model: string; judge_model: string | null;
  contract_version: string; judge_version: string; dataset_version: string;
  status: "PASS" | "REGRESSION" | "INCONCLUSIVE" | "QUALITY_GATE_FAILED";
  score_delta: number; regression_tolerance: number; pass_score: number;
  api_requests: number; cache_hits: number; actual_cost: number;
  summary_json: Record<string, unknown>; fingerprints_json: Record<string, unknown>;
  created_at: string;
};
export type PromptReleaseReadiness = {
  ready: boolean; candidate_prompt_id: string; active_prompt_id: string | null;
  evidence: { run_id: string | null; dataset_id: string | null; dataset_fingerprint: string | null;
    status: string | null; reviewed: number; required: number; expires_at: string | null };
  blockers: string[];
};
export type RegressionHumanReview = {
  review_id: string; result_id: string; reviewer_user_id: string;
  verdict: "approved" | "needs_revision" | "rejected";
  score: number | null; notes: string | null; created_at: string; updated_at: string;
};
export type RegressionResult = {
  result_id: string; run_id: string; case_key: string; prompt_version: string;
  output_json: Record<string, unknown> | null; format_valid: boolean;
  rule_score: number; judge_score: number | null; final_score: number;
  issues_json: string[]; error_code: string | null; cost_usd: number;
  latency_seconds: number; created_at: string; human_review: RegressionHumanReview | null;
};
export type RegressionAnalytics = {
  prompt_key: string; total_runs: number; passed_runs: number; pass_rate: number;
  average_candidate_score: number | null; average_delta: number | null;
  total_actual_cost: number;
  trend: Array<{
    run_id: string; created_at: string; baseline_version: string;
    candidate_version: string; status: RegressionRun["status"];
    baseline_score: number; candidate_score: number; score_delta: number;
    actual_cost: number;
  }>;
  failures: Array<{ category: string; count: number }>;
};
export type AgentTraceSummary = {
  trace_id: string; root_agent: string; status: "succeeded" | "degraded";
  span_count: number; total_duration_ms: number; degraded_spans: number;
  started_at: string;
};
export type AgentTraceDetail = {
  trace_id: string; status: "succeeded" | "degraded";
  total_duration_ms: number;
  spans: Array<{
    span_id: string; trace_id: string; parent_span_id: string | null;
    span_type: "agent" | "dispatch"; agent_name: string;
    status: "succeeded" | "degraded" | "routed" | "failed";
    prompt_version: string | null; model: string | null;
    duration_ms: number | null; quality_score: number | null;
    metadata_json: Record<string, unknown>; created_at: string;
  }>;
};

export type PlatformUser = {
  id: string; email: string; display_name: string; locale: string; timezone: string;
  analytics_subject_id?: string | null;
};
export type PlatformWorkspace = {
  id: string; name: string; slug: string; type: "personal" | "team";
  default_locale: string; default_currency: string;
  role: "owner" | "admin" | "member" | "viewer";
};
export type PlatformWorkspaceSummary = {
  id: string; name: string; slug: string; type: "personal" | "team";
  role: "owner" | "admin" | "member" | "viewer";
  status: "active"; seat_limit: number; seat_used: number;
};
export type PlatformPlan = {
  key: string; name: string; description: string | null;
  monthly_price: number; yearly_price: number; currency: string; is_active: boolean;
};
export type PlatformSubscription = {
  id: string; status: string; plan_key: string; plan_name: string; currency: string;
  provider: string; current_period_start: string | null; current_period_end: string | null;
  cancel_at_period_end: boolean;
};
export type PlatformQuota = {
  dimension: string; limit_value: number; used_value: number; remaining: number;
};
export type CommercialAllowance = {
  key: string; label: string; limit: number; used: number; remaining: number;
  reset_period: string; period_started_at: string | null;
  plan: string; plan_tier: string;
};
export type CommercialAllowances = {
  effective_plan: string; subscription_status: string | null;
  billing_enabled: boolean;
  allowances: {
    thinking_credits: CommercialAllowance;
    pattern_discovery: CommercialAllowance;
  };
};
export type PlatformUsage = {
  id: string; provider: string | null; model: string | null; cost_usd: number | null;
  metadata_json: { input_tokens?: number; output_tokens?: number } | null;
  created_at: string;
};
export type WorkspaceAccess = {
  workspace_id: string; membership_id: string; role: string; permissions: string[];
};
export type WorkspaceMember = {
  membership_id: string; user_id: string; email: string; display_name: string | null;
  role: "owner" | "admin" | "member" | "viewer";
  status: "active" | "invited" | "suspended"; created_at: string;
};
export type WorkspaceInvitation = {
  id: string; email: string; role: "admin" | "member" | "viewer";
  status: "pending" | "accepted" | "revoked" | "expired";
  expires_at: string; created_at: string;
  accepted_at: string | null; revoked_at: string | null;
};
export type PlatformAdminSummary = {
  users: number; active_users: number; workspaces: number; team_workspaces: number;
  active_subscriptions: number; usage_events: number; pending_webhooks: number;
  estimated_cost: number;
};
export type PlatformAdminUser = {
  user_id: string; email: string; display_name: string | null;
  status: "active" | "disabled" | "deleted"; created_at: string;
  workspace_count: number; last_usage_at: string | null;
};
export type PlatformAdminWorkspace = {
  id: string; name: string; slug: string; type: "personal" | "team";
  owner_email: string; active_members: number; plan_key: string | null;
  subscription_status: string | null; seat_limit: number | null; created_at: string;
};
export type PlatformAdminSubscription = {
  id: string; workspace_id: string; workspace_name: string; plan_key: string;
  provider: string; status: string; current_period_end: string | null;
  cancel_at_period_end: boolean; ai_limit: number; ai_used: number; created_at: string;
};
export type PlatformAdminAudit = {
  id: string; workspace_id: string | null; actor_user_id: string | null;
  actor_email: string | null; action: string; resource_type: string;
  resource_id: string | null; metadata_json: Record<string, unknown> | null; created_at: string;
};

export type SituationObservation = {
  observation_id: string;
  statement: string;
  why_testable: string;
  what_would_change_it: string;
  status: "proposed" | "watching" | "dismissed";
  user_text: string | null;
  watching_since?: string | null;
  provenance?: Record<string, unknown> | null;
};

export type SituationImmediateHelpOption = {
  title: string;
  detail?: string | null;
};

export type SituationImmediateHelp = {
  real_problem: string;
  reframe: string;
  options: SituationImmediateHelpOption[];
  next_step?: string | null;
};

export type SituationUnderstandingSummary = {
  clarification?: { restated_problem?: string; mixed_issues?: string[] };
  immediate_help?: SituationImmediateHelp;
  facts?: { statement: string }[];
  interpretations?: { statement: string; basis?: string | null }[];
  uncertainties?: { question: string }[];
  routing_hint?: { category?: string; confidence?: number };
  pattern_application?: {
    pattern_asset_id: string;
    relevance_summary?: string;
    changed_understanding?: string;
    status?: string;
  };
  prompt_version?: string | null;
  request_id?: string | null;
};

export type Situation = {
  asset_id: string;
  original_question: string;
  normalized_question: string;
  understanding_summary: SituationUnderstandingSummary;
  observations: SituationObservation[];
  connection_proposals: Record<string, unknown>[];
  decision_id: string | null;
  status: "open" | "closed";
  version: number;
  thought_state?: {
    state: string;
    awaiting: boolean;
    progress: string;
    updated_at?: string;
  } | null;
  created_at: string;
  updated_at: string;
};

export type HistoryItem = {
  stable_id: string;
  item_type: "situation" | "experience" | "decision" | "pattern";
  item_id: string;
  title: string;
  status: string;
  occurred_at: string;
  href: string;
};

export type HistoryPage = {
  items: HistoryItem[];
  pagination: { page: number; limit: number; total: number; has_more: boolean };
};

export type RelevantPastCandidate = {
  asset_type: "situation" | "moment" | "pattern" | "decision";
  asset_id: string;
  proposal_id: string;
  title: string;
  relevance_reason: string;
  system_reason: string;
  user_correction: string | null;
  connection_status: "proposed" | "accepted" | "rejected" | "corrected";
  matched_signals: string[];
  updated_at: string;
};

export type RelevantPast = {
  situation_id: string;
  candidates: RelevantPastCandidate[];
  connected_return_completed: boolean;
  limits: Record<string, number>;
};

export type ConnectionFeedbackResult = {
  proposal: {
    proposal_id: string;
    target_asset_id: string;
    target_type: RelevantPastCandidate["asset_type"];
    reason: string;
    status: RelevantPastCandidate["connection_status"];
    user_note: string | null;
    resolved_at: string | null;
  };
  relationship_id: string | null;
  connected_return_completed: boolean;
};

// P1-1 UX 「先不提这件事」: durable, Situation-local, non-terminal hide.
export type RelevantPastHideResult = {
  hidden: boolean;
  already_hidden?: boolean;
};

// P1-1 G0 situation_pair-v1: provisional repeated-structure inspection over
// two user-connected situations. Never exposes internal discovery terms.
export type SituationPairPatternCandidate = {
  name: string;
  behavior_description: string;
  decision_style?: string;
  cognitive_characteristics?: string;
  reasoning_summary?: string;
  // Cognitive-lift contract (hotfix): the transferable hypothesis is the
  // user-facing concise statement; boundary stays in structured output.
  repeated_structure?: string;
  transferable_hypothesis?: string;
  boundary?: string;
  suggestion_id: string;
};

export type SituationPairPatternDiscoveryResult = {
  situation_id: string;
  related_situation_id: string;
  status: "candidates_ready" | "no_reliable_pattern" | "unavailable";
  message: string | null;
  reason: string | null;
  ai_available: boolean;
  candidate: SituationPairPatternCandidate | null;
  suggestion_id: string | null;
  suggestion_status?: string | null;
  calibration?: Record<string, unknown> | null;
  superseded_hypothesis?: Record<string, unknown> | null;
  source_situation_ids?: string[] | null;
  long_term_recognition?: { eligible: boolean; reason?: string } | null;
  thought_state?: { state: string; awaiting: boolean; progress: string } | null;
  request_id: string | null;
  trace_id: string | null;
  model_used: string | null;
  prompt_version: string | null;
};

// P1-2 calibration on the Emerging Understanding (suggestion layer only).
export type ConfirmLongTermResult = {
  pattern_asset_id: string;
  asset_id: string;
  name: string;
};

export type SuggestionCalibrateResult = {
  suggestion_id: string;
  action: "affirm" | "correct" | "defer";
  calibration: Record<string, unknown>;
  superseded_hypothesis?: Record<string, unknown> | null;
  long_term_recognition: { eligible: boolean; reason?: string };
  refresh: {
    status: string;
    reason?: string | null;
    candidate?: SituationPairPatternCandidate | null;
  } | null;
};

export type FeedbackCategory = "something_broke" | "hard_to_understand" | "suggestion" | "other";
export type FeedbackStatus = "received" | "reviewing" | "waiting_user" | "resolved" | "closed";
export type FeedbackMessage = {
  message_id: string;
  author_kind: "user" | "owner";
  message: string;
  created_at: string;
};
export type FeedbackTicket = {
  ticket_id: string;
  reference: string;
  category: FeedbackCategory;
  status: FeedbackStatus;
  subject: string;
  context: Record<string, string>;
  locale: "en" | "zh-CN" | "zh-TW";
  user_confirmed_resolved: boolean;
  created_at: string;
  updated_at: string;
  resolved_at: string | null;
  closed_at: string | null;
  message_count: number;
  messages?: FeedbackMessage[];
};

export type SituationUnderstanding = {
  asset_id: string;
  ai_available: boolean;
  needs_clarification: boolean;
  clarification_question: string | null;
  clarification: { restated_problem?: string; mixed_issues?: string[] };
  immediate_help: SituationImmediateHelp;
  facts: { statement: string }[];
  interpretations: { statement: string; basis?: string | null }[];
  uncertainties: { question: string }[];
  provisional_observations: {
    observation_id?: string;
    statement: string;
    why_testable: string;
    what_would_change_it: string;
    user_text?: string | null;
    status?: "proposed" | "watching" | "dismissed";
  }[] | null;
  routing_hint: { category?: string; confidence?: number };
  request_id: string | null;
  trace_id: string | null;
  prompt_version: string | null;
  model_used: string | null;
  saved: boolean;
};
