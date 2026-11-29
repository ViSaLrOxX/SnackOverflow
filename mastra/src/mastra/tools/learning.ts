import { createTool } from "@mastra/core/tools";
import { z } from "zod";
import { asUser, backend, enc } from "../lib/backend";
import { userIdField as userId } from "./users";


export const newDetectiveCase = createTool({
  id: "new-detective-case",
  description:
    "Misconception Detective: get a statement with one planted error. Leave everything empty to target the " +
    "learner's latest unsolved gap, falling back to a built-in case. source=gaps only uses their gaps, " +
    "source=bank only built-in cases. A topic alone picks the built-in case for it; for any other topic give " +
    "the correct fact too (practice only, no XP). Show ONLY the statement until they answer.",
  inputSchema: z.object({
    userId,
    source: z.enum(["auto", "gaps", "bank"]).optional(),
    topic: z.string().max(200).optional(),
    fact: z.string().max(1000).optional(),
  }),
  execute: async ({ userId, source, topic, fact }, ctx) =>
    asUser(ctx, userId, (api, uid) =>
      api.send("POST", "/api/challenges/detective", { user_id: uid, source, topic, fact })),
});

export const getOpenDetectiveCase = createTool({
  id: "get-open-detective-case",
  description: "The learner's unanswered detective case, if any ({ case: null } otherwise). Resume it before opening another.",
  inputSchema: z.object({ userId }),
  execute: async ({ userId }, ctx) =>
    asUser(ctx, userId, (api, uid) => api.get(`/api/challenges/detective/open?user_id=${enc(uid)}`)),
});

export const answerDetectiveCase = createTool({
  id: "answer-detective-case",
  description:
    "Mark the learner's detective answer (their words, unedited). Pass confidence only if they stated it. " +
    "Returns the verdict, explanation and XP. A case can be answered once.",
  inputSchema: z.object({
    userId,
    challengeId: z.string().min(1),
    answer: z.string().trim().min(3).max(4000),
    confidence: z.number().int().min(0).max(100).optional(),
  }),
  execute: async ({ userId, challengeId, answer, confidence }, ctx) =>
    asUser(ctx, userId, (api, uid) =>
      api.send("POST", `/api/challenges/${enc(challengeId)}/answer`, { user_id: uid, answer, confidence })),
});

export const skipDetectiveCase = createTool({
  id: "skip-detective-case",
  description: "Only when the learner gives up: close their case and reveal the error and the correct idea. No XP.",
  inputSchema: z.object({ userId, challengeId: z.string().min(1) }),
  execute: async ({ userId, challengeId }, ctx) =>
    asUser(ctx, userId, (api, uid) =>
      api.send("POST", `/api/challenges/${enc(challengeId)}/skip`, { user_id: uid })),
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
