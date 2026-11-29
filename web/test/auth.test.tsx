import { act, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { backend, click, fail, flush, healthy, reply, student } from "./helpers";

const auth0 = vi.hoisted(() => ({ state: {} as any, provider: {} as any }));

vi.mock("@auth0/auth0-react", () => ({
  Auth0Provider: (props: any) => {
    auth0.provider = props;
    return props.children;
  },
  useAuth0: () => auth0.state,
}));

beforeEach(() => vi.resetModules());

async function mount() {
  const auth = await import("../src/auth");
  const api = await import("../src/api");
  let identity!: ReturnType<typeof auth.useIdentity>;
  function Probe() {
    identity = auth.useIdentity();
    return <p>{identity.provider} {identity.status} {identity.user?.name} {identity.error}</p>;
  }
  const view = render(<auth.IdentityProvider><Probe /></auth.IdentityProvider>);
  await flush();
  await flush();
  const text = () => view.container.textContent!.trim();
  return { api, view, text, me: () => identity };
}

it("refuses to be used outside the provider", async () => {
  const { useIdentity } = await import("../src/auth");
  vi.spyOn(console, "error").mockImplementation(() => {});
  function Probe() {
    useIdentity();
    return null;
  }
  expect(() => render(<Probe />)).toThrow("useIdentity must be used inside <IdentityProvider>");
});

describe("dev accounts", () => {
  it("waits for the backend, then creates and forgets an account", async () => {
    const server = backend({ "GET /api/health": healthy, "POST /api/users": student });
    const auth = await import("../src/auth");
    const view = render(<auth.IdentityProvider><p>app</p></auth.IdentityProvider>);
    expect(screen.getByRole("status").textContent).toContain("Loading");
    await flush();
    expect(view.container.textContent).toBe("app");
    view.unmount();

    const { text, me, api } = await mount();
    expect(text()).toBe("local signed-out");
    me().login();
    await act(() => me().devSignIn("Ana Reid", "student"));
    expect(text()).toBe("local ready Ana Reid");
    expect(server.last("POST", "/api/users").body).toEqual({ name: "Ana Reid", role: "student" });
    expect(JSON.parse(localStorage.getItem("whisper:dev-user")!)).toEqual(student);
    expect(await api.authHeaders()).toEqual({});
    act(() => me().logout());
    expect(text()).toBe("local signed-out");
    expect(localStorage.getItem("whisper:dev-user")).toBeNull();
  });

  it("restores a saved account", async () => {
    localStorage.setItem("whisper:dev-user", JSON.stringify(student));
    backend({ "GET /api/health": healthy, "GET /api/users/u1": student });
    const { text } = await mount();
    expect(text()).toBe("local ready Ana Reid");
  });

  it("forgets an account the server no longer has", async () => {
    localStorage.setItem("whisper:dev-user", JSON.stringify(student));
    backend({ "GET /api/health": healthy, "GET /api/users/u1": fail("gone", 404) });
    const { text } = await mount();
    expect(text()).toBe("local signed-out");
  });

  it("keeps the account when the server has a passing problem", async () => {
    localStorage.setItem("whisper:dev-user", JSON.stringify(student));
    backend({ "GET /api/health": reply(500), "GET /api/users/u1": reply(500) });
    const { text } = await mount();
    expect(text()).toBe("local ready Ana Reid");
  });

  it("survives unusable browser storage", async () => {
    localStorage.setItem("whisper:dev-user", "{");
    backend({ "GET /api/health": healthy, "POST /api/users": student });
    const { text, me } = await mount();
    expect(text()).toBe("local signed-out");
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    await act(() => me().devSignIn("Ana", "student"));
    expect(text()).toBe("local ready Ana Reid");
    act(() => me().setUser({ ...student, name: "Bo" }));
    expect(text()).toBe("local ready Bo");
  });
});

describe("sign-in handled by the backend", () => {
  const health = { ...healthy, server_sign_in: true };

  it("signs in from the server session and gives agents their own token", async () => {
    const server = backend({
      "GET /api/health": health, "GET /auth/me": { name: "Ana" }, "POST /api/me": student,
      "GET /auth/token": { access_token: "agent-token" },
    });
    const { text, me, api } = await mount();
    expect(text()).toBe("server ready Ana Reid");
    expect(server.last("POST", "/api/me").body).toEqual({ name: "Ana" });
    expect(await api.agentHeaders()).toEqual({ Authorization: "Bearer agent-token" });
    expect(await api.authHeaders()).toEqual({});
    server.routes["GET /auth/token"] = reply(401);
    expect(await api.agentHeaders()).toEqual({});
    await expect(me().devSignIn("x", "student")).rejects.toThrow("Dev sign-in is disabled");
    act(() => me().setUser({ ...student, name: "Bo" }));
    expect(text()).toBe("server ready Bo");
  });

  it("sends the browser to the server to sign in and out", async () => {
    const server = backend({ "GET /api/health": health, "GET /auth/me": reply(401) });
    const { text, me } = await mount();
    expect(text()).toBe("server signed-out");
    expect(server.sent("POST", "/api/me")).toEqual([]);
    const seen: string[] = [];
    const fake = { hash: "#/s/AB", set href(v: string) { seen.push(v); } };
    vi.spyOn(window, "window", "get").mockReturnValue({ location: fake } as never);
    me().login();
    fake.hash = "";
    me().login();
    me().logout();
    expect(seen).toEqual(["/auth/login?to=%23%2Fs%2FAB", "/auth/login?to=%23%2F", "/auth/logout"]);
  });

  it("shows other failures", async () => {
    backend({ "GET /api/health": health, "GET /auth/me": {}, "POST /api/me": fail("Database down", 503) });
    const { text } = await mount();
    expect(text()).toBe("server error  Database down");
  });
});

describe("Auth0", () => {
  const signedIn = (over: object = {}) => ({
    isLoading: false, isAuthenticated: true, user: { name: "Ana" }, error: undefined,
    getAccessTokenSilently: vi.fn(async () => "auth0-token"), loginWithRedirect: vi.fn(), logout: vi.fn(), ...over,
  });

  beforeEach(() => {
    vi.stubEnv("VITE_AUTH0_DOMAIN", "tenant.test");
    vi.stubEnv("VITE_AUTH0_CLIENT_ID", "client");
    vi.stubEnv("VITE_AUTH0_AUDIENCE", "aud");
  });

  it("configures Auth0 and returns to the page the learner came from", async () => {
    auth0.state = signedIn({ isAuthenticated: false });
    const { text, me, api } = await mount();
    expect(text()).toBe("auth0 signed-out");
    expect(await api.authHeaders()).toEqual({});
    expect(auth0.provider).toMatchObject({
      domain: "tenant.test", clientId: "client", useRefreshTokens: true, cacheLocation: "localstorage",
      authorizationParams: { audience: "aud", redirect_uri: "http://app.test/", scope: "openid profile email offline_access" },
    });
    const moved = vi.fn();
    window.addEventListener("hashchange", moved);
    auth0.provider.onRedirectCallback({ returnTo: "#/s/AB" });
    expect(window.location.hash).toBe("#/s/AB");
    auth0.provider.onRedirectCallback(undefined);
    expect(window.location.hash).toBe("#/");
    expect(moved).toHaveBeenCalled();
    window.removeEventListener("hashchange", moved);

    window.location.hash = "";
    me().login();
    expect(auth0.state.loginWithRedirect).toHaveBeenCalledWith({ appState: { returnTo: "#/" } });
    window.location.hash = "#/org";
    me().login();
    expect(auth0.state.loginWithRedirect).toHaveBeenLastCalledWith({ appState: { returnTo: "#/org" } });
    me().logout();
    expect(auth0.state.logout).toHaveBeenCalledWith({ logoutParams: { returnTo: "http://app.test/" } });
    await expect(me().devSignIn("x", "student")).rejects.toThrow("Dev sign-in is disabled");
  });

  it("links the account and sends the token", async () => {
    auth0.state = signedIn({ user: { nickname: "annie" } });
    const server = backend({ "POST /api/me": student });
    const { text, me, api } = await mount();
    expect(text()).toBe("auth0 ready Ana Reid");
    expect(server.calls[0].body).toEqual({ name: "annie" });
    expect(server.calls[0].headers.Authorization).toBe("Bearer auth0-token");
    auth0.state.getAccessTokenSilently.mockResolvedValue(undefined);
    expect(await api.authHeaders()).toEqual({});
    act(() => me().setUser({ ...student, name: "Bo" }));
    expect(text()).toBe("auth0 ready Bo");
  });

  it("is loading while Auth0 or the account is", async () => {
    auth0.state = signedIn({ isLoading: true, isAuthenticated: false, user: undefined });
    expect((await mount()).text()).toBe("auth0 loading");
  });

  it("explains a rejected token", async () => {
    auth0.state = signedIn({ user: undefined });
    const server = backend({ "POST /api/me": reply(401) });
    const { text } = await mount();
    expect(text()).toContain("auth0 error  The server rejected your Auth0 token.");
    expect(server.calls[0].body).toEqual({});
  });

  it("shows other errors", async () => {
    auth0.state = signedIn();
    backend({ "POST /api/me": fail("Nope", 500) });
    expect((await mount()).text()).toBe("auth0 error  Nope");
    auth0.state = signedIn({ isAuthenticated: false, error: new Error("Blocked") });
    vi.resetModules();
    const again = await mount();
    expect(again.view.container.textContent).toContain("Blocked");
  });

  it("ignores answers that arrive after leaving", async () => {
    auth0.state = signedIn();
    for (const answer of [student, fail("late", 500)]) {
      backend({ "POST /api/me": answer });
      const auth = await import("../src/auth");
      render(<auth.IdentityProvider><p>x</p></auth.IdentityProvider>).unmount();
      await flush();
    }
  });
});

describe("start-up", () => {
  it("mounts the app into the page", async () => {
    const root = document.createElement("div");
    root.id = "root";
    document.body.append(root);
    backend({ "GET /api/health": healthy });
    await act(async () => {
      await import("../src/main");
    });
    await flush();
    expect(root.textContent).toContain("Find where an explanation changes");
    await click("Educator");
    root.remove();
  });
});

describe("choosing a role at sign-in", () => {
  const KEY = "whisper:join-role";
  const health = { ...healthy, server_sign_in: true };
  const profile = { isLoading: false, user: { name: "Ana" }, error: undefined, logout: vi.fn() };

  beforeEach(() => sessionStorage.clear());

  const useTenant = () => {
    vi.stubEnv("VITE_AUTH0_DOMAIN", "tenant.test");
    vi.stubEnv("VITE_AUTH0_CLIENT_ID", "client");
    vi.stubEnv("VITE_AUTH0_AUDIENCE", "aud");
  };
  const state = (isAuthenticated: boolean) => ({
    ...profile, isAuthenticated, getAccessTokenSilently: vi.fn(async () => "t"), loginWithRedirect: vi.fn(),
  });

  it.each(["student", "educator"] as const)("carries %s through the Auth0 redirect, once", async (role) => {
    useTenant();
    auth0.state = state(false);
    const before = await mount();
    before.me().login(role);
    expect(sessionStorage.getItem(KEY)).toBe(role);
    before.view.unmount();

    auth0.state = state(true);
    const server = backend({ "POST /api/me": student });
    await mount();
    expect(server.last("POST", "/api/me").body).toEqual({ name: "Ana", role });
    expect(sessionStorage.getItem(KEY)).toBeNull();
  });

  it("drops an abandoned choice when the person just signs in", async () => {
    useTenant();
    auth0.state = state(false);
    const { me } = await mount();
    me().login("educator");
    me().login();
    expect(sessionStorage.getItem(KEY)).toBeNull();
  });

  it("does not repeat a refused role", async () => {
    useTenant();
    sessionStorage.setItem(KEY, "educator");
    auth0.state = state(true);
    backend({ "POST /api/me": fail("Lecturer accounts are limited to approved email addresses", 403) });
    const { text } = await mount();
    expect(text()).toContain("limited to approved email addresses");
    expect(sessionStorage.getItem(KEY)).toBeNull();
  });

  it("keeps the choice for a retry after a passing server problem", async () => {
    useTenant();
    sessionStorage.setItem(KEY, "educator");
    auth0.state = state(true);
    backend({ "POST /api/me": fail("Database down", 503) });
    await mount();
    expect(sessionStorage.getItem(KEY)).toBe("educator");
  });

  it("ignores anything else in storage", async () => {
    useTenant();
    sessionStorage.setItem(KEY, "admin");
    auth0.state = state(true);
    const server = backend({ "POST /api/me": student });
    await mount();
    expect(server.last("POST", "/api/me").body).toEqual({ name: "Ana" });
  });

  it("carries the role through sign-in handled by the backend", async () => {
    const server = backend({ "GET /api/health": health, "GET /auth/me": reply(401), "POST /api/me": student });
    const first = await mount();
    vi.spyOn(window, "window", "get").mockReturnValue({ location: { hash: "", set href(_: string) {} } } as never);
    first.me().login("educator");
    vi.restoreAllMocks();
    first.view.unmount();
    expect(sessionStorage.getItem(KEY)).toBe("educator");

    expect(server.sent("POST", "/api/me")).toEqual([]);
    const again = backend({ "GET /api/health": health, "GET /auth/me": { name: "Ana" }, "POST /api/me": student });
    await mount();
    expect(again.last("POST", "/api/me").body).toEqual({ name: "Ana", role: "educator" });
  });

  it("still signs in when the browser blocks session storage", async () => {
    useTenant();
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    vi.spyOn(Storage.prototype, "removeItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    auth0.state = state(true);
    const server = backend({ "POST /api/me": student });
    const { text, me } = await mount();
    expect(text()).toBe("auth0 ready Ana Reid");
    expect(server.last("POST", "/api/me").body).toEqual({ name: "Ana" });
    me().login();
    expect(auth0.state.loginWithRedirect).toHaveBeenCalled();
  });
});
