export const sdk = (globalThis.__elevenlabs ||= { sessions: [], next: null });

export const Conversation = {
  startSession(options) {
    const conversation = {
      muted: [],
      ended: 0,
      setMicMuted(value) { this.muted.push(value); },
      endSession() { this.ended += 1; return Promise.reject(new Error("already closed")); },
    };
    sdk.sessions.push({ options, conversation });
    return sdk.next ? sdk.next(options, conversation) : Promise.resolve(conversation);
  },
};
