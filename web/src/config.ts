const env = import.meta.env;

const trim = (v: unknown) => (typeof v === "string" ? v.trim().replace(/\/$/, "") : "");

export const config = {
  apiUrl: trim(env.VITE_API_URL),
  mastraUrl: trim(env.VITE_MASTRA_URL) || "http://localhost:4111",
  auth0: {
    domain: trim(env.VITE_AUTH0_DOMAIN).replace(/^https?:\/\//, ""),
    clientId: trim(env.VITE_AUTH0_CLIENT_ID),
    audience: trim(env.VITE_AUTH0_AUDIENCE),
  },
};

export const auth0Enabled = !!(config.auth0.domain && config.auth0.clientId && config.auth0.audience);
