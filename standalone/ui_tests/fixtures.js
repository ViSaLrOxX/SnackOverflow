export const caps = (extra = {}) => ({
  gemini: false, gemini_model: "g-model", openrouter: false, openrouter_model: "o-model", groq: false, groq_model: "q-model",
  cloudflare: false, cloudflare_model: "c-model", mistral: false, mistral_model: "m-model", cohere: false,
  elevenlabs: false, elevenlabs_agent: false, offline_only: false, ...extra,
});

export const consent = (extra = {}) => ({
  given: false, names: [], gemini: false, openrouter: false, mistral: false, groq: false, cloudflare: false,
  cohere: false, elevenlabs: false, crawl: false, ...extra,
});

const cell = (status, extra = {}) => ({
  status, coverage: status === "survived" ? 1 : 0.5, missing: [], wrong_found: [], negated: [], overridden: false, ...extra,
});

export const change = (extra = {}) => ({
  step: 2, to: "distorted", dropped: ["moves"], introduced: ["uses"], to_phrase: "creates heat",
  narration: "Between student 1 and student 2 the verb changed.", quote: "It creates heat.", at: 0.5,
  explanation: "", test_question: "", expected_answer: "", ...extra,
});

export const point = (id, extra = {}) => ({
  id, text: `Idea ${id}`, source_issue: false, first_change: null, evidence: [],
  steps: [cell("survived"), cell("survived"), cell("survived"), cell("survived")], ...extra,
});

export const changed = (id = "p1", fc = {}, extra = {}) => point(id, {
  first_change: change(fc),
  steps: [cell("survived"), cell("survived"), cell("distorted", { wrong_found: ["creates heat"], missing: ["moves"] }), cell("lost", { missing: ["heat", "moves"] })],
  evidence: [{ step: 1, verified: true }, { step: 2, verified: false }, { step: 3, verified: null }],
  ...extra,
});

export const analysis = (points = [changed(), point("p2")], extra = {}) => ({
  engine: "offline", note: "", summary: "One idea changed.", points, ...extra,
});

export const step = (extra = {}) => ({ transcript: "A heat pump moves heat.", has_audio: true, duration: 12, ...extra });

export const session = (extra = {}) => ({
  id: "s1", title: "Heat pumps", students: 3, sample: false, instructions: "One laptop.",
  points: [{ id: "p1", text: "Idea p1" }, { id: "p2", text: "Idea p2" }],
  steps: [step(), step(), step(), step()], consent: consent(), analysis: analysis(), disputes: [], challenges: [], ...extra,
});

export const empty = (extra = {}) => session({
  analysis: null, steps: [0, 1, 2, 3].map(() => step({ transcript: "", has_audio: false, duration: 0 })), ...extra,
});
