import { useEffect } from "react";
import { useIdentity } from "./auth";
import { BrandMark } from "./components/Academic";
import { ErrorNote, Spinner } from "./components/ui";
import { useRoute } from "./hooks/useRoute";
import { ArenaPage } from "./pages/ArenaPage";
import { HomePage } from "./pages/HomePage";
import { SessionPage } from "./pages/SessionPage";
import { SignInPage } from "./pages/SignInPage";
import { TutorPage } from "./pages/TutorPage";

export function App() {
  const identity = useIdentity();
  const route = useRoute();
  const page = identity.status === "ready" && identity.user ? route.name : null;
  useEffect(() => {
    if (page) window.scrollTo(0, 0);
  }, [page]);

  if (identity.status === "loading") {
    return <div className="center"><Spinner label="Loading" /></div>;
  }
  if (identity.status === "error") {
    return (
      <div className="center stack narrow">
        <ErrorNote error={identity.error} />
        <button className="btn" onClick={identity.logout}>Sign out and try again</button>
      </div>
    );
  }
  if (identity.status === "signed-out" || !identity.user) return <SignInPage />;

  const user = identity.user;
  const nav: [string, string, string, boolean][] = [
    ["#/", "", "Home", route.name === "home" || route.name === "session"],
    ["#/arena", "", "Arena", route.name === "arena"],
    ["#/tutor", "", "Tutor", route.name === "tutor"],
  ];

  return (
    <div className="app">
      <header className="topbar">
        <a href="#/" className="brand">
          <BrandMark /> Whisper Chain
        </a>
        <nav>
          {nav.map(([href, , label, on]) => (
            <a key={href} href={href} className={on ? "on" : ""} aria-current={on ? "page" : undefined}>
              {label}
            </a>
          ))}
        </nav>
        <div className="who">
          <span className="small">
            {user.name}
            {identity.provider === "local" && <span className="tag">dev</span>}
          </span>
          <button className="link small" onClick={identity.logout}>Sign out</button>
        </div>
      </header>
      <main className="main">
        {route.name === "home" && <HomePage />}
        {route.name === "session" && <SessionPage key={route.code} code={route.code} />}
        {route.name === "arena" && <ArenaPage key={`${route.game ?? ""}/${route.id ?? ""}`} game={route.game} id={route.id} seed={route.seed} />}
        {route.name === "tutor" && <TutorPage key={route.id ?? ""} id={route.id} />}
      </main>
      <footer className="app-footer">Whisper Chain · Trace an idea from one student to the next</footer>
    </div>
  );
}
