import { createTool } from "@mastra/core/tools";
import { z } from "zod";
import { API } from "./trace.ts";

const PATHS: Record<string, string> = { interview: "/api/interviews/", boss: "/api/boss/", duel: "/api/duels/" };

export const getActivity = createTool({
  id: "get-activity",
  description: "Read the current state of one interview, boss battle or duel from the Whisper Chain API.",
  inputSchema: z.object({ kind: z.enum(["interview", "boss", "duel"]), id: z.string(), player: z.string().optional() }),
  outputSchema: z.object({ view: z.string() }),
  execute: async ({ kind, id, player }) => {
    const c = await fetch(`${API()}/api/arena/consent/${kind}/${encodeURIComponent(id)}`);
    const consent = c.ok ? ((await c.json()) as { gemini?: boolean }) : undefined;
    if (!(consent && consent.gemini)) throw new Error("no cloud consent for Gemini on this activity, so it was not read");
    const q = kind === "duel" && player ? `?player=${encodeURIComponent(player)}` : "";
    const r = await fetch(`${API()}${PATHS[kind]}${encodeURIComponent(id)}${q}`);
    if (!r.ok) throw new Error(`activity request failed with ${r.status}`);
    return { view: JSON.stringify(await r.json()).slice(0, 6000) };
  },
});
