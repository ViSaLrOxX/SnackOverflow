import { useEffect } from "react";
import { useIdentity } from "./auth";
import { BrandMark } from "./components/Academic";
import { ErrorNote, Spinner } from "./components/ui";
import { useRoute } from "./hooks/useRoute";
import { ArenaPage } from "./pages/ArenaPage";
import { InsightsPage } from "./pages/InsightsPage";
import { ConfidencePage } from "./pages/ConfidencePage";
import { ClassPage } from "./pages/ClassPage";
import { CoachPage } from "./pages/CoachPage";
import { HomePage } from "./pages/HomePage";
import { InterviewPage } from "./pages/InterviewPage";
import { OrgPage } from "./pages/OrgPage";
import { SessionPage } from "./pages/SessionPage";
import { QuizPage } from "./pages/QuizPage";
import { SocraticPage } from "./pages/SocraticPage";
import { SignInPage } from "./pages/SignInPage";
import { TutorPage } from "./pages/TutorPage";

export function App() {
  const identity = useIdentity();
  const route = useRoute();
  const page = identity.status === "ready" && identity.user ? route.name : null;
  // A new page starts at the top instead of wherever the last one, or the sign-in screen, was scrolled to.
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
    ["#/confidence", "", "Confidence", route.name === "confidence"],
    ["#/interview", "", "Interview", route.name === "interview"],
    ["#/quiz", "", "Quiz", route.name === "quiz"],
    ["#/socratic", "", "Lessons", route.name === "socratic"],
    ["#/class", "", "Class", route.name === "class" || route.name === "org"],
    ...(user.role === "educator" ? [["#/insights", "", "Practice insights", route.name === "insights"] as [string, string, string, boolean]] : []),
    ["#/coach", "", "Assistants", route.name === "coach"],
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
        {route.name === "arena" && <ArenaPage key={`${route.game ?? ""}/${route.id ?? ""}`} game={route.game} id={route.id} />}
        {route.name === "quiz" && <QuizPage />}
        {route.name === "socratic" && <SocraticPage key={route.lesson ?? ""} lesson={route.lesson} />}
        {route.name === "class" && <ClassPage />}
        {route.name === "insights" && <InsightsPage />}
        {route.name === "org" && <OrgPage />}
        {route.name === "interview" && <InterviewPage />}
        {route.name === "confidence" && <ConfidencePage />}
        {route.name === "tutor" && <TutorPage key={route.id ?? ""} id={route.id} />}
        {route.name === "coach" && <CoachPage agent={route.agent} />}
      </main>
      <footer className="app-footer">Whisper Chain · Trace an idea from one student to the next</footer>
    </div>
  );
}
