import { createStep, createWorkflow } from "@mastra/core/workflows";
import { z } from "zod";
import { parseKeyPoints, analyzeOffline } from "../../core/analysis.ts";

const parse = createStep({
  id: "parse-key-points",
  inputSchema: z.object({ keyPoints: z.string(), transcripts: z.array(z.string()).min(2) }),
  outputSchema: z.object({ points: z.array(z.any()), transcripts: z.array(z.string()) }),
  execute: async ({ inputData }) => ({ points: parseKeyPoints(inputData.keyPoints), transcripts: inputData.transcripts }),
});

const analyze = createStep({
  id: "analyze-chain",
  inputSchema: z.object({ points: z.array(z.any()), transcripts: z.array(z.string()) }),
  outputSchema: z.object({ result: z.any() }),
  execute: async ({ inputData }) => ({ result: analyzeOffline(inputData.points, inputData.transcripts) }),
});

export const compareWorkflow = createWorkflow({
  id: "compare-chain",
  inputSchema: z.object({ keyPoints: z.string(), transcripts: z.array(z.string()).min(2) }),
  outputSchema: z.object({ result: z.any() }),
})
  .then(parse)
  .then(analyze)
  .commit();

export async function runCompare(keyPoints: string, transcripts: string[]) {
  const run = await compareWorkflow.createRun();
  const out = await run.start({ inputData: { keyPoints, transcripts } });
  if (out.status !== "success") throw new Error("comparison workflow failed");
  return (out.result as { result: unknown }).result;
}
