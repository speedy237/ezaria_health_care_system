// Formats reels de l'API EZARIA (releves sur la stack locale, lot 07).
export interface Concept { text: string | null; system: string | null; code: string | null }
export interface Provenance { resource: string; version: string | null; last_updated: string | null; source: string | null; synthetic: boolean }

export interface Patient {
  id: string; display_name: string; gender: string | null; birth_date: string | null;
  age_years: number | null; deceased: boolean; synthetic: boolean; provenance: Provenance;
}
export interface TimelineEvent { date: string | null; type: string; concept: Concept; status: string | null; provenance: Provenance }
export interface Timeline { patient_id: string; total: number; returned: number; undated: number; events: TimelineEvent[] }

export interface Quantity { value: number; unit: string | null; code: string | null; system: string | null; ucum_check: string }
export interface LabObservation {
  date: string | null; concept: Concept; status: string | null; value: Quantity | null; value_text: string | null;
  interpretation: Concept | null; reference_range: { status: string; ranges: unknown[] }; provenance: Provenance;
}
export interface Labs {
  quality: { observations: number; with_quantity: number; ucum_ok: number; with_reference_range: number };
  series: { concept: Concept; count: number; latest: LabObservation }[];
  observations: LabObservation[]; returned: number; note: string;
}
export interface Item { concept: Concept; date: string | null; provenance: Provenance }
export interface Summary {
  generated_by: string; patient: Patient; active_conditions: Item[]; active_medications: Item[];
  active_allergies: Item[]; latest_labs: LabObservation[];
  last_encounter: { date: string | null; type: Concept; provenance: Provenance } | null;
  missing_or_unknown: string[]; safety: string;
}
export interface Criterion { section: string; text: string; status: string }
export interface TrialCandidate {
  nct_id: string; title: string; overall_status: string | null; status_as_of: string | null; phases: string[];
  trial_conditions: string[]; why_listed: { patient_condition: string; shared_terms: string[] }[];
  published_constraints: { min_age: string | null; max_age: string | null; sex: string | null };
  criteria: Criterion[]; eligibility: string; url: string;
}
export interface TrialReview { id: number; nct_id: string; reviewer: string; decision: "to_discuss" | "not_relevant" | "needs_information"; note: string | null; created_at: string }
export interface Trials { method: string; candidates: TrialCandidate[]; reviews: TrialReview[]; safety: string }

export interface Citation {
  chunk_id: string; parent_type: string; parent_id: string; title: string;
  identifiers: Record<string, string>; urls: Record<string, string>; field: string;
  offsets: [number, number]; excerpt: string; categories: string[]; retracted: boolean;
  evidence_level: string | null; sources: string[];
  verification: { identifier_present: boolean; offsets_match_source: boolean; verified: boolean };
}
export interface Evidence { passage_id: string; rerank_score: number; instruction_like: boolean; citation: Citation }
export interface Claim { text: string; citations: string[]; quote: string; quote_verified: boolean }
export interface AskResult {
  question: string; disclaimer: string; answer_type: "generated_with_citations" | "evidence_only" | "abstention";
  abstain_reason?: string; retrieval: { mode: string; top_score: number; abstain_threshold: number };
  evidence: Evidence[];
  generation: { status: string; reason?: string | null; provider?: string; claims?: Claim[]; rejected_claims?: number; verified_claims?: number; abstain?: boolean; abstain_reason?: string | null; conflict?: boolean };
}
export interface SearchResult { rank: number; score: number; rerank_score: number | null; citation: Citation }

export interface MetricSummary { n: number; mean: number; median: number; min: number; p05: number; ci95_mean: [number, number] }
export interface SegScore { dice: number; iou: number; dice_left: number; dice_right: number }
export interface ImagingStudy {
  id: string; study_uid: string; case_id: string; pseudo_id: string; sex: string | null; study_date: string | null;
  modalities: string[]; has_segmentation: boolean; segmentation_description: string | null;
  evaluation: { model: SegScore; baseline: SegScore; uncertainty: { available: boolean; uncertain_fraction?: number }; quality_flags: string[]; abstain: boolean; label_abnormal: boolean; image_sha256: string } | null;
}
export interface ImagingModel { model: string; torchxrayvision: string; weights_sha256: string; weights_training_data: string; preprocessing: string; status: string }
export interface ImagingList {
  notice: string; status: string; studies: ImagingStudy[]; model: ImagingModel | null;
  dataset: { name: string; cases: number; unit: string; license: string } | null;
  summary: Record<string, MetricSummary | number | null>;
}
export type Capabilities = Record<string, string>;
export interface Status { pilot_status: string; version: string; capabilities: Capabilities }
