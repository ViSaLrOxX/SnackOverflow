import { useEffect, useRef } from "react";
import { socketToken, socketUrl } from "../api";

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
      const socket = new WebSocket(socketUrl(code));
      ws = socket;
      socket.onopen = () => {
        void socketToken().then((token) => token && socket.send(JSON.stringify({ token })), () => socket.close());
        retry = 0;
        if (dropped) handler.current();
        dropped = false;
      };
      socket.onmessage = (e) => {
        try {
          const { event } = JSON.parse(e.data);
          if (event === "session_updated") handler.current();
          else if (event === "error") closed = true;
        } catch {
        }
      };
      socket.onclose = () => {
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
