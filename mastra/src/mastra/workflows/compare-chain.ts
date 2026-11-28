import { createStep, createWorkflow } from "@mastra/core/workflows";
import { z } from "zod";
import { compareChain } from "../../core/analysis";

const status = z.enum(["retained", "partial", "omitted", "distorted"]);

const input = z.object({
  keyPoints: z.array(z.string().min(1)).min(1).max(8)
    .describe("One idea each; add known mistakes as 'idea | wrong: phrase, phrase'"),
  reference: z.string().min(1),
  turns: z.array(z.string()).min(1).max(12),
});

const output = z.object({
  rows: z.array(z.object({
    keyPoint: z.string(),
    cells: z.array(z.object({ status, evidence: z.string(), note: z.string() })),
    firstChange: z.object({ turn: z.number(), status, note: z.string(), before: z.string(), after: z.string() }).nullable(),
  })),
});

const compare = createStep({
  id: "compare-offline",
  description: "Judge every turn against every key point with the offline rules, without any model call",
  inputSchema: input,
  outputSchema: output,
  execute: async ({ inputData }) => ({
    rows: compareChain(inputData.keyPoints, inputData.reference, inputData.turns,
      Number(process.env.RETAINED_THRESHOLD || 0.5)),
  }),
});

export const compareChainWorkflow = createWorkflow({
  id: "compare-chain",
  description: "Offline comparison of a chain: where each key point first changed",
  inputSchema: input,
  outputSchema: output,
})
  .then(compare)
  .commit();
