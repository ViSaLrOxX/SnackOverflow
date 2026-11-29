import { useCallback, useEffect, useRef, useState } from "react";

export type RecorderState = "idle" | "recording" | "done" | "unsupported" | "denied";

export function useRecorder(maxSeconds = 60) {
  const supported = typeof window !== "undefined" && !!navigator.mediaDevices?.getUserMedia && typeof MediaRecorder !== "undefined";
  const [state, setState] = useState<RecorderState>(supported ? "idle" : "unsupported");
  const [blob, setBlob] = useState<Blob | null>(null);
  const [url, setUrl] = useState<string | null>(null);
  const [seconds, setSeconds] = useState(0);
  const recorder = useRef<MediaRecorder | null>(null);
  const timer = useRef<number | null>(null);
  const generation = useRef(0);
  const preview = useRef<string | null>(null);

  const releasePreview = () => {
    if (preview.current) URL.revokeObjectURL(preview.current);
    preview.current = null;
  };

  const clearTimer = () => {
    if (timer.current !== null) window.clearInterval(timer.current);
    timer.current = null;
  };

  const stop = useCallback(() => {
    clearTimer();
    if (recorder.current?.state === "recording") recorder.current.stop();
  }, []);

  const start = useCallback(async () => {
    if (!supported || recorder.current?.state === "recording") return;
    const mine = ++generation.current;
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch {
      if (mine === generation.current) setState("denied");
      return;
    }
    if (mine !== generation.current) {
      stream.getTracks().forEach((t) => t.stop());
      return;
    }
    const chunks: Blob[] = [];
    const rec = new MediaRecorder(stream);
    rec.ondataavailable = (e) => e.data.size && chunks.push(e.data);
    rec.onstop = () => {
      stream.getTracks().forEach((t) => t.stop());
      if (mine !== generation.current) return;
      clearTimer();
      const b = new Blob(chunks, { type: rec.mimeType || "audio/webm" });
      releasePreview();
      preview.current = URL.createObjectURL(b);
      setBlob(b);
      setUrl(preview.current);
      setState("done");
    };
    recorder.current = rec;
    rec.start();
    setSeconds(0);
    setState("recording");
    const began = Date.now();
    timer.current = window.setInterval(() => {
      const s = Math.floor((Date.now() - began) / 1000);
      setSeconds(s);
      if (s >= maxSeconds) stop();
    }, 250);
  }, [supported, maxSeconds, stop]);

  const reset = useCallback(() => {
    generation.current++;
    stop();
    setBlob(null);
    releasePreview();
    setUrl(null);
    setSeconds(0);
    setState(supported ? "idle" : "unsupported");
  }, [stop, supported]);

  useEffect(() => () => {
    generation.current++;
    releasePreview();
    clearTimer();
    if (recorder.current?.state === "recording") recorder.current.stop();
  }, []);

  return { state, blob, url, seconds, start, stop, reset, maxSeconds };
}
