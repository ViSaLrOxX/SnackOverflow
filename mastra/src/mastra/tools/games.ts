import { createTool } from "@mastra/core/tools";
import { z } from "zod";
import { asUser, backend, enc, isError } from "../lib/backend";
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

const words = z.string().trim().min(1).max(4000);
const confidence = z.number().int().min(0).max(100).optional()
  .describe("How sure the learner said they were, 0-100. Leave out unless they told you; never guess it.");

export const BOSS_IDS = ["entropy", "ohm", "golem"] as const;
export const DUEL_PRESETS = ["heat-pump", "series", "photosynthesis", "free-fall"] as const;

export const getArenaCatalog = createTool({
  id: "get-arena-catalog",
  description: "What there is to play in the Arena: bosses, duel topics, case topics and the XP rules. No answers.",
  inputSchema: z.object({}),
  execute: async (_input, ctx) => backend(ctx).get("/api/arena/catalog"),
});

export const getArenaSummary = createTool({
  id: "get-arena-summary",
  description:
    "The learner's Arena progress: XP, level, streak, badges, weekly rank, whether today's challenge is solved, " +
    "their unanswered case and their recent boss battles and duels with ids.",
  inputSchema: z.object({ userId }),
  execute: async ({ userId }, ctx) =>
    asUser(ctx, userId, (api, uid) => api.get(`/api/arena/summary?user_id=${enc(uid)}`)),
});

export const getDailyChallenge = createTool({
  id: "get-daily-challenge",
  description:
    "Today's daily detective statement, which contains one deliberate error, its day, and whether this learner " +
    "has already solved it.",
  inputSchema: z.object({ userId }),
  execute: async ({ userId }, ctx) => {
    const api = backend(ctx);
    const uid = await api.userId(userId);
    return api.get(isError(uid) ? "/api/daily" : `/api/daily?user_id=${enc(uid)}`);
  },
});

export const answerDailyChallenge = createTool({
  id: "answer-daily-challenge",
  description:
    "Mark the learner's answer to today's challenge (their words, unedited). Pass the day from " +
    "get-daily-challenge so an answer to yesterday's statement isn't marked against today's. XP once a day.",
  inputSchema: z.object({ userId, answer: words, confidence, day: z.string().max(10).optional() }),
  execute: async ({ userId, answer, confidence, day }, ctx) =>
    asUser(ctx, userId, (api, uid) =>
      api.send("POST", "/api/daily/answer", { user_id: uid, text: answer, confidence, day })),
});

export const startBossBattle = createTool({
  id: "start-boss-battle",
  description:
    "Start a boss battle. With a finished session code the boss guards that chain's lost and distorted ideas; " +
    "otherwise choose a boss (entropy: heat pumps, ohm: series circuits, golem: forces and motion). The team has " +
    "five hearts and each attack that lands nothing costs one. Returns the boss id others use to join.",
  inputSchema: z.object({ userId, sessionCode: z.string().length(5).optional(), boss: z.enum(BOSS_IDS).optional() }),
  execute: async ({ userId, sessionCode, boss }, ctx) =>
    asUser(ctx, userId, (api, uid) =>
      api.send("POST", "/api/boss", { user_id: uid, session_code: sessionCode, boss })),
});

export const getBossBattle = createTool({
  id: "get-boss-battle",
  description: "Where a boss battle stands: health, hearts, status, who is fighting and the moves so far.",
  inputSchema: z.object({ userId, bossId: id }),
  execute: async ({ userId, bossId }, ctx) =>
    asUser(ctx, userId, (api, uid) => api.get(`/api/boss/${enc(bossId)}?user_id=${enc(uid)}`)),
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
  description:
    "Submit the learner's explanation to the boss, word for word. Returns damage, health, hearts, status and a " +
    "follow-up. Only players who land a hit share the XP for a win.",
  inputSchema: z.object({ userId, bossId: id, answer: words, confidence }),
  execute: async ({ userId, bossId, answer, confidence }, ctx) =>
    asUser(ctx, userId, (api, uid) =>
      api.send("POST", `/api/boss/${enc(bossId)}/answer`, { user_id: uid, text: answer, confidence })),
});

export const startDuel = createTool({
  id: "start-duel",
  description:
    "Start an explanation duel: two people explain one topic and see results only after both answer. Give a " +
    "preset topic, or a custom topic with 1-5 key points (the opponent is told who wrote them). Returns the " +
    "duel id to share. The creator still has to submit their own explanation.",
  inputSchema: z.object({
    userId,
    preset: z.enum(DUEL_PRESETS).optional(),
    topic: z.string().trim().min(1).max(120).optional(),
    keyPoints: z.array(z.string().trim().min(1)).min(1).max(5).optional(),
  }),
  execute: async ({ userId, preset, topic, keyPoints }, ctx) =>
    asUser(ctx, userId, (api, uid) =>
      api.send("POST", "/api/duels", { user_id: uid, preset, topic, key_points: keyPoints })),
});

export const getDuel = createTool({
  id: "get-duel",
  description: "A duel as this learner may see it: who has answered, and their own feedback once both have.",
  inputSchema: z.object({ userId, duelId: id }),
  execute: async ({ userId, duelId }, ctx) =>
    asUser(ctx, userId, (api, uid) => api.get(`/api/duels/${enc(duelId)}?user_id=${enc(uid)}`)),
});

export const submitDuel = createTool({
  id: "submit-duel",
  description: "Submit the learner's duel explanation, word for word. Each side submits once.",
  inputSchema: z.object({ userId, duelId: id, explanation: words, confidence }),
  execute: async ({ userId, duelId, explanation, confidence }, ctx) =>
    asUser(ctx, userId, (api, uid) =>
      api.send("POST", `/api/duels/${enc(duelId)}/submit`, { user_id: uid, text: explanation, confidence })),
});
