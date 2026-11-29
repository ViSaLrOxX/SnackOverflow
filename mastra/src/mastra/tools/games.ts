import { createTool } from "@mastra/core/tools";
import { z } from "zod";
import { asUser, backend, enc } from "../lib/backend";
import { userIdField as userId } from "./users";

const id = z.string().min(1);

export const lectureToChain = createTool({
  id: "lecture-to-chain",
  description:
    "Turn pasted lecture notes into a finished practice chain: key sentences become key points and labelled AI " +
    "students drift the idea. Returns the session code. Pass the notes unedited.",
  inputSchema: z.object({
    userId,
    title: z.string().min(1).max(120),
    notes: z.string().min(20).max(12000),
    students: z.number().int().min(2).max(5).default(3),
    points: z.number().int().min(2).max(5).default(4),
  }),
  execute: async ({ userId, title, notes, students, points }, ctx) =>
    asUser(ctx, userId, (api, uid) =>
      api.send("POST", "/api/lecture", { user_id: uid, title, notes, students, points })),
});

export const getClassDashboard = createTool({
  id: "get-class-dashboard",
  description:
    "Across the lecturer's own finished chains: which key points drift most, at which turn and how. About ideas, " +
    "never about individual students. Turn numbers start at 1.",
  inputSchema: z.object({ userId }),
  execute: async ({ userId }, ctx) =>
    asUser(ctx, userId, (api, uid) => api.get(`/api/dashboard?user_id=${enc(uid)}`)),
});

export const askAboutFinding = createTool({
  id: "ask-about-finding",
  description:
    "Question or challenge one Knowledge DNA finding; answered from the recorded evidence. The key point id " +
    "comes from get-knowledge-dna.",
  inputSchema: z.object({ userId, code: z.string().length(5), keyPointId: id, question: z.string().min(1).max(500) }),
  execute: async ({ userId, code, keyPointId, question }, ctx) =>
    asUser(ctx, userId, (api, uid) =>
      api.send("POST", `/api/sessions/${enc(code)}/ask`, { user_id: uid, key_point_id: keyPointId, question })),
});

export const getDailyChallenge = createTool({
  id: "get-daily-challenge",
  description: "Today's daily detective statement, which contains one deliberate error.",
  inputSchema: z.object({}),
  execute: async (_input, ctx) => backend(ctx).get("/api/daily"),
});

export const answerDailyChallenge = createTool({
  id: "answer-daily-challenge",
  description: "Mark the learner's answer to today's challenge (their words, unedited). XP is awarded once a day.",
  inputSchema: z.object({ userId, answer: z.string().min(1).max(4000) }),
  execute: async ({ userId, answer }, ctx) =>
    asUser(ctx, userId, (api, uid) => api.send("POST", "/api/daily/answer", { user_id: uid, text: answer })),
});

export const startBossBattle = createTool({
  id: "start-boss-battle",
  description:
    "Start a boss battle. With a finished session code the boss guards that chain's lost and distorted ideas; " +
    "without one it's the Entropy Dragon. Returns the boss id others use to join.",
  inputSchema: z.object({ userId, sessionCode: z.string().length(5).optional() }),
  execute: async ({ userId, sessionCode }, ctx) =>
    asUser(ctx, userId, (api, uid) => api.send("POST", "/api/boss", { user_id: uid, session_code: sessionCode })),
});

export const joinBossBattle = createTool({
  id: "join-boss-battle",
  description: "Join a boss battle by its id (up to six players).",
  inputSchema: z.object({ userId, bossId: id }),
  execute: async ({ userId, bossId }, ctx) =>
    asUser(ctx, userId, (api, uid) => api.send("POST", `/api/boss/${enc(bossId)}/join`, { user_id: uid })),
});

export const attackBoss = createTool({
  id: "attack-boss",
  description: "Submit the learner's explanation to the boss, word for word. Returns damage, health and a follow-up.",
  inputSchema: z.object({ userId, bossId: id, answer: z.string().min(1).max(4000) }),
  execute: async ({ userId, bossId, answer }, ctx) =>
    asUser(ctx, userId, (api, uid) =>
      api.send("POST", `/api/boss/${enc(bossId)}/answer`, { user_id: uid, text: answer })),
});
