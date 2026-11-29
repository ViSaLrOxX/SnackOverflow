import { useEffect, useState } from "react";
import { spokenUtterance, warmVoices } from "../speech";

export function ReadAloud({ text, lang, label = "Read aloud" }: { text: string; lang?: string; label?: string }) {
  const [speaking, setSpeaking] = useState(false);
  const supported = typeof window !== "undefined" && "speechSynthesis" in window;

  useEffect(() => {
    if (supported) warmVoices();
    return () => {
      if (supported) window.speechSynthesis.cancel();
    };
  }, [supported]);

  if (!supported) return null;
  const toggle = () => {
    window.speechSynthesis.cancel();
    if (speaking) return setSpeaking(false);
    const utterance = spokenUtterance(text, lang);
    utterance.onend = utterance.onerror = () => setSpeaking(false);
    setSpeaking(true);
    window.speechSynthesis.speak(utterance);
  };
  return (
    <button type="button" className="link small" onClick={toggle}>
      {speaking ? "Stop reading" : label}
    </button>
  );
}
