import { MastraAuthAuth0 } from "@mastra/auth-auth0";
import { permitted } from "./allowlist";

export function serverOptions(env: Record<string, string | undefined>, allowed: string[]) {
  const { AUTH0_DOMAIN: domain, AUTH0_AUDIENCE: audience } = env;
  if (!domain || !audience) return undefined;
  return {
    auth: new MastraAuthAuth0({ domain, audience, ...(allowed.length ? { authorizeUser: permitted } : {}) }),
  };
}
