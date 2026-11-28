import { act } from "@testing-library/react";
import { useEffect, useState, type ReactNode } from "react";

const listeners = new Set<() => void>();

export const voice = {
  status: "disconnected",
  isSpeaking: false,
  message: undefined as string | undefined,
  session: null as any,
  ended: 0,
  reset() {
    Object.assign(voice, { status: "disconnected", isSpeaking: false, message: undefined, session: null, ended: 0 });
  },
  set(next: { status?: string; isSpeaking?: boolean; message?: string }) {
    act(() => {
      Object.assign(voice, next);
      listeners.forEach((f) => f());
    });
  },
};

export const elevenlabsModule = {
  ConversationProvider: ({ children }: { children: ReactNode }) => children,
  useConversation() {
    const [, setVersion] = useState(0);
    useEffect(() => {
      const f = () => setVersion((v) => v + 1);
      listeners.add(f);
      return () => void listeners.delete(f);
    }, []);
    return {
      status: voice.status,
      isSpeaking: voice.isSpeaking,
      message: voice.message,
      startSession: (options: unknown) => (voice.session = options),
      endSession: () => void voice.ended++,
    };
  },
};
