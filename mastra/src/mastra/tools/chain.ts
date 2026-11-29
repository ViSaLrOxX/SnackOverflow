import { createTool } from "@mastra/core/tools";
import { z } from "zod";
import { asUser, backend, enc } from "../lib/backend";
import { userIdField as userId } from "./users";

const code = z.string().length(5).describe("5-character session code, e.g. 'K3P9Q'");

export const AI_STYLES = ["faithful", "oversimplify", "omit", "jargon", "wrong_assumption", "sceptic"] as const;

export const createSession = createTool({
  id: "create-session",
  description:
    "Create a Whisper Chain session. The creator becomes the lecturer (owner) who gives the reference " +
    "explanation and approves its key points. Returns the session code to share.",
  inputSchema: z.object({
    userId,
    topic: z.string().min(1),
    mode: z.enum(["group", "individual"]).default("group").describe("individual = practise alone with AI participants"),
    visibility: z.enum(["private", "public"]).default("private"),
    maxTurns: z.number().int().min(1).max(12).default(4),
  }),
  execute: async ({ userId, topic, mode, visibility, maxTurns }, ctx) =>
    asUser(ctx, userId, (api, uid) =>
      api.send("POST", "/api/sessions", { owner_id: uid, topic, mode, visibility, max_turns: maxTurns })),
});

export const listPublicSessions = createTool({
  id: "list-public-sessions",
  description: "List public sessions that are open to join.",
  inputSchema: z.object({}),
  execute: async (_input, ctx) => backend(ctx).get("/api/sessions"),
});

export const getSession = createTool({
  id: "get-session",
  description:
    "Get a session as this user is allowed to see it: status, key points and turns. While the chain is active, " +
    "other people's turns come back without content. Never guess hidden content.",
  inputSchema: z.object({ code, userId }),
  execute: async ({ code, userId }, ctx) =>
    asUser(ctx, userId, (api, uid) => api.get(`/api/sessions/${enc(code)}?user_id=${enc(uid)}`)),
});

export const setReference = createTool({
  id: "set-reference",
  description:
    "Lecturer only: save the ~30 second reference explanation. Returns SUGGESTED key points, which the " +
    "lecturer must review and approve with approve-key-points before the chain opens.",
  inputSchema: z.object({ code, userId, explanation: z.string().min(10) }),
  execute: async ({ code, userId, explanation }, ctx) =>
    asUser(ctx, userId, (api, uid) =>
      api.sendForm(`/api/sessions/${enc(code)}/reference`, { user_id: uid, text: explanation })),
});

export const approveKeyPoints = createTool({
  id: "approve-key-points",
  description:
    "Lecturer only: approve the final key points (after they have reviewed or edited them). This opens the chain. " +
    "Only call this after the lecturer explicitly confirms the list.",
  inputSchema: z.object({ code, userId, keyPoints: z.array(z.string().min(1)).min(1).max(8) }),
  execute: async ({ code, userId, keyPoints }, ctx) =>
    asUser(ctx, userId, (api, uid) =>
      api.send("PUT", `/api/sessions/${enc(code)}/key-points`, { user_id: uid, key_points: keyPoints })),
});

export const getHandoff = createTool({
  id: "get-handoff",
  description:
    "What the next participant receives: ONLY the immediately preceding turn (or the lecturer's explanation " +
    "for turn 1). Only the person who can take the next turn gets it. Give them exactly this and nothing from " +
    "earlier turns.",
  inputSchema: z.object({ code, userId }),
  execute: async ({ code, userId }, ctx) =>
    asUser(ctx, userId, (api, uid) => api.get(`/api/sessions/${enc(code)}/handoff?user_id=${enc(uid)}`)),
});

export const submitTurn = createTool({
  id: "submit-turn",
  description:
    "Submit the participant's own paraphrase, word for word as they wrote it. Never rewrite, correct or " +
    "improve it first. Use the turn_index from get-handoff. How the turn compared is returned only to the lecturer until the chain finishes.",
  inputSchema: z.object({ code, userId, paraphrase: z.string().min(1), turnIndex: z.number().int().nonnegative() }),
  execute: async ({ code, userId, paraphrase, turnIndex }, ctx) =>
    asUser(ctx, userId, (api, uid) =>
      api.sendForm(`/api/sessions/${enc(code)}/turns`, { user_id: uid, text: paraphrase, turn_index: String(turnIndex) })),
});

export const addAIParticipant = createTool({
  id: "add-ai-participant",
  description:
    "Fill the next chain slot with a clearly labelled AI participant. Styles: faithful, oversimplify, omit, " +
    "jargon, wrong_assumption, sceptic. Any deliberate change is hidden until the chain ends. Only the lecturer " +
    "and people already in the chain can do this.",
  inputSchema: z.object({ code, userId, style: z.enum(AI_STYLES).default("wrong_assumption") }),
  execute: async ({ code, userId, style }, ctx) =>
    asUser(ctx, userId, (api, uid) =>
      api.send("POST", `/api/sessions/${enc(code)}/ai-turns`, { user_id: uid, style })),
});

export const finishChain = createTool({
  id: "finish-chain",
  description: "Lecturer only: end the chain early and move to the repair phase.",
  inputSchema: z.object({ code, userId }),
  execute: async ({ code, userId }, ctx) =>
    asUser(ctx, userId, (api, uid) => api.send("POST", `/api/sessions/${enc(code)}/finish`, { user_id: uid })),
});

export const getKnowledgeDNA = createTool({
  id: "get-knowledge-dna",
  description:
    "Knowledge DNA: for each key point, its status at every turn (retained / partial / omitted / distorted) and " +
    "the FIRST recorded change with before/after wording. Available to the lecturer anytime, to everyone once the chain ends.",
  inputSchema: z.object({ code, userId }),
  execute: async ({ code, userId }, ctx) =>
    asUser(ctx, userId, (api, uid) => api.get(`/api/sessions/${enc(code)}/dna?user_id=${enc(uid)}`)),
});

export const getVoicedReplay = createTool({
  id: "get-voiced-replay",
  description:
    "Narrated replay of where each idea first changed, with a discussion question. Includes an audio_url " +
    "when ElevenLabs voice is configured (the app plays it; in chat just read the narration).",
  inputSchema: z.object({ code, userId }),
  execute: async ({ code, userId }, ctx) =>
    asUser(ctx, userId, (api, uid) => api.send("POST", `/api/sessions/${enc(code)}/replay`, { user_id: uid })),
});

export const submitRepair = createTool({
  id: "submit-repair",
  description:
    "Check the group's reconstructed explanation against the key points. kind=group_repair (fix it together) or " +
    "reverse_whisper (rebuild the original from the final turn). Submit their words unedited. Only the lecturer " +
    "and people in the chain can submit.",
  inputSchema: z.object({
    code,
    userId,
    kind: z.enum(["group_repair", "reverse_whisper"]).default("group_repair"),
    explanation: z.string().min(1),
  }),
  execute: async ({ code, userId, kind, explanation }, ctx) =>
    asUser(ctx, userId, (api, uid) =>
      api.sendForm(`/api/sessions/${enc(code)}/repairs`, { user_id: uid, kind, text: explanation })),
});

export const getTutorPack = createTool({
  id: "get-tutor-pack",
  description:
    "Tutor material for one turn that lost or changed key points: explanation, points to remember, a check " +
    "question and YouTube links. Opens for people in the chain once it finishes, and for the lecturer anytime.",
  inputSchema: z.object({ code, userId, turnId: z.string() }),
  execute: async ({ code, userId, turnId }, ctx) =>
    asUser(ctx, userId, (api, uid) =>
      api.send("POST", `/api/sessions/${enc(code)}/turns/${enc(turnId)}/tutor`, { user_id: uid })),
});

export const deleteSession = createTool({
  id: "delete-session",
  description: "Lecturer only: permanently delete the session, its transcripts and all recordings.",
  inputSchema: z.object({ code, userId }),
  requireApproval: true,
  execute: async ({ code, userId }, ctx) =>
    asUser(ctx, userId, (api, uid) => api.send("DELETE", `/api/sessions/${enc(code)}?user_id=${enc(uid)}`)),
});
