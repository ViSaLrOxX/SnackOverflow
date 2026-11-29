export type Role = "student" | "educator";
export type ConceptStatus = "retained" | "partial" | "omitted" | "distorted";
export type SessionStatus = "reference_pending" | "active" | "repair" | "complete";
export type AIStyle = "faithful" | "oversimplify" | "omit" | "jargon" | "wrong_assumption" | "sceptic";
export type InterviewMode = "technical" | "behavioural" | "graduate" | "viva";

export interface User {
  id: string;
  name: string;
  role: Role;
  leaderboard_opt_in: boolean;
  signed_in_with?: "auth0" | "local";
}

export interface Gap {
  status: "distorted" | "omitted";
  note: string;
  key_point: string;
  topic: string;
  session_code: string;
  at: string;
}

export interface Badge {
  id: string;
  label: string;
}

export interface Profile extends User {
  badges: Badge[];
  xp: number;
  streak_days: number;
  recent_xp: { kind: string; points: number; at: string }[];
  gaps: Gap[];
}

export interface Health {
  ok: boolean;
  auth: "auth0" | "off";
  ai_providers: string[];
  analysis_provider: string;
  interview_provider: string;
  speech_to_text: boolean;
  voiced_replay: boolean;
  voice_tutor: boolean;
  youtube: boolean;
  paraphrase_check: boolean;
  nsfw_check: boolean;
  offline_only: boolean;
  database: string;
  cloud_consent_required?: boolean;
  server_sign_in?: boolean;
  facilitator?: boolean;
  socratic_voice?: boolean;
}

export interface KeyPoint {
  id: string;
  text: string;
  approved: boolean;
  wrong: string[];
}

export interface Change {
  key_point_id: string;
  status: ConceptStatus;
  evidence: string;
  note: string;
}

export interface Turn {
  id: string;
  index: number;
  speaker: string;
  user_id: string | null;
  is_ai: boolean;
  ai_style: AIStyle | null;
  input_mode: "audio" | "text";
  lang: Lang;
  translation?: string | null;
  created_at: string;
  transcript?: string;
  audio_url?: string | null;
  transcription_confidence?: number | null;
  transcription_concerns?: string | null;
  summary?: string | null;
  planted_change?: string | null;
  analysed_by?: string | null;
  changes?: Change[];
}

export interface Repair {
  id: string;
  kind: "group_repair" | "reverse_whisper";
  text: string;
  score: number;
  success: boolean;
  results: Change[];
  created_at: string;
}

export interface ChainSession {
  id: string;
  code: string;
  topic: string;
  mode: "group" | "individual" | "seats";
  seats: ({ name: string; mine: boolean } | null)[] | null;
  visibility: "private" | "public";
  status: SessionStatus;
  max_turns: number;
  owner_id: string;
  is_owner: boolean;
  is_member: boolean;
  revealed: boolean;
  offline: boolean;
  reference_text: string | null;
  reference_audio_url: string | null;
  key_points: KeyPoint[];
  turns: Turn[];
  repairs: Repair[];
  extracted_by?: string;
}

export interface PublicSession {
  code: string;
  topic: string;
  status: SessionStatus;
  turns: number;
  max_turns: number;
}

export interface Handoff {
  turn_index: number;
  from: string;
  is_ai: boolean;
  audio_url: string | null;
  transcript: string | null;
  lang?: Lang;
  translated_from?: Lang | null;
}

export interface DnaCell {
  turn_id: string;
  turn_index: number;
  status: ConceptStatus | "pending";
  evidence: string | null;
  note: string | null;
  verified: boolean | null;
  overridden: boolean;
  auto_status: ConceptStatus | null;
  verdict_reason: string | null;
}

export interface FirstChange {
  turn_id: string;
  turn_index: number;
  status: ConceptStatus;
  speaker: string;
  is_ai: boolean;
  before: string | null;
  after: string | null;
  note: string | null;
  quote: string | null;
  verified: boolean | null;
  overridden: boolean;
  uncertain: boolean;
}

export interface Dna {
  turns: { id: string; index: number; speaker: string; is_ai: boolean }[];
  key_points: {
    key_point_id: string;
    text: string;
    cells: DnaCell[];
    first_change: FirstChange | null;
    repair_status: ConceptStatus | null;
  }[];
}

export interface ReplayItem {
  key_point_id: string;
  turn_index: number;
  text: string;
  audio_url: string | null;
}

export interface XPAward {
  user_id?: string;
  kind: string;
  points: number;
}

export interface RepairResult {
  id: string;
  kind: Repair["kind"];
  score: number;
  success: boolean;
  summary: string;
  results: Change[];
  session_status: SessionStatus;
  xp_awarded: XPAward[];
  recovered: number;
  final_recording_kept: number;
}

export interface TutorPack {
  turn_id: string;
  speaker: string;
  notes: { headline: string; explanation: string; key_points: string[]; check_question: string };
  videos: { title: string; url: string; channel: string | null }[];
  voice_agent_available: boolean;
  agent_variables: Record<string, string>;
}

export interface InterviewFeedback {
  clarity: number;
  relevance: number;
  reasoning: number;
  technical_accuracy: number;
  strengths: string[];
  improvements: string[];
  targeted_exercise: string;
  follow_up_question: string;
}

export interface Calibration {
  confidence: number;
  accuracy: number;
  gap: number;
  calibration: "overconfident" | "underconfident" | "calibrated";
  revise: boolean;
}

export interface ConfidenceReport {
  topics: (Calibration & { topic: string; answers: number; counted: number })[];
  revision: (Calibration & {
    record_id: string; topic: string; question: string; source: string; at: string; can_tutor: boolean;
  })[];
  overall: (Calibration & { answers: number }) | null;
  rules: { gap: number; high_confidence: number; low_accuracy: number; recent: number };
}

export interface PracticeQuestion {
  id: string;
  topic: string;
  question: string;
}

export interface Practice {
  id: string;
  mode: "check" | "tutor";
  topic: string;
  question: string;
  status: "active" | "answered" | "resolved" | "revealed";
  confidence: number | null;
  offline: boolean;
  ideas: number;
  reached: string[];
  history: { role: "tutor" | "student"; text: string; via?: "text" | "voice"; by?: string }[];
  attempts: number;
  can_reveal: boolean;
  answer: string[] | null;
  result: (Calibration & {
    record_id: string; marked_by: string; rows?: { point: string; status: ConceptStatus }[];
  }) | null;
  consent_scope: "you" | "room";
  voice: { configured: boolean; consented: boolean };
}

export interface Interview {
  offline: boolean;
  id: string;
  mode: InterviewMode;
  topic: string;
  target_gap: string | null;
  pressure: boolean;
  status: "active" | "complete";
  summary: { average_score: number | null; questions_answered: number; improvements: string[]; note: string } | null;
  turns: { index: number; question: string; answer: string | null; feedback: InterviewFeedback | null }[];
  xp_awarded?: XPAward[];
}

export interface DetectiveCase {
  id: string;
  topic: string;
  statement: string;
  prompt: string;
}

export interface DetectiveVerdict {
  found_error: boolean;
  explained_correctly: boolean;
  feedback: string;
  error_explanation: string;
  correct_fact: string;
  calibration: Calibration | null;
  xp_awarded: XPAward[];
}

export type Lang = "en" | "es" | "fr" | "de" | "zh" | "hi" | "ar" | "bn" | "pt" | "ru" | "ur";

export interface FacilitatorTrace {
  brief: string;
  points: { point_id: string; key_point_id: string; text: string }[];
}

export interface ConsentState {
  given: boolean;
  names: string[];
  providers: string[];
  given_at?: string;
}

export interface DataLogEntry {
  service: string;
  purpose: string;
  bytes: number;
  at: string;
}

export interface DailyCase {
  id: string;
  day: string;
  statement: string;
  task: string;
}

export interface DailyVerdict {
  correct: boolean;
  rows: { point: string; status: ConceptStatus }[];
  calibration: Calibration | null;
  xp_awarded: XPAward[];
}

export interface Boss {
  id: string;
  boss: string;
  question: string;
  hp: number;
  max_hp: number;
  won: boolean;
  players: string[];
  joined: boolean;
  coop: boolean;
  remaining: number;
  turns: { player: string; damage: number; hit: string[]; wrong: number; hint: string | null; follow_up: string | null }[];
  calibration?: Calibration | null;
  xp_awarded?: XPAward[];
}

export interface Duel {
  id: string;
  topic: string;
  done: boolean;
  players: string[];
  you?: {
    score: number; improved: boolean | null; confidence: number | null; rows: { point: string; status: ConceptStatus }[];
  };
  feedback?: {
    strengths: string[];
    to_work_on: string[];
    ask_your_opponent_about: string[];
    summary: string;
    clarity: { words: number; average_sentence_words: number; filler_words: number };
    coach: string | null;
  };
  xp_awarded?: XPAward[];
}

export interface Dashboard {
  sessions: number;
  hardest_turn: number | null;
  points: {
    text: string;
    sessions: number;
    drifted: number;
    rate: number;
    usual_turn: number | null;
    usual_kind: ConceptStatus | null;
  }[];
  turns: { turn: number; first_changes: number }[];
  recent: { code: string; topic: string }[];
}

export interface ScanResult {
  filename: string;
  flagged: boolean;
  flags: { type: string; detail: string }[];
  stages: { stage: string; done: boolean; note?: string; nsfw_note?: string }[];
  message: string;
  status: "passed" | "flagged" | "partial" | "unchecked";
  unchecked_images: number;
  notices: { type: string; detail: string }[];
  text?: string;
  truncated?: boolean;
}

export type LeaderRow =
  | { user_id: string; name: string; xp: number }
  | { session_code: string; topic: string; members: number; xp_per_member: number };

export interface SpokenInput {
  audio?: Blob;
  text?: string;
  consent: boolean;
}

export type CalibrationVerdict = "collecting" | "calibrated" | "overconfident" | "underconfident" | "misconception_risk";

export interface CalibrationTopic {
  topic: string;
  answered?: number;
  confidence: number;
  accuracy: number;
  verdict: CalibrationVerdict;
  gap: number | null;
  message: string;
  lesson: string | null;
  confident_errors?: string[];
}

export interface CalibrationQuestion {
  id: string;
  topic: string;
  question: string;
  choices: string[];
}

export interface CalibrationReport {
  topics: CalibrationTopic[];
  answered: number;
}

export interface CalibrationResult {
  correct: boolean;
  correct_choice: number;
  explanation: string;
  confident_error: boolean;
  report: CalibrationReport;
}

export interface SocraticLesson {
  id: string;
  topic: string;
  title: string;
}

export interface SocraticTalk {
  id: string;
  lesson: string;
  title: string;
  topic: string;
  status: "active" | "complete";
  messages: { role: "tutor" | "student"; text: string }[];
}

export interface InsightConcept {
  concept: string;
  pct: number;
  students: number;
  topic?: string;
}

export interface InsightTopic {
  topic: string;
  students: number;
  misconceptions: number;
  repaired: number;
  repair_rate: number | null;
  concepts: InsightConcept[];
  calibration?: { confidence: number; accuracy: number; verdict: CalibrationVerdict; gap: number; message: string };
}

export interface InsightRecommendation {
  text: string;
  source: "ai" | "rules" | "example";
  topic?: string;
  concept?: string;
}

export interface LecturerInsights {
  live: {
    topics: InsightTopic[];
    misunderstood: InsightConcept[];
    recommendation: InsightRecommendation | null;
    students: number;
    sources: { chains: number; duels: number; boss: number; answers: number };
    min_cohort: number;
  };
  example: { topics: InsightTopic[]; recommendation: InsightRecommendation };
}

export interface Advice {
  text: string;
  why: string;
  concept: string | null;
  by: string;
  note?: string | null;
}

export interface Modules {
  min_students: number;
  teaching: { id: string; name: string; join_code: string; members: number }[];
  joined: { id: string; name: string; lecturer: string; current: boolean }[];
}

export interface Organisation {
  billing_available: boolean;
  free_seats: number;
  paid_seats: number;
  modules: { id: string; name: string; shared: boolean }[];
  org: {
    id: string;
    name: string;
    role: "admin" | "lecturer";
    seats: number;
    plan: "free" | "institution";
    subscription_status: string | null;
    invite_code: string | null;
    can_upgrade: boolean;
    can_manage_billing: boolean;
    members: { id: string; name: string; role: "admin" | "lecturer"; you: boolean }[];
  } | null;
}

export interface OrgInsights {
  min_students: number;
  totals: {
    modules: number; students: number; rooms: number; misconceptions: number; repair_rate: number | null;
  } | null;
  modules: {
    id: string; module: string; lecturer: string; enough: boolean; students: number | null; rooms: number | null;
    repair_rate: number | null; misconceptions: number | null;
    concepts: { concept: string; misunderstood: number; students: number }[];
    confidently_wrong: { topic: string; percent: number; students: number } | null;
  }[];
}

export interface Insights {
  includes_ai: boolean;
  practice_students: number | null;
  topics: {
    topic: string; students: number; accuracy: number; rated_students: number | null; confidence: number | null;
    rated_accuracy: number | null; confidently_wrong: number | null; sources: string[];
  }[];
  enough: boolean;
  example: boolean;
  min_students: number;
  module: string | null;
  modules: string[];
  students: number;
  rooms: number;
  running: number;
  misconceptions: number | null;
  repair: { broken: number; repaired: number; rate: number | null; unrepaired_rooms: number } | null;
  concepts: {
    concept: string; students: number; rooms: number; misunderstood: number; incomplete: number;
    common_mistake: string | null; sources?: string[];
  }[];
  hidden_concepts: number;
  recurring: { concept: string; claim: string; students: number }[];
  materials: {
    title: string; excerpt: string; rooms: number; students: number; changed: number; first_listen: number | null;
  }[];
  recommendation: Advice | null;
  room_list: { code: string; topic: string; module: string | null; status: string }[];
}
