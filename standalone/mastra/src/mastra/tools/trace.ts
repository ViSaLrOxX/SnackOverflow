import { createTool } from "@mastra/core/tools";
import { z } from "zod";

export const API = () => process.env.WHISPER_API || "http://127.0.0.1:8470";

export const getTrace = createTool({
  id: "get-trace",
  description: "Read the compared chain for one session: key points, what each student said and the first change.",
  inputSchema: z.object({ sessionId: z.string() }),
  outputSchema: z.object({ brief: z.string() }),
  execute: async ({ sessionId }) => {
    const doc = await fetch(`${API()}/api/sessions/${encodeURIComponent(sessionId)}`);
    const consent = doc.ok ? ((await doc.json()) as { consent?: { given?: boolean; gemini?: boolean } }).consent : undefined;
    if (!(consent && consent.given && consent.gemini)) throw new Error("no cloud consent for Gemini on this session, so the chain was not read");
    const r = await fetch(`${API()}/api/sessions/${encodeURIComponent(sessionId)}/brief`);
    if (!r.ok) throw new Error(`trace request failed with ${r.status}`);
    const j = (await r.json()) as { brief: string };
    return { brief: j.brief };
  },
});
