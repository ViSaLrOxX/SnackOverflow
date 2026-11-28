import { agentHeaders } from "./api";
import { config } from "./config";


export type AgentId = "whisper-chain-host" | "tutor" | "interviewer" | "arena";

export const AGENTS: { id: AgentId; name: string; blurb: string; starter: string }[] = [
  { id: "whisper-chain-host", name: "Session host", blurb: "Run or join a Whisper Chain by chat", starter: "Hi! I'd like to start or join a Whisper Chain." },
  { id: "tutor", name: "Study tutor", blurb: "Talk through an idea that changed in your turn", starter: "Can you help me with something I got wrong in my last chain?" },
  { id: "interviewer", name: "Fireside interviewer", blurb: "Practise technical, behavioural or viva questions", starter: "I'd like to practise an interview." },
  { id: "arena", name: "Case coach", blurb: "Detective cases, XP and leaderboards", starter: "Give me a Misconception Detective case." },
];

export interface PendingApproval {
  runId: string;
  toolCallId: string;
  toolName: string;
  args: unknown;
}

export interface StreamHandlers {
  onText: (delta: string) => void;
  onTool?: (toolName: string) => void;
  onError?: (message: string) => void;
  onApproval?: (approval: PendingApproval) => void;
}

interface Chunk {
  type: string;
  runId?: string;
  payload?: { text?: string; toolName?: string; toolCallId?: string; args?: unknown; error?: unknown };
}

async function mastraFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const res = await fetch(`${config.mastraUrl}/api${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(await agentHeaders()), ...(init.headers as Record<string, string>) },
  });
  if (!res.ok) {
    const body = (await res.json().catch(() => ({}))) as { error?: unknown; message?: unknown };
    const detail = body.error ?? body.message;
    throw new Error(typeof detail === "string" ? detail
      : res.status === 401 ? "Mastra rejected your sign-in. Check its AUTH0_DOMAIN/AUTH0_AUDIENCE."
      : `Mastra request failed (${res.status})`);
  }
  return res;
}

async function readSse(res: Response, onChunk: (c: Chunk) => void): Promise<void> {
  if (!res.body) return;
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  const flush = (event: string) => {
    const data = event.split("\n").filter((l) => l.startsWith("data:")).map((l) => l.slice(5).trimStart()).join("\n");
    if (!data || data === "[DONE]") return;
    try {
      onChunk(JSON.parse(data) as Chunk);
    } catch {
    }
  };
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer = (buffer + value).replace(/\r\n/g, "\n");
    let end: number;
    while ((end = buffer.indexOf("\n\n")) !== -1) {
      flush(buffer.slice(0, end));
      buffer = buffer.slice(end + 2);
    }
  }
  flush(buffer);
}

function dispatch(handlers: StreamHandlers) {
  return (chunk: Chunk) => {
    const p = chunk.payload;
    if (chunk.type === "text-delta" && p?.text) handlers.onText(p.text);
    else if (chunk.type === "tool-call" && p?.toolName) handlers.onTool?.(p.toolName);
    else if (chunk.type === "tool-call-approval" && chunk.runId && p?.toolCallId)
      handlers.onApproval?.({ runId: chunk.runId, toolCallId: p.toolCallId, toolName: p.toolName ?? "tool", args: p.args });
    else if (chunk.type === "error") handlers.onError?.(describeError(p?.error));
  };
}

export async function streamAgent(
  agentId: AgentId,
  message: string,
  memory: { thread: string; resource: string },
  handlers: StreamHandlers,
  signal?: AbortSignal,
): Promise<void> {
  const res = await mastraFetch(`/agents/${agentId}/stream`, {
    method: "POST",
    body: JSON.stringify({ messages: message, memory }),
    signal,
  });
  await readSse(res, dispatch(handlers));
}

export async function answerApproval(
  agentId: AgentId,
  approval: PendingApproval,
  approve: boolean,
  handlers: StreamHandlers,
): Promise<void> {
  const res = await mastraFetch(`/agents/${agentId}/${approve ? "approve" : "decline"}-tool-call`, {
    method: "POST",
    body: JSON.stringify({ runId: approval.runId, toolCallId: approval.toolCallId }),
  });
  await readSse(res, dispatch(handlers));
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
}

export async function loadThread(agentId: AgentId, threadId: string): Promise<ChatMessage[]> {
  try {
    const res = await mastraFetch(`/memory/threads/${encodeURIComponent(threadId)}/messages?agentId=${agentId}`);
    const body = (await res.json()) as { messages?: { id: string; role: string; content?: unknown }[] };
    return (body.messages ?? []).flatMap((m): ChatMessage[] => {
      if (m.role !== "user" && m.role !== "assistant") return [];
      const text = messageText(m.content).trim();
      return text ? [{ id: m.id, role: m.role, text }] : [];
    });
  } catch {
    return [];
  }
}

function messageText(content: unknown): string {
  if (typeof content === "string") return content;
  if (!content || typeof content !== "object") return "";
  const c = content as { parts?: { type: string; text?: string }[]; content?: string };
  if (Array.isArray(c.parts)) return c.parts.filter((p) => p.type === "text" && p.text).map((p) => p.text).join("");
  return typeof c.content === "string" ? c.content : "";
}

function describeError(err: unknown): string {
  if (typeof err === "string") return err;
  if (err && typeof err === "object" && "message" in err) return String((err as { message: unknown }).message);
  return "The agent hit an error.";
}
