import { useEffect, useState } from "react";

export type Route =
  | { name: "home" }
  | { name: "session"; code: string }
  | { name: "arena"; game?: "boss" | "duel"; id?: string; seed?: CaseSeed }
  | { name: "tutor"; id?: string };

/** A gap to open a detective case on as soon as the Arena loads. */
export interface CaseSeed {
  topic: string;
  fact: string;
  offline: boolean;
}

export function parseRoute(hash: string): Route {
  const [path, query = ""] = hash.replace(/^#\/?/, "").split("?", 2);
  const parts = path.split("/").filter(Boolean);
  switch (parts[0]) {
    case "s":
      return parts[1] ? { name: "session", code: parts[1].toUpperCase() } : { name: "home" };
    case "arena": {
      if (parts[1] === "boss" || parts[1] === "duel") return { name: "arena", game: parts[1], id: parts[2] };
      const params = new URLSearchParams(query);
      const fact = params.get("fact");
      return fact
        ? { name: "arena", seed: { topic: params.get("topic") ?? "", fact, offline: params.get("offline") === "1" } }
        : { name: "arena" };
    }
    case "tutor":
      return { name: "tutor", id: parts[1] };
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

export const caseHash = (seed: CaseSeed) =>
  `#/arena?${new URLSearchParams({ topic: seed.topic, fact: seed.fact, ...(seed.offline ? { offline: "1" } : {}) })}`;
