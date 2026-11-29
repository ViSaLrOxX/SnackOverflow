import { config } from "./config";
import type {
  Advice, Insights, Modules, Organisation, OrgInsights, Boss, ConceptStatus, ConsentState, FacilitatorTrace, DailyCase, DailyVerdict, Dashboard, DataLogEntry, Duel, Lang, ScanResult,
  AIStyle, ChainSession, DetectiveCase, DetectiveVerdict, Dna, Handoff, Health, Interview, InterviewFeedback,
  InterviewMode, LeaderRow, Profile, PublicSession, RepairResult, ReplayItem, Role, SpokenInput, Turn,
  TutorPack, User, CalibrationQuestion, CalibrationReport, CalibrationResult, CalibrationTopic, SocraticLesson, SocraticTalk, LecturerInsights,
  Calibration, ConfidenceReport, Practice, PracticeQuestion,
} from "./types";

const API_URL = config.apiUrl;

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}


type TokenGetter = () => Promise<string | null>;
let getToken: TokenGetter = async () => null;

let getAgentToken: TokenGetter | null = null;

export function setAgentTokenGetter(fn: TokenGetter) {
  getAgentToken = fn;
}

export async function agentHeaders(): Promise<Record<string, string>> {
  const token = await (getAgentToken ?? getToken)();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

export function setTokenGetter(fn: TokenGetter) {
  getToken = fn;
}

export async function authHeaders(): Promise<Record<string, string>> {
  const token = await getToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const isForm = init.body instanceof FormData;
  const res = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: {
      ...(isForm ? {} : { "Content-Type": "application/json" }),
      ...(await authHeaders()),
      ...(init.headers as Record<string, string> | undefined),
    },
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    const detail = typeof body.detail === "string" ? body.detail
      : Array.isArray(body.detail)
        ? body.detail.map((d: { loc?: unknown[]; msg?: string }) => `${d.loc?.at(-1) ?? "input"}: ${d.msg}`).join("; ")
        : `Request failed (${res.status})`;
    throw new ApiError(res.status, detail);
  }
  return res.json() as Promise<T>;
}

const json = (method: string, body: unknown): RequestInit => ({ method, body: JSON.stringify(body) });

function spokenForm(userId: string, input: SpokenInput, extra: Record<string, string> = {}): FormData {
  const form = new FormData();
  form.append("user_id", userId);
  form.append("consent", String(input.consent));
  if (input.text?.trim()) form.append("text", input.text.trim());
  if (input.audio) {
    const ext = input.audio.type.includes("mp4") ? "mp4" : input.audio.type.includes("ogg") ? "ogg" : "webm";
    form.append("audio", input.audio, `recording.${ext}`);
  }
  for (const [k, v] of Object.entries(extra)) form.append(k, v);
  return form;
}

export async function fetchMediaBlobUrl(url: string): Promise<string> {
  const res = await fetch(`${API_URL}${url}`, { headers: await authHeaders() });
  if (!res.ok) throw new ApiError(res.status, "Couldn't load the recording");
  return URL.createObjectURL(await res.blob());
}

export const socketToken = () => getToken();

export const socketUrl = (code: string) =>
  `${(API_URL || window.location.origin).replace(/^http/, "ws")}/ws/sessions/${code}`;

export const api = {
  health: () => request<Health>("/api/health"),

  signIn: (body: { name?: string; role?: Role }) => request<User>("/api/me", json("POST", body)),
  createLocalUser: (name: string, role: Role) => request<User>("/api/users", json("POST", { name, role })),
  profile: (id: string) => request<Profile>(`/api/users/${id}`),
  updateUser: (id: string, patch: { leaderboard_opt_in?: boolean; name?: string }) =>
    request<User>(`/api/users/${id}`, json("PATCH", patch)),

  createSession: (body: {
    owner_id: string; topic: string; mode: string; visibility: string; max_turns: number; offline: boolean;
    course: string;
  }) =>
    request<ChainSession>("/api/sessions", json("POST", body)),
  publicSessions: () => request<PublicSession[]>("/api/sessions"),
  session: (code: string, userId: string) =>
    request<ChainSession>(`/api/sessions/${code}?user_id=${encodeURIComponent(userId)}`),
  setReference: (code: string, userId: string, input: SpokenInput) =>
    request<ChainSession>(`/api/sessions/${code}/reference`, { method: "POST", body: spokenForm(userId, input) }),
  approveKeyPoints: (code: string, userId: string, keyPoints: string[]) =>
    request<ChainSession>(`/api/sessions/${code}/key-points`, json("PUT", { user_id: userId, key_points: keyPoints })),
  handoff: (code: string, userId: string) =>
    request<Handoff>(`/api/sessions/${code}/handoff?user_id=${encodeURIComponent(userId)}`),
  submitTurn: (code: string, userId: string, input: SpokenInput, lang: Lang = "en", turnIndex?: number) =>
    request<Turn>(`/api/sessions/${code}/turns`, {
      method: "POST",
      body: spokenForm(userId, input, turnIndex === undefined ? { lang } : { lang, turn_index: String(turnIndex) }),
    }),
  aiTurn: (code: string, userId: string, style: AIStyle) =>
    request<Turn>(`/api/sessions/${code}/ai-turns`, json("POST", { user_id: userId, style })),
  finish: (code: string, userId: string) =>
    request<ChainSession>(`/api/sessions/${code}/finish`, json("POST", { user_id: userId })),
  dna: (code: string, userId: string) => request<Dna>(`/api/sessions/${code}/dna?user_id=${encodeURIComponent(userId)}`),
  replay: (code: string, userId: string) =>
    request<{ items: ReplayItem[]; voiced: boolean }>(`/api/sessions/${code}/replay`, json("POST", { user_id: userId })),
  repair: (code: string, userId: string, kind: "group_repair" | "reverse_whisper", input: SpokenInput) =>
    request<RepairResult>(`/api/sessions/${code}/repairs`, { method: "POST", body: spokenForm(userId, input, { kind }) }),
  tutor: (code: string, turnId: string, userId: string) =>
    request<TutorPack>(`/api/sessions/${code}/turns/${turnId}/tutor`, json("POST", { user_id: userId })),
  deleteSession: (code: string, userId: string) =>
    request<{ deleted: string }>(`/api/sessions/${code}?user_id=${encodeURIComponent(userId)}`, { method: "DELETE" }),
  tutorSignedUrl: (code: string, userId: string) =>
    request<{ signed_url: string }>(
      `/api/tutor/signed-url?code=${encodeURIComponent(code)}&user_id=${encodeURIComponent(userId)}`),
  serverMe: () => request<{ name: string; email: string }>("/auth/me"),
  serverToken: () => request<{ access_token: string }>("/auth/token"),
  brief: (code: string, userId: string) =>
    request<FacilitatorTrace>(`/api/sessions/${code}/brief?user_id=${encodeURIComponent(userId)}`),
  facilitator: (code: string, userId: string) =>
    request<FacilitatorTrace & { signed_url: string }>(`/api/sessions/${code}/facilitator`,
      json("POST", { user_id: userId })),
  takeSeat: (code: string, userId: string, name: string) =>
    request<{ seat: number; session: ChainSession }>(`/api/sessions/${code}/seats`, json("POST", { user_id: userId, name })),
  leaveSeat: (code: string, index: number, userId: string) =>
    request<ChainSession>(`/api/sessions/${code}/seats/${index}?user_id=${encodeURIComponent(userId)}`, { method: "DELETE" }),
  fillAi: (code: string, userId: string) =>
    request<{ filled: number; session: ChainSession }>(`/api/sessions/${code}/fill-ai`, json("POST", { user_id: userId })),

  verdict: (code: string, body: {
    user_id: string; turn_id: string; key_point_id: string; status: ConceptStatus | null; reason: string;
  }) => request<Dna>(`/api/sessions/${code}/verdicts`, json("PUT", body)),
  askGuide: (code: string, userId: string, keyPointId: string, question: string) =>
    request<{ reply: string; answered_by: string }>(`/api/sessions/${code}/ask`,
      json("POST", { user_id: userId, key_point_id: keyPointId, question })),
  report: (code: string, userId: string) =>
    request<Record<string, unknown>>(`/api/sessions/${code}/report?user_id=${encodeURIComponent(userId)}`),
  sessionConsent: (code: string, userId: string) =>
    request<ConsentState>(`/api/sessions/${code}/consent?user_id=${encodeURIComponent(userId)}`),
  giveSessionConsent: (code: string, userId: string, names: string[], providers: string[]) =>
    request<ConsentState>(`/api/sessions/${code}/consent`, json("PUT", { user_id: userId, names, providers })),
  withdrawSessionConsent: (code: string, userId: string) =>
    request<{ given: boolean }>(`/api/sessions/${code}/consent?user_id=${encodeURIComponent(userId)}`, { method: "DELETE" }),
  dataLog: (code: string, userId: string) =>
    request<DataLogEntry[]>(`/api/sessions/${code}/data-log?user_id=${encodeURIComponent(userId)}`),

  sample: (userId: string) => request<ChainSession>("/api/sample", json("POST", { user_id: userId })),
  lecture: (body: {
    user_id: string; title: string; notes: string; students: number; points: number; offline: boolean; course: string;
  }) =>
    request<ChainSession>("/api/lecture", json("POST", body)),
  dashboard: (userId: string) => request<Dashboard>(`/api/dashboard?user_id=${encodeURIComponent(userId)}`),
  insights: (userId: string, course: string, includeAi: boolean) =>
    request<Insights>(`/api/insights?user_id=${encodeURIComponent(userId)}&course=${encodeURIComponent(course)}&include_ai=${includeAi}`),
  insightsExample: () => request<Insights>("/api/insights/example"),
  insightsAdvice: (userId: string, course: string, example: boolean, includeAi: boolean) =>
    request<Advice>("/api/insights/advice", json("POST", { user_id: userId, course, example, include_ai: includeAi })),
  modules: (userId: string) => request<Modules>(`/api/modules?user_id=${encodeURIComponent(userId)}`),
  openModule: (userId: string, name: string) =>
    request<Modules>("/api/modules", json("POST", { user_id: userId, name })),
  closeModule: (id: string, userId: string) =>
    request<Modules>(`/api/modules/${id}?user_id=${encodeURIComponent(userId)}`, { method: "DELETE" }),
  joinModule: (userId: string, code: string) =>
    request<Modules>("/api/modules/join", json("POST", { user_id: userId, code, agree: true })),
  currentModule: (userId: string, moduleId: string | null) =>
    request<Modules>("/api/modules/current", json("PUT", { user_id: userId, module_id: moduleId })),
  leaveModule: (id: string, userId: string) =>
    request<Modules>(`/api/modules/${id}/membership?user_id=${encodeURIComponent(userId)}`, { method: "DELETE" }),
  organisation: (userId: string) => request<Organisation>(`/api/orgs?user_id=${encodeURIComponent(userId)}`),
  createOrganisation: (userId: string, name: string) =>
    request<Organisation>("/api/orgs", json("POST", { user_id: userId, name })),
  joinOrganisation: (userId: string, code: string) =>
    request<Organisation>("/api/orgs/join", json("POST", { user_id: userId, code })),
  newInviteCode: (orgId: string, userId: string) =>
    request<Organisation>(`/api/orgs/${orgId}/invite-code`, json("POST", { user_id: userId })),
  setOrgRole: (orgId: string, memberId: string, userId: string, role: "admin" | "lecturer") =>
    request<Organisation>(`/api/orgs/${orgId}/members/${memberId}`, json("PUT", { user_id: userId, role })),
  removeOrgMember: (orgId: string, memberId: string, userId: string) =>
    request<Organisation>(`/api/orgs/${orgId}/members/${memberId}?user_id=${encodeURIComponent(userId)}`, { method: "DELETE" }),
  shareWithOrg: (orgId: string, moduleId: string, userId: string, shared: boolean) =>
    request<Organisation>(`/api/orgs/${orgId}/modules/${moduleId}`, json("PUT", { user_id: userId, shared })),
  orgInsights: (orgId: string, userId: string) =>
    request<OrgInsights>(`/api/orgs/${orgId}/insights?user_id=${encodeURIComponent(userId)}`),
  checkout: (orgId: string, userId: string) =>
    request<{ url: string }>(`/api/orgs/${orgId}/billing/checkout`, json("POST", { user_id: userId })),
  billingPortal: (orgId: string, userId: string) =>
    request<{ url: string }>(`/api/orgs/${orgId}/billing/portal`, json("POST", { user_id: userId })),
  setCourse: (code: string, userId: string, course: string) =>
    request<ChainSession>(`/api/sessions/${code}/course`, json("PUT", { user_id: userId, course })),
  scanUpload: (userId: string, file: File, webConsent: boolean, offline = false) => {
    const form = new FormData();
    form.append("user_id", userId);
    form.append("web_consent", String(webConsent && !offline));
    form.append("offline", String(offline));
    form.append("file", file);
    return request<ScanResult>("/api/scan", { method: "POST", body: form });
  },

  daily: () => request<DailyCase>("/api/daily"),
  answerDaily: (userId: string, text: string, confidence: number | null) =>
    request<DailyVerdict>("/api/daily/answer", json("POST", { user_id: userId, text, confidence })),
  newBoss: (userId: string, sessionCode?: string) =>
    request<Boss>("/api/boss", json("POST", { user_id: userId, session_code: sessionCode })),
  boss: (id: string, userId: string) =>
    request<Boss>(`/api/boss/${encodeURIComponent(id)}?user_id=${encodeURIComponent(userId)}`),
  joinBoss: (id: string, userId: string) =>
    request<Boss>(`/api/boss/${encodeURIComponent(id)}/join`, json("POST", { user_id: userId })),
  attackBoss: (id: string, userId: string, text: string, confidence: number | null) =>
    request<Boss>(`/api/boss/${encodeURIComponent(id)}/answer`, json("POST", { user_id: userId, text, confidence })),
  newDuel: (userId: string, topic: string, keyPoints: string[]) =>
    request<Duel>("/api/duels", json("POST", { user_id: userId, topic, key_points: keyPoints })),
  duel: (id: string, userId: string) =>
    request<Duel>(`/api/duels/${encodeURIComponent(id)}?user_id=${encodeURIComponent(userId)}`),
  submitDuel: (id: string, userId: string, text: string, confidence: number | null) =>
    request<Duel>(`/api/duels/${encodeURIComponent(id)}/submit`, json("POST", { user_id: userId, text, confidence })),

  leaderboard: (scope: "individual" | "group", days: number) =>
    request<LeaderRow[]>(`/api/leaderboard?scope=${scope}&days=${days}`),
  newDetective: (userId: string, topic?: string, fact?: string) =>
    request<DetectiveCase>("/api/challenges/detective", json("POST", { user_id: userId, topic, fact })),
  answerDetective: (id: string, userId: string, answer: string, confidence: number | null) =>
    request<DetectiveVerdict>(`/api/challenges/${id}/answer`, json("POST", { user_id: userId, answer, confidence })),

  startInterview: (body: { user_id: string; mode: InterviewMode; topic?: string; target_gap?: string; pressure: boolean }) =>
    request<Interview>("/api/interviews", json("POST", body)),
  answerInterview: (id: string, userId: string, input: SpokenInput, confidence: number | null) =>
    request<{ feedback: InterviewFeedback; next_question: string; calibration: Calibration | null }>(
      `/api/interviews/${id}/answer`, {
        method: "POST",
        body: spokenForm(userId, input, confidence === null ? {} : { confidence: String(confidence) }),
      }),
  setInterviewPressure: (id: string, userId: string, pressure: boolean) =>
    request<Interview>(`/api/interviews/${id}`, json("PATCH", { user_id: userId, pressure })),
  endInterview: (id: string, userId: string) => request<Interview>(`/api/interviews/${id}/end`, json("POST", { user_id: userId })),
  calibrationTopics: () => request<{ topics: string[]; example: CalibrationTopic[] }>("/api/calibration/topics"),
  calibrationQuestions: (userId: string, topic: string) =>
    request<{ questions: CalibrationQuestion[] }>(`/api/calibration/questions?user_id=${userId}&topic=${encodeURIComponent(topic)}`),
  calibrationAnswer: (body: { user_id: string; question_id: string; choice: number; confidence: number }) =>
    request<CalibrationResult>("/api/calibration/answer", json("POST", body)),
  calibrationReport: (userId: string) => request<CalibrationReport>(`/api/calibration/report?user_id=${userId}`),
  calibrationReset: (userId: string) => request<{ cleared: boolean }>(`/api/calibration/answers?user_id=${userId}`, { method: "DELETE" }),
  socraticLessons: () => request<{ lessons: SocraticLesson[]; voice: boolean }>("/api/socratic/lessons"),
  startSocratic: (userId: string, lesson: string) => request<SocraticTalk>("/api/socratic", json("POST", { user_id: userId, lesson })),
  getSocratic: (id: string, userId: string) => request<SocraticTalk>(`/api/socratic/${id}?user_id=${encodeURIComponent(userId)}`),
  lecturerInsights: (userId: string) => request<LecturerInsights>(`/api/lecturer/insights?user_id=${encodeURIComponent(userId)}`),
  replySocratic: (id: string, userId: string, message: string) =>
    request<SocraticTalk>(`/api/socratic/${id}/reply`, json("POST", { user_id: userId, message })),
  async speakSocratic(userId: string, text: string): Promise<string | null> {
    const res = await fetch(`${API_URL}/api/socratic/speak`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...(await authHeaders()) },
      body: JSON.stringify({ user_id: userId, text }),
    });
    if (res.status === 204 || !res.ok) return null;
    return URL.createObjectURL(await res.blob());
  },

  confidenceReport: (userId: string) =>
    request<ConfidenceReport>(`/api/confidence?user_id=${encodeURIComponent(userId)}`),
  practiceQuestions: () => request<PracticeQuestion[]>("/api/practice/questions"),
  newPractice: (body: {
    user_id: string; mode: "check" | "tutor"; bank_id?: string; topic?: string; fact?: string; record_id?: string;
    session_code?: string; turn_id?: string; offline?: boolean;
  }) => request<Practice>("/api/practice", json("POST", body)),
  practice: (id: string, userId: string) =>
    request<Practice>(`/api/practice/${encodeURIComponent(id)}?user_id=${encodeURIComponent(userId)}`),
  ratePractice: (id: string, userId: string, confidence: number) =>
    request<Practice>(`/api/practice/${encodeURIComponent(id)}/confidence`,
      json("PUT", { user_id: userId, confidence })),
  answerPractice: (id: string, userId: string, text: string) =>
    request<Practice>(`/api/practice/${encodeURIComponent(id)}/answer`, json("POST", { user_id: userId, text })),
  replyPractice: (id: string, userId: string, text: string, via: "text" | "voice" = "text") =>
    request<Practice>(`/api/practice/${encodeURIComponent(id)}/reply`, json("POST", { user_id: userId, text, via })),
  revealPractice: (id: string, userId: string) =>
    request<Practice>(`/api/practice/${encodeURIComponent(id)}/reveal`, json("POST", { user_id: userId })),
  practiceVoice: (id: string, userId: string) =>
    request<{ signed_url: string; variables: Record<string, string> }>(
      `/api/practice/${encodeURIComponent(id)}/voice`, json("POST", { user_id: userId })),
  userConsent: (userId: string) => request<ConsentState>(`/api/consent?user_id=${encodeURIComponent(userId)}`),
  giveUserConsent: (userId: string, names: string[], providers: string[]) =>
    request<ConsentState>("/api/consent", json("PUT", { user_id: userId, names, providers })),
  withdrawUserConsent: (userId: string) =>
    request<{ given: boolean }>(`/api/consent?user_id=${encodeURIComponent(userId)}`, { method: "DELETE" }),
};
