import { useEffect, useRef } from "react";
import { socketUrl } from "../api";

export function useSessionSocket(code: string, onUpdate: () => void) {
  const handler = useRef(onUpdate);
  handler.current = onUpdate;

  useEffect(() => {
    let ws: WebSocket | null = null;
    let closed = false;
    let retry = 0;
    let timer: number | undefined;
    let dropped = false;

    const connect = () => {
      ws = new WebSocket(socketUrl(code));
      ws.onopen = () => {
        retry = 0;
        if (dropped) handler.current();
        dropped = false;
      };
      ws.onmessage = (e) => {
        try {
          const { event } = JSON.parse(e.data);
          if (event === "session_updated") handler.current();
          else if (event === "error") closed = true;
        } catch {
        }
      };
      ws.onclose = () => {
        if (closed) return;
        dropped = true;
        timer = window.setTimeout(connect, Math.min(10_000, 1000 * 2 ** retry++));
      };
    };
    connect();
    return () => {
      closed = true;
      window.clearTimeout(timer);
      ws?.close();
    };
  }, [code]);
}
