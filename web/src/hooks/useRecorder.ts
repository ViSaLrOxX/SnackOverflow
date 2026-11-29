import { useCallback, useEffect, useRef, useState } from "react";

export type RecorderState = "idle" | "recording" | "done" | "unsupported" | "denied";

const TRACE = 40;
const quiet = () => Array<number>(TRACE).fill(0);

export function useRecorder(maxSeconds = 60) {
  const supported = typeof window !== "undefined" && !!navigator.mediaDevices?.getUserMedia && typeof MediaRecorder !== "undefined";
  const [state, setState] = useState<RecorderState>(supported ? "idle" : "unsupported");
  const [blob, setBlob] = useState<Blob | null>(null);
  const [url, setUrl] = useState<string | null>(null);
  const [seconds, setSeconds] = useState(0);
  const [levels, setLevels] = useState<number[]>(quiet);
  const meter = useRef<{ ctx: AudioContext; timer: number } | null>(null);
  const recorder = useRef<MediaRecorder | null>(null);
  const timer = useRef<number | null>(null);
  const generation = useRef(0);

  const clearTimer = () => {
    if (timer.current !== null) window.clearInterval(timer.current);
    timer.current = null;
  };

  const stopMeter = () => {
    if (!meter.current) return;
    window.clearInterval(meter.current.timer);
    void meter.current.ctx.close().catch(() => undefined);
    meter.current = null;
  };

  // A restrained input-level trace. Optional: skipped where Web Audio is missing.
  const startMeter = (stream: MediaStream) => {
    const Ctx = typeof window !== "undefined"
      ? window.AudioContext ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext
      : undefined;
    if (!Ctx) return;
    try {
      const ctx = new Ctx();
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 512;
      ctx.createMediaStreamSource(stream).connect(analyser);
      const buf = new Uint8Array(analyser.fftSize);
      const timer = window.setInterval(() => {
        analyser.getByteTimeDomainData(buf);
        let sum = 0;
        for (const v of buf) sum += ((v - 128) / 128) ** 2;
        const rms = Math.min(1, Math.sqrt(sum / buf.length) * 3);
        setLevels((l) => [...l.slice(1), rms]);
      }, 90);
      meter.current = { ctx, timer };
    } catch {
      meter.current = null;
    }
  };

  const stop = useCallback(() => {
    clearTimer();
    stopMeter();
    if (recorder.current?.state === "recording") recorder.current.stop();
  }, []);

  const start = useCallback(async () => {
    if (!supported) return;
    const mine = ++generation.current;
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch {
      setState("denied");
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
      const b = new Blob(chunks, { type: rec.mimeType || "audio/webm" });
      setBlob(b);
      setUrl((old) => {
        if (old) URL.revokeObjectURL(old);
        return URL.createObjectURL(b);
      });
      setState("done");
    };
    recorder.current = rec;
    rec.start();
    setLevels(quiet());
    startMeter(stream);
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
    setUrl((old) => {
      if (old) URL.revokeObjectURL(old);
      return null;
    });
    setSeconds(0);
    setLevels(quiet());
    setState(supported ? "idle" : "unsupported");
  }, [stop, supported]);

  useEffect(() => () => {
    generation.current++;
    clearTimer();
    stopMeter();
    if (recorder.current?.state === "recording") recorder.current.stop();
  }, []);

  return { state, blob, url, seconds, levels, start, stop, reset, maxSeconds };
}
