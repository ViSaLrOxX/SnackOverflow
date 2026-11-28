import { afterEach, describe, expect, it, vi } from "vitest";
import { setTokenGetter } from "../src/api";
import { answerApproval, loadThread, streamAgent, type StreamHandlers } from "../src/mastra";

afterEach(() => setTokenGetter(async () => null));

function serve(response: () => Response) {
  const calls: { url: string; init: RequestInit }[] = [];
  vi.stubGlobal("fetch", async (url: string, init: RequestInit) => {
    calls.push({ url, init });
    return response();
  });
  return calls;
}

const stream = (...parts: string[]) => () => new Response(new ReadableStream({
  start(c) {
    for (const part of parts) c.enqueue(new TextEncoder().encode(part));
    c.close();
  },
}));

const event = (chunk: object) => `data: ${JSON.stringify(chunk)}\n\n`;
const text = (t: string) => event({ type: "text-delta", payload: { text: t } });

function recorder() {
  const seen: unknown[][] = [];
  const handlers: StreamHandlers = {
    onText: (d) => seen.push(["text", d]),
    onTool: (n) => seen.push(["tool", n]),
    onError: (m) => seen.push(["error", m]),
    onApproval: (a) => seen.push(["approval", a]),
  };
  return { seen, handlers };
}

const memory = { thread: "t", resource: "r" };

describe("streaming", () => {
  it("sends the message with the sign-in token and reports every kind of event", async () => {
    setTokenGetter(async () => "tok");
    const calls = serve(stream(
      text("Hel"), text("lo"),
      event({ type: "tool-call", payload: { toolName: "join" } }),
      event({ type: "tool-call-approval", runId: "run", payload: { toolCallId: "c1", toolName: "delete", args: { a: 1 } } }),
      event({ type: "tool-call-approval", runId: "run", payload: { toolCallId: "c2" } }),
      event({ type: "error", payload: { error: "plain" } }),
      event({ type: "error", payload: { error: { message: "object" } } }),
      event({ type: "error", payload: { error: 7 } }),
      event({ type: "error" }),
      event({ type: "text-delta", payload: {} }),
      event({ type: "tool-call", payload: {} }),
      event({ type: "tool-call-approval", payload: { toolCallId: "c3" } }),
      event({ type: "tool-call-approval", runId: "run" }),
      event({ type: "finish" }),
      ": ping\n\n", "data: [DONE]\n\n", "data: {broken\n\n",
      'data: {"type":"text-delta",\ndata: "payload":{"text":"!"}}',
    ));
    const { seen, handlers } = recorder();
    await streamAgent("tutor", "hi", memory, handlers);
    expect(calls[0].url).toBe("http://localhost:4111/api/agents/tutor/stream");
    expect(calls[0].init.headers).toEqual({ "Content-Type": "application/json", Authorization: "Bearer tok" });
    expect(JSON.parse(calls[0].init.body as string)).toEqual({ messages: "hi", memory });
    expect(seen).toEqual([
      ["text", "Hel"], ["text", "lo"], ["tool", "join"],
      ["approval", { runId: "run", toolCallId: "c1", toolName: "delete", args: { a: 1 } }],
      ["approval", { runId: "run", toolCallId: "c2", toolName: "tool", args: undefined }],
      ["error", "plain"], ["error", "object"], ["error", "The agent hit an error."], ["error", "The agent hit an error."],
      ["text", "!"],
    ]);
  });

  it("handles events and Windows line endings split across network chunks", async () => {
    const wire = (text("one") + text("two")).replace(/\n/g, "\r\n");
    for (let cut = 1; cut < wire.length; cut++) {
      serve(stream(wire.slice(0, cut), wire.slice(cut)));
      const { seen, handlers } = recorder();
      await streamAgent("tutor", "hi", memory, handlers);
      expect(seen).toEqual([["text", "one"], ["text", "two"]]);
    }
  });

  it("works when only text is wanted", async () => {
    serve(stream(
      event({ type: "tool-call", payload: { toolName: "x" } }),
      event({ type: "tool-call-approval", runId: "r", payload: { toolCallId: "c" } }),
      event({ type: "error" }), text("ok"),
    ));
    const out: string[] = [];
    await streamAgent("arena", "hi", memory, { onText: (t) => out.push(t) });
    expect(out).toEqual(["ok"]);
  });

  it("does nothing for an empty reply", async () => {
    serve(() => new Response(null));
    const { seen, handlers } = recorder();
    await streamAgent("arena", "hi", memory, handlers);
    expect(seen).toEqual([]);
  });

  it.each([[true, "approve"], [false, "decline"]])("answers an approval (%s)", async (yes, verb) => {
    const calls = serve(stream(text("done")));
    const { seen, handlers } = recorder();
    await answerApproval("arena", { runId: "r", toolCallId: "c", toolName: "t", args: {} }, yes, handlers);
    expect(calls[0].url).toBe(`http://localhost:4111/api/agents/arena/${verb}-tool-call`);
    expect(JSON.parse(calls[0].init.body as string)).toEqual({ runId: "r", toolCallId: "c" });
    expect(seen).toEqual([["text", "done"]]);
  });

  it.each([
    [400, '{"error":"bad thing"}', "bad thing"],
    [400, '{"message":"other thing"}', "other thing"],
    [401, "{}", "Mastra rejected your sign-in. Check its AUTH0_DOMAIN/AUTH0_AUDIENCE."],
    [500, "<html>", "Mastra request failed (500)"],
    [500, '{"error":{"code":1}}', "Mastra request failed (500)"],
  ])("explains a %i failure", async (status, body, message) => {
    serve(() => new Response(body, { status }));
    await expect(streamAgent("tutor", "hi", memory, { onText: () => {} })).rejects.toThrow(message);
  });
});

describe("saved threads", () => {
  it("keeps what the learner and the guide said", async () => {
    const calls = serve(() => Response.json({
      messages: [
        { id: "1", role: "user", content: "plain" },
        { id: "2", role: "assistant", content: { parts: [{ type: "text", text: "from " }, { type: "tool" }, { type: "text", text: "parts" }] } },
        { id: "3", role: "assistant", content: { content: "nested" } },
        { id: "4", role: "system", content: "hidden" },
        { id: "5", role: "user", content: { other: 1 } },
        { id: "6", role: "user", content: 7 },
        { id: "7", role: "user" },
      ],
    }));
    expect(await loadThread("tutor", "a/b")).toEqual([
      { id: "1", role: "user", text: "plain" },
      { id: "2", role: "assistant", text: "from parts" },
      { id: "3", role: "assistant", text: "nested" },
    ]);
    expect(calls[0].url).toBe("http://localhost:4111/api/memory/threads/a%2Fb/messages?agentId=tutor");
  });

  it("starts empty when there is nothing or the server fails", async () => {
    serve(() => Response.json({}));
    expect(await loadThread("tutor", "t")).toEqual([]);
    serve(() => new Response("{}", { status: 404 }));
    expect(await loadThread("tutor", "t")).toEqual([]);
  });
});
