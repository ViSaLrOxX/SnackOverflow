import { createTool } from "@mastra/core/tools";
import { z } from "zod";
import { asUser, backend, enc } from "../lib/backend";

export const userIdField = z.string().optional()
  .describe("The acting user's id. Omit when the person is signed in to the Whisper Chain app.");

export const registerUser = createTool({
  id: "register-user",
  description:
    "Identify the person you're talking to. If they are signed in to the app, this links their account and " +
    "returns their user (no name needed). Otherwise it creates a local account from their name. Call once; " +
    "remember the returned id.",
  inputSchema: z.object({
    name: z.string().optional().describe("Their display name (needed only when not signed in)"),
    role: z.enum(["student", "educator"]).optional(),
  }),
  execute: async ({ name, role }, ctx) => {
    const api = backend(ctx);
    if (api.signedIn) return api.send("POST", "/api/me", { name, role });
    if (!name) return { error: "Ask for their name first.", status: 400 };
    return api.send("POST", "/api/users", { name, role: role ?? "student" });
  },
});

export const getProfile = createTool({
  id: "get-profile",
  description:
    "The learner's XP, day streak, recent XP events and their private knowledge gaps (key points their own " +
    "turns distorted or left out). Only show gaps to that learner.",
  inputSchema: z.object({ userId: userIdField }),
  execute: async ({ userId }, ctx) => asUser(ctx, userId, (api, uid) => api.get(`/api/users/${enc(uid)}`)),
});

export const setLeaderboardOptIn = createTool({
  id: "set-leaderboard-opt-in",
  description: "Opt the learner in to (or out of) the public individual leaderboard. Rankings are opt-in; only change this when they ask.",
  inputSchema: z.object({ userId: userIdField, optIn: z.boolean() }),
  execute: async ({ userId, optIn }, ctx) =>
    asUser(ctx, userId, (api, uid) => api.send("PATCH", `/api/users/${enc(uid)}`, { leaderboard_opt_in: optIn })),
});
