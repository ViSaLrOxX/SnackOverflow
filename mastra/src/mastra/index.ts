import { MastraAuthAuth0 } from "@mastra/auth-auth0";
import { Mastra } from "@mastra/core/mastra";
import { LibSQLStore } from "@mastra/libsql";
import { PinoLogger } from "@mastra/loggers";
import { arena, interviewer, tutor } from "./agents/coaches";
import { whisperChainHost } from "./agents/host";
import { allowlist, permitted } from "./lib/allowlist";
import { compareChainWorkflow } from "./workflows/compare-chain";
import { soloChainWorkflow } from "./workflows/solo-chain";

const auth0Enabled = !!(process.env.AUTH0_DOMAIN && process.env.AUTH0_AUDIENCE);

export const mastra = new Mastra({
  agents: { whisperChainHost, tutor, interviewer, arena },
  workflows: { soloChainWorkflow, compareChainWorkflow },
  storage: new LibSQLStore({ id: "whisper-chain-mastra", url: "file:../mastra.db" }),
  logger: new PinoLogger({ name: "WhisperChain", level: "info" }),
  server: auth0Enabled
    ? {
        auth: new MastraAuthAuth0({
          domain: process.env.AUTH0_DOMAIN,
          audience: process.env.AUTH0_AUDIENCE,
          ...(allowlist.length ? { authorizeUser: permitted } : {}),
        }),
      }
    : undefined,
});
