import { Auth0Provider, useAuth0, type AppState } from "@auth0/auth0-react";
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, ApiError, setAgentTokenGetter, setTokenGetter } from "./api";
import { Spinner } from "./components/ui";
import { useHealth } from "./hooks/useHealth";
import { auth0Enabled, config } from "./config";
import type { Role, User } from "./types";

export interface Identity {
  provider: "auth0" | "server" | "local";
  status: "loading" | "signed-out" | "ready" | "error";
  user: User | null;
  error: string | null;
  /** Pass a role only when the person picks one; signing in without it keeps their current role. */
  login: (role?: Role) => void;
  logout: () => void;
  devSignIn: (name: string, role: Role) => Promise<void>;
  setUser: (u: User) => void;
}

const IdentityContext = createContext<Identity | null>(null);

export function useIdentity(): Identity {
  const ctx = useContext(IdentityContext);
  if (!ctx) throw new Error("useIdentity must be used inside <IdentityProvider>");
  return ctx;
}

const JOIN_ROLE_KEY = "whisper:join-role";

/** The chosen role has to survive the redirect to the sign-in page and back. */
function rememberRole(role?: Role) {
  try {
    if (role) sessionStorage.setItem(JOIN_ROLE_KEY, role);
    else sessionStorage.removeItem(JOIN_ROLE_KEY);
  } catch {
  }
}

function chosenRole(): Role | undefined {
  try {
    const role = sessionStorage.getItem(JOIN_ROLE_KEY);
    return role === "student" || role === "educator" ? role : undefined;
  } catch {
    return undefined;
  }
}

async function linkAccount(name: string | undefined): Promise<User> {
  try {
    const user = await api.signIn({ name, role: chosenRole() });
    rememberRole();
    return user;
  } catch (e) {
    // A refused role must not be sent again on the next attempt.
    if (e instanceof ApiError && e.status === 403) rememberRole();
    throw e;
  }
}

export function IdentityProvider({ children }: { children: ReactNode }) {
  if (!auth0Enabled) return <ServerOrLocal>{children}</ServerOrLocal>;

  const onRedirectCallback = (appState?: AppState) => {
    const returnTo = typeof appState?.returnTo === "string" ? appState.returnTo : "#/";
    window.history.replaceState(null, "", `${window.location.pathname}${returnTo}`);
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  };

  return (
    <Auth0Provider
      domain={config.auth0.domain}
      clientId={config.auth0.clientId}
      authorizationParams={{
        audience: config.auth0.audience,
        redirect_uri: window.location.origin + window.location.pathname,
        scope: "openid profile email offline_access",
      }}
      useRefreshTokens
      cacheLocation="localstorage"
      onRedirectCallback={onRedirectCallback}
    >
      <Auth0Identity>{children}</Auth0Identity>
    </Auth0Provider>
  );
}

function Auth0Identity({ children }: { children: ReactNode }) {
  const { isLoading, isAuthenticated, user: profile, error, getAccessTokenSilently, loginWithRedirect, logout } = useAuth0();
  const [user, setUser] = useState<User | null>(null);
  const [linkError, setLinkError] = useState<string | null>(null);

  useEffect(() => {
    setTokenGetter(async () => (isAuthenticated ? (await getAccessTokenSilently()) ?? null : null));
  }, [isAuthenticated, getAccessTokenSilently]);

  useEffect(() => {
    if (!isAuthenticated) {
      setUser(null);
      return;
    }
    let cancelled = false;
    linkAccount(profile?.name || profile?.nickname || undefined)
      .then((u) => !cancelled && setUser(u))
      .catch((e: Error) => !cancelled && setLinkError(
        e instanceof ApiError && e.status === 401
          ? "The server rejected your Auth0 token. Check that the backend's AUTH0_DOMAIN/AUTH0_AUDIENCE match this app."
          : e.message));
    return () => {
      cancelled = true;
    };
  }, [isAuthenticated, profile?.name, profile?.nickname]);

  const value: Identity = {
    provider: "auth0",
    status: isLoading || (isAuthenticated && !user && !linkError) ? "loading"
      : error || linkError ? "error"
      : isAuthenticated && user ? "ready" : "signed-out",
    user,
    error: error?.message ?? linkError,
    login: (role) => {
      rememberRole(role);
      void loginWithRedirect({ appState: { returnTo: window.location.hash || "#/" } });
    },
    logout: () => logout({ logoutParams: { returnTo: window.location.origin + window.location.pathname } }),
    devSignIn: async () => {
      throw new Error("Dev sign-in is disabled when Auth0 is configured");
    },
    setUser,
  };
  return <IdentityContext.Provider value={value}>{children}</IdentityContext.Provider>;
}

const LOCAL_KEY = "whisper:dev-user";

function ServerOrLocal({ children }: { children: ReactNode }) {
  const health = useHealth();
  if (health === undefined) return <div className="center"><Spinner label="Loading" /></div>;
  return health?.server_sign_in
    ? <ServerIdentity>{children}</ServerIdentity>
    : <LocalIdentity>{children}</LocalIdentity>;
}

function ServerIdentity({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [checked, setChecked] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setTokenGetter(async () => null);
    setAgentTokenGetter(() => api.serverToken().then((t) => t.access_token, () => null));
    api.serverMe()
      .then((me) => linkAccount(me.name || undefined))
      .then(setUser)
      .catch((e: Error) => !(e instanceof ApiError && e.status === 401) && setError(e.message))
      .finally(() => setChecked(true));
  }, []);

  const value: Identity = {
    provider: "server",
    status: !checked ? "loading" : error ? "error" : user ? "ready" : "signed-out",
    user,
    error,
    login: (role) => {
      rememberRole(role);
      window.location.href = `${config.apiUrl}/auth/login?to=${encodeURIComponent(window.location.hash || "#/")}`;
    },
    logout: () => {
      window.location.href = `${config.apiUrl}/auth/logout`;
    },
    devSignIn: async () => {
      throw new Error("Dev sign-in is disabled when Auth0 is configured");
    },
    setUser,
  };
  return <IdentityContext.Provider value={value}>{children}</IdentityContext.Provider>;
}

function LocalIdentity({ children }: { children: ReactNode }) {
  const [user, setUserState] = useState<User | null>(() => {
    try {
      const raw = localStorage.getItem(LOCAL_KEY);
      return raw ? (JSON.parse(raw) as User) : null;
    } catch {
      return null;
    }
  });
  const [checked, setChecked] = useState(false);

  const setUser = useCallback((u: User | null) => {
    try {
      if (u) localStorage.setItem(LOCAL_KEY, JSON.stringify(u));
      else localStorage.removeItem(LOCAL_KEY);
    } catch {
    }
    setUserState(u);
  }, []);

  useEffect(() => {
    setTokenGetter(async () => null);
    if (!user) return setChecked(true);
    api.profile(user.id)
      .catch((e) => e instanceof ApiError && e.status === 404 && setUser(null))
      .finally(() => setChecked(true));
  }, []);

  const value: Identity = {
    provider: "local",
    status: !checked ? "loading" : user ? "ready" : "signed-out",
    user,
    error: null,
    login: () => undefined,
    logout: () => setUser(null),
    devSignIn: async (name, role) => setUser(await api.createLocalUser(name, role)),
    setUser,
  };
  return <IdentityContext.Provider value={value}>{children}</IdentityContext.Provider>;
}
