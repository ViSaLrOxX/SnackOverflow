import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../src/App";
import { HomePage } from "../src/pages/HomePage";
import { SignInPage } from "../src/pages/SignInPage";
import { backend, click, fail, flush, healthy, reply, resetWorld, submit, type, world } from "./helpers";

vi.mock("../src/auth", async () => (await import("./helpers")).authModule);
vi.mock("../src/hooks/useHealth", async (original) => {
  const { world } = await import("./helpers");
  return { ...(await original<object>()), useHealth: () => world.health };
});
beforeEach(() => resetWorld());
afterEach(() => vi.useRealTimers());

const body = () => document.body.textContent!;
const button = (name: string | RegExp) => screen.getByRole("button", { name }) as HTMLButtonElement;
const field = (name: string | RegExp) => screen.getByLabelText(name) as HTMLInputElement;

describe("sign-in page", () => {
  it("creates a dev account with a role", async () => {
    render(<SignInPage />);
    expect(button("Join").disabled).toBe(true);
    await type(field("Your name"), " Ana ");
    await click("Educator");
    await click("Student");
    await click("Educator");
    await submit(button("Join"));
    expect(world.devSignIn).toHaveBeenCalledWith("Ana", "educator");
  });

  it("shows why joining failed", async () => {
    world.devSignIn.mockRejectedValueOnce(new Error("Name taken"));
    render(<SignInPage />);
    await type(field("Your name"), "Ana");
    await submit(button("Join"));
    expect(screen.getByRole("alert").textContent).toBe("Name taken");
  });

  it("offers secure sign-in when it is set up", async () => {
    world.identity = { provider: "auth0", error: "Rejected" };
    render(<SignInPage />);
    await click("Sign in");
    expect(world.login).toHaveBeenLastCalledWith();
    await click("Join as a student");
    expect(world.login).toHaveBeenLastCalledWith("student");
    await click("Join as a lecturer");
    expect(world.login).toHaveBeenLastCalledWith("educator");
    expect(body()).toContain("Rejected");
  });
});

describe("home page", () => {
  const profile = {
    ...{ id: "u1" }, xp: 120, streak_days: 3, badges: [], recent_xp: [],
    gaps: Array.from({ length: 6 }, (_, i) => ({ status: "omitted", key_point: `Idea ${i}`, topic: "Heat", note: i ? "" : "dropped" })),
  };
  const publicList = [{ code: "PUB01", topic: "Tides", status: "active", turns: 1, max_turns: 4 }];
  const routes = { "GET /api/users/u1": profile, "GET /api/sessions": publicList };

  it("greets the learner with their progress and rooms", async () => {
    resetWorld({}, { ai_providers: ["gemini", "groq"], auth: "auth0", speech_to_text: true });
    localStorage.setItem("whisper:recent-sessions", JSON.stringify([{ code: "OLD01", topic: "Light" }]));
    backend(routes);
    render(<HomePage />);
    await flush();
    expect(body()).toContain("Welcome back, Ana.");
    expect(body()).toContain("120XP3day streak6topics to revisit");
    expect(screen.getByRole("link", { name: /OLD01 Light/ }).getAttribute("href")).toBe("#/s/OLD01");
    expect(body()).toContain("PUB01 Tides · In progress · 1/4 turns");
    expect(body()).toContain("AI analysis (gemini, groq)");
    expect(body()).toContain("Sign-in (Auth0)");
    expect(body()).toContain("dropped");
    expect(body()).not.toContain("Idea 5");
  });

  it("copes without a profile, rooms or a backend", async () => {
    resetWorld();
    world.health = null;
    backend({ "GET /api/users/u1": reply(500), "GET /api/sessions": reply(500) });
    render(<HomePage />);
    await flush();
    expect(body()).toContain("No open sessions");
    expect(body()).toContain("Can't reach the Whisper Chain backend");
    expect(body()).not.toContain("Your recent sessions");
    expect(body()).not.toContain("trails to revisit");
  });

  it("describes offline mode and waits for the service check", async () => {
    backend({ "GET /api/users/u1": { ...profile, gaps: [] }, "GET /api/sessions": [] });
    world.health = undefined;
    const view = render(<HomePage />);
    await flush();
    expect(body()).not.toContain("Signal check");
    expect(body()).not.toContain("Only you can see these");
    world.health = healthy;
    view.rerender(<HomePage />);
    expect(body()).toContain("off-grid mode");
    expect(body()).toContain("Sign-in (dev mode)");
  });

  it("pitches a new chain with the chosen settings", async () => {
    const server = backend({ ...routes, "POST /api/sessions": { code: "NEW01" } });
    render(<HomePage />);
    await flush();
    expect(button("Create the chain").disabled).toBe(true);
    await type(field("Topic"), " Tides ");
    await type(field(/Module \(optional/), "Sea");
    await type(field("Mode"), "seats");
    await type(field("Room"), "public");
    await type(field("Turns"), "6");
    await click(/Offline room/, "checkbox");
    await submit(button("Create the chain"));
    expect(server.last("POST", "/api/sessions").body).toEqual({
      owner_id: "u1", topic: "Tides", mode: "seats", visibility: "public", max_turns: 6, offline: true, course: "Sea",
    });
    expect(window.location.hash).toBe("#/s/NEW01");
  });

  it("joins by code and loads the sample", async () => {
    const server = backend({ ...routes, "POST /api/sample": { code: "SMPL1" } });
    render(<HomePage />);
    await flush();
    await type(field("Session code"), "ab");
    await submit(field("Session code"));
    expect(window.location.hash).toBe("");
    await type(field("Session code"), "ab-12c");
    expect(field("Session code").value).toBe("AB12C");
    await submit(field("Session code"));
    expect(window.location.hash).toBe("#/s/AB12C");
    await click("Load the sample chain");
    expect(window.location.hash).toBe("#/s/SMPL1");
    expect(server.last("POST", "sample").body).toEqual({ user_id: "u1" });
  });
});

const dashboard = {
  sessions: 2, hardest_turn: 3, turns: [],
  points: [
    { text: "Moves heat", sessions: 2, drifted: 1, rate: 0.5, usual_turn: 2, usual_kind: "distorted" },
    { text: "Needs work", sessions: 2, drifted: 0, rate: 0, usual_turn: null, usual_kind: null },
  ],
  recent: [{ code: "R0001", topic: "Heat" }],
};

describe("lecturer home page", () => {
  const lecturer = (routes: Record<string, unknown> = {}) => {
    resetWorld({ role: "educator", name: "Dr Lee" });
    return backend({ "GET /api/dashboard": dashboard, "GET /api/sessions": [], ...routes });
  };

  it("builds a chain from lecture notes", async () => {
    const server = lecturer({ "POST /api/lecture": { code: "LEC01" } });
    render(<HomePage />);
    await flush();
    expect(button("Build the chain").disabled).toBe(true);
    await type(field("Notes"), "Heat pumps move heat from cold to warm.");
    await type(field("Module (optional)"), "Thermo");
    await type(field("Title"), "  ");
    await type(field("AI students"), "4");
    await type(field("Key points"), "2");
    await click(/keep these notes off cloud services/, "checkbox");
    await submit(button("Build the chain"));
    expect(server.last("POST", "lecture").body).toEqual({
      user_id: "u1", title: "Lecture notes", notes: "Heat pumps move heat from cold to warm.", students: 4, points: 2, offline: true, course: "Thermo",
    });
    expect(window.location.hash).toBe("#/s/LEC01");
  });

  it("loads notes from a file", async () => {
    lecturer({
      "GET /api/dashboard": { ...dashboard, hardest_turn: null },
      "POST /api/scan": { filename: "n.txt", flagged: false, status: "passed", flags: [], notices: [], stages: [], message: "ok", text: "x".repeat(13000) },
    });
    render(<HomePage />);
    await flush();
    expect(body()).not.toContain("Ideas most often first change");
    await act(async () => void fireEvent.change(field("File to check"), { target: { files: [new File(["x"], "n.txt")] } }));
    await flush();
    expect(field("Notes").value).toHaveLength(12000);
    expect(body()).toContain("Only the first 12,000 characters were loaded.");
  });

  it("explains an empty or unavailable dashboard", async () => {
    lecturer({ "GET /api/dashboard": { ...dashboard, sessions: 0 } });
    const view = render(<HomePage />);
    expect(view.container.querySelector(".spinner")).toBeTruthy();
    await flush();
    expect(body()).toContain("Finish a chain you're guiding");
    view.unmount();
    backend({ "GET /api/dashboard": fail("Down", 500), "GET /api/sessions": [] });
    render(<HomePage />);
    await flush();
    expect(screen.getAllByRole("alert").map((n) => n.textContent)).toContain("Down");
  });

  it("shows the class dashboard", async () => {
    const server = lecturer();
    const view = render(<HomePage />);
    await flush();
    expect(server.sent("GET", "/api/dashboard")).toHaveLength(1);
    expect(body()).toContain("Good to see you, Dr Lee.");
    expect(body()).toContain("2finished chains3usual drift turn1ideas drifting");
    expect(body()).toContain("turn 3");
    expect(body()).toContain("2 finished chain(s)");
    expect(screen.getByRole("row", { name: /Moves heat/ }).textContent).toBe("Moves heat1 / 250%2distorted");
    expect(screen.getByRole("row", { name: /Needs work/ }).textContent).toBe("Needs work0 / 20%––");
    expect(screen.getByRole("link", { name: /R0001 Heat/ }).getAttribute("href")).toBe("#/s/R0001");
    view.unmount();
    backend({ "GET /api/dashboard": { ...dashboard, hardest_turn: null }, "GET /api/sessions": [] });
    render(<HomePage />);
    await flush();
    expect(body()).toContain("–usual drift turn");
    cleanup();
    backend({ "GET /api/dashboard": fail("Down", 500), "GET /api/sessions": [] });
    render(<HomePage />);
    await flush();
    expect(body()).toContain("Good to see you, Dr Lee.");
    expect(body()).not.toContain("finished chains");
  });
});

describe("app shell", () => {
  const quiet = () => vi.stubGlobal("fetch", () => new Promise(() => {}));

  it("waits, reports errors and asks for sign-in", async () => {
    quiet();
    world.identity = { status: "loading" };
    const view = render(<App />);
    expect(body()).toContain("Loading");
    world.identity = { status: "error", error: "Bad token" };
    view.rerender(<App />);
    expect(body()).toContain("Bad token");
    await click("Sign out and try again");
    expect(world.logout).toHaveBeenCalled();
    world.identity = { status: "signed-out" };
    view.rerender(<App />);
    expect(body()).toContain("Join");
    world.identity = { status: "ready", user: null };
    view.rerender(<App />);
    expect(body()).toContain("Join");
  });

  it("starts each new page at the top", async () => {
    quiet();
    const top = vi.spyOn(window, "scrollTo");
    const move = async (hash: string) => {
      await act(async () => {
        window.location.hash = hash;
        window.dispatchEvent(new HashChangeEvent("hashchange"));
      });
      await flush();
    };
    world.identity = { status: "signed-out" };
    const view = render(<App />);
    expect(top).not.toHaveBeenCalled();
    resetWorld();
    view.rerender(<App />);
    await flush();
    expect(top.mock.calls).toEqual([[0, 0]]);
    await move("#/tutor");
    expect(top).toHaveBeenCalledTimes(2);
    await move("#/tutor/p1");
    expect(top).toHaveBeenCalledTimes(2);
    await move("#/arena");
    expect(top).toHaveBeenCalledTimes(3);
    top.mockRestore();
  });

  it.each([
    ["", "Home", "Set up a new chain"], ["#/s/AB123", "Home", "Loading session"], ["#/arena", "Arena", "Misconception Detective"],
    ["#/arena/duel/d1", "Arena", "Explanation duel"], ["#/tutor", "Tutor", "Pick something to work out"],
    ["#/tutor/p1", "Tutor", "Work it out"], ["#/quiz", "Home", "Set up a new chain"], ["#/coach", "Home", "Set up a new chain"],
  ])("opens %s", async (hash, tab, shown) => {
    quiet();
    window.location.hash = hash;
    render(<App />);
    await flush();
    expect(screen.getByRole("link", { current: "page" }).textContent).toBe(tab);
    expect(document.querySelector("main")!.textContent).toContain(shown);
    expect([...document.querySelectorAll("nav a")].map((a) => a.textContent)).toEqual(["Home", "Arena", "Tutor"]);
  });

  it("gives educators the same tabs and shows who is signed in", async () => {
    quiet();
    resetWorld({ role: "educator" });
    window.location.hash = "#/insights";
    const view = render(<App />);
    await flush();
    expect(screen.getByRole("link", { current: "page" }).textContent).toBe("Home");
    expect([...document.querySelectorAll("nav a")].map((a) => a.textContent)).toEqual(["Home", "Arena", "Tutor"]);
    expect(document.querySelector(".who")!.textContent).toBe("Ana ReiddevSign out");
    await click("Sign out");
    expect(world.logout).toHaveBeenCalled();
    world.identity = { provider: "auth0" };
    view.rerender(<App />);
    expect(document.querySelector(".who")!.textContent).toBe("Ana ReidSign out");
  });
});
