import { useEffect, useState } from "react";

export type Route =
  | { name: "home" }
  | { name: "session"; code: string }
  | { name: "arena"; game?: "boss" | "duel"; id?: string }
  | { name: "class" }
  | { name: "org" }
  | { name: "interview" }
  | { name: "coach"; agent?: string }
  | { name: "confidence" }
  | { name: "tutor"; id?: string }
  | { name: "quiz" }
  | { name: "insights" }
  | { name: "socratic"; lesson?: string };

export function parseRoute(hash: string): Route {
  const parts = hash.replace(/^#\/?/, "").split("/").filter(Boolean);
  switch (parts[0]) {
    case "s":
      return parts[1] ? { name: "session", code: parts[1].toUpperCase() } : { name: "home" };
    case "arena":
      return parts[1] === "boss" || parts[1] === "duel"
        ? { name: "arena", game: parts[1], id: parts[2] }
        : { name: "arena" };
    case "class":
      return { name: "class" };
    case "org":
      return { name: "org" };
    case "interview":
      return { name: "interview" };
    case "insights":
      return { name: "insights" };
    case "confidence":
      return { name: "confidence" };
    case "quiz":
      return { name: "quiz" };
    case "tutor":
      return { name: "tutor", id: parts[1] };
    case "socratic":
      return { name: "socratic", lesson: parts[1] };
    case "coach":
      return { name: "coach", agent: parts[1] };
    default:
      return { name: "home" };
  }
}

export function useRoute(): Route {
  const [route, setRoute] = useState(() => parseRoute(window.location.hash));
  useEffect(() => {
    const onChange = () => setRoute(parseRoute(window.location.hash));
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return route;
}

export const go = (hash: string) => {
  window.location.hash = hash;
};
