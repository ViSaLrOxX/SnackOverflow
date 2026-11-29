import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { useIdentity } from "../auth";
import {
  AGENTS, answerApproval, loadThread, streamAgent, type AgentId, type ChatMessage, type PendingApproval,
  type StreamHandlers,
} from "../mastra";
import { ErrorNote } from "./ui";

const threadKey = (userId: string, agent: AgentId, scope: string) => `whisper:thread:${userId}:${agent}:${scope}`;

function storedThread(key: string): string {
  try {
    const existing = localStorage.getItem(key);
    if (existing) return existing;
    const id = crypto.randomUUID();
    localStorage.setItem(key, id);
    return id;
  } catch {
    return crypto.randomUUID();
  }
}

const TOOL_LABELS: Record<string, string> = {
  registerUser: "checking who you are", getSession: "reading the session", getHandoff: "fetching your handoff",
  submitTurn: "submitting your turn", getKnowledgeDNA: "building the Knowledge DNA", getTutorPack: "preparing tutor notes",
  newDetectiveCase: "opening a case", answerDetectiveCase: "checking your answer", getLeaderboard: "reading leaderboards",
  getProfile: "reading your profile", getArenaSummary: "checking your Arena progress", getDailyChallenge: "fetching today's challenge",
  answerDailyChallenge: "checking your answer", startBossBattle: "summoning the boss", attackBoss: "landing your attack",
  startDuel: "setting up the duel", submitDuel: "sending your explanation",
};

export function AgentChat({ agent, scope = "main", context, compact = false }: {
  agent: AgentId; scope?: string; context?: string; compact?: boolean;
}) {
  const { user } = useIdentity();
  const meta = AGENTS.find((a) => a.id === agent)!;
  const key = threadKey(user!.id, agent, scope);
  const [thread, setThread] = useState(() => storedThread(key));
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [activity, setActivity] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [approval, setApproval] = useState<PendingApproval | null>(null);
  const [loading, setLoading] = useState(true);
  const abort = useRef<AbortController | null>(null);
  const log = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setThread(storedThread(key));
  }, [key]);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setMessages([]);
    loadThread(agent, thread).then((m) => {
      if (!cancelled) {
        setMessages(m);
        setLoading(false);
      }
    });
    return () => {
      cancelled = true;
      abort.current?.abort();
    };
  }, [agent, thread]);

  useEffect(() => {
    const list = log.current!;
    list.scrollTop = list.scrollHeight;
  }, [messages, activity]);

  const handlers = useCallback((replyId: string): StreamHandlers => ({
    onText: (delta) => {
      setActivity(null);
      setMessages((ms) => ms.map((m) => (m.id === replyId ? { ...m, text: m.text + delta } : m)));
    },
    onTool: (name) => setActivity(TOOL_LABELS[name] ?? name.replace(/([A-Z])/g, " $1").toLowerCase()),
    onError: (msg) => setError(msg),
    onApproval: (a) => setApproval(a),
  }), []);

  const runStream = async (replyId: string, fn: (h: StreamHandlers) => Promise<void>) => {
    setBusy(true);
    setError(null);
    setMessages((ms) => [...ms, { id: replyId, role: "assistant", text: "" }]);
    try {
      await fn(handlers(replyId));
    } catch (e) {
      if (!(e instanceof DOMException && e.name === "AbortError")) {
        setError(e instanceof Error && /fetch|network/i.test(e.message)
          ? "Can't reach the Mastra server. Is `npm run dev` running in mastra/?"
          : e instanceof Error ? e.message : String(e));
      }
    } finally {
      setBusy(false);
      setActivity(null);
      setMessages((ms) => ms.filter((m) => m.id !== replyId || m.text));
    }
  };

  const send = async (text: string) => {
    const content = text.trim();
    if (!content || busy || loading) return;
    setDraft("");
    const first = messages.length === 0;
    const outgoing = first && context ? `${context}\n\n${content}` : content;
    setMessages((ms) => [...ms, { id: crypto.randomUUID(), role: "user", text: content }]);
    abort.current = new AbortController();
    await runStream(crypto.randomUUID(), (h) =>
      streamAgent(agent, outgoing, { thread, resource: user!.id }, h, abort.current!.signal));
  };

  const decide = async (approve: boolean) => {
    const a = approval!;
    setApproval(null);
    await runStream(crypto.randomUUID(), (h) => answerApproval(agent, a, approve, h));
  };

  const newChat = () => {
    abort.current?.abort();
    setApproval(null);
    setError(null);
    const id = crypto.randomUUID();
    try {
      localStorage.setItem(key, id);
    } catch {
    }
    setThread(id);
  };

  const submit = (e: FormEvent) => {
    e.preventDefault();
    void send(draft);
  };

  return (
    <div className={`chat ${compact ? "chat-compact" : ""}`}>
      <div className="chat-head">
        <div>
          <strong>{meta.name}</strong> <span className="muted small">· Mastra assistant</span>
        </div>
        <button className="link small" onClick={newChat} disabled={busy}>New chat</button>
      </div>
      <div className="chat-log" aria-live="polite" ref={log}>
        {loading ? (
          <p className="muted small">Loading conversation…</p>
        ) : messages.length === 0 ? (
          <div className="chat-empty">
            <p className="muted">{meta.blurb}.</p>
            <button className="btn ghost" onClick={() => send(meta.starter)}>{meta.starter}</button>
          </div>
        ) : (
          messages.map((m) => (
            <div key={m.id} className={`bubble ${m.role}`}>
              <Markdownish text={m.text} />
            </div>
          ))
        )}
        {activity && <div className="activity muted small">⋯ {activity}</div>}
        {busy && !activity && messages.at(-1)?.text === "" && <div className="activity muted small">⋯ thinking</div>}
        {approval && (
          <div className="approval">
            <p>
              The agent wants to run <code>{approval.toolName}</code>. This can't be undone.
            </p>
            <div className="row">
              <button className="btn danger" onClick={() => decide(true)}>Approve</button>
              <button className="btn ghost" onClick={() => decide(false)}>Decline</button>
            </div>
          </div>
        )}
      </div>
      <ErrorNote error={error} onDismiss={() => setError(null)} />
      <form className="chat-input" onSubmit={submit}>
        <textarea
          value={draft}
          rows={compact ? 1 : 2}
          placeholder={`Message ${meta.name}…`}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              void send(draft);
            }
          }}
          disabled={!!approval}
        />
        {busy ? (
          <button type="button" className="btn ghost" onClick={() => abort.current?.abort()}>Stop</button>
        ) : (
          <button className="btn primary" disabled={!draft.trim() || !!approval || loading}>Send</button>
        )}
      </form>
    </div>
  );
}

function Markdownish({ text }: { text: string }) {
  const blocks = text.split(/\n{2,}/);
  return (
    <>
      {blocks.map((block, i) => {
        const lines = block.split("\n");
        if (lines.length > 1 && lines.every((l) => l.trim().startsWith("|"))) {
          const rows = lines.filter((l) => !/^\s*\|?\s*:?-{2,}/.test(l)).map((l) =>
            l.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim()));
          return (
            <div className="md-table" key={i}>
              <table>
                <tbody>
                  {rows.map((r, ri) => (
                    <tr key={ri}>{r.map((c, ci) => (ri === 0 ? <th key={ci}>{inline(c)}</th> : <td key={ci}>{inline(c)}</td>))}</tr>
                  ))}
                </tbody>
              </table>
            </div>
          );
        }
        if (lines.every((l) => /^\s*([-*]|\d+\.)\s/.test(l))) {
          const ordered = /^\s*\d+\./.test(lines[0]);
          const items = lines.map((l, li) => <li key={li}>{inline(l.replace(/^\s*([-*]|\d+\.)\s/, ""))}</li>);
          return ordered ? <ol key={i}>{items}</ol> : <ul key={i}>{items}</ul>;
        }
        return (
          <p key={i}>
            {lines.map((l, li) => (
              <span key={li}>
                {li > 0 && <br />}
                {inline(l.replace(/^#+\s*/, ""))}
              </span>
            ))}
          </p>
        );
      })}
    </>
  );
}

function inline(s: string) {
  return s.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).map((part, i) =>
    part.startsWith("**") && part.endsWith("**") ? <strong key={i}>{part.slice(2, -2)}</strong>
      : part.startsWith("`") && part.endsWith("`") ? <code key={i}>{part.slice(1, -1)}</code>
      : part);
}
