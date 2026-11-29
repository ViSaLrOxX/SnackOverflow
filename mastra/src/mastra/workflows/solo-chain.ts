import { createStep, createWorkflow } from "@mastra/core/workflows";
import { z } from "zod";
import { backend, enc, isError } from "../lib/backend";
import { AI_STYLES } from "../tools/chain";


function unwrap<T>(result: T | { error: string; status: number }, step: string): T {
  if (isError(result)) throw new Error(`${step} failed: ${result.error}`);
  return result as T;
}

const input = z.object({
  userId: z.string().optional().describe("Owner's user id. Omit when called with an Auth0 token (the token decides)."),
  topic: z.string(),
  explanation: z.string().min(10).describe("The ~30 second reference explanation"),
  keyPoints: z.array(z.string()).optional().describe("Approved key points; omit to accept the suggestions"),
  styles: z.array(z.enum(AI_STYLES)).min(1).max(8).default(["faithful", "oversimplify", "wrong_assumption", "omit"]),
});

const setup = createStep({
  id: "set-up-session",
  description: "Create the session, save the reference and approve key points",
  inputSchema: input,
  outputSchema: z.object({
    code: z.string(), userId: z.string(), styles: z.array(z.string()), keyPoints: z.array(z.string()),
    opening: z.array(z.object({ style: z.string(), text: z.string() })),
  }),
  execute: async ({ inputData, requestContext }) => {
    const { topic, explanation, keyPoints, styles } = inputData;
    const { send, sendForm, userId: resolveUser } = backend({ requestContext });
    const userId = unwrap(await resolveUser(inputData.userId), "identify user");
    const session = unwrap(await send<{ code: string }>("POST", "/api/sessions", {
      owner_id: userId, topic, mode: "individual", visibility: "private", max_turns: styles.length,
    }), "create session");
    const ref = unwrap(await sendForm<{ key_points: { text: string }[] }>(
      `/api/sessions/${session.code}/reference`, { user_id: userId, text: explanation }), "set reference");
    const approved = keyPoints?.length ? keyPoints : ref.key_points.map((k) => k.text);
    const opened = unwrap(await send<{ turns: { ai_style: string | null; transcript?: string }[] }>(
      "PUT", `/api/sessions/${session.code}/key-points`, { user_id: userId, key_points: approved }),
      "approve key points");
    // Approving the key points makes the AI participant who opens every chain take the first turn.
    const opening = opened.turns.map((t) => ({ style: t.ai_style ?? "opening", text: t.transcript ?? "" }));
    return { code: session.code, userId, styles, keyPoints: approved, opening };
  },
});

const passAlong = createStep({
  id: "pass-along-ai-chain",
  description: "Each labelled AI participant hears only the most recent fully correct turn and paraphrases it",
  inputSchema: setup.outputSchema,
  outputSchema: z.object({ code: z.string(), userId: z.string(), turns: z.array(z.object({ style: z.string(), text: z.string() })) }),
  execute: async ({ inputData, requestContext }) => {
    const { send } = backend({ requestContext });
    const turns = [...inputData.opening];
    for (const style of inputData.styles) {
      const turn = unwrap(await send<{ transcript?: string }>("POST", `/api/sessions/${inputData.code}/ai-turns`,
        { user_id: inputData.userId, style }), `AI turn (${style})`);
      turns.push({ style, text: turn.transcript ?? "" });
    }
    return { code: inputData.code, userId: inputData.userId, turns };
  },
});

const summarise = createStep({
  id: "knowledge-dna",
  description: "Return the Knowledge DNA: where each key point first changed",
  inputSchema: passAlong.outputSchema,
  outputSchema: z.object({
    code: z.string(),
    chain: z.array(z.object({ style: z.string(), text: z.string() })),
    firstChanges: z.array(z.object({
      keyPoint: z.string(), turn: z.number().nullable(), status: z.string(), before: z.string().nullable(),
      after: z.string().nullable(), note: z.string().nullable(),
    })),
  }),
  execute: async ({ inputData, requestContext }) => {
    const { get } = backend({ requestContext });
    type Dna = { key_points: { text: string; first_change: { turn_index: number; status: string; before: string | null;
      after: string | null; note: string | null } | null }[] };
    const dna = unwrap(await get<Dna>(`/api/sessions/${inputData.code}/dna?user_id=${enc(inputData.userId)}`), "DNA");
    return {
      code: inputData.code,
      chain: inputData.turns,
      firstChanges: dna.key_points.map((k) => ({
        keyPoint: k.text,
        turn: k.first_change ? k.first_change.turn_index + 1 : null,
        status: k.first_change?.status ?? "retained throughout",
        before: k.first_change?.before ?? null,
        after: k.first_change?.after ?? null,
        note: k.first_change?.note ?? null,
      })),
    };
  },
});

export const soloChainWorkflow = createWorkflow({
  id: "solo-chain",
  description: "Run a full individual-mode chain with AI participants and return the Knowledge DNA",
  inputSchema: input,
  outputSchema: summarise.outputSchema,
})
  .then(setup)
  .then(passAlong)
  .then(summarise)
  .commit();
