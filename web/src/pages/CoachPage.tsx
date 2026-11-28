import { AgentChat } from "../components/AgentChat";
import { go } from "../hooks/useRoute";
import { AGENTS, type AgentId } from "../mastra";

export function CoachPage({ agent }: { agent?: string }) {
  const current = (AGENTS.find((a) => a.id === agent)?.id ?? "whisper-chain-host") as AgentId;
  return (
    <div className="coach">
      <nav className="coach-list" aria-label="Agents">
        {AGENTS.map((a) => (
          <button key={a.id} className={`coach-item ${a.id === current ? "on" : ""}`} onClick={() => go(`#/coach/${a.id}`)}>
            <strong>{a.name}</strong>
            <span className="muted small">{a.blurb}</span>
          </button>
        ))}
        <p className="muted small">Your study assistants are Mastra agents. They act as you, using your sign-in, and see only what the backend shows you.</p>
      </nav>
      <AgentChat key={current} agent={current} />
    </div>
  );
}
