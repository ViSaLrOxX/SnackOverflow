# Whisper Chain: running build notes

A telephone game for engineering ideas. A lecturer records a short explanation, four people pass it on one at a time, and the tool shows which key points survived and where the meaning first changed.

It runs on a laptop with Python 3.10 or newer and nothing to install.

    python3 -m whisperchain serve
    open http://127.0.0.1:8470

The "Load the heat pump example" button fills in a topic, three checked key points and a ready-made chain of five transcripts, so you can see the timeline before recording anything.

## What is new in version 4.1

- Interview coach, boss master and duel coach agents on Mastra (`mastra/src/mastra/agents/arena.ts`), with routes `POST /agents/interview|boss|duel`. New Python routes: `GET /api/arena/consent/<kind>/<id>` and `POST /api/arena/mastra-log` (logs `mastra-gemini` only with that activity consent).

## What is new in version 4

- `mastra/`: a TypeScript layer on Mastra with a facilitator agent and a `get-trace` tool, a consent-checking server and a TypeScript page. See README.md. New Python route: `POST /api/sessions/<id>/egress` lets the agent layer write `mastra-gemini` entries to the data log, and only after Gemini consent.

## What is new in version 3.3

- Groq and Cloudflare Workers AI are text providers next to Gemini and OpenRouter, behind the same consent, data log and offline fallback. They handle the chain comparison, challenge and question answers, and (when ticked in the Arena tab) interview feedback, duel coaching, boss follow-ups and translation checks. Each one has its own consent tick in a session. `WHISPER_LLM` picks the first choice.
- Cohere embeddings give the offline comparison a paraphrase check. When ticked, key points and transcript sentences are sent to Cohere. A point rated lost or weakened is upgraded to survived only if a sentence scores 0.8 or more cosine similarity (`WHISPER_COHERE_THRESHOLD`) and the word rules found no negation or known wrong phrase. The threshold was set from one example and embeddings do not read negation reliably, so treat upgrades as a hint. Upgraded steps carry `paraphrase: true`.
- ElevenLabs Scribe is a second transcription option next to Gemini, with its own consent tick. The Transcribe button uses whichever of the two is ticked.
- Gemini defaults moved to gemini-3.1-flash-lite with gemini-3-flash-preview as fallback, because the 2.5 models are closed to new keys.
- Requests carry a plain User-Agent so providers behind Cloudflare do not reject them.

## What is new in version 3.2

- Interview feedback, duel coaching, boss follow-ups and translation checks can use Gemini when consent is ticked for that activity (consent names are required) and a key is set. Prompts treat answers as data, each call is logged (`GET /api/arena/egress/<id>`), and a failed or unusable reply falls back to the offline rules with a note. Fake Gemini only. OpenRouter is deliberately not wired into these.
- Duel coaching sends each player's own explanation only, never the other player's.
- Concurrency tests for rooms: simultaneous joins never share a seat, and a full chain works through the host's network address.
- The Arena tab has a cloud consent box and shows which engine scored an answer.

## What is new in version 3.1

- The Arena tab and the pillars in README.md: rooms, doppelganger seats, reverse whisper, duels, interviews with pressure mode, multilingual checks, XP, streaks, badges, leaderboards, boss battles and the detective challenge. Logic is in `whisperchain/arena.py`.
- OpenRouter as a text provider next to Gemini. It handles the chain comparison and answers to challenges and questions, not audio transcription. It has its own consent tick and shows in the data log. `WHISPER_LLM=openrouter` makes it the first choice when both keys exist.
- The hackathon OpenRouter key reaches five models (GPT-6.1 terra, GPT-6 luna, Claude Sonnet 5.5, Claude Haiku 5.5 and DeepSeek v4.1 flash) with a small spend cap. The model is a setting, `WHISPER_OPENROUTER_MODEL`, defaulting to deepseek/deepseek-v4.1-flash. A side-by-side on the chain comparison, a challenge answer, interview feedback and a boss follow-up is in the delivery notes, not a decision.

## What is new in version 3

The page now has three tabs: Record, Reveal and Repair.

- Try the demo opens a ready-made chain of four voices with a voiced debrief, so you can see the whole flow without a mic. The voices are synthetic speech made for the demo, not real recordings. Nothing leaves the machine.
- Every finding has a "Play from" link that jumps into the recording near where the words changed. The position is estimated from where the phrase sits in the transcript and the clip length, so it is close, not exact.
- The first-change banner has a "Hear the change" link and quotes the sentence involved. Offline, the quote only exists when a known wrong phrase matched. Gemini is asked to supply it.
- The findings list filters by All, Survived, Changed, Dropped and Unclear.
- Each voice has a card with a verdict badge, the exact quote and a one-line explanation that expands.
- Setup takes a concept, one to five key points of up to 200 characters each, and recording instructions (one laptop, others step out or wear headphones).
- The Repair tab holds the finding under discussion, the debrief transcript, a group explanation you can save, and a question box for the voice guide, typed or by mic. Without consent the guide answers from the local evidence; with consent Gemini answers and the call is logged.

## What is new in version 2

- Rounds of 3, 4 or 5 students, picked before the chain starts.
- A live two-way voice facilitator on ElevenLabs Agents. `python3 -m whisperchain setup-agent` creates it ahead of time, with its five browser actions (play a recording, point at a change, note a challenge, read the trace, check a repair). It is created private, with voice recording off. Without that step the first click creates it.
- Group verdicts. Overrule a cell with a status of your own and undo it later. The first change is recomputed. A challenge raised by the facilitator stays pending until the group applies it on screen.
- A test question and expected answer for each change when Gemini wrote the analysis. The answer stays hidden until you ask.
- A point the lecturer's own recording did not carry is marked as such in the offline comparison, and no student is blamed for it.
- `DEMO.md`, a six-minute script where the judges are the chain.

## How a session goes

1. Write the topic and the lecturer's checked key points, one per line. After a bar you can list known mistakes: `A heat pump moves heat from a cold place to a warm place | wrong: creates heat, makes heat`.
2. Record the chain. Each card has a record button and a transcript box. Screen-free mode shows one big button, plays the previous recording for the next person, and moves on by itself, so nobody has to look at the page.
3. Compare. The timeline has one row per key point and one column per person. Each cell is kept, weaker, lost or wrong. The outlined cell is where that point first changed.
4. Replay and challenge. Click a cell to read the transcript and the finding, replay the recording, and hear the voiced debrief: "Here, 'moves heat' became 'makes heat'. Let's test the difference." Anyone can challenge a reading, by typing or speaking. The point is then marked disputed until the group settles it.
5. Repair. The group writes the explanation it now agrees on and sees which key points are back.

Nothing is ranked or scored per person. The timeline is about the idea, not the people.

## Offline and cloud use

Recordings are stored in `data/` on the laptop and never leave it by themselves. The offline comparison works without any key: it matches the key words of each point against each transcript, flags a point as wrong when a listed mistake appears or a key word is negated (including by an opening phrase such as "it is not true that", which covers the rest of its clause), and reports the first person where that happens. You type transcripts yourself in this mode.

The cloud parts are opt-in. Under "Consent for cloud use" you enter who agreed and tick what they agreed to, separately for Gemini and for ElevenLabs. Without a recorded consent for a service, the server refuses calls to it, whatever the buttons say. The Data section lists every call that was made and how many bytes were sent.

| Service | Used for | Sent |
| --- | --- | --- |
| Gemini | transcribing a recording, comparing the chain with the key points, answering a challenge | audio of one step, or transcripts and key points |
| ElevenLabs | speaking the debrief and replies | the text to be spoken |
| ElevenLabs agent | a live two-way voice session | the trace and transcripts as the opening brief, then the microphone audio for as long as the conversation is on, sent by the browser directly to ElevenLabs |

If a cloud call fails or returns something unusable, the comparison falls back to the offline one and says so. If ElevenLabs is unavailable the browser's own voice reads the text. The "Speak the challenge" button uses the browser's speech recognition, which in Chrome sends audio to Google, and the page says so next to the button.

## Settings

Set these as environment variables before starting.

    GEMINI_API_KEY             Gemini
    WHISPER_GEMINI_MODEL       default gemini-2.5-flash, change it to whatever model you have access to
    ELEVENLABS_API_KEY         ElevenLabs text to speech
    ELEVENLABS_VOICE_ID        optional voice
    ELEVENLABS_AGENT_ID        optional, use an agent you made yourself instead of the generated one
    ELEVENLABS_AGENT_LLM       model the facilitator thinks with, default gemini-2.5-flash
    WHISPER_GEMINI_FALLBACK_MODEL  optional second model tried when the first returns 404
    GEMINI_API_VERSION         default v1beta
    WHISPER_OFFLINE_ONLY=1     blocks every cloud call regardless of consent
    WHISPER_DATA               where recordings and the database go, default ./data

Options: `--host`, `--port`, `--data`.

## Tests

    python3 -m unittest discover -s tests -t .
    python3 tests/run_browser.py

The first runs the comparison and API tests, including consent enforcement, fallbacks and parallel sessions. The second drives Chrome with a fake microphone through the whole page and needs Google Chrome and Node 22.

## What is tested, and what is not

The ElevenLabs browser library in `static/vendor` is the unmodified MIT-licensed client from ElevenLabs, with its licence notices. It is the only thing that makes the live conversation work, and the facilitator conversation itself, a real microphone talking to a real agent, has not been exercised. What was tested is that the library loads from this laptop, that the page gets a link and handles a failed connection, and that each action the agent can call behaves.

Everything cloud-facing was tested against local fakes that imitate the provider endpoints. Gemini, Groq, Cohere and OpenRouter have also been called live with one cheap request each (`python3 -m whisperchain check <provider>`). ElevenLabs, Mistral and Cloudflare have not worked live, see the README for the exact errors. Expect to check the ElevenLabs voice and agent IDs on first use.

The offline comparison is word matching. It will miss a paraphrase that keeps the meaning and can miss a wrong idea that uses the same words. Treat it as a fallback and a second opinion, which is why every reading can be challenged. Transcripts from the offline path are typed, there is no local speech recognition.

Chrome's MediaRecorder is the only recording path tested. Other browsers are untested.


Optional: `pip install -r requirements-tiger.txt` adds the Postgres driver used when `TIGER_DATABASE_URL` is set. Nothing else needs installing.
