import { useEffect, useState, type FormEvent } from "react";
import { api } from "../api";
import type { PracticeQuestion } from "../types";
import { ErrorNote, useAction } from "./ui";

export interface Choice {
  bank_id?: string;
  topic?: string;
  fact?: string;
  offline?: boolean;
}

export function QuestionPicker({ action, busy, onPick }: {
  action: string; busy: boolean; onPick: (choice: Choice) => void;
}) {
  const [questions, setQuestions] = useState<PracticeQuestion[]>([]);
  const [source, setSource] = useState<"bank" | "own">("bank");
  const [bankId, setBankId] = useState("");
  const [topic, setTopic] = useState("");
  const [fact, setFact] = useState("");
  const [offline, setOffline] = useState(false);
  const { error, run } = useAction();

  useEffect(() => {
    void run(async () => {
      const list = await api.practiceQuestions();
      setQuestions(list);
      setBankId((current) => current || list[0]?.id || "");
    });
  }, [run]);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    onPick(source === "bank"
      ? { bank_id: bankId, offline }
      : { topic: topic.trim(), fact: fact.trim() || undefined, offline });
  };

  return (
    <form className="form" onSubmit={submit}>
      <div className="seg">
        <button type="button" className={source === "bank" ? "on" : ""} onClick={() => setSource("bank")}>Built-in question</button>
        <button type="button" className={source === "own" ? "on" : ""} onClick={() => setSource("own")}>My own topic</button>
      </div>
      {source === "bank" ? (
        <label>Question
          <select value={bankId} onChange={(e) => setBankId(e.target.value)}>
            {questions.map((q) => <option key={q.id} value={q.id}>{q.topic}: {q.question}</option>)}
          </select>
        </label>
      ) : (
        <>
          <label>Topic<input value={topic} onChange={(e) => setTopic(e.target.value)} maxLength={200} placeholder="Photosynthesis" /></label>
          <label>The correct idea (needed without an AI provider; it stays hidden while you work)
            <textarea rows={2} value={fact} onChange={(e) => setFact(e.target.value)} maxLength={1000}
              placeholder="Plants release oxygen by splitting water | wrong: oxygen from carbon dioxide" />
          </label>
        </>
      )}
      <label className="check">
        <input type="checkbox" checked={offline} onChange={(e) => setOffline(e.target.checked)} />
        Offline only: mark this one on the server and send nothing to a cloud provider
      </label>
      <button className="btn primary" disabled={busy || (source === "bank" ? !bankId : !topic.trim())}>{action}</button>
      <ErrorNote error={error} />
    </form>
  );
}
