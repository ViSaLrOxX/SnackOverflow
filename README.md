# Whisper Chain: find where understanding gets lost

A voice-first, gamified learning platform. A lecturer records a short explanation and approves its key
points. An AI participant opens the chain by wrapping the idea in jargon, then students pass it along, each
hearing only the most recent turn that kept every key point. The backend transcribes every turn and builds a
**Knowledge DNA** showing how each key point survives each link (retained, partial, omitted or distorted),
and where it first changed. It then narrates a voiced replay of those changes, checks the group's repair, and
turns each learner's gaps into detective cases in the **Arena**. A Socratic **Tutor** works through an idea by
typing or by voice, and lecturers see which ideas drift across their chains.

What changed in the latest bug-fix pass is listed in [CHANGELOG.md](CHANGELOG.md).

## Run it locally

Three parts, one terminal each. Start them in this order: **backend, then Mastra, then the web app**.

| Part | Folder | Address | What it does |
|---|---|---|---|
| Backend (Python, FastAPI) | `backend/` | http://localhost:8000 | Sessions, scoring, Knowledge DNA, recordings, games, XP |
| Agent server (Mastra) | `mastra/` | http://localhost:4111 | The chat agents (session host, tutor, Arena coach) |
| Web app (React, Vite) | `web/` | http://localhost:5173 | The website you open in the browser |

You need:

- **Python 3.11 or newer** (3.13 recommended): `python --version`
- **Node.js 22.13 or newer**: `node --version`
- A browser with microphone access (Chrome, Edge or Firefox) if you want to record your voice

No API keys are needed to try it. Without keys the backend runs in "off-grid mode": it uses built-in
rules instead of AI models. Only the chat agents need a model key (step 2).

### 1. Backend

Windows (PowerShell):
```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload --port 8000
```

macOS / Linux:
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

Check it works: http://localhost:8000/api/health should return `{"ok": true, ...}`. Interactive API docs are
at http://localhost:8000/docs.

Run `uvicorn` from inside `backend/`. Running `python app/main.py` breaks the relative imports.

Run one backend process only. Don't use `--workers` above 1 or set `WEB_CONCURRENCY`: see "one process" below.

### 2. Mastra (agent server)

In a second terminal:
```powershell
cd mastra
npm install
copy .env.example .env
npm run dev
```

On macOS or Linux use `cp` instead of `copy`. Mastra Studio runs at http://localhost:4111 and the API at http://localhost:4111/api.

Before `npm run dev`, open `mastra/.env` and set a model for the chat agents (`provider/model`), for example:
```
MASTRA_MODEL=google/gemini-3.8-flash
GOOGLE_GENERATIVE_AI_API_KEY=your-key-here
```
OpenAI and Anthropic work too: use `openai/<model>` or `anthropic/<model>` with `OPENAI_API_KEY` or `ANTHROPIC_API_KEY`. Without a key the server still starts, but chatting
with an agent shows "Could not find API key". The tools, the solo-chain workflow and the rest of the app work
without one.

### 3. Web app

In a third terminal:
```powershell
cd web
npm install
copy .env.example .env.local
npm run dev
```

On macOS or Linux use `cp` instead of `copy`. The dev server proxies /api and /ws to the backend on port 8000.

Open **http://localhost:5173**. With the Auth0 values in `.env.local` left empty, the app runs in dev mode:
you sign in with just a name. Recording needs a browser microphone; anywhere other than localhost it also
needs HTTPS.

## Trying it

1. Sign in. For a quick look, press **Load the sample chain**: a finished heat pump chain with synthetic voices.
2. Or sign in as an **Educator** and use **Set up a new chain**. You're the lecturer. Tick **Offline room** to
   keep it off cloud services.
3. Record or type a short explanation (or load it from a file), then approve the key points. To catch a specific
   misconception, write a point as `A heat pump moves heat | wrong: creates heat`.
4. The AI opener takes the first turn. Open the same session code in a second browser, or a private window, as
   another person to take the next one. Or press **Add AI turn** to fill the slots with AI students. A turn that
   is a near copy of what you heard is refused: put it in your own words.
5. When the chain finishes you get the **Knowledge DNA** report, the replay and the repair step. Question
   any finding, record a group verdict, summon a boss from the lost ideas, or download the report.
6. Open **Arena** for detective cases, the daily challenge, boss battles and duels.
7. Open **Tutor**, pick the resistor question and answer `Because the resistor consumes current.` The tutor
   replies with questions until you reach the idea yourself.

## The Arena

One page (`#/arena`) with your progress at the top: level, XP, day streak, solved cases, weekly rank, badges and
your recent games.

| Game | How it works |
|---|---|
| **Misconception Detective** | A statement with one planted error. Say what is wrong, why, and what really happens. The case comes from your latest unsolved gap or a built-in set of six, or from your own topic and correct fact (practice only, no XP). An unanswered case is waiting when you come back. **Give up** reveals the answer |
| **Daily challenge** | One statement a day for everyone. Try as often as you like; XP is paid for the first correct answer and only the first try counts towards your confidence record |
| **Boss battle** | Three built-in bosses (heat pumps, series circuits, forces) or one made from a finished chain's lost ideas. Up to 6 players, 5 shared hearts: an attack that lands nothing costs one, and at zero the boss wins and shows what was still missing. The same wording cannot be tried twice. Only players who landed a hit are rewarded |
| **Explanation duel** | Two people explain one topic: four built-in topics, or your own with up to 5 key points (the opponent is told who wrote them). Neither side sees results until both have answered |
| **Leaderboards** | Opt-in individual board, and open rooms ranked by XP per member |

Share a boss or duel with **Copy invite link**. Open games refresh themselves every few seconds. Games created
**off-grid** never call a cloud model and are hidden from the chat agents.

A correct detective answer has to deny the planted claim and state what really happens. Repeating the statement,
saying only "that is wrong" or asserting the opposite of the correct idea does not count. Without an AI key this is
judged by wording rules, which can miss a correct answer phrased unusually.

API: `GET /api/arena/catalog`, `GET /api/arena/summary?user_id=`, and the game routes under **Main flow (API)**.

### Load testing

With the backend running, from `backend/`:
```bash
python tools/arena_stress.py --url http://127.0.0.1:8000 --players 200 --in-flight 100
```
Simulated players play every game at once, including deliberate double submissions. It checks the rules (one daily
reward, daily XP caps, no more than 6 boss players, 2 duel players, hearts never below zero and so on), prints
response times and exits with an error if anything breaks. **It creates users and games, so point it at a
throwaway database** (`SQLITE_PATH=/tmp/stress.db`).

## AI Socratic tutor

Open **Tutor**, choose a built-in question (two each for Electronics, Thermodynamics and Mechanics) or your own
topic, and answer by typing or by voice. From a chain, **Guide me to it** starts the tutor on the ideas your
turn missed.

```
Tutor:  Why do you think current decreases after passing through a resistor?
You:    Because the resistor consumes current.
Tutor:  If less charge leaves the resistor than enters it, where would the remaining charge accumulate?
You:    It would accumulate inside the resistor. That doesn't make sense in a steady-state circuit.
Tutor:  Exactly. So what does the resistor actually dissipate?
You:    Energy, as heat.
Tutor:  Exactly. You worked that out yourself.
```

- The tutor asks instead of telling. The answer can be revealed only after 3 tries.
- **Without an AI key** the built-in questions use written probes and hints, and answers are marked by wording
  rules. Your own topic then also needs the correct idea, optionally as `idea | wrong: common mistake`. The
  hints for your own topic are generic.
- **With an AI key** (`INTERVIEW_PROVIDER` for the questions, `ANALYSIS_PROVIDER` for marking) the model writes
  the guiding questions and can make a question for any topic. A reply that gives an unreached idea away is
  replaced with a built-in question. The wording then differs from the example above.

### Voice conversation (ElevenLabs)

1. Set `ELEVENLABS_API_KEY` in `backend/.env`.
2. From `backend/`, run `python -m app.socratic_agent` once, then restart the backend. This creates the agent
   and its two tools and saves the ID in `backend/socratic_agent.json`. To use an agent made earlier, set
   `ELEVENLABS_SOCRATIC_AGENT_ID` instead. Add `--recreate` to build a fresh one.
3. In **Tutor**, start a question, rate your confidence (or skip), and press **Talk it through (voice)**. Allow
   the microphone.

The agent speaks the questions and sends each answer to the backend (`check_answer`), which marks it and returns
the next question, so the screen and the conversation stay in step. The agent is not sent the answers in advance
and is told never to comment on how you sound. Voice recording is turned off in its settings. With
`REQUIRE_CLOUD_CONSENT=1`, tick ElevenLabs in the consent box on the Tutor page (or on the room
page for a chain turn). Offline questions and offline rooms never connect. Each connection appears in the data
log. A single conversation question accepts at most 30 answers.

## Confidence ratings

The tutor and the Arena games (detective, daily challenge, boss, duel) ask how sure you are, from 0 to 100%,
before you answer. After marking, the two numbers are compared: confidence at least 15 points above accuracy is
overconfident, 15 or more below is underconfident, anything closer is well calibrated. Rating is optional
(**Answer without rating**). Nothing is guessed from voice, tone or typing behaviour. A duel's comparison appears
once both people have explained.

## Lecturer tools

The home page of an **Educator** account has:

- **Class dashboard** (`GET /api/dashboard`): across your finished chains, which key points drift, how often, at
  which turn and how. About ideas, never about individual students. It counts your latest 50 finished chains. The
  optional module name is saved with a chain but the dashboard does not filter by it.
- **Lecture to chain:** paste notes (or load a file) and get a finished practice chain with labelled AI students.
- **Upload check** and **named seats**: see below.

## Project layout

```
web/       React + Vite web app
  src/
    auth.tsx           Auth0 sign-in (or a labelled dev sign-in when Auth0 isn't configured)
    api.ts             typed client for the Python backend; attaches the Auth0 access token
    mastra.ts          small fetch/SSE client for Mastra
    pages/             Home (by role), Session (setup -> turns -> Knowledge DNA, replay, repair), Arena, Tutor, SignIn
    components/        recorder and consent, DNA grid, findings, detective, games, upload check, tutor, agent chat
    hooks/             routing, live session and live game polling, service status
  test/                Vitest tests for the screens, hooks and clients
mastra/    Mastra (TypeScript): agents you chat with in the app or in Mastra Studio, plus two workflows
  src/mastra/
    agents/            host.ts (Whisper Chain Host), coaches.ts (Tutor, Arena), shared.ts (rules)
    tools/             tools that call the backend (users, chain, learning, games)
    workflows/         solo-chain (a whole chain with AI participants), compare-chain (offline comparison)
    lib/backend.ts     HTTP client for the Python backend
  src/core/            TypeScript port of the offline scoring, checked against the Python results
backend/   Python FastAPI: data, scoring and the rules (agents only see what it returns)
  app/
    main.py            app setup, health, media, voice tutor URL
    config.py          env settings
    db.py              SQLAlchemy models (SQLite locally, Tiger Data/Postgres in production)
    datalog.py         offline rooms, cloud consent and the log of what left the server
    routers/           users, sessions, arena, games (daily, boss, duels), learning (Socratic tutor),
                       consent, extras (sample, lecture-to-chain, dashboard, upload check)
    services/          knowledge_dna, participants, detective, tutor, guided, confidence, xp, voice,
                       storage, heuristics, realtime, single_instance
    wc/                meaning-flip rules, translation glossary, upload check, game content, sample voices
    ai/                structured outputs routed per task
  tests/ and *_test.py  pytest tests and end-to-end scripts
  tools/arena_stress.py load test for the Arena
standalone/ Whisper Chain v4.6.1 (stdlib Python, plain JS front end), with its own tests
docs/       tests that were removed because the code they test is not in this copy
test.sh     runs every test with coverage, the web build and the type checks
```

## What's implemented

Rooms with codes, lecturer reference (audio or text), key-point extraction and approval, the AI opener,
sequential turns, speech-to-text (ElevenLabs, Gemini fallback), Knowledge DNA with first change and checked
evidence quote, voiced replay, group repair and reverse whisper, group verdicts and **Ask the tutor**, labelled AI
participants (6 styles), named seats, live voice facilitator, the Arena, the Socratic tutor, confidence ratings,
XP, streaks, badges and leaderboards, lecture notes to chain, upload check, class dashboard, turns in other
languages, offline rooms, cloud consent and a data log, Auth0 sign-in, Postgres (Tiger Data) support and a
Dockerfile.

**Not in this copy.** Earlier descriptions of this project also listed Whisper Interview, the Confidence page and
multiple-choice Quiz, scripted Socratic Lessons, module sharing, lecturer practice insights, organisations with
Stripe billing and request throttling for join codes. Their pages and API routes are not in the code, so they have
been taken out of this README. Some database tables, XP kinds and an offline interview scorer for them are still
there. The tests written for them are kept in `docs/tests-for-missing-features/`.

Not done yet: retention limits, rate limits on calls that can cost money, and restricting Mastra memory threads to
their owner (thread ids are random, but any signed-in user who knew one could read it).

## Auth0 sign-in (optional)

With Auth0 configured, one access token secures all three parts: the web app signs the user in (Universal
Login), the backend checks the token on every `/api` route and maps it to a Whisper Chain user, and Mastra
checks it too (`@mastra/auth-auth0`). The agents' tools forward that same token to the backend, so an agent can
only ever act as, and see what is visible to, the person chatting with it.

1. Create a free tenant at auth0.com.
2. **Applications → APIs → Create API.** Identifier e.g. `https://api.whisperchain.dev` (this is the
   *audience*), signing algorithm RS256. Turn on **Allow Offline Access**.
3. **Applications → Create Application → Single Page Application.** In its settings set Allowed Callback URLs,
   Allowed Logout URLs and Allowed Web Origins to `http://localhost:5173` (add your deployed URL later), and
   turn on **Refresh Token Rotation**.
4. Put the values in each `.env`:

| File | Settings |
|---|---|
| `web/.env.local` | `VITE_AUTH0_DOMAIN`, `VITE_AUTH0_CLIENT_ID` (from the SPA), `VITE_AUTH0_AUDIENCE` |
| `backend/.env` | `AUTH0_DOMAIN`, `AUTH0_AUDIENCE` |
| `mastra/.env` | `AUTH0_DOMAIN`, `AUTH0_AUDIENCE` |

With sign-in on, the live-update websocket needs it too (the web app sends the token as its first message, or the
browser sends the sign-in cookie), and a recording is served only to someone who may hear it: the people entitled to the
room's results, the speaker for their own turn, and the next speaker for the handoff.
The sign-in screen offers **Sign in** (keeps your current role; a new account is a student), **Join as a student** and
**Join as a lecturer**. Choosing a Join button sets the role of that account, including an existing one. Anyone signed
in can choose to be a lecturer unless `AUTH0_LECTURER_EMAILS` lists who may.

Restart all three. Without these values everything runs in dev mode: the web app shows a "dev sign-in" that
creates an unprotected local account, and the backend trusts the `user_id` it is sent. Never deploy that.

## Using it: Mastra Studio

The same agents also run in Mastra Studio (http://localhost:4111), which is handy for development. Each
person opens their own chat thread with an agent:

| Agent | What it does |
|---|---|
| **Whisper Chain Host** | Registers you, creates or joins a session. As lecturer: saves your explanation, has you approve the key points. As a student: gives you only the previous turn, submits your paraphrase word for word; comparisons stay hidden until the chain finishes (except from the lecturer). After the chain: Knowledge DNA table, voiced replay, group repair or reverse whisper |
| **Tutor** | Talks you through an idea your turn changed, one question at a time, using the tutor pack (notes, check question, YouTube links) |
| **Whisper Arena** | Detective cases (your latest gap by default; resume or give up), daily challenge, boss battles, duels, Arena progress, opt-in leaderboards |

The **solo-chain** workflow (Studio → Workflows) runs individual mode in one go: create session → reference →
key points → the AI opener and your chosen AI participants pass it along → Knowledge DNA summary.

The agents' instructions carry the rules in this README (privacy, consent, labelled AI, never ranking mistakes,
submitting learners' words unedited). The backend still enforces them: an agent can only see what the backend returns.
`delete-session` asks for approval before it runs (in Studio, and in the web app's chat).

The chat agents' conversation memory (who you are, your current session) is stored in
`mastra/src/mastra/mastra.db`.

## AI and voice providers

Every key goes in `backend/.env` and is optional. Without keys the whole flow runs on offline rules, which are
good for demos but weak on subtle paraphrases.

| Task | Default | Env |
|---|---|---|
| Key points, Knowledge DNA, replay narration, repair checks, translation | Gemini | `ANALYSIS_PROVIDER`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `GEMINI_FALLBACK_MODEL` |
| Detective, game follow-ups, tutor, AI participants | OpenAI | `INTERVIEW_PROVIDER`, `OPENAI_API_KEY`, `OPENAI_MODEL` |
| Either, as an alternative | Claude, Groq, Mistral, OpenRouter, Cloudflare | `ANTHROPIC_*`, `GROQ_*`, `MISTRAL_*`, `OPENROUTER_*`, `CLOUDFLARE_API_TOKEN` + `CLOUDFLARE_ACCOUNT_ID` |
| Paraphrase check for the offline comparison | off | `COHERE_API_KEY`, `COHERE_THRESHOLD` |
| Speech-to-text | ElevenLabs, then Gemini | `ELEVENLABS_API_KEY` |
| Socratic voice tutor | ElevenLabs | `ELEVENLABS_API_KEY`, `ELEVENLABS_SOCRATIC_AGENT_ID` (or `python -m app.socratic_agent`) |
| Voiced replay, tutor agent on results | ElevenLabs | `ELEVENLABS_API_KEY`, `ELEVENLABS_AGENT_ID`, `ELEVENLABS_VOICE_ID` |

If the preferred provider has no key or fails, the next configured one is tried, then the offline rules.
Set the model variables to models your keys can use, and check a key with one tiny call:

```bash
python -m app.check gemini
python -m app.check storage
```

Live status of these integrations: in earlier Whisper Chain testing Gemini, Groq, Cohere and OpenRouter
answered, while Mistral, ElevenLabs speech and Cloudflare were refused by the accounts used. No live calls have
been made from this combined code, so check your keys before a demo.

`WHISPER_OFFLINE_ONLY=1` (or `OFFLINE_ONLY=1`) blocks every outbound AI, voice and search call from the **backend**. It does not
control Mastra, which calls its own model; leave `mastra/.env` without a key if nothing may leave the machine.

## How the offline comparison works

It matches words. On top of that it marks a point distorted when a listed wrong claim appears, when a word's
meaning is flipped ("transfers" to "creates"), or when a new "not" lands on the point. Quotes shown as evidence
are checked against the transcript. It misses heavy paraphrase and can be wrong, which is why the group can
overrule it. Translations without an AI key use a small glossary and are always flagged for review.

## Upload check

The lecturer setup and **Lecture to chain** can load `.pptx`, `.docx`, `.pdf`, text and image files (up to 25 MB). This is
copyright-risk and image screening, not a verdict. Each file ends in one of four states:

| State | Meaning | Text |
|---|---|---|
| `passed` | nothing flagged and every picture found was checked | loaded into the box |
| `flagged` | copyright notices or rights metadata, a match with a page found online (web search ticked), or a picture the model scored as not safe for work | withheld |
| `partial` | nothing flagged, but one or more pictures could not be checked (unreadable, an unsupported format, or over the limits) | loaded only if you press **Load the text anyway** |
| `unchecked` | nothing flagged, but no picture was checked, usually because the model is not installed | the same |

Overlap with an earlier upload by the same person under another file name is shown as a notice and no longer flags the
file. Only the first 30,000 characters are returned (12,000 in **Lecture to chain**), and the screen says when text was cut.
Pictures inside Word, PowerPoint and PDF files are looked at, up to 200 per file and 10 seconds of PDF extraction.
Every frame of an animated picture is scored, up to 300 extra frames and 20 seconds per file. A longer animation counts
as unchecked unless a frame is flagged first.

Text that is typed or transcribed (the lecturer's explanation, turns, repairs and lecture notes) is refused when it
carries a "copyright ... year" or "all rights reserved" notice without an open licence. That also refuses honest text
that quotes such a line. There is no classifier for unsuitable **text**, and recordings are screened only through their
transcript.

Pictures are only checked if you install the optional local model (Falconsai ViT, Apache 2.0, int8 ONNX, about 87 MB):

```bash
pip install onnxruntime numpy
python -m app.wc.fetch_nsfw
```

The command downloads one fixed revision of the model and saves it only if its SHA-256 matches the expected value.

Its limits: on a small set of author-written cases the local checks flagged all 26 that should be flagged, passed all
16 clean ones and noted all 5 light rewordings of an earlier upload, but on harder cases they missed copied text with
no notice and a heavily paraphrased upload, and wrongly flagged a lecture about copyright law and notes quoting a
licence line. The picture model has not been tried on explicit images. A pass is not legal clearance.

## Main flow (API)

| Step | Call |
|---|---|
| Create users | `POST /api/users {name, role}` → keep the `id` |
| Lecturer creates a room | `POST /api/sessions {owner_id, topic, mode, visibility, max_turns}` → `code` |
| Lecturer records the reference | `POST /api/sessions/{code}/reference` (form: `user_id`, `audio` + `consent=true`, or `text`) → suggested key points |
| Lecturer approves the key points | `PUT /api/sessions/{code}/key-points {user_id, key_points}` → chain opens |
| Next player listens | `GET /api/sessions/{code}/handoff?user_id=` → previous recording only, for whoever may speak next |
| Player records a paraphrase | `POST /api/sessions/{code}/turns` (form: `user_id`, `audio` + `consent`, or `text`) |
| Fill a slot with AI | `POST /api/sessions/{code}/ai-turns {user_id, style}` |
| Chain ends (at `max_turns`, or the owner calls `/finish`) | status → `repair` |
| Knowledge DNA | `GET /api/sessions/{code}/dna?user_id=` |
| Voiced replay | `POST /api/sessions/{code}/replay {user_id}` → text + `audio_url`, narrated once and reused until a finding changes |
| Repair | `POST /api/sessions/{code}/repairs` (form: `user_id`, `kind=group_repair|reverse_whisper`, text/audio) |
| Tutor for a turn | `POST /api/sessions/{code}/turns/{turn_id}/tutor {user_id}` |
| Live updates | `WS /ws/sessions/{code}`: `session_updated` events, then re-fetch with your `user_id` |
| Profile, XP, streak, gaps | `GET /api/users/{id}` |
| Signed-in user (Auth0) | `POST /api/me {name?, role?}`: gets or creates the user for the token |
| Sample chain / notes to chain | `POST /api/sample {user_id}`, `POST /api/lecture {user_id, title, notes, students, points}` |
| Turn in another language | add `lang=` to the turn form: `en es fr de zh hi ar bn pt ru ur` |
| Group verdict | `PUT /api/sessions/{code}/verdicts {user_id, turn_id, key_point_id, status, reason}` (`status: null` undoes) |
| Ask about a finding | `POST /api/sessions/{code}/ask {user_id, key_point_id, question}` |
| Report and data log | `GET /api/sessions/{code}/report?user_id=`, `/data-log` |
| Class dashboard | `GET /api/dashboard?user_id=` (your own finished chains) |
| Upload check | `POST /api/scan` (form: `user_id`, `file`, `web_consent`) |
| Talk to the tutor | `POST /api/practice/{id}/reply {user_id, text}`, `/reveal` |
| Voice conversation | `POST /api/practice/{id}/voice {user_id}` → signed URL and agent variables |
| Arena | `GET /api/arena/catalog`, `GET /api/arena/summary?user_id=` |
| Daily challenge | `GET /api/daily?user_id=`, `POST /api/daily/answer {user_id, text, day?}` |
| Detective | `POST /api/challenges/detective {user_id, source?: auto\|gaps\|bank, topic?, fact?}`, `GET /api/challenges/detective/open?user_id=`, `POST /api/challenges/{id}/answer {user_id, answer}`, `/skip {user_id}` |
| Boss battle | `POST /api/boss {user_id, session_code? \| boss?, offline?}`, `GET /api/boss/{id}`, `POST /api/boss/{id}/join`, `/answer {user_id, text}` |
| Duel | `POST /api/duels {user_id, preset \| topic + key_points, offline?}`, `GET /api/duels/{id}`, `POST /api/duels/{id}/submit {user_id, text}` |
| Rate a game answer | add `confidence` (0-100) to the detective, daily, boss or duel answer |
| Tutor conversation | `POST /api/practice {user_id, mode: "tutor", bank_id}` (or `topic` + `fact`, or `session_code` + `turn_id`; `offline`) |
| Rate, then talk to the tutor | `PUT /api/practice/{id}/confidence`, `POST /api/practice/{id}/reply {user_id, text}`, `/reveal`, `/voice` |
| Module name for a chain | `course` when creating, or `PUT /api/sessions/{code}/course {user_id, course}` |
| Leaderboards | `GET /api/leaderboard?scope=individual|group&days=7` (individual is opt-in: `PATCH /api/users/{id} {leaderboard_opt_in: true}`) |
| Delete a room and its recordings | `DELETE /api/sessions/{code}?user_id=` |

While a chain is running, other players' transcripts and recordings, the key points, the DNA and the replay stay
hidden. You see your own words and the handoff, but not how your turn compared, and the tutor waits too, so nobody
learns the original early. The owner sees everything. Once repair starts, the people in the room see the results; in an
open (public) room anyone with the code does.

### Who can do what in a room

You are **in** a room if you opened it, have taken a turn in it, or hold a seat in it. The server enforces this.

| Action | Who |
|---|---|
| Open a room and see its name, status and who has spoken | anyone with the code |
| Read the results of a finished room | people in the room; anyone with the code if the room is open (public) |
| Take a turn or a seat in a group or named-seat room | anyone with the code, which is how you join |
| Hear the handoff | whoever may take the next turn: not the last speaker in a group room, only the named person in a seat room |
| Take a turn in a solo room | the person who opened it |
| Add an AI turn, repair, replay, verdicts, ask about a finding, report, facilitator, boss from the chain | people in the room |
| Tutor for a turn | once the chain has finished: the speaker, or anyone in the room |
| Reference, key points, module, fill with AI, finish, consent, data log, delete | the person who opened it |

The names recorded with a room's cloud consent are returned only to the person who opened it. Deleting a room also
deletes that consent record. Agents calling the API never see offline rooms, including in the public room list and
the group leaderboard.

### Who can do what in a room

You are **in** a room if you opened it, have taken a turn in it, or hold a seat in it. The server enforces this.

| Action | Who |
|---|---|
| Open a room and see its name, status and who has spoken | anyone with the code |
| Read the results of a finished room | people in the room; anyone with the code if the room is open (public) |
| Take a turn or a seat in a group or named-seat room | anyone with the code, which is how you join |
| Hear the handoff | whoever may take the next turn: not the last speaker in a group room, only the named person in a seat room |
| Take a turn in a solo room | the person who opened it |
| Add an AI turn, repair, replay, verdicts, ask about a finding, report, facilitator, boss from the chain | people in the room |
| Tutor for a turn | once the chain has finished: the speaker, or anyone in the room |
| Reference, key points, module, fill with AI, finish, consent, data log, delete | the person who opened it |

The names recorded with a room's cloud consent are returned only to the person who opened it. Deleting a room also
deletes that consent record. Agents calling the API never see offline rooms, including in the public room list and
the group leaderboard.

## XP and badges

| Activity | XP | Counted per day |
|---|---|---|
| Whisper Chain turn that touches at least one key point | 30 | up to 5 |
| Successful knowledge repair | 50 | up to 5 |
| Group challenge completed (two or more people), or a boss beaten by two or more hitters | 100 | up to 5 |
| Boss beaten by one hitter | 60 | up to 5 |
| Daily challenge solved | 20 | once |
| Detective case solved (once per idea; not for your own facts) | 20 | up to 5 |
| Duel finished with at least one idea covered | 20 | up to 5 |
| Better than last time on the same duel topic and key points | 40 | up to 5 |
| Every 7-day streak | 150 | once |

A level is 200 XP. The group leaderboard lists open rooms where at least two people earned XP. Streak days are
counted in UTC. A per-person lock keeps awards that arrive at the same moment inside these limits (on Postgres a
database lock as well).

Badges mark the first time you earn each kind of XP. A group repair counts as a group challenge when the people who
spoke in the chain and the person repairing it add up to at least two. Named speakers sharing one screen count
separately.

## ElevenLabs tutor agent

This is the tutor on a chain's results page (the Socratic tutor above has its own agent). Create a
Conversational AI agent and put its ID in `ELEVENLABS_AGENT_ID`. Turn on authentication so only signed URLs from
`GET /api/tutor/signed-url?user_id=&code=` work. With `code` the room's consent applies and offline rooms are
refused; without it your own consent applies. The tutor endpoint returns `agent_variables` to pass as
dynamic variables: `student_name`, `topic`, `student_claim`, `correct_fact`, `misconception_summary`,
`lecture_source`.

Suggested prompt:
```
You are a warm, patient tutor helping {{student_name}} with {{topic}}.
In a study game they said: "{{student_claim}}". What changed: {{misconception_summary}}.
The lecture's key points: {{correct_fact}}. Lecture: {{lecture_source}}
Help them find the difference themselves, one short question at a time. Never shame them.
```

## Named seats, live facilitator and server-side sign-in

- **Named seats:** pick Named seats when creating a room. Each turn belongs to a named seat, taken from its own device or by passing one laptop round. Only the person in a seat, or the lecturer, can speak for it. The lecturer can fill every empty seat with AI participants. API: `POST /api/sessions/{code}/seats {user_id, name}`, `DELETE /api/sessions/{code}/seats/{index}?user_id=`, `POST /api/sessions/{code}/fill-ai {user_id}`.
- **Live voice facilitator:** run `python -m app.facilitator` once in `backend/` to create the ElevenLabs agent, or set `ELEVENLABS_FACILITATOR_AGENT_ID`. It needs `ELEVENLABS_API_KEY` and the room's cloud consent for ElevenLabs. Offline rooms and non-members are refused. API: `POST /api/sessions/{code}/facilitator {user_id}`, `GET /api/sessions/{code}/brief?user_id=`.
- **Server-side Auth0 sign-in:** set `AUTH0_DOMAIN`, `AUTH0_CLIENT_ID`, `AUTH0_CLIENT_SECRET` and `WHISPER_SESSION_SECRET` in `backend/.env`, with a Regular Web Application in Auth0 whose callback is `http://localhost:5173/auth/callback`. The session lives in an HttpOnly cookie and cross-site writes are refused.
- **Email allowlist:** set `AUTH0_ALLOWED_EMAILS=ada@example.ac.uk,bo@example.ac.uk` in `backend/.env` and `mastra/.env`. Only those accounts, with an email Auth0 has verified, get in, for cookies and bearer tokens alike.
- **Mastra compare-chain workflow:** judges every turn against every key point with the offline rules and no model call. `npm test` in `mastra/` checks the port against saved Python results.

None of these were run against real Auth0 or ElevenLabs. The tests use test keys and mocked responses.

## Voice delivery

Spoken replies are tuned to sound less like a reading machine. With an ElevenLabs key, replay and read-aloud lines are sent with voice settings: stability 0.4, similarity 0.75, style 0.3, speaker boost on, and normal speed. Change them with `ELEVENLABS_STABILITY`, `ELEVENLABS_SIMILARITY`, `ELEVENLABS_STYLE` and `ELEVENLABS_SPEED` in `backend/.env` (each between 0 and 1, speed between 0.7 and 1.2). The facilitator and the Socratic tutor use the same stability, similarity and speed, and their prompts ask for short, plain, varied spoken turns that pick up what the person just said. Changing them does not make existing agents unavailable, but the agents only pick up the new stability, similarity and speed after `python -m app.facilitator --recreate` and `python -m app.socratic_agent --recreate`.

Without a key, the browser voice is used. It prefers a natural, neural, enhanced or online voice in the right language and speaks slightly slower than the default. The standalone build has the same settings through the same variable names. The voices themselves vary by browser and device, and none of this was judged by ear in this build.

## Languages

A turn can be given in English, Spanish, French, German, Mandarin Chinese, Hindi, Standard Arabic, Bengali,
Portuguese, Russian or Urdu. Pick the language on the session page, or leave English selected and the app tries to
detect it.

- **Detection:** non-Latin scripts are recognised by their characters (a single Chinese character is enough),
  Latin-script languages by their common words. An English sentence with a name or a foreign word in it stays
  English.
- **Your pick versus detection:** if the text is clearly another language, the turn is recorded in the detected
  language with a note. When two languages fit equally well, the one you picked wins. English text under a
  non-English picker is kept as English and not translated.
- **Romanized text:** Hindi, Urdu and Bengali in Latin letters are detected from a list of common words and need at
  least three hits and a third of the words. Romanized Hindi and Urdu cannot be told apart, so they are recorded as
  Hindi unless Urdu is selected.
- **Translation:** the turn is translated to English for scoring and flagged for a person to check, and the next
  person gets the English text, not the recording. With no AI key a small built-in glossary does the translation,
  keeps words it does not know, and keeps the original wording when it knows fewer than half. The next person is
  then told it could not be translated, and **Read aloud** asks the browser for a voice in that language.
- **Limits:** detection is a word-list heuristic. A short sentence in Spanish, French, German or Portuguese typed
  without accents can be taken for English when English is selected, so pick the language for those.
- Transcripts take their reading direction from the text, so Arabic and Urdu show right to left.

`backend/language_test.py` covers detection, translation, the turn form and the handoff.

## Consent and the data log

With `REQUIRE_CLOUD_CONSENT=1`, the backend refuses to send anything to a provider until consent is recorded. On a
session page the owner enters who agreed and ticks the providers they agreed to, and can withdraw at any time.
Individual use (Arena and tutor) has the same thing at `/api/consent`, with a consent box on the Tutor page. Each
call that does leave the server is logged with the provider, a short purpose and the number of bytes, never the
content. The owner and the people in the room can read a room's log (`GET /api/sessions/{code}/data-log`), and
`GET /api/data-log` lists your own.

| Provider | What is sent |
|---|---|
| Gemini, OpenAI, Claude, OpenRouter, Groq, Mistral, Cloudflare | transcripts and key points for a comparison, or a game or tutor answer |
| Cohere | key points and transcript sentences, for the paraphrase check |
| ElevenLabs | audio to transcribe, or the text to be spoken |
| YouTube | the topic, to look for tutor videos |

`WHISPER_OFFLINE_ONLY=1` blocks all of it. Offline rooms are blocked the same way for that room. `/api/health` reports both switches.

Without `REQUIRE_CLOUD_CONSENT`, a log entry that cannot be written is only reported in the server output. With it, the
cloud call is not made: the feature falls back to its offline behaviour where it has one, and otherwise answers 503.

The backend runs as one process (the Dockerfile does), because room locks, the consent record and live updates
are held in memory. It locks `.server.lock` in `STORAGE_DIR`, and a second process using the same folder fails to
start with a message saying so. Asked for several workers, uvicorn stops altogether. The lock cannot see a copy on
another machine, or one with a different storage folder, so never point two backends at one database.

## Tests

`./test.sh` from the top folder runs everything and fails if any part drops below 100% coverage. The scripts have been
run on Linux only. On Windows, try them from Git Bash with the virtual environment active.

Set up once (Python 3.11 or newer, Node.js 22.13 or newer):
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements-dev.txt -r standalone/requirements-dev.txt
(cd web && npm ci)
(cd mastra && npm ci)
(cd standalone/mastra && npm ci)
(cd standalone/ui_tests && npm ci)
./test.sh
```

| Part | Command, from its folder | What runs | Coverage, enforced at 100% |
|---|---|---|---|
| `backend/` | `bash cov.sh` | the 12 `*_test.py` scripts and the pytest tests in `tests/` | lines and branches of `app/` |
| `web/` | `npm run coverage` | Vitest and Testing Library in jsdom | statements, branches, functions and lines of `src/` |
| `mastra/` | `npm run coverage` | Node's test runner | lines, branches and functions of `src/` |
| `standalone/` | `bash cov.sh` | `unittest` in `tests/` and `tests_extra/` | lines and branches of `whisperchain/` |
| `standalone/mastra/` | `npm run coverage` | Node's test runner | lines, branches and functions of `src/` and `web/` |
| `standalone/ui_tests/` | `npm run coverage` | Vitest in jsdom | statements, branches, functions and lines of `app.js` and `arena.js` in `standalone/whisperchain/static/` |

With `google-chrome` on the PATH, `test.sh` also runs the two browser click-throughs of the standalone build
(`standalone/tests/run_browser.py` and `standalone/mastra/test/browser.ts`). Without it they are skipped and the
script says so.

Not part of the coverage figures:
- `web/src/types.ts` holds type declarations only.
- `standalone/whisperchain/static/vendor/` is the third-party ElevenLabs browser library.
- HTML, CSS and shell scripts.
- Build and helper scripts, such as `build.mjs`, `tools/arena_stress.py` and the `make_parity.py` fixture generators.

100% coverage means every line and branch ran in a test. It does not prove every behaviour is right, and the tests
replace outside services with fakes (see **What is tested and what is not**).

## Stopping and resetting

Press `Ctrl+C` in each terminal. If a port still says it's in use, find and end the leftover process
(Windows PowerShell):
```powershell
Get-NetTCPConnection -LocalPort 5173,4111,8000 -State Listen | Select-Object LocalPort, OwningProcess
taskkill /PID <OwningProcess> /T /F
```

To reset all data, stop the backend and delete `backend/whisper.db`, `backend/storage/` and
`backend/scan_libraries/`. They're recreated on the next start.

## Troubleshooting

| Problem | Fix |
|---|---|
| Home page says "Can't reach the Whisper Chain backend" | Start the backend (step 1) on port 8000 |
| Chat says "Can't reach the Mastra server" | Start Mastra (step 2) on port 4111 |
| Chat says "Could not find API key" | Add a model key to `mastra/.env` and restart Mastra |
| Agent says a room is offline-only | Expected: use the app's own screens for that room |
| `ModuleNotFoundError` when starting the backend | Activate the virtual environment, then run `pip install -r requirements.txt` again |
| "Found another Vite dev process" or "port in use" | An old server is still running. See **Stopping and resetting** |
| "The voice tutor isn't set up" | Set `ELEVENLABS_API_KEY`, run `python -m app.socratic_agent` in `backend/`, restart |
| Voice tutor asks for consent | Tick ElevenLabs in the consent box on that page, or on the room page |
| Microphone doesn't work | Allow mic access in the browser. Anywhere other than `localhost` the site must use HTTPS |

## Deploying (Vultr and Tiger Data)

- Database: sign up for Tiger Data through MLH at https://www.mlh.com/partners/tigerdata, create a service and set
  `TIGER_DATABASE_URL` in `backend/.env` to its `postgres://` string (or set `DATABASE_URL` directly). Tables are
  created on startup, and on Tiger Data the `egress_log` and `xp_events` tables become TimescaleDB hypertables
  automatically. If the Tiger host cannot be reached the backend logs one line and runs on the local SQLite file
  instead. Check the connection with `python -m app.check` from `backend/` (the storage row reports the database,
  hypertables and write-read-delete round trip, with passwords scrubbed). SQLite stays
  the default when both variables are empty.
- Backend: build `backend/Dockerfile` on a Vultr instance (MLH has a promo code at https://www.mlh.com/partners/vultr),
  mount a volume at `/data` for recordings, set the keys and `CORS_ORIGINS`, and serve it over HTTPS, which browsers
  need for microphone access. This build was not deployed to Vultr.
- Mastra: `npm run build` in `mastra/` (outputs `.mastra/output`), then `npm start` on the same or another
  Vultr instance with `WHISPER_API_URL` pointing at the backend and the model key set. Studio is a
  developer console, so for a public demo put it behind access control.

## Settings reference

Copy `backend/.env.example` to `backend/.env`, `web/.env.example` to `web/.env.local`, and `mastra/.env.example` to `mastra/.env`. Every key is optional, and a missing one switches that feature to an offline fallback.

| Variable | Where | Meaning |
|---|---|---|
| `TIGER_DATABASE_URL` | backend | Tiger Data `postgres://` string. Tried first at startup; on failure the app falls back to the local database and `python -m app.check` says so |
| `DATABASE_URL` | backend | Empty means a local SQLite file. A Tiger Data `postgres://` string, with `sslmode=require`, also works. If the host cannot be reached the backend prints one line and uses SQLite |
| `SQLITE_PATH` | backend | Where the local SQLite file lives, default `backend/whisper.db` |
| `STORAGE_DIR` | backend | Where recordings go, default `backend/storage` |
| `ANALYSIS_PROVIDER` | backend | `gemini`, `openai`, `anthropic`, `openrouter`, `groq`, `mistral` or `cloudflare`. Key points, Knowledge DNA, replay narration, repair checks |
| `INTERVIEW_PROVIDER` | backend | Same choices. Detective, game follow-ups, tutor, AI participants |
| `*_API_KEY`, `*_MODEL` | backend | Per provider, see AI and voice providers. Defaults are the models tested live in Whisper Chain v4.6.1 |
| `CORS_ORIGINS` | backend | Allowed web origins, default `http://localhost:5173` |
| `YOUTUBE_API_KEY` | backend | YouTube Data API v3 for tutor videos, with search links as the fallback |
| `AUTH0_DOMAIN`, `AUTH0_AUDIENCE` | backend and mastra | Your tenant, for example `whisper-chain.us.auth0.com`, and the Auth0 API identifier. When both are set, every `/api` route except `/api/health` needs a valid Auth0 access token. Mastra reads the same values, requires a token for every call and forwards it to the backend so the agents act as the signed-in user |
| `WHISPER_OFFLINE_ONLY` | backend | Set to `1` (`OFFLINE_ONLY` also works) to block every cloud call, whatever consent says |
| `REQUIRE_CLOUD_CONSENT` | backend | Set to `1` so that no provider is called for a session or user until consent for it is recorded, and nothing is sent if the data log cannot be written |
| `AUTH0_ALLOWED_EMAILS` | backend and mastra | Optional. Only these verified addresses can sign in |
| `AUTH0_LECTURER_EMAILS` | backend | Optional. When set, only these verified addresses can become lecturer accounts. Accounts that are already lecturers stay so |
| `VITE_API_URL` | web | Leave empty in development, because Vite proxies `/api` and `/auth` to localhost:8000 |
| `VITE_MASTRA_URL` | web | The Mastra server, default `http://localhost:4111` |
| `VITE_AUTH0_DOMAIN`, `VITE_AUTH0_CLIENT_ID` | web | An Auth0 Single Page Application. Leave empty to run with local dev sign-in |
| `VITE_AUTH0_AUDIENCE` | web | The Auth0 API that the backend and Mastra both trust, the same value as their `AUTH0_AUDIENCE` |
| `ELEVENLABS_SOCRATIC_AGENT_ID` | backend | Optional. An existing Socratic voice agent; otherwise the one saved by `python -m app.socratic_agent` is used |
| `WHISPER_API_URL` | mastra | The Python backend, start it first, default `http://localhost:8000` |
| `MASTRA_MODEL` | mastra | `provider/model` for the conversational agents. `google/gemini-3.8-flash` needs `GOOGLE_GENERATIVE_AI_API_KEY`, `openai/gpt-6.1-sol` needs `OPENAI_API_KEY`, `anthropic/claude-opus-5.5` needs `ANTHROPIC_API_KEY` |

## Judge demo, about six minutes

The judges are the chain. You are not testing them, you are finding where an idea breaks, and they become the experiment.

Before they arrive: set a key for the provider you will use and do one full rehearsal with the real services, including one voiced replay and one conversation with the tutor agent. Keep headphones plugged in and the microphone allowed in Chrome, and have a phone hotspot ready, because venue Wi-Fi sometimes blocks the websocket the voice agent needs. The analysis and replay still work without it. Pick the number of turns to match the number of judges.

Pick a short idea where one verb carries the meaning, for example:

    A fridge moves heat from inside to outside | wrong: makes cold, creates cold, removes cold
    It needs work from the compressor to move heat the wrong way | wrong: needs no energy
    The refrigerant takes in heat as it evaporates and gives it out as it condenses

1. Hook, 20 seconds. "You are about to be the experiment. We are not scoring you. We are finding where an idea breaks."
2. Consent, 30 seconds. With `REQUIRE_CLOUD_CONSENT=1`, type the judges' names and tick the providers only if every one of them agrees. If anyone does not, leave them empty and run offline with typed transcripts.
3. Lecturer, 45 seconds. Record the explanation in about 30 seconds. Nobody sees the key points.
4. Relay, two to three minutes. Each judge hears only the recording before theirs, then explains it in their own words, and the others step back.
5. Reconnect, 15 seconds. Say it out loud: "Everything so far stayed on this laptop. With your consent we now go online."
6. Reveal, one minute. Open the Knowledge DNA and walk along the timeline one column at a time. Stop at the first change and let the judges react before you play it.
7. Debrief, one minute. Play the voiced replay. At the end of each line, let the judges argue the test question before opening the expected answer.
8. Repair, one minute. The group says a repaired version and you check it.

The pitch line: "The telephone game and peer discussion tools already exist. We trace meaning through spoken, student-to-student explanations, show the first place it moved, and help the group repair it." Do not claim it has never been done, that the AI is always right, or that the whole thing works offline. The exercise and the recordings do, the analysis and the voices do not.

If asked what happens when the AI is wrong: replay the recording and let the group decide. Is this assessing students? No scores and no ranking. What leaves the laptop? Nothing until consent is recorded, and the data log lists every call and its size.

## What is tested and what is not

- **No live service was called** while fixing and testing this copy: AI providers, ElevenLabs, Auth0, YouTube,
  Postgres/Tiger Data and Vultr are replaced by fakes in the tests. Check your keys before a demo.
- **Without an AI key, marking matches wording.** It misses paraphrases that keep the meaning and can accept a wrong
  idea that reuses the right words, in chains, the tutor and every Arena game.
- **Arena:** covered by `backend/tests/test_arena.py`, `web/test/arena.test.tsx`, a two-player run in Chrome
  (desktop, phone width and dark mode) and `tools/arena_stress.py` with up to 300 simulated players (150 requests in
  flight) against one backend process on SQLite. It has not been load tested on Postgres or on a deployed server.
- **The web app and the standalone page** are otherwise tested in jsdom with a stand-in backend. Microphone, speech
  recognition, browser voice and the ElevenLabs SDK are fakes there.
- There is no local speech recognition, so offline transcripts are typed.

**Known limits left as they are.**
- A room code is the invitation: anyone who has it can join a running group chain, which puts them in the room and
  gives them its results when it finishes. There is no invite list or way to lock a room. Boss and duel links work
  the same way.
- One person can claim several named seats, so one laptop can be passed round.
- Without Auth0 the server believes the `user_id` it is sent and serves recordings to anyone who has the address. Dev
  mode is for your own machine only.
- The `X-Whisper-Client: agent` header that keeps offline rooms from the chat agents is sent by the app's own tools. It
  is not a security boundary against a client that leaves it off.
- Locks, the consent cache and live updates are per process, so run one backend process.
- Results show the lecturer's original explanation, so someone in the room can paste it as their repair.
- Calls that can cost money (tutor, ask, replay, game marking) have no rate limit.
- Any signed-in user with a room code can listen for its live updates, which carry only the status and turn count.
- Two accounts run by one person can play both sides of a duel.

## Standalone build

`standalone/` holds Whisper Chain v4.6.1 (keyless), the stdlib-only build (Python 3.10 standard library, plain JavaScript front end, SQLite) with its own Mastra layer and tests. It is a complete second implementation of the same idea. See `standalone/README.md`, `standalone/BUILD.md`, `standalone/DEMO.md` and `standalone/TECHSTACK.md`. Run it with `python3 -m whisperchain serve` from that folder, which serves on port 8470. Its own Tiger Data store is `TIGER_DATABASE_URL` with `requirements-tiger.txt` (psycopg), and `standalone/deploy/` has its Dockerfile and Vultr notes. It has no accounts: whoever types a name is treated as that person, so run it only for people you trust. In a room chain, only a name that holds a seat can submit a reverse whisper. The Tiger Data support in the main app goes through `DATABASE_URL` and asyncpg instead, with the unreachable-host fallback and the `sslmode` handling ported from that store. Names in any language are supported, and only boss players who land a hit earn XP.

## Responsible AI notes

- Audio uploads require `consent=true`. Owners can delete a room with all its recordings.
- Transcription doubts are reported separately (`transcription_concerns`) from conceptual errors.
- Knowledge gaps are visible only on the learner's own profile. Leaderboards rank XP, never errors.
- The class dashboard counts drift per idea, never per person.
- Upload fingerprints are stored per user, as hashes, outside the folder that serves recordings.
- Model output is fallible: lecturers approve the key points, and the DNA shows the evidence quote for each judgement.
