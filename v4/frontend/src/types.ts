// TypeScript mirror of v4/server/t2s_v4/contract.py (t2s-v4-contract/1). Field names, optionality and literal
// unions follow the pydantic models one to one: a pydantic `X | None = None` is `X | null` here, because the API
// serialises None as null. Keep this file in step with contract.py; data.test.ts parses the committed fixture
// through it.

export const CONTRACT_VERSION = 't2s-v4-contract/1';
export const RUN_FORMAT = 't2s-run/1';

// ---------------------------------------------------------------------------------------------- vocabulary
/** The V3 packers V4 runs (contract.PACKERS); V1 and V4 are the default pair. */
export type Packer = 'V1' | 'V2' | 'V3' | 'V4' | 'V5' | 'V6' | 'V9';
export type VariantSource = Packer | 'proposed';
/** 3U, 6U or 12U, or 'custom': the brief's own container, a plain box that is not a CubeSat (contract.py CUSTOM). */
export type FormFactor = '3U' | '6U' | '12U' | 'custom';
export type Feedback = 'structured' | 'plain';
export type Level = 'G0' | 'G1' | 'G2' | 'G3' | 'G4' | 'OVERLAP' | 'INDETERMINATE';
export type Axis = '+x' | '-x' | '+y' | '-y' | '+z' | '-z';
export type Verdict = 'certified' | 'not_certified' | 'no_certified_layout' | 'not_checked_yet';
export type RunStatus = 'queued' | 'running' | 'done' | 'failed';
export type VariantStatus = 'queued' | 'packing' | 'certifying' | 'done' | 'timed_out' | 'failed';
export type PartRole = 'packed' | 'external' | 'frame';
export type PartShape = 'cad' | 'idealized_box';
export type OutputKind = 'bom';
export type Subsystem = 'payload' | 'adcs' | 'power' | 'comms' | 'obc' | 'gnss' | 'propulsion' | 'structure';
/** Where a part in a run came from: the brief itself, V3's Builder engine (which fills a subsystem the brief requires
 * but names no part for, or the frame), V4's default frame for the size, a proposed layout that added it (not in the
 * brief), or the brief's own user STL part. contract.py PartSource. */
export type PartSource = 'brief' | 'builder' | 'default' | 'proposed' | 'user';
export type Vec3 = [number, number, number];
export type Measured = number | string | boolean | null;

export const CHECK_NAMES = [
  'layout_validated', 'form_factor', 'container', 'required_parts', 'required_subsystems', 'max_mass_kg', 'com_offset_max_mm',
  'min_clearance_mm', 'engineering_violations', 'all_parts_placed',
] as const;
export const HONESTY_LABELS = ['Conceptual design only', 'not flight-qualified'] as const;
export const NOT_CHECKED_YET_BASE = [
  'Launch loads and vibration', 'Thermal', 'Power over an orbit', 'Pointing', 'Harness routing', 'Fields of view',
  'Insertion order',
] as const;
/** The same for a custom container, which need not fly in orbit (contract.py CUSTOM_NOT_CHECKED_YET_BASE). */
export const CUSTOM_NOT_CHECKED_YET_BASE = [
  'Loads and vibration', 'Thermal', 'Power', 'Harness routing', 'Fields of view', 'Insertion order',
] as const;

// ---------------------------------------------------------------------------------------------- errors
export type ErrorCode = 'invalid_brief' | 'unsupported_brief' | 'invalid_argument' | 'unknown_run' | 'unknown_variant'
  | 'unknown_check' | 'unknown_part' | 'not_ready' | 'busy' | 'internal';
export interface ApiError { code: ErrorCode; message: string; valid_values?: string[] | null }
export interface ErrorPayload { error: ApiError }

// ---------------------------------------------------------------------------------------------- checks
export interface Hint { axis?: Axis | null; mm?: number | null; direction?: Vec3 | null }
export interface Failure {
  check: string; parts: string[]; measured: Measured; limit: Measured; unit: string;
  level?: Level | null; hint?: Hint | null;
}
export interface PlainFailure { check: string; sentence: string }
export type AnyFailure = Failure | PlainFailure;
export const isStructured = (f: AnyFailure): f is Failure => 'parts' in f;

export interface CheckResult {
  check: string; passed: boolean; sentence: string;
  measured?: Measured; limit?: Measured; unit?: string | null; parts?: string[]; level?: Level | null;
  source?: string | null;
  /** For a failed check: true when it fails for every layout of the brief's own parts (a proof, so a "no"), false
   * when it depends on the layout the search found or the parts the proposer chose (a "not found"). Null for a
   * passed check or when not stated (feedback plain, files written before the field existed). */
  conclusive?: boolean | null;
  /** Why an inconclusive failure is not a "no", in the benchmark's words ("search found none"). contract.py does
   * not send it yet; model.ts inconclusiveReason() fills it from the same table as benchmarks/backends/v4.py. */
  inconclusive_reason?: string | null;
  /** False when the check does not apply to this layout and measured nothing (engineering_violations in a custom
   * container whose brief gives no centre-of-mass box, min_clearance_mm with fewer than two parts placed). Shown as
   * "Does not apply", never as a pass, and left out of checks_passed / checks_total. Absent when it applies. */
  applies?: boolean | null;
}

// ---------------------------------------------------------------------------------------------- parts, layout
/** contract.py Container: the brief's custom container as V4 packs it (never a CubeSat frame). */
export interface Container {
  name?: string | null; inner_mm: Vec3; wall_mm?: number | null; outer_mm: Vec3; cubesat: false;
}
/** For a CubeSat, the CDS rail envelope and its centre-of-mass box. For a custom container (form_factor 'custom'),
 * its inside size, the brief's centre-of-mass box or null, and `container`. Recordings made before custom
 * containers have no `container` key, which reads as a CubeSat. */
export interface Envelope {
  form_factor: FormFactor; envelope_mm: Vec3; lo_mm: Vec3; hi_mm: Vec3; com_box_mm: Vec3 | null;
  wall_clearance_mm: number; part_clearance_mm: number; source: string; container?: Container | null;
}
export interface RunPart {
  part_id: string; catalog_id: string; name: string; vendor: string; category: string;
  subsystem?: Subsystem | null; role: PartRole; mass_kg?: number | null; mass_source: string;
  source_url?: string | null; dimensions_mm: Vec3; bbox_min_mm: Vec3; bbox_max_mm: Vec3; shape: PartShape;
  labels: string[];
  /** The API and the fixture send it; absent in files written before parity, which read as 'brief'. */
  source?: PartSource;
}
export interface Pose { part_id: string; orient: number; position_mm: Vec3 }
export interface Placement extends Pose { world_min_mm: Vec3; world_max_mm: Vec3 }
export interface PairCheck { a: string; b: string; level: Level; gap_lb_mm: number; required_mm: number; ok: boolean }
export interface VariantMetrics {
  fill_pct: number; mass_kg: number; mass_packed_kg: number; mass_external_kg: number; mass_frame_kg: number;
  mass_limit_kg?: number | null; com_mm?: Vec3 | null; com_offset_mm?: number | null;
  min_clearance_mm?: number | null; min_clearance_exact: boolean; min_clearance_pair?: string[] | null;
  overflow_mm: number;
}
export interface BomRow {
  part_id: string; name: string; qty: number; mass_kg?: number | null; line_mass_kg?: number | null; vendor: string;
  source_url?: string | null; role: PartRole; mass_source: string;
}
export interface VariantRecord {
  variant_id: string; run_id: string; brief_rev: number; packer: VariantSource; seed: number | null;
  form_factor: FormFactor; status: VariantStatus; verdict: Verdict; certified: boolean;
  checks_passed: number; checks_total: number; checks: CheckResult[]; failures: AnyFailure[];
  metrics: VariantMetrics | null; placements: Placement[]; unplaced: string[]; pairs: PairCheck[];
  levels: Partial<Record<Level, number>>; violations: string[]; budget_evals: number; evals_used?: number | null;
  setup_s?: number | null; pack_s?: number | null; certify_s?: number | null; bom: BomRow[];
}

// ---------------------------------------------------------------------------------------------- operations
export interface CertifyLayoutOut {
  certified: boolean; checks_passed: number; checks_total: number; checks: CheckResult[]; failures: AnyFailure[];
  /** part_ids checked as IDEALIZED boxes (no imported CAD), so their gaps are proved for the box. The API always
   * sends it; files written before the field existed (the committed fixture) leave it out. */
  idealized_parts?: string[];
  /** Added by the screen from the layout's record (not in compare_variants), for its name. */
  budget_evals?: number; form_factor?: string;
}
export interface CompareRow {
  variant_id: string; certified: boolean; checks_passed: number; checks_total: number;
  fill_pct?: number | null; mass_kg?: number | null; com_offset_mm?: number | null; min_clearance_mm?: number | null;
  min_clearance_exact: boolean; packer: VariantSource; seed?: number | null; status: VariantStatus; verdict: Verdict;
  idealized_parts?: string[];
}
export interface CompareVariantsOut { run_id: string; brief_rev: number; rows: CompareRow[] }
export interface ExplainCheckOut {
  check: string; passed: boolean; applies?: boolean | null; rule: string; sentence: string; measured: Measured; limit: Measured;
  unit: string | null; parts: string[]; source: string; hint?: Hint | null;
}
export interface GetRunOut {
  run_id: string; status: RunStatus; verdict: Verdict; brief_rev: number; best_variant_id: string | null;
  events: RunEvent[]; last_seq: number;
  /** The V4 app's page for the run; it works only while the app runs on the same data folder. */
  view_url?: string | null;
}
export interface GetOutputsOut { run_id: string; variant_id: string; kind: OutputKind; rows: BomRow[] }
/** GET /api/v4/runs/{run_id}/variants/{variant_id}: one variant with the parts and envelope it was packed in.
 * brief_rev is the run's current revision; stale is true when the variant was made for an older one. */
/** A mount (the space between a part and its wall, with its screws) or the harness channel, drawn with a layout. */
export interface Hardware {
  id: string; kind: 'mount' | 'harness' | 'cable'; part_id: string | null; min_mm: Vec3; max_mm: Vec3; how: string;
  screws_mm: Vec3[]; normal_axis: number | null;
  /** A cable's route (route_harness): its corner points from the first part's surface to the second's. */
  path_mm?: Vec3[]; to_part_id?: string | null;
}
export interface GetVariantOut {
  run_id: string; brief_rev: number; stale: boolean; variant: VariantRecord; parts: RunPart[]; envelope: Envelope;
  labels: string[];
  /** Absent before 2026-11-17 and before the layout is certified. */
  hardware?: Hardware[];
}

// ---------------------------------------------------------------------------------------------- brief and catalog
export interface BriefError { path: string; message: string }
export interface ValidateBriefOut { ok: boolean; errors: BriefError[]; brief_sha256: string | null; unsupported_reason: string | null }
/** view_url: the V4 app's page for the run (works only while the app runs on the same data folder). */
export interface StartRunOut { run_id: string; brief_rev: number; job_id: string; view_url?: string | null }
/** GET /api/v4/catalog (list_catalog): one Builder catalog part, published values only. */
export interface CatalogRow {
  catalog_id: string; name: string; vendor: string; category: string; category_label: string; subsystems: Subsystem[];
  role: PartRole; mass_kg: number | null; dims_mm: number[] | null; frame_for: FormFactor | null; v4_can_pack: boolean;
  source_url: string | null;
}
export interface ListCatalogOut { source: string; catalog_version: string; count: number; parts: CatalogRow[] }

// ---------------------------------------------------------------------------------------------- run record
export interface Proposer { kind: 'rules' | 'llm' | 'human'; name: string }
export interface RunRecord {
  format: 't2s-run/1'; contract: string; run_id: string; created_at: string; finished_at?: string | null;
  brief: Record<string, unknown> & { title?: string; mission_summary?: string; id?: string };
  brief_sha256: string; brief_rev: number; engine_commit: string; catalog_version: string; proposer: Proposer;
  model?: string | null; seeds: number[]; packers: Packer[]; form_factor: FormFactor; budget_evals: number;
  wall_limit_s: number; feedback: Feedback; status: RunStatus; verdict: Verdict; verdict_reason?: string | null;
  best_variant_id?: string | null; envelope: Envelope; parts: RunPart[]; not_checked_yet: string[];
  labels: string[]; wall_s?: number | null;
}

// ---------------------------------------------------------------------------------------------- events
export type EventKind = 'brief.validated' | 'brief.revised' | 'parts.chosen' | 'variant.packed' | 'check.result'
  | 'certify.verdict' | 'fix.proposed' | 'output.made' | 'note';
export type Stage = 'brief' | 'parts' | 'pack' | 'certify' | 'fix' | 'output';
export interface Actor { role: 'proposer' | 'engine' | 'certifier' | 'user' | 'system'; who: string; model?: string | null }
export interface Evidence { kind: 'file' | 'variant' | 'check' | 'source' | 'url'; ref: string; sha256?: string | null; note?: string | null }
export interface Cost { tokens: number; usd: number }
export interface RunEvent {
  seq: number; ts: string; run_id: string; brief_rev: number; stage: Stage; kind: EventKind; actor: Actor;
  variant_id?: string | null; summary: string; data: Record<string, unknown>; evidence: Evidence[];
  cost?: Cost | null; wall_s: number; supersedes?: number | null;
}

// ---------------------------------------------------------------------------------------------- steps (t2s-steps/1)
/** GET /api/v4/runs/{run_id}/variants/{variant_id}/steps: what the packer really did for one variant, recorded while it
 * ran. Mirrors contract.py GetStepsOut (schema t2s-steps/1). A pose is the same shape, frame of reference and units
 * (mm) as get_variant's placements (contract.py Placement, world box included). */
export const STEPS_SCHEMA = 't2s-steps/1';
export type StepPose = Placement;
export interface StepScore { cv: number; g: number | null }
/** What a part touches where the decoder put it, at the clearance the packer keeps (engine/why.py). */
export interface StepTouch { what: 'wall' | 'end_plate' | 'rail' | 'harness' | 'part'; id: string | null; name: string; side: '-x' | '+x' | '-y' | '+y' | '-z' | '+z' }
export interface StepBracket { ok: boolean; to: string | null; type: string | null; gap_mm: number | null; how: string }
/** Why a part went where it did, from the recorded poses only (added within t2s-steps/1; older records lack it). */
export interface StepWhy {
  sentence: string; touches: StepTouch[]; turned: boolean; bracket: StepBracket | null;
  /** Used length after this part, mm along z from the bottom end plate (a custom container's -z wall). */
  length_mm: number; length_before_mm: number | null; limit_mm: number;
  /** The part's box where the decoder put it, before any centre-of-mass shift. */
  decoded_min_mm: Vec3; decoded_max_mm: Vec3;
}
export interface StepShift { mm: number; axis: 'z'; moved: string[]; sentence: string }
export interface StepFrame { part_id: string; pose: StepPose; note: string; why?: StepWhy | null }
export interface StepPlacement {
  order: string[];
  /** True only when this is the order the decoder really placed the parts in; otherwise it is a display order. */
  is_decoder_order: boolean;
  how: string;
  frames: StepFrame[];
  /** The packer's rule, said once, and the centre-of-mass shift after the last part (both absent from older records). */
  rule?: string | null;
  shift?: StepShift | null;
}
export interface SearchImprovement {
  /** 1-based position among every recorded improvement ("improvement index of recorded"). */
  index: number;
  evals: number;
  score: StepScore;
  placed: string[];
  poses: Record<string, StepPose>;
  note: string;
}
export interface StepSearch {
  evals_total: number;
  improvements: SearchImprovement[];
  recorded: number; kept: number;
  /** recorded - kept: improvements thinned out of the replay, never dropped silently. */
  dropped: number;
  how: string;
}
export interface GetStepsOut {
  run_id: string; variant_id: string; schema: 't2s-steps/1';
  available: boolean; reason: string | null;
  packer: Packer | null; seed: number | null; budget_evals: number | null;
  placement: StepPlacement;
  search: StepSearch;
}

// ---------------------------------------------------------------------------------------------- list_packers
export type EvidenceSource = 'v3-benchmark' | 'v4-briefs' | 'nesting-benchmark' | 'this-run';
export interface PackerEvidence { source: EvidenceSource; sentence: string; numbers: Record<string, unknown> }
export interface PackerInfo {
  id: string; name: string; algorithm: string; family: string; how: string; good_at: string; bad_at: string;
  runs_in_v4: boolean; why_not: string | null; default: boolean; evidence: PackerEvidence[];
}
export interface DefaultReason { default: string[]; written_down: boolean; searched: string[]; basis: string; reason: string; summary: string;
  /** The numbers behind the plain sentences, with their spread and source (one click away). */
  numbers?: string }
export interface BenchmarkSource {
  id: EvidenceSource; label: string; file: string; date: string | null; measures: string; instances: string[]; headline: string; caveats: string[];
}
export interface ListPackersOut {
  run_id: string | null; packers: PackerInfo[]; default: string[]; default_reason: DefaultReason; sources: BenchmarkSource[]; certifier: string;
}
/** v3-benchmark numbers of one packer (t2s_v4.packers.v3_evidence). */
export interface V3Numbers {
  mean_rank: number; rank_q1: number; rank_median: number; rank_q3: number; rank_best: number; rank_worst: number;
  blocks: number; of: number; wins: number; hypervolume: number | null;
  vs_hybrid?: Record<string, number>;
  i2?: { runs: number; feasible: number; median_g: number; iqr_g: [number, number]; median_L_mm: number; median_runtime_s: number;
    vs_hybrid?: { verdict: string; a12: number; a12_ci: [number, number]; p_holm: number } };
}
/** v4-briefs numbers of one packer. */
export interface V4Numbers { briefs: number; variants: number; done: number; certified: number; briefs_certified: string[]; only_packer_certified: string[]; mean_checks_share: number | null }

// ---------------------------------------------------------------------------------------------- the pipeline
// contract.py GetPipelineOut (t2s-pipeline/1): the team's six stages for one run, each check with its source.
export type StageKey = 'prompt' | 'requirements' | 'subsystems' | 'layout' | 'verification' | 'build';
export type StageStatus = 'given' | 'pass' | 'fail' | 'unproven' | 'not_checked' | 'running' | 'not_applicable';
export type ItemStatus = 'given' | 'pass' | 'fail' | 'unproven' | 'not_checked' | 'not_applicable';
export interface PipelineInput { name: string; value: number | string | null; unit: string | null; source: string }
/** One program a check runs (t2s_v4/verifiers.py). */
export interface Software { name: string; version: string | null; licence: string; open_source: boolean; url: string | null }
/** How a check is computed: the method, the software it runs and the reference it follows. */
export interface Verifier { method: string; software: Software[]; reference: string | null }
export interface PipelineItem {
  key: string; title: string; status: ItemStatus; value: number | string | null; unit: string | null;
  limit: string | null; sentence: string; fix: string | null; source: string; equation: string | null;
  inputs: PipelineInput[]; assumptions: string[];
  /** Absent in records written before 2026-11-17 and in the MCP summary. */
  checked_by?: Verifier | null;
}
export interface PipelineGroup { key: string; title: string; status: ItemStatus; sentence: string; items: PipelineItem[] }
export interface PipelineStage {
  key: StageKey; n: number; title: string; status: StageStatus; answer: string; sentence: string;
  on_fail: string | null; groups: PipelineGroup[];
}
export interface MassProperties {
  mass_kg: number; com_mm: Vec3; com_box_mm: Vec3 | null; com_offset_mm: number | null; inertia_kgm2: Vec3[];
  principal_kgm2: Vec3; principal_axes: Vec3[]; box_check_kgm2: Vec3 | null; included: string[]; left_out: string[];
  assumptions: string[]; source: string;
}
export interface GetPipelineOut {
  format: 't2s-pipeline/1'; run_id: string | null; variant_id: string | null; layout_name: string | null;
  run_status: RunStatus | null; headline: string; stages: PipelineStage[]; mass_properties: MassProperties | null;
  disclaimer: string;
}
