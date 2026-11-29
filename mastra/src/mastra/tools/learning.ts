import { createTool } from "@mastra/core/tools";
import { z } from "zod";
import { asUser, backend, enc } from "../lib/backend";
import { userIdField as userId } from "./users";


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
