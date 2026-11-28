import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { useIdentity } from "../auth";
import { useHealth } from "../hooks/useHealth";
import type { ConsentState } from "../types";
import { Card, ErrorNote, useAction } from "./ui";

export function UserConsent({ onChange }: { onChange?: () => void }) {
  const { user } = useIdentity();
  const me = user!;
  const health = useHealth();
  const [consent, setConsent] = useState<ConsentState | null>(null);
  const { busy, error, run } = useAction();
  const required = !!health?.cloud_consent_required && !health.offline_only;

  const refresh = useCallback(async () => setConsent(await api.userConsent(me.id)), [me.id]);
  useEffect(() => {
    if (required) void run(refresh);
  }, [required, refresh, run]);

  if (!required || !health || !consent) return null;

  const providers = [...new Set([
    ...(health.socratic_voice || health.voiced_replay ? ["elevenlabs"] : []),
    ...health.ai_providers,
  ])];
  if (!providers.length) return null;

  const change = (action: () => Promise<unknown>) => run(async () => {
    await action();
    await refresh();
    onChange?.();
  });

  return (
    <Card title="Cloud use for your own practice">
      {consent.given ? (
        <div className="row wrap between">
          <p>You allow: {consent.providers.join(", ")}.</p>
          <button className="btn ghost" disabled={busy} onClick={() => change(() => api.withdrawUserConsent(me.id))}>Withdraw consent</button>
        </div>
      ) : (
        <div className="stack">
          <p className="muted">This server asks before anything leaves it. Allowing this sends your practice answers and, for voice, your microphone audio to: {providers.join(", ")}. It also covers sending class totals if you ask for an AI teaching recommendation. Without it everything stays on this server.</p>
          <button className="btn primary" disabled={busy}
            onClick={() => change(() => api.giveUserConsent(me.id, [me.name], providers))}>
            I agree
          </button>
        </div>
      )}
      <ErrorNote error={error} />
    </Card>
  );
}
