export interface LiveFeatures {
  keys_per_second?: number;
  error_rate?: number;
  mean_dwell?: number;
  std_dwell?: number;
  mean_flight?: number;
  std_flight?: number;
  flight_count?: number;
  mouse_distance?: number;
  mouse_clicks?: number;
  cov?: number;
}

export interface LiveState {
  ts: number;
  score: number;
  tier: 0 | 1 | 2;
  label: 'Calm' | 'Mild' | 'Elevated';
  features: LiveFeatures;
  condition: string;
  calibrated: boolean;
  baseline_cov: number;
  baseline_err: number;
  baseline_kps?: number;
  baseline_dwell?: number;
  dnd_active: boolean;
  focus_blocking: boolean;
  breathing_active: boolean;
  held_count: number;
  simulated: boolean;
  demo: boolean;
  recording: boolean;
  brightness: number | null;
  color_temp?: number;
  session_stats: Record<string, unknown>;
}

export type HciState = 'focused' | 'overwhelmed' | 'fatigued' | 'energized' | 'disoriented';
export type ViewPolicyName = HciState | 'neutral';
export type ThemeId = 'dark' | 'slate' | 'light' | 'sepia' | 'contrast';

export interface XaiCondition {
  label: string;
  value: number | boolean | null;
  op: '>=' | '>' | '<' | 'is';
  threshold: number | boolean;
  unit: string;
  met: boolean;
  progress: number;
}

export interface XaiClause {
  name: string;
  conditions: XaiCondition[];
  met: boolean;
  closeness: number;
}

export interface XaiMood {
  state: HciState;
  clauses: XaiClause[];
  matched: boolean;
  closeness: number;
  chosen: boolean;
  priority: number;
}

export interface Xai {
  model: string;
  priority: HciState[];
  moods: XaiMood[];
  stress_fusion: {
    parts: { source: string; value: number; weight: number; share: number }[];
    fused: number | null;
    formula: string;
  };
}

export interface CameraDetail {
  ts: number;
  frame_jpeg_b64: string | null;
  face: boolean;
  face_count: number;
  raw_emotions: Record<string, number>;
  emotions: Record<string, number>;
  dominant: string | null;
  detector_confidence: number;
  valence: number;
  arousal: number;
  attention: number;
  head_pitch: number;
  volatility: number;
  cognitive_load: number;
  load_parts: { label: string; value: number; weight: number; contribution: number }[];
  camera_state: HciState | null;
  camera_candidate: HciState | null;
  camera_state_confidence: number;
  anchors: Record<string, [number, number]>;
  latency_ms: number | null;
}

export interface CameraExplain {
  active: boolean;
  detail: CameraDetail | null;
  used_by_fusion: boolean;
}

export interface Simulation {
  state: HciState;
  remaining_s: number;
  inputs: Record<string, unknown>;
}

export interface FusedState {
  xai?: Xai;
  state: HciState;
  confidence: number;
  stress: number | null;
  evidence: string[];
  contributions: Record<string, number>;
  sources: string[];
  quiet: boolean;
  committed_state: HciState;
  candidate_state: HciState | null;
  dwell_progress: number;
  flickers_prevented: number;
  transitions: number;
}

export type PaletteId = 'default' | 'ocean' | 'emerald' | 'amber' | 'violet' | 'rose' | 'mono';
export type CardStyleId = 'default' | 'elevated' | 'minimal' | 'bordered';
export type FontFamilyId = 'sans' | 'serif' | 'mono';

export interface Policy {
  name: ViewPolicyName;
  label: string;
  summary: string;
  answer_word_budget: number;
  reading_level: string;
  max_primary_options: number;
  max_key_facts: number;
  required_widgets: string[];
  allowed_widgets: string[];
  density: 'sparse' | 'regular' | 'dense';
  tone: string;
  show_facets: boolean;
  show_sources_inline: boolean;
  proactive: { clarifiers: boolean; followups: boolean; breathing_nudge: boolean };
  allow_custom_widget: boolean;
  tokens: {
    targetScale: number;
    typographyScale: number;
    lineHeight: number;
    accent: 'calm' | 'mild' | 'elev';
    palette?: PaletteId;
    cardStyle?: CardStyleId;
    fontFamily?: FontFamilyId;
  };
}

export interface Proposal {
  id: string;
  search_id: string;
  from: string;
  target: HciState;
  reason: string;
  text: string;
  created_at: number;
}

export interface Anticipation {
  proposal: Proposal | null;
  ack: { text: string } | null;
  can_undo: boolean;
  view: { search_id: string; policy: string } | null;
}

export interface ProposalResponse {
  search_id: string;
  action: 'accept' | 'dismiss' | 'undo';
  policy: Policy | null;
  spec: Spec | null;
}

export interface StateSnapshot {
  fused: FusedState;
  adaptive: boolean;
  anticipation?: Anticipation;
  camera?: { active: boolean; face: boolean };
  policy: Policy;
  typing: { fresh: boolean; age_s: number | null; score: number; features: LiveFeatures };
  behaviour: { rage_clicks: number; hesitations: number; backtracks: number; reformulations: number };
  query_trail: string[];
  simulation?: Simulation | null;
}

export interface AppStatus {
  comfort: {
    auto_bright: boolean;
    focus_mode: boolean;
    auto_music: boolean;
    theme: ThemeId;
    auto_adapt: boolean;
    view_mode_override: string;
    onboarding_complete: boolean;
    layout_preferences?: Record<string, LayoutPreference>;
    brightness: number;
    color_temp: number;
    focus_blocking: boolean;
    held_count: number;
    delivered_count: number;
    held_total: number;
  };
  audio: {
    spotify_configured: boolean;
    spotify_connected: boolean;
    spotify_status: string;
    track: { title: string; artist: string; is_playing: boolean; volume: number } | null;
    volume: number | null;
    backend: string;
  };
  nudge: { id: string; ts: number; score: number; message: string } | null;
  focus_digest: {
    id: string;
    count: number;
    apps: string[];
    items: { app: string; text: string; ts: number }[];
    ts: number;
  } | null;
  calibration: {
    active: boolean;
    status: 'idle' | 'running' | 'done' | 'insufficient';
    duration_s: number;
    remaining_s: number;
    progress: number;
    samples: number;
    message: string;
    calibrated: boolean;
    baselines: { cov: number; err: number; kps: number; dwell: number };
    camera?: {
      active: boolean;
      status: 'idle' | 'running' | 'done' | 'insufficient' | 'no_camera';
      samples: number;
      needed: number;
      progress: number;
      message: string;
      calibrated: boolean;
      baselines: { valence: number | null; arousal: number | null; attention: number | null; at: string | null };
    };
  };
  recording: {
    recording: boolean;
    pending_finalize: boolean;
    elapsed_s: number;
    ticks_logged?: number;
    tick_errors?: number;
    summary: Record<string, unknown>;
  };
  consent: {
    granted: boolean;
    version?: string;
    required_version: string;
    granted_at?: string;
    store_queries: boolean;
    participant_code: string;
    pseudonym?: string | null;
    pseudonym_mismatch?: boolean;
    local_sessions: number;
    cloud_sync_enabled: boolean;
    cloud_status: string;
    pending_uploads: number;
    storage_summary: string;
    consent_text: string;
  };
  study: {
    condition: 'intervention' | 'control' | 'yoked';
    ambient_enabled?: boolean;
    pressure?: 'calm' | 'pressure';
    block_id?: string;
    task_set?: string;
    order_row?: string;
    pinned_model?: string;
    model_mode?: 'formula' | 'fitted';
    model_load_error?: string | null;
    yoked?: { schedule: string[]; index: number; source: string } | null;
    blinded: boolean;
    lab_unlocked: boolean;
  };
  demo: {
    active: boolean;
    status: string;
    note: string;
  };
}

export interface StatePayload {
  live: LiveState | null;
  state: StateSnapshot | null;
  app?: AppStatus | null;
  server_ts: number;
}

export type WidgetType =
  | 'AnswerCard' | 'KeyFactsList' | 'GuidedSteps' | 'ComparisonTable' | 'ProsCons' | 'Timeline'
  | 'SourceList' | 'FacetChips' | 'FollowUpChips' | 'ClarifierChips' | 'QueryTrail'
  | 'BreathingNudge' | 'ReadAloud'
  | 'EntityCard' | 'VisualDiagram' | 'MetricVisual';

export interface SpecComponent {
  id: string;
  type: WidgetType;
  region: 'main' | 'side';
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  props: Record<string, any>;
}

export interface Spec {
  topology: 'stack' | 'split' | 'stepper';
  components: SpecComponent[];
  custom_widget: { title: string; html: string } | null;
  rationale: string;
  tokens?: Policy['tokens'];
  policy: string;
  source: 'llm' | 'template';
  model: string | null;
  note: string;
  ms: number;
  claims_shown: string[];
  report: {
    fixes?: string[];
    dropped?: string[];
    grounding_failures?: { where: string; novel_ratio: number; novel_words: string[]; novel_numbers: string[] }[];
    ungrounded_before_fix?: number;
    evaluative_cells?: number;
    truth_invariant?: boolean;
  };
}

export interface SourceItem {
  id: string;
  title: string;
  url: string;
  snippet: string;
  published: string;
  provider: string;
}

export interface Claim {
  id: string;
  text: string;
  source_ids: string[];
  importance: 1 | 2 | 3;
}

export interface EntityFact {
  label: string;
  value: string;
  source_ids: string[];
}

export interface EntityInfo {
  name: string;
  kind: 'person' | 'place' | 'organization' | 'object' | 'concept';
  subtitle: string;
  image_id: string | null;
  image_url: string | null;
  image_caption: string;
  image_source: string;
  image_domain: string;
  facts: EntityFact[];
}

export interface GalleryItem {
  image_id: string;
  url: string;
  caption: string;
  source: string;
  domain: string;
}

export interface DiagramNode {
  id: string;
  label: string;
  detail: string;
  source_ids: string[];
}

export interface DiagramEdge {
  from: string;
  to: string;
  label?: string;
}

export interface DiagramData {
  title: string;
  kind: 'flow' | 'cycle' | 'cause_effect' | 'hierarchy';
  nodes: DiagramNode[];
  edges: DiagramEdge[];
}

export interface MetricItem {
  label: string;
  value: number;
  display: string;
  source_ids: string[];
}

export interface MetricsData {
  title: string;
  unit: string;
  items: MetricItem[];
}

export interface StageA {
  tldr: string;
  tldr_source_ids: string[];
  claims: Claim[];
  key_entities: string[];
  comparison_axes: string[];
  steps: string[];
  intent?: string;
  entity?: EntityInfo | null;
  gallery?: GalleryItem[];
  diagram?: DiagramData | null;
  metrics?: MetricsData | null;
  used_llm: boolean;
  model: string | null;
  note: string;
  cached: boolean;
}

export interface SearchResponse {
  search_id: string;
  query: string;
  condition: string | null;
  state_at_query: { score: number | null; tier: number | null; label: string | null };
  provider: 'fixture' | 'tavily' | 'wikipedia' | string;
  provider_note: string;
  sources: SourceItem[];
  stageA: StageA;
  reformulation: boolean;
  fused_at_query: FusedState | null;
  adaptive: boolean;
  policy: Policy;
  spec: Spec;
  quiet: boolean;
  timings_ms: { retrieval: number; stageA: number; stageB: number; total: number };
}

export interface StreamStageAPayload {
  search_id: string;
  query: string;
  provider: string;
  provider_note: string;
  sources: SourceItem[];
  stageA: StageA;
  policy: Policy;
  adaptive: boolean;
  timings_ms: { retrieval: number; stageA: number };
}

export interface RerenderResponse {
  search_id: string;
  policy: Policy;
  spec: Spec;
  ms: number;
}

export interface LayoutPreference {
  confirmed?: boolean;
  label?: string;
  preset_id?: string | null;
  topology?: 'stack' | 'split' | 'stepper' | null;
  density?: 'sparse' | 'regular' | 'dense' | null;
  palette?: PaletteId | null;
  card_style?: CardStyleId | null;
  font_family?: FontFamilyId | null;
  answer_word_budget?: number | null;
  max_key_facts?: number | null;
  visual_budget?: number | null;
  compact_sources?: boolean | null;
  preferred_widgets?: WidgetType[];
  hidden_widgets?: WidgetType[];
  typography_scale?: number | null;
  target_scale?: number | null;
  custom_note?: string;
  updated_at?: number;
}

export interface LayoutAlternative {
  id: string;
  label: string;
  description: string;
  badges: string[];
  preference: LayoutPreference;
  policy: Policy;
  spec: Spec;
}

export interface AlternativesResponse {
  search_id: string;
  state: ViewPolicyName;
  alternatives: LayoutAlternative[];
}

export interface CustomizeLayoutResponse {
  search_id: string;
  state: ViewPolicyName;
  preference: LayoutPreference;
  policy: Policy;
  spec: Spec;
}

export interface LayoutPreferenceSaveResponse {
  ok: boolean;
  preferences: Record<string, LayoutPreference>;
  policy?: Policy;
  spec?: Spec;
}

export interface FixtureInfo {
  id: string;
  query: string;
  task: string;
  task_set?: string;
  type?: string;
  n_sources: number;
}

export interface StudyTask {
  id: string;
  task: string;
  started: number;
  searches: number;
  elapsed_s?: number;
  time_limit_s?: number | null;
  timed_out?: boolean;
  pressure?: string;
}

export interface StudyStatus {
  recording: boolean;
  task: StudyTask | null;
  tasks: FixtureInfo[];
  completed_task_ids?: string[];
  sus_done?: boolean;
  sus_items: string[];
  pressure?: 'calm' | 'pressure';
  block_id?: string;
  task_set?: string;
  time_limit_s?: number | null;
  yoked?: { schedule: string[]; index: number; source: string };
}

export type ConnectionStatus = 'connecting' | 'live' | 'offline' | 'unauthorized';

export interface StudyBlock {
  index: number;
  block_id: string;
  condition: 'control' | 'intervention' | 'yoked';
  condition_label: string;
  pressure: 'calm' | 'pressure';
  pressure_label: string;
  task_slot: number;
  task_id: string;
  sus: boolean;
  yoked: boolean;
  time_limit_s: number | null;
}

export interface StudyPlan {
  code: string;
  cycle: number;
  order_row: string;
  form: 'A' | 'B';
  blocks: StudyBlock[];
  sus_after: number[];
  done_block_ids: string[];
  next: StudyBlock | null;
  consent_issue: string | null;
}

export interface StudySessionRow {
  session_id: string;
  file: string;
  pseudonym: string;
  started: string | null;
  condition: string | null;
  pressure: string | null;
  block_id: string | null;
  task_set: string | null;
  order_row: string | null;
  finalized: boolean;
  size_kb: number;
  mtime: number;
}

export interface BlockReport {
  available: boolean;
  reason?: string;
  block_id?: string | null;
  condition?: string | null;
  pressure?: string | null;
  duration_s?: number;
  mean_stress?: number | null;
  tier_s?: number[];
  states?: Record<string, number>;
  searches?: number;
  tasks_done?: number;
  camera?: { samples: number; coverage: number; mean_valence: number | null; mean_arousal: number | null };
  self_report?: { sam_valence: number | null; sam_arousal: number | null; sam_dominance: number | null; success: number | null; trust: number | null };
  agreement?: { stress_vs_arousal?: number; face_valence_vs_sam?: number };
  typing?: { keys: number; backspaces: number; deletes: number; error_rate: number; chars_typed: number; chars_final: number; chars_per_min: number; corrections_per_100_chars: number };
  cues?: string[];
}
