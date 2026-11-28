import { Mastra } from "@mastra/core/mastra";
import { LibSQLStore } from "@mastra/libsql";
import { PinoLogger } from "@mastra/loggers";
import { arena, interviewer, tutor } from "./agents/coaches";
import { whisperChainHost } from "./agents/host";
import { allowlist } from "./lib/allowlist";
import { serverOptions } from "./lib/server";
import { compareChainWorkflow } from "./workflows/compare-chain";
import { soloChainWorkflow } from "./workflows/solo-chain";

export const mastra = new Mastra({
  agents: { whisperChainHost, tutor, interviewer, arena },
  workflows: { soloChainWorkflow, compareChainWorkflow },
  storage: new LibSQLStore({ id: "whisper-chain-mastra", url: "file:../mastra.db" }),
  logger: new PinoLogger({ name: "WhisperChain", level: "info" }),
  server: serverOptions(process.env, allowlist),
});
