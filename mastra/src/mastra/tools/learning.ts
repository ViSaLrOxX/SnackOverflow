import { createTool } from "@mastra/core/tools";
import { z } from "zod";
import { asUser, backend, enc } from "../lib/backend";
import { userIdField as userId } from "./users";


export const startInterview = createTool({
  id: "start-interview",
  description:
    "Start a mock interview. Leave topic and targetGap empty to target the learner's most recent knowledge gap. " +
    "Returns the first question.",
  inputSchema: z.object({
    userId,
    mode: z.enum(["technical", "behavioural", "graduate", "viva"]).default("technical"),
    topic: z.string().optional(),
    targetGap: z.string().optional(),
    pressure: z.boolean().default(false).describe("Pressure mode: tougher follow-ups. The learner can leave it anytime."),
  }),
  execute: async ({ userId, mode, topic, targetGap, pressure }, ctx) =>
    asUser(ctx, userId, (api, uid) =>
      api.send("POST", "/api/interviews", { user_id: uid, mode, topic, target_gap: targetGap, pressure })),
});

export const answerInterview = createTool({
  id: "answer-interview",
  description:
    "Submit the learner's answer to the current question, word for word. Returns scores (1-5) for clarity, " +
    "relevance, reasoning and technical accuracy, feedback, an exercise, and the next question.",
  inputSchema: z.object({ userId, interviewId: z.string(), answer: z.string().min(1) }),
  execute: async ({ userId, interviewId, answer }, ctx) =>
    asUser(ctx, userId, (api, uid) =>
      api.sendForm(`/api/interviews/${enc(interviewId)}/answer`, { user_id: uid, text: answer })),
});

export const endInterview = createTool({
  id: "end-interview",
  description: "Finish the interview: returns the summary and any XP earned.",
  inputSchema: z.object({ userId, interviewId: z.string() }),
  execute: async ({ userId, interviewId }, ctx) =>
    asUser(ctx, userId, (api, uid) => api.send("POST", `/api/interviews/${enc(interviewId)}/end`, { user_id: uid })),
});


export const newDetectiveCase = createTool({
  id: "new-detective-case",
  description:
    "Misconception Detective: get a statement with one planted error. Leave topic and fact empty to target the " +
    "learner's latest knowledge gap. Show ONLY the statement; keep the error secret until they answer.",
  inputSchema: z.object({ userId, topic: z.string().optional(), fact: z.string().optional() }),
  execute: async ({ userId, topic, fact }, ctx) =>
    asUser(ctx, userId, (api, uid) => api.send("POST", "/api/challenges/detective", { user_id: uid, topic, fact })),
});

export const answerDetectiveCase = createTool({
  id: "answer-detective-case",
  description: "Mark the learner's detective answer (their words, unedited). Returns the verdict, explanation and XP.",
  inputSchema: z.object({ userId, challengeId: z.string(), answer: z.string().min(1) }),
  execute: async ({ userId, challengeId, answer }, ctx) =>
    asUser(ctx, userId, (api, uid) =>
      api.send("POST", `/api/challenges/${enc(challengeId)}/answer`, { user_id: uid, answer })),
});

export const getLeaderboard = createTool({
  id: "get-leaderboard",
  description:
    "Leaderboards. individual = opted-in learners ranked by XP; group = public sessions ranked by XP per member. " +
    "Never rank anyone by mistakes.",
  inputSchema: z.object({ scope: z.enum(["individual", "group"]).default("individual"), days: z.number().int().min(1).max(365).default(7) }),
  execute: async ({ scope, days }, ctx) => backend(ctx).get(`/api/leaderboard?scope=${scope}&days=${days}`),
});

export const getServiceStatus = createTool({
  id: "get-service-status",
  description: "Which backend integrations are live (auth, AI providers, ElevenLabs speech/voice, YouTube, database).",
  inputSchema: z.object({}),
  execute: async (_input, ctx) => backend(ctx).get("/api/health"),
});
