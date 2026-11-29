import { useState, type FormEvent } from "react";
import { useIdentity } from "../auth";
import { BrandMark } from "../components/Academic";
import { ErrorNote, useAction } from "../components/ui";
import type { Role } from "../types";

export function SignInPage() {
  const identity = useIdentity();
  return (
    <div className="signin">
      <div className="signin-card card">
        <BrandMark size={44} />
        <p className="eyebrow">Whisper Chain</p>
        <h1>Find where an explanation changes as it is passed on.</h1>
        <p className="lede">
          An explanation travels from one student to the next. See exactly where each idea changed, then work together to put it right.
        </p>
        <ol className="how">
          <li><span><strong>The lecturer</strong> records a 30-second explanation and marks its key points.</span></li>
          <li><span><strong>Each student</strong> hears only the person before them, then passes it on.</span></li>
          <li><span><strong>The Knowledge DNA</strong> report shows where each idea first changed. Then the group repairs it.</span></li>
        </ol>
        {identity.provider !== "local" ? (
          <>
            <button className="btn primary big" onClick={() => identity.login()}>Sign in</button>
            <p>New here? Choose how you are joining.</p>
            <div className="row wrap">
              <button className="btn" onClick={() => identity.login("student")}>Join as a student</button>
              <button className="btn" onClick={() => identity.login("educator")}>Join as a lecturer</button>
            </div>
            <p className="muted small">Secure sign-in with Auth0.</p>
            <ErrorNote error={identity.error} />
          </>
        ) : (
          <DevSignIn />
        )}
      </div>
    </div>
  );
}

function DevSignIn() {
  const { devSignIn } = useIdentity();
  const [name, setName] = useState("");
  const [role, setRole] = useState<Role>("student");
  const { busy, error, run } = useAction();

  const submit = (e: FormEvent) => {
    e.preventDefault();
    void run(() => devSignIn(name.trim(), role));
  };

  return (
    <form className="form" onSubmit={submit}>
      <p className="note">
        <strong>Dev mode:</strong> Auth0 isn't configured (set <code>VITE_AUTH0_*</code> in <code>web/.env.local</code>), so this
        creates an unprotected local account.
      </p>
      <label>Your name<input value={name} onChange={(e) => setName(e.target.value)} required maxLength={80} /></label>
      <div className="seg">
        <button type="button" className={role === "student" ? "on" : ""} onClick={() => setRole("student")}>Student</button>
        <button type="button" className={role === "educator" ? "on" : ""} onClick={() => setRole("educator")}>Educator</button>
      </div>
      <button className="btn primary" disabled={busy || !name.trim()}>Join</button>
      <ErrorNote error={error} />
    </form>
  );
}
