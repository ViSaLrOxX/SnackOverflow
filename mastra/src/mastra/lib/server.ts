import { MastraAuthAuth0 } from "@mastra/auth-auth0";
import { permitted } from "./allowlist";

export function serverOptions(env: Record<string, string | undefined>, allowed: string[]) {
  const { AUTH0_DOMAIN: domain, AUTH0_AUDIENCE: audience } = env;
  if (!domain || !audience) {
    if (domain || audience || allowed.length) {
      throw new Error("Sign-in is only partly set up. Set both AUTH0_DOMAIN and AUTH0_AUDIENCE, " +
        "or leave them and AUTH0_ALLOWED_EMAILS empty.");
    }
    return undefined;
  }
  return {
    auth: new MastraAuthAuth0({ domain, audience, ...(allowed.length ? { authorizeUser: permitted } : {}) }),
  };
}
