type AskReply = { reply?: string; engine?: string; via?: string; note?: string; error?: string };

const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
let sessionId = "";

async function api(method: string, url: string, body?: unknown) {
  const r = await fetch(url, {
    method,
    headers: body === undefined ? {} : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  return { status: r.status, json: await r.json() };
}

$("sample").onclick = async () => {
  const r = await api("POST", "/api/sample");
  sessionId = r.json.id;
  $("session").textContent = "Session " + sessionId;
};

$("ask").onclick = async () => {
  const out = $("out");
  out.hidden = false;
  if (!sessionId) {
    out.textContent = "Load the example first.";
    return;
  }
  const names = $<HTMLInputElement>("names").value.split(",").map((s) => s.trim()).filter(Boolean);
  const on = $<HTMLInputElement>("consent").checked;
  const saved = await api("POST", `/api/sessions/${sessionId}/consent`, { names, gemini: on });
  if (saved.status !== 200) {
    out.textContent = (saved.json as AskReply).error || "The consent choice could not be saved";
    return;
  }
  const r = await api("POST", "/agents/facilitator", { session_id: sessionId, question: $<HTMLTextAreaElement>("q").value });
  const j = r.json as AskReply;
  out.textContent = j.reply ? `${j.reply} (${j.engine}${j.note ? ", " + j.note : ""})` : j.error || "Something went wrong";
};
document.body.dataset.ready = "1";
