import { act, fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { LecturerInsights } from "../src/components/Insights";
import { InsightsPage } from "../src/pages/InsightsPage";
import { OrgPage } from "../src/pages/OrgPage";
import type { Insights, Organisation, OrgInsights } from "../src/types";
import { backend, click, fail, flush, reply, resetWorld, submit, type } from "./helpers";

vi.mock("../src/auth", async () => (await import("./helpers")).authModule);
vi.mock("../src/hooks/useHealth", async (original) => {
  const { world } = await import("./helpers");
  return { ...(await original<object>()), useHealth: () => world.health };
});

beforeEach(() => resetWorld({ role: "educator" }));

const body = () => document.body.textContent!;
const button = (name: string | RegExp) => screen.getByRole("button", { name }) as HTMLButtonElement;
const field = (name: string | RegExp) => screen.getByLabelText(name) as HTMLInputElement;
const row = (name: RegExp) => screen.getByRole("row", { name }).textContent;

const insights = (over: Partial<Insights> = {}): Insights => ({
  includes_ai: false, practice_students: 2, enough: true, example: false, min_students: 3, module: null,
  modules: ["Thermo"], students: 5, rooms: 2, running: 0, misconceptions: 4,
  repair: { broken: 4, repaired: 3, rate: 75, unrepaired_rooms: 0 },
  concepts: [], hidden_concepts: 0, recurring: [], materials: [], topics: [], recommendation: null, room_list: [], ...over,
});

const full = () => insights({
  running: 1,
  repair: { broken: 4, repaired: 3, rate: 75, unrepaired_rooms: 1 },
  concepts: [
    { concept: "Direction", students: 5, rooms: 2, misunderstood: 60, incomplete: 20, common_mistake: "cold flows", sources: ["chain", "daily"] },
    { concept: "Work", students: 4, rooms: 1, misunderstood: 25, incomplete: 0, common_mistake: null, sources: ["chain"] },
    { concept: "Entropy", students: 3, rooms: 1, misunderstood: 10, incomplete: 0, common_mistake: null },
  ],
  hidden_concepts: 2,
  topics: [
    { topic: "Heat", students: 5, accuracy: 40, rated_students: 4, confidence: 80, rated_accuracy: 35, confidently_wrong: 50, sources: ["boss", "new_kind"] },
    { topic: "Ohm", students: 3, accuracy: 70, rated_students: null, confidence: null, rated_accuracy: null, confidently_wrong: null, sources: ["check"] },
  ],
  recurring: [{ concept: "Direction", claim: "Cold flows", students: 3 }],
  materials: [
    { title: "Lecture 1", excerpt: "Heat…", rooms: 2, students: 5, changed: 40, first_listen: 20 },
    { title: "Lecture 2", excerpt: "Work…", rooms: 1, students: 3, changed: 0, first_listen: null },
  ],
  recommendation: { text: "Revisit direction", why: "Most missed", concept: "Direction", by: "rules" },
  room_list: [{ code: "R0001", topic: "Heat", module: null, status: "complete" }, { code: "R0002", topic: "Work", module: "Thermo", status: "active" }],
});

const sharing = { "GET /api/modules": { min_students: 3, teaching: [], joined: [] } };

describe("lecturer intelligence", () => {
  it("shows class totals, concepts, practice and materials", async () => {
    backend({ ...sharing, "GET /api/insights": full() });
    render(<LecturerInsights />);
    await flush();
    expect(body()).toContain("All my modules and rooms");
    expect(body()).toContain("Students52 finished chain(s); 2 shared practice results");
    expect(body()).toContain("Repair rate75%3 of 4 lost ideas recovered; 1 chain(s) haven't tried");
    expect(body()).toContain("1 chain(s) still running aren't counted yet.");
    expect(body()).toContain("5 students · from chains, daily challenge · 20% left it out or only part-explained it · common mix-up: “cold flows”");
    expect(body()).toContain("2 concept(s) with fewer than 3 students are hidden.");
    expect(row(/^Heat/)).toBe("HeatFrom boss battles, new_kind540%480%35%50%");
    expect(row(/^Ohm/)).toBe("OhmFrom checks370%––––");
    expect(row(/Lecture 1/)).toContain("20%40%");
    expect(row(/Lecture 2/)).toContain("–0%");
    expect(body()).toContain("Cold flows");
    expect(body()).toContain("Built-in rules");
    expect(body()).toContain("Add an AI provider key");
    expect(body()).not.toContain("These figures include AI participants");
  });

  it("filters by module, includes AI players and shows the example", async () => {
    const server = backend({
      ...sharing,
      "GET /api/insights": (call: { path: string }) => insights({
        module: call.path.includes("Thermo") ? "Thermo" : null, includes_ai: call.path.includes("include_ai=true"),
        practice_students: null, repair: null, concepts: [], recommendation: null,
      }),
      "GET /api/insights/example": insights({ example: true, module: "Thermodynamics", repair: { broken: 0, repaired: 0, rate: null, unrepaired_rooms: 0 } }),
    });
    render(<LecturerInsights />);
    await flush();
    expect(body()).toContain("needs 3 students in finished chains");
    expect(body()).toContain("No concept has reached 3 students yet.");
    expect(body()).not.toContain("shared practice results");
    await type(field("Module"), "Thermo");
    await flush();
    expect(server.calls.at(-1)!.path).toContain("course=Thermo");
    await click(/Include AI participants/, "checkbox");
    await flush();
    expect(body()).toContain("These figures include AI participants");
    expect(body()).toContain("Participants5");
    expect(body()).toContain("needs 3 participants");
    await click("Show example class");
    await flush();
    expect(body()).toContain("Example data: a made-up Thermodynamics class");
    expect(body()).toContain("no repairs to measure yet");
    expect(body()).toContain("–");
    expect(screen.queryByLabelText("Module")).toBeNull();
    expect(screen.queryByText("Collect practice, game and interview results")).toBeNull();
    await click("Back to my classes");
  });

  it("forgets a module that no longer exists", async () => {
    let modules = ["Thermo"];
    const server = backend({
      ...sharing, "GET /api/insights": () => insights({ modules, room_list: full().room_list }),
      "PUT /api/sessions/R0002/course": () => ((modules = ["thermo-new"]), {}),
    });
    render(<LecturerInsights />);
    await flush();
    await type(field("Module"), "Thermo");
    await flush();
    await type(field("Module for room R0002"), "thermo-new");
    await submit(field("Module for room R0002"));
    await flush();
    await flush();
    expect(field("Module").value).toBe("");
    expect(server.calls.at(-1)!.path).not.toContain("Thermo&");
  });

  it("asks AI for advice when allowed", async () => {
    resetWorld({ role: "educator" }, { ai_providers: ["gemini"] });
    const server = backend({ ...sharing, "GET /api/insights": full(), "POST /api/insights/advice": fail("Quota") });
    render(<LecturerInsights />);
    await flush();
    await click("Ask AI for a recommendation");
    expect(body()).toContain("Quota");
    server.routes["POST /api/insights/advice"] = { text: "Draw it", why: "", concept: null, by: "gemini", note: "Check this" };
    await click("Ask AI for a recommendation");
    expect(server.last("POST", "advice").body).toEqual({ user_id: "u1", course: "", example: false, include_ai: false });
    expect(body()).toContain("AI: gemini");
    expect(body()).toContain("Draw it");
    expect(body()).toContain("Check this");
    expect(body()).not.toContain("Most missed");
  });

  it("hides the AI button in offline-only mode", async () => {
    resetWorld({ role: "educator" }, { ai_providers: ["gemini"], offline_only: true });
    backend({ ...sharing, "GET /api/insights": full() });
    render(<LecturerInsights />);
    await flush();
    expect(screen.queryByRole("button", { name: "Ask AI for a recommendation" })).toBeNull();
  });

  it("calls them participants in concept counts when AI players are included", async () => {
    backend({ ...sharing, "GET /api/insights": { ...full(), includes_ai: true } });
    render(<LecturerInsights />);
    await flush();
    expect(body()).toContain("5 participants · from chains, daily challenge");
  });

  it.each([
    [{ students: 0 }, "No results yet. Results appear once at least 3 students have results", "AI participants only when you include them"],
    [{ students: 2, running: 2 }, "2 student(s) so far.", "2 chain(s) still running will count when they finish."],
    [{ students: 1, includes_ai: true }, "1 participant(s) so far.", "at least 3 participants"],
  ])("waits for enough students (%#)", async (over, first, second) => {
    backend({ ...sharing, "GET /api/insights": insights({ enough: false, ...over }) });
    render(<LecturerInsights />);
    await flush();
    expect(body()).toContain(first);
    expect(body()).toContain(second);
    expect(body()).not.toContain("Most misunderstood concepts");
  });

  it("words the note differently once AI players are included", async () => {
    backend({ ...sharing, "GET /api/insights": insights({ enough: false, students: 0 }) });
    render(<LecturerInsights />);
    await flush();
    await click(/Include AI participants/, "checkbox");
    await flush();
    expect(body()).toContain("Your own turns aren't counted.");
  });

  it("shows loading errors", async () => {
    backend({ ...sharing, "GET /api/insights": fail("No access", 403) });
    render(<LecturerInsights />);
    await flush();
    expect(body()).toContain("No access");
    expect(screen.queryByText("Most misunderstood concepts")).toBeNull();
  });

  it("groups rooms into modules", async () => {
    const server = backend({ ...sharing, "GET /api/insights": full(), "PUT /api/sessions/R0001/course": fail("Too long") });
    render(<LecturerInsights />);
    await flush();
    const input = field("Module for room R0001");
    const save = () => input.closest("li")!.querySelector("button")!;
    expect(save().disabled).toBe(true);
    await type(input, "Maths");
    await submit(input);
    expect(server.last("PUT", "course").body).toEqual({ user_id: "u1", course: "Maths" });
    expect(body()).toContain("Too long");
  });
});

const topic = (name: string, over: object = {}) => ({
  topic: name, students: 4, misconceptions: 2, repaired: 1, repair_rate: 50, concepts: [{ concept: `${name} idea`, pct: 40, students: 4 }], ...over,
});
const practiceInsights = (topics: unknown[], over: object = {}) => ({
  live: {
    topics, misunderstood: [{ concept: "Direction", pct: 60, students: 4, topic: "Heat" }, { concept: "Loose", pct: 10, students: 3 }],
    recommendation: { text: "Teach direction", source: "ai" }, students: 4, sources: { chains: 1, duels: 2, boss: 3, answers: 4 }, min_cohort: 5, ...over,
  },
  example: {
    topics: [topic("Sample", { repair_rate: null, calibration: { confidence: 80, accuracy: 50, verdict: "overconfident", gap: 30, message: "Too sure." } })],
    recommendation: { text: "Example text", source: "example" },
  },
});

describe("practice insights", () => {
  it("is only for lecturers", () => {
    resetWorld({ role: "student" });
    const server = backend({});
    render(<InsightsPage />);
    expect(body()).toContain("This dashboard is for lecturer accounts.");
    expect(server.calls).toHaveLength(0);
  });

  it("shows class results, with the example on request", async () => {
    backend({ "GET /api/lecturer/insights": practiceInsights([topic("Heat")]) });
    render(<InsightsPage />);
    expect(body()).toContain("at least 3 students");
    await flush();
    expect(body()).toContain("4 students · 1 chains, 2 duels, 3 boss fights, 4 confidence answers");
    expect(body()).toContain("AI teaching recommendationTeach direction");
    expect(body()).toContain("Heat: Direction60%");
    expect(body()).toContain("Loose10%");
    expect(body()).toContain("at least 5 students");
    expect(body()).not.toContain("Illustrative numbers");
    await click("Show example data", "checkbox");
    expect(body()).toContain("Example recommendationExample text");
    expect(body()).toContain("Class confidence 80% against accuracy 50%. Too sure.");
    expect(body()).toContain("–repair rate");
  });

  it("labels rule-based advice and handles none", async () => {
    backend({ "GET /api/lecturer/insights": practiceInsights([topic("Heat")], { recommendation: { text: "R", source: "rules" } }) });
    const view = render(<InsightsPage />);
    await flush();
    expect(body()).toContain("Teaching recommendationR");
    view.unmount();
    backend({ "GET /api/lecturer/insights": practiceInsights([topic("Heat")], { recommendation: null }) });
    render(<InsightsPage />);
    await flush();
    expect(body()).not.toContain("Teaching recommendation");
  });

  it("shows the example while there is nothing yet", async () => {
    backend({ "GET /api/lecturer/insights": practiceInsights([]) });
    render(<InsightsPage />);
    await flush();
    expect(body()).toContain("Not enough class results yet. Once at least 5 students");
    expect(body()).toContain("Illustrative numbers");
    expect(screen.queryByRole("checkbox")).toBeNull();
  });

  it("shows loading errors", async () => {
    backend({ "GET /api/lecturer/insights": fail("Down", 500) });
    render(<InsightsPage />);
    await flush();
    expect(body()).toContain("Down");
  });
});

const org = (over: Partial<NonNullable<Organisation["org"]>> = {}, top: Partial<Organisation> = {}): Organisation => ({
  billing_available: true, free_seats: 3, paid_seats: 50, modules: [{ id: "m1", name: "Thermo", shared: false }],
  org: {
    id: "o1", name: "Engineering", role: "admin", seats: 3, plan: "free", subscription_status: null, invite_code: "INVITE",
    can_upgrade: true, can_manage_billing: true,
    members: [{ id: "a", name: "Ana", role: "admin", you: true }, { id: "b", name: "Bo", role: "lecturer", you: false }, { id: "c", name: "Cy", role: "admin", you: false }],
    ...over,
  },
  ...top,
});
const totals = (over: Partial<OrgInsights> = {}): OrgInsights => ({
  min_students: 3, totals: { modules: 2, students: 9, rooms: 3, misconceptions: 5, repair_rate: 60 },
  modules: [
    { id: "m1", module: "Thermo", lecturer: "Ana", enough: true, students: 9, rooms: 3, repair_rate: 60, misconceptions: 5,
      concepts: [{ concept: "Direction", misunderstood: 44, students: 9 }], confidently_wrong: { topic: "Heat", percent: 22, students: 9 } },
    { id: "m2", module: "Tiny", lecturer: "Bo", enough: false, students: null, rooms: null, repair_rate: null, misconceptions: null, concepts: [], confidently_wrong: null },
  ],
  ...over,
});

describe("organisation", () => {
  it("creates or joins an organisation", async () => {
    const none = org({}, { org: null });
    const server = backend({ "GET /api/orgs": none, "POST /api/orgs": fail("Taken"), "POST /api/orgs/join": org(), "GET /api/orgs/o1/insights": totals() });
    render(<OrgPage />);
    expect(body()).toContain("Loading");
    await flush();
    expect(button("Create").disabled).toBe(true);
    expect(body()).toContain("free plan has 3 lecturer seats; the institution plan has 50");
    await type(field("Name"), "Eng");
    await submit(field("Name"));
    expect(server.last("POST", "orgs").body).toEqual({ user_id: "u1", name: "Eng" });
    expect(body()).toContain("Taken");
    await type(field("Invite code from an admin"), "CODE");
    await submit(field("Invite code from an admin"));
    await flush();
    expect(server.last("POST", "join").body).toEqual({ user_id: "u1", code: "CODE" });
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Engineering");
  });

  it("shows shared totals and lets an admin manage members", async () => {
    const server = backend({
      "GET /api/orgs": org(), "GET /api/orgs/o1/insights": totals(), "PUT /api/orgs/o1/modules/m1": org(),
      "POST /api/orgs/o1/invite-code": org({ invite_code: "FRESH" }), "PUT /api/orgs/o1/members/b": org(),
      "PUT /api/orgs/o1/members/c": org(), "DELETE /api/orgs/o1/members/b": org(), "DELETE /api/orgs/o1/members/a": org({}, { org: null }),
    });
    render(<OrgPage />);
    await flush();
    await flush();
    expect(body()).toContain("Students9in 2 module(s)");
    expect(row(/^Thermo/)).toBe("ThermoAna9560%Direction 44%Heat 22%");
    expect(row(/^Tiny/)).toBe("TinyBoUnder 3––––");
    await click(/Share Thermo totals with Engineering/, "checkbox");
    expect(server.last("PUT", "modules/m1").body).toEqual({ user_id: "u1", shared: true });
    await click("Make admin");
    expect(server.last("PUT", "members/b").body.role).toBe("admin");
    await click("Make lecturer");
    expect(server.last("PUT", "members/c").body.role).toBe("lecturer");
    const confirm = vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValue(true);
    await click("Remove Bo");
    expect(server.sent("DELETE", "members")).toHaveLength(0);
    await click("Remove Bo");
    expect(confirm.mock.calls[0][0]).toBe("Remove Bo?");
    await click("New code");
    expect(body()).toContain("Invite code FRESH");
    await click("Leave organisation");
    expect(confirm.mock.lastCall![0]).toContain("Leave Engineering?");
    expect(body()).toContain("Start an organisation");
  });

  it("limits what a lecturer can do", async () => {
    backend({
      "GET /api/orgs": org({ role: "lecturer", invite_code: null, plan: "free", subscription_status: "past_due", can_upgrade: false }, { modules: [] }),
      "GET /api/orgs/o1/insights": totals({ totals: null, modules: totals().modules.slice(1) }),
    });
    render(<OrgPage />);
    await flush();
    await flush();
    expect(body()).toContain("Totals appear once a shared module has results from at least 3 students.");
    expect(body()).toContain("Get a module code on the Class page first");
    expect(body()).toContain("An admin manages billing.");
    expect(body()).not.toContain("past due");
    expect(screen.queryByRole("button", { name: "New code" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Remove Bo" })).toBeNull();
    expect(screen.getByRole("button", { name: "Leave organisation" })).toBeTruthy();
  });

  it("sends admins to Stripe", async () => {
    const assign = vi.fn();
    backend({
      "GET /api/orgs": org({ subscription_status: "past_due" }), "GET /api/orgs/o1/insights": totals({ modules: [] }),
      "POST /api/orgs/o1/billing/checkout": { url: "https://pay" }, "POST /api/orgs/o1/billing/portal": fail("No customer"),
    });
    render(<OrgPage />);
    await flush();
    await flush();
    expect(body()).toContain("No modules are shared yet.");
    expect(body()).not.toContain("past due");
    const real = window.location;
    Object.defineProperty(window, "location", { configurable: true, value: { assign, hash: "" } });
    try {
      await act(async () => fireEvent.click(button("Upgrade with Stripe")));
      await act(async () => new Promise((r) => setTimeout(r, 0)));
    } finally {
      Object.defineProperty(window, "location", { configurable: true, value: real });
    }
    expect(assign).toHaveBeenCalledWith("https://pay");
  });

  it("explains billing states", async () => {
    const server = backend({
      "GET /api/orgs": org({ subscription_status: "past_due", can_upgrade: false }), "GET /api/orgs/o1/insights": fail("Hidden", 500),
      "POST /api/orgs/o1/billing/portal": fail("No customer"),
    });
    render(<OrgPage />);
    await flush();
    await flush();
    expect(body()).toContain("The subscription is past due");
    expect(body()).toContain("Hidden");
    await click("Manage billing");
    expect(body()).toContain("No customer");
    server.routes["GET /api/orgs"] = org({ plan: "institution", can_upgrade: false, can_manage_billing: false }, { billing_available: false });
    await click("Refresh");
    await flush();
    expect(body()).toContain("Institution");
    expect(body()).toContain("Billing isn't set up on this server.");
    expect(body()).not.toContain("raises this to");
  });

  it("shows loading errors", async () => {
    backend({ "GET /api/orgs": reply(500) });
    render(<OrgPage />);
    await flush();
    expect(body()).toContain("Request failed (500)");
    expect(screen.queryByRole("status")).toBeNull();
  });
});
