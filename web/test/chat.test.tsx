import { act, fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AgentChat } from "../src/components/AgentChat";
import { answerApproval, loadThread, streamAgent, type StreamHandlers } from "../src/mastra";
import { CoachPage } from "../src/pages/CoachPage";
import { click, flush, resetWorld, submit, type } from "./helpers";

vi.mock("../src/auth", async () => (await import("./helpers")).authModule);
vi.mock("../src/mastra", async (original) => ({
  ...(await original<object>()), loadThread: vi.fn(), streamAgent: vi.fn(), answerApproval: vi.fn(),
}));

beforeEach(() => {
  resetWorld();
  vi.mocked(loadThread).mockReset().mockResolvedValue([]);
  vi.mocked(streamAgent).mockReset().mockResolvedValue();
  vi.mocked(answerApproval).mockReset().mockResolvedValue();
});

const body = () => document.body.textContent!;
const box = () => screen.getByRole("textbox") as HTMLTextAreaElement;
const button = (name: string) => screen.getByRole("button", { name }) as HTMLButtonElement;
const bubbles = () => [...document.querySelectorAll(".bubble")].map((b) => b.textContent);

function held() {
  let handlers!: StreamHandlers;
  let finish!: () => void;
  let break_!: (e: unknown) => void;
  vi.mocked(streamAgent).mockImplementation((_a, _m, _mem, h) => {
    handlers = h;
    return new Promise<void>((ok, no) => {
      finish = ok;
      break_ = no;
    });
  });
  return {
    say: (f: (h: StreamHandlers) => void) => act(async () => f(handlers)),
    finish: () => act(async () => finish()),
    break: (e: unknown) => act(async () => break_(e)),
  };
}

async function mount(props: Partial<Parameters<typeof AgentChat>[0]> = {}) {
  const view = render(<AgentChat agent="arena" {...props} />);
  await flush();
  return view;
}

describe("chatting with a guide", () => {
  it("waits for the saved conversation, then shows it", async () => {
    let arrive!: (m: never[]) => void;
    vi.mocked(loadThread).mockReturnValue(new Promise((r) => (arrive = r)));
    await mount();
    expect(body()).toContain("Loading conversation");
    await type(box(), "early");
    await submit(box());
    expect(streamAgent).not.toHaveBeenCalled();
    await act(async () => arrive([{ id: "1", role: "assistant", text: "Welcome back" }] as never[]));
    expect(bubbles()).toEqual(["Welcome back"]);
  });

  it("follows new messages inside the message list without moving the page", async () => {
    const reply = held();
    const height = vi.spyOn(Element.prototype, "scrollHeight", "get").mockReturnValue(900);
    const page = vi.spyOn(Element.prototype, "scrollIntoView");
    await mount();
    const log = document.querySelector(".chat-log")!;
    await type(box(), "hi");
    await submit(box());
    expect(log.scrollTop).toBe(900);
    height.mockReturnValue(1400);
    await reply.say((h) => h.onText("A long answer"));
    expect(log.scrollTop).toBe(1400);
    expect(page).not.toHaveBeenCalled();
    await reply.finish();
    height.mockRestore();
    page.mockRestore();
  });

  it("keeps one thread per learner, guide and room", async () => {
    const view = await mount();
    const first = vi.mocked(loadThread).mock.calls[0][1];
    expect(localStorage.getItem("whisper:thread:u1:arena:main")).toBe(first);
    view.rerender(<AgentChat agent="arena" scope="AB" />);
    await flush();
    expect(localStorage.getItem("whisper:thread:u1:arena:AB")).not.toBe(first);
    view.unmount();
    await mount();
    expect(vi.mocked(loadThread).mock.lastCall![1]).toBe(first);
  });

  it("streams a reply, showing what the guide is doing", async () => {
    const reply = held();
    await mount({ context: "[ctx]" });
    await click("Give me a Misconception Detective case.");
    expect(vi.mocked(streamAgent).mock.calls[0].slice(0, 3)).toEqual([
      "arena", "[ctx]\n\nGive me a Misconception Detective case.", { thread: expect.any(String), resource: "u1" },
    ]);
    expect(body()).toContain("⋯ thinking");
    expect(button("New chat").disabled).toBe(true);
    await reply.say((h) => h.onTool!("getLeaderboard"));
    expect(body()).toContain("⋯ reading leaderboards");
    await reply.say((h) => h.onTool!("makeNewThing"));
    expect(body()).toContain("⋯ make new thing");
    await type(box(), "more");
    await submit(box());
    expect(streamAgent).toHaveBeenCalledTimes(1);
    await reply.say((h) => h.onText("Hello "));
    await reply.say((h) => h.onText("there"));
    await reply.finish();
    expect(bubbles()).toEqual(["Give me a Misconception Detective case.", "Hello there"]);
    expect(button("Send").disabled).toBe(false);
    await submit(box());
    expect(vi.mocked(streamAgent).mock.lastCall![1]).toBe("more");
    expect(box().value).toBe("");
    await reply.finish();
    expect(bubbles()).toEqual(["Give me a Misconception Detective case.", "Hello there", "more"]);
  });

  it("sends on Enter but not Shift+Enter or for blank messages", async () => {
    await mount({ compact: true });
    expect(box().rows).toBe(1);
    await type(box(), "  ");
    await act(async () => void fireEvent.keyDown(box(), { key: "Enter" }));
    await type(box(), "hi");
    await act(async () => void fireEvent.keyDown(box(), { key: "Enter", shiftKey: true }));
    await act(async () => void fireEvent.keyDown(box(), { key: "a" }));
    expect(streamAgent).not.toHaveBeenCalled();
    await act(async () => void fireEvent.keyDown(box(), { key: "Enter" }));
    expect(streamAgent).toHaveBeenCalledTimes(1);
  });

  it("can be stopped", async () => {
    const reply = held();
    await mount();
    await type(box(), "hi");
    await submit(box());
    const signal = vi.mocked(streamAgent).mock.calls[0][4]!;
    await click("Stop");
    expect(signal.aborted).toBe(true);
    await reply.break(new DOMException("stopped", "AbortError"));
    expect(screen.queryByRole("alert")).toBeNull();
    expect(bubbles()).toEqual(["hi"]);
  });

  it.each([
    [new TypeError("Failed to fetch"), "Can't reach the Mastra server. Is `npm run dev` running in mastra/?"],
    [new Error("Quota"), "Quota"],
    ["odd", "odd"],
  ])("explains a failed reply (%s)", async (error, shown) => {
    vi.mocked(streamAgent).mockRejectedValue(error);
    await mount();
    await type(box(), "hi");
    await submit(box());
    expect(screen.getByRole("alert").textContent).toContain(shown);
    await click("Dismiss");
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it.each([[true, "Approve"], [false, "Decline"]])("asks before a risky action (%s)", async (yes, label) => {
    const reply = held();
    await mount();
    await type(box(), "delete it");
    await submit(box());
    const approval = { runId: "r", toolCallId: "c", toolName: "deleteSession", args: {} };
    await reply.say((h) => h.onApproval!(approval));
    await reply.finish();
    expect(body()).toContain("deleteSession");
    expect(box().disabled).toBe(true);
    vi.mocked(answerApproval).mockImplementation(async (_a, _p, _y, h) => {
      h.onText("Done");
      h.onError!("But late");
    });
    await click(label);
    expect(vi.mocked(answerApproval).mock.calls[0].slice(0, 3)).toEqual(["arena", approval, yes]);
    expect(bubbles()).toEqual(["delete it", "Done"]);
    expect(screen.getByRole("alert").textContent).toContain("But late");
    expect(box().disabled).toBe(false);
  });

  it("starts afresh without the old approval or error", async () => {
    const reply = held();
    await mount();
    await type(box(), "delete it");
    await submit(box());
    const before = vi.mocked(loadThread).mock.calls[0][1];
    await reply.say((h) => {
      h.onApproval!({ runId: "r", toolCallId: "c", toolName: "deleteSession", args: {} });
      h.onError!("Oops");
    });
    await reply.finish();
    await click("New chat");
    await flush();
    expect(screen.queryByRole("button", { name: "Approve" })).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
    expect(vi.mocked(loadThread).mock.lastCall![1]).not.toBe(before);
    expect(bubbles()).toEqual([]);
  });

  it("works when the browser blocks storage", async () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    await mount();
    const calls = vi.mocked(loadThread).mock.calls.length;
    await click("New chat");
    await flush();
    expect(vi.mocked(loadThread).mock.calls.length).toBeGreaterThan(calls);
  });

  it("ignores a saved conversation that arrives after leaving", async () => {
    let arrive!: (m: never[]) => void;
    vi.mocked(loadThread).mockReturnValue(new Promise((r) => (arrive = r)));
    (await mount()).unmount();
    await act(async () => arrive([]));
  });

  it("formats lists, tables, headings, bold and code", async () => {
    vi.mocked(loadThread).mockResolvedValue([{
      id: "1", role: "assistant", text: [
        "## Title\nwith **bold** and `code`",
        "| a | b |\n|:--|---|\n| **c** | d |",
        "- one\n* two",
        "1. first\n2. second",
      ].join("\n\n"),
    }]);
    await mount();
    const log = document.querySelector(".bubble")!;
    expect(log.querySelector("p")!.innerHTML).toContain("<strong>bold</strong>");
    expect(log.querySelector("p code")!.textContent).toBe("code");
    expect(log.querySelector("p")!.textContent).toBe("Titlewith bold and code");
    expect([...log.querySelectorAll("th")].map((c) => c.textContent)).toEqual(["a", "b"]);
    expect([...log.querySelectorAll("td")].map((c) => c.textContent)).toEqual(["c", "d"]);
    expect([...log.querySelectorAll("ul li")].map((c) => c.textContent)).toEqual(["one", "two"]);
    expect([...log.querySelectorAll("ol li")].map((c) => c.textContent)).toEqual(["first", "second"]);
  });
});

describe("guides page", () => {
  it("switches between guides", async () => {
    const view = render(<CoachPage agent="nobody" />);
    await flush();
    expect(vi.mocked(loadThread).mock.calls[0][0]).toBe("whisper-chain-host");
    await click(/Study tutor/);
    expect(window.location.hash).toBe("#/coach/tutor");
    view.rerender(<CoachPage agent="tutor" />);
    await flush();
    expect(vi.mocked(loadThread).mock.lastCall![0]).toBe("tutor");
  });
});
