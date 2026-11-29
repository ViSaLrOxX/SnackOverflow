import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api";
import { spokenUtterance, warmVoices } from "../speech";

interface Recognition {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }> & { isFinal: boolean }> }) => void) | null;
  onerror: (() => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
}

type RecognitionCtor = new () => Recognition;

function recognitionCtor(): RecognitionCtor | null {
  const w = window as unknown as { SpeechRecognition?: RecognitionCtor; webkitSpeechRecognition?: RecognitionCtor };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

export function useSpeech(userId: string, onHeard: (text: string) => void) {
  const [speaking, setSpeaking] = useState(false);
  const [listening, setListening] = useState(false);
  const [engine, setEngine] = useState<"elevenlabs" | "browser" | null>(null);
  const audio = useRef<HTMLAudioElement | null>(null);
  const recognition = useRef<Recognition | null>(null);
  const heard = useRef(onHeard);
  heard.current = onHeard;
  const turn = useRef(0);
  const canListen = typeof window !== "undefined" && recognitionCtor() !== null;
  const canSpeak = typeof window !== "undefined" && "speechSynthesis" in window;

  const stopSpeaking = useCallback(() => {
    turn.current++;
    audio.current?.pause();
    audio.current = null;
    if (canSpeak) window.speechSynthesis.cancel();
    setSpeaking(false);
  }, [canSpeak]);

  const stopListening = useCallback(() => {
    recognition.current?.stop();
    recognition.current = null;
    setListening(false);
  }, []);

  const listen = useCallback(() => {
    const Ctor = recognitionCtor();
    if (!Ctor) return;
    stopListening();
    const rec = new Ctor();
    rec.lang = navigator.language || "en-GB";
    rec.interimResults = false;
    rec.continuous = false;
    rec.onresult = (e) => {
      const text = Array.from(e.results).map((r) => r[0].transcript).join(" ").trim();
      if (text) heard.current(text);
    };
    rec.onerror = rec.onend = () => {
      if (recognition.current === rec) setListening(false);
    };
    recognition.current = rec;
    setListening(true);
    rec.start();
  }, [stopListening]);

  const speak = useCallback(async (text: string): Promise<boolean> => {
    stopSpeaking();
    const mine = turn.current;
    const url = await api.speakSocratic(userId, text).catch(() => null);
    if (mine !== turn.current) {
      if (url) URL.revokeObjectURL(url);
      return false;
    }
    if (url) {
      setEngine("elevenlabs");
      setSpeaking(true);
      const el = new Audio(url);
      audio.current = el;
      await new Promise<void>((resolve) => {
        el.onended = el.onerror = el.onpause = () => resolve();
        el.play().catch(() => resolve());
      });
      URL.revokeObjectURL(url);
      if (mine !== turn.current) return false;
      setSpeaking(false);
      return true;
    }
    if (!canSpeak) return true;
    setEngine("browser");
    setSpeaking(true);
    await new Promise<void>((resolve) => {
      const utterance = spokenUtterance(text);
      utterance.onend = utterance.onerror = () => resolve();
      window.speechSynthesis.speak(utterance);
    });
    if (mine !== turn.current) return false;
    setSpeaking(false);
    return true;
  }, [userId, canSpeak, stopSpeaking]);

  useEffect(() => {
    if (canSpeak) warmVoices();
    return () => {
      turn.current++;
      recognition.current?.stop();
      audio.current?.pause();
      if (canSpeak) window.speechSynthesis.cancel();
    };
  }, [canSpeak]);

  return { speak, stopSpeaking, listen, stopListening, speaking, listening, canListen, canSpeak, engine };
}
