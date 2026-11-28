# Whisper Chain: find where understanding gets lost

A voice-first, gamified learning platform. A lecturer records a short explanation and approves its key
points. Students pass it along the chain, each hearing only the previous recording. The backend
transcribes every turn and builds a **Knowledge DNA** showing how each key point survives each link
(retained, partial, omitted or distorted), and where it first changed. It then narrates a voiced replay
of those changes, checks the group's repair, and turns each learner's gaps into detective challenges
and interview questions.

## Run it locally

Three parts, one terminal each. Start them in this order: **backend, then Mastra, then the web app**.

| Part | Folder | Address | What it does |
|---|---|---|---|
| Backend (Python, FastAPI) | `backend/` | http://localhost:8000 | Sessions, scoring, Knowledge DNA, recordings, games, XP |
| Agent server (Mastra) | `mastra/` | http://localhost:4111 | The chat agents (camp host, tutor, interviewer, ranger) |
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

### 2. Mastra (agent server)

In a second terminal:
```powershell
cd mastra
npm install
copy .env.example .env        # macOS/Linux: cp .env.example .env
npm run dev                   # Studio: http://localhost:4111   API: http://localhost:4111/api
```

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
copy .env.example .env.local  # macOS/Linux: cp .env.example .env.local
npm run dev                   # proxies /api and /ws to the backend on :8000
```

Open **http://localhost:5173**. With the Auth0 values in `.env.local` left empty, the app runs in dev mode:
you sign in with just a name. Recording needs a browser microphone; anywhere other than localhost it also
needs HTTPS.

## Trying it

1. Sign in. For a quick look, press **Load the sample chain**: a finished heat pump chain with synthetic voices.
2. Or use **Pitch a new chain**. You're the guide (lecturer). Tick **Offline room** to keep it off cloud services.
3. Record or type a short explanation (or load it from a file), then approve the key points. To catch a specific
   misconception, write a point as `A heat pump moves heat | wrong: creates heat`.
4. Open the same session code in a second browser, or a private window, as another person to take a turn.
   Or press **Add AI turn** to fill the slots with AI hikers.
5. When the chain finishes you get the **Trail log (Knowledge DNA)**, the replay and the repair step. Question
   any finding, record a group verdict, summon a boss from the lost ideas, or download the report.
6. Also try **Arena** (detective, daily challenge, boss battle, duel), **Interview**, **Class** and **Guides**.

## Project layout

```
web/       React + Vite web app: sign in with Auth0, run chains, Arena, interviews, class tools, agent chat
  src/
    auth.tsx           Auth0 sign-in (or a labelled dev sign-in when Auth0 isn't configured)
    api.ts             typed client for the Python backend; attaches the Auth0 access token
    mastra.ts          small fetch/SSE client for Mastra (no @mastra/client-js, which pulls in all of @mastra/core)
    pages/             Home, Session (setup -> turns -> Knowledge DNA, replay, repair), Arena, Interview,
                       Class (lecture-to-chain, dashboard), Coaches (agent chat)
    components/        recorder with consent, DNA grid, findings, games, upload check, tutor, agent chat
mastra/    Mastra (TypeScript): agents you chat with in the app or in Mastra Studio, plus a workflow
  src/mastra/
    index.ts           registers agents, workflow, memory storage
    agents/            host.ts (Whisper Chain Host), coaches.ts (Tutor, Interviewer, Arena), shared.ts (rules)
    tools/             one tool per backend route (users, chain, learning, games)
    workflows/solo-chain.ts   individual mode in one run: setup -> AI participants -> Knowledge DNA
    lib/backend.ts     HTTP client for the Python backend
backend/   Python FastAPI: data, scoring and the rules (agents only see what it returns)
  app/
    main.py            app setup, health, media, voice tutor URL
    config.py          env settings
    db.py              SQLAlchemy models (SQLite locally, Tiger Data/Postgres in production)
    datalog.py         offline rooms, cloud consent and the log of what left the server
    check_db.py        python -m app.check_db: which database was reached
    check.py           one-call live check of a provider key
    ai/                structured outputs routed per task, and the JSON schemas models must return
    services/          knowledge_dna, participants, interview, detective, tutor, xp, voice, storage,
                       heuristics, realtime
    routers/           users, sessions, interviews, arena, games (daily, boss, duels), extras
                       (sample, lecture-to-chain, dashboard, upload check)
    wc/                the Whisper Chain engine: meaning-flip rules, translation glossary, upload check,
                       question bank, game content, sample voices
  smoke_test.py        the demo flow end to end, offline
  auth_test.py         sign-in and cross-user rules
  merge_test.py        scoring rules, class tools, games and upload check
  consent_test.py      consent, offline switch, data log, database fallback, provider calls against a fake server

standalone/ Whisper Chain v4.6.1 (stdlib Python, plain JS front end), kept whole, with its own tests
test.sh     runs every test, the web build and the Mastra typecheck
```

## What's implemented

| Proposal phase | Status |
|---|---|
| 1. Core MVP | Rooms with codes, lecturer reference (audio or text), key-point extraction and approval, sequential turns that each hear only the previous one, speech-to-text (ElevenLabs, Gemini fallback), Knowledge DNA with first change and checked evidence quote per key point, voiced replay, group repair |
| 2. Engagement | Labelled AI participants (6 styles), Whisper Interview with feedback, pressure mode and answer timer, Misconception Detective, daily challenge, XP with daily caps, streaks, badges, opt-in individual and group-normalised leaderboards, Postgres (Tiger Data) support, Docker for Vultr |
| 3. Extensions | Reverse Whisper (with recovery comparison), adaptive memory (gaps feed detective and interviews), individual mode, boss battles (solo and co-op), explanation duels, lecture notes to chain, file upload check, class dashboard. **Not built:** revision planner, skill tree |
| 4. Stretch | Spanish, French and German turns. Not built: guilds, university wars, peer teaching, library, Solana |

Also built:

- **Group verdicts and Ask the guide:** the group can overrule a Knowledge DNA cell (with a reason, undoable) and
  question any finding.
- **Offline rooms:** the backend uses no cloud AI, voice or search service for that room, and the web app and
  agent tools don't hand its content to the chat agents.
- **Data log:** each cloud call the backend makes (service, purpose, size, never content). Download it with the
  chain report.
- **Read aloud:** the browser's own voice reads handoffs and replays when there is no cloud narration.

Not done yet: membership checks on `/api/media` (it does require sign-in when Auth0 is on), retention
limits, and restricting Mastra memory threads to their owner (thread ids are random, but any signed-in user
who knew one could read it).

## Confidence vs competence

Open **Confidence** in the top bar. Pick Thermodynamics, Electronics or Mechanics (five multiple-choice questions each).
Before each answer the student sets a confidence slider from 0 to 100. The backend grades the answer and keeps the
confidence and the result together, then compares average confidence with accuracy for each topic once three
answers are in.

| Reading | Rule |
|---|---|
| Possible misconception | Confidence 70% or more with accuracy 50% or less. The topic gets a button into the Socratic tutor for targeted revision |
| Overconfident | Confidence at least 20 points above accuracy |
| Underconfident | Confidence at least 20 points below accuracy |
| Well calibrated | Anything closer than that |

Example readings, shown on the page as examples: Thermodynamics 95% confidence and 40% accuracy (possible
misconception), Electronics 50% and 90% (underconfident), Mechanics 85% and 85% (well calibrated). Questions answered
with 70% confidence or more and wrong are listed as "sure but wrong". Nothing is inferred from the student's voice or
emotion, only from the numbers they enter and the answers they give.

API: `GET /api/calibration/topics`, `GET /api/calibration/questions?topic=`, `POST /api/calibration/answer`,
`GET /api/calibration/report`, `DELETE /api/calibration/answers`. Questions live in `backend/app/wc/calibration_bank.py`,
the rules in `backend/app/services/calibration.py`. Students only ever see their own results, and they can clear them.

## Socratic tutor

Open **Socratic tutor** in the top bar and pick a conversation (current through a resistor, heat and cold, force and
constant speed). The tutor asks a question, listens to the answer, and replies with another question that tests the
reasoning instead of handing over the answer. A wrong idea is challenged until the student sees the problem, and a
stuck student gets a hint and, after three tries on one step, a short worked step so the conversation always finishes.

The resistor conversation runs like this: "Why do you think current decreases after passing through a resistor?",
"Because the resistor consumes current.", "If less charge leaves the resistor than enters it, where would the remaining
charge accumulate?", "Inside the resistor.", "That doesn't make sense in a steady-state circuit... So what does the
resistor actually dissipate?"

The lessons are written scripts with keyword matching, so they work with no AI key and nothing leaves the machine
except the voice call below. Lessons live in `backend/app/wc/socratic_lessons.py`, the dialogue logic in
`backend/app/services/socratic.py`.

Voice: press **Start voice conversation**. The tutor speaks each question, then the page listens for the answer and
sends it, and the loop repeats. Speaking uses ElevenLabs when `ELEVENLABS_API_KEY` is set in `backend/.env` (voice from
`ELEVENLABS_VOICE_ID`, model from `ELEVENLABS_TTS_MODEL`, and cloud consent when it is required). With no key, in offline
mode or without consent, `POST /api/socratic/speak` answers 204 and the page speaks with the browser's own voice.
Listening uses the browser's speech recognition (Chrome and Edge); where it is missing, type the answers. No key is
included in this zip.

API: `GET /api/socratic/lessons`, `POST /api/socratic`, `POST /api/socratic/{id}/reply`, `GET /api/socratic/{id}`,
`POST /api/socratic/speak`.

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

Restart all three. Without these values everything runs in dev mode: the web app shows a "dev sign-in" that
creates an unprotected local account, and the backend trusts the `user_id` it is sent. Never deploy that.

## Using it: Mastra Studio

The same agents also run in Mastra Studio (http://localhost:4111), which is handy for development. Each
person opens their own chat thread with an agent:

| Agent | What it does |
|---|---|
| **Whisper Chain Host** | Registers you, creates or joins a session. As lecturer: saves your explanation, has you approve the key points. As a student: gives you only the previous turn, submits your paraphrase word for word, tells you how it came through. After the chain: Knowledge DNA table, voiced replay, group repair or reverse whisper |
| **Tutor** | Talks you through an idea your turn changed, one question at a time, using the tutor pack (notes, check question, YouTube links) |
| **Interviewer** | Technical, behavioural, graduate or viva practice with 1-5 scores; pressure mode can be switched off anytime |
| **Whisper Arena** | Misconception Detective cases (targets your latest gap by default), daily challenge, boss battles, XP, streak, opt-in leaderboards |

The **solo-chain** workflow (Studio → Workflows) runs individual mode in one go: create session → reference →
key points → labelled AI participants pass it along → Knowledge DNA summary.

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
| Interviews, detective, tutor notes, AI participants | OpenAI | `INTERVIEW_PROVIDER`, `OPENAI_API_KEY`, `OPENAI_MODEL` |
| Either, as an alternative | Claude, Groq, Mistral, OpenRouter, Cloudflare | `ANTHROPIC_*`, `GROQ_*`, `MISTRAL_*`, `OPENROUTER_*`, `CLOUDFLARE_API_TOKEN` + `CLOUDFLARE_ACCOUNT_ID` |
| Paraphrase check for the offline comparison | off | `COHERE_API_KEY`, `COHERE_THRESHOLD` |
| Speech-to-text | ElevenLabs, then Gemini | `ELEVENLABS_API_KEY` |
| Voiced replay, voice tutor, Socratic tutor voice | ElevenLabs | `ELEVENLABS_API_KEY`, `ELEVENLABS_AGENT_ID`, `ELEVENLABS_VOICE_ID` |

If the preferred provider has no key or fails, the next configured one is tried, then the offline rules.
Set the model variables to models your keys can use, and check a key with one tiny call:

```bash
python -m app.check gemini     # or openai, anthropic, groq, mistral, openrouter, cloudflare, cohere, elevenlabs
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

**Class** and the lecturer setup can load `.pptx`, `.docx`, `.pdf`, text and image files (up to 25 MB). A file
is flagged, and its text withheld, when it carries copyright notices or metadata, closely matches an earlier
clean upload by the same person, or (with web search ticked) matches a page found online.

Images are only checked for not-safe-for-work content if you install the optional local model
(Falconsai ViT, Apache 2.0, int8 ONNX, about 87 MB):

```bash
pip install onnxruntime numpy pillow
python -m app.wc.fetch_nsfw          # saved to backend/models/
```

Its limits: on a small set of author-written cases the local checks flagged all 31 that should be flagged and
passed all 16 clean ones, but on harder cases they missed copied text with no notice and a heavily paraphrased
upload, and wrongly flagged a lecture about copyright law and notes quoting a licence line. A pass is not
legal clearance.

## Main flow (API)

| Step | Call |
|---|---|
| Create users | `POST /api/users {name, role}` → keep the `id` |
| Lecturer creates a room | `POST /api/sessions {owner_id, topic, mode, visibility, max_turns}` → `code` |
| Lecturer records the reference | `POST /api/sessions/{code}/reference` (form: `user_id`, `audio` + `consent=true`, or `text`) → suggested key points |
| Lecturer approves the key points | `PUT /api/sessions/{code}/key-points {user_id, key_points}` → chain opens |
| Next player listens | `GET /api/sessions/{code}/handoff` → previous recording only |
| Player records a paraphrase | `POST /api/sessions/{code}/turns` (form: `user_id`, `audio` + `consent`, or `text`) |
| Fill a slot with AI | `POST /api/sessions/{code}/ai-turns {user_id, style}` |
| Chain ends (at `max_turns`, or the owner calls `/finish`) | status → `repair` |
| Knowledge DNA | `GET /api/sessions/{code}/dna?user_id=` |
| Voiced replay | `POST /api/sessions/{code}/replay {user_id}` → text + `audio_url` |
| Repair | `POST /api/sessions/{code}/repairs` (form: `user_id`, `kind=group_repair|reverse_whisper`, text/audio) |
| Tutor for a turn | `POST /api/sessions/{code}/turns/{turn_id}/tutor {user_id}` |
| Live updates | `WS /ws/sessions/{code}`: `session_updated` events, then re-fetch with your `user_id` |
| Profile, XP, streak, gaps | `GET /api/users/{id}` |
| Signed-in user (Auth0) | `POST /api/me {name?, role?}`: gets or creates the user for the token |
| Leave or enter pressure mode | `PATCH /api/interviews/{id} {user_id, pressure}` |
| Sample chain / notes to chain | `POST /api/sample {user_id}`, `POST /api/lecture {user_id, title, notes, students, points}` |
| Turn in another language | add `lang=es|fr|de` to the turn form |
| Group verdict | `PUT /api/sessions/{code}/verdicts {user_id, turn_id, key_point_id, status, reason}` (`status: null` undoes) |
| Ask about a finding | `POST /api/sessions/{code}/ask {user_id, key_point_id, question}` |
| Report and data log | `GET /api/sessions/{code}/report?user_id=`, `/data-log` |
| Class dashboard | `GET /api/dashboard?user_id=` (your own finished chains) |
| Upload check | `POST /api/scan` (form: `user_id`, `file`, `web_consent`) |
| Daily challenge | `GET /api/daily`, `POST /api/daily/answer {user_id, text}` |
| Boss battle | `POST /api/boss {user_id, session_code?}`, `/api/boss/{id}/join`, `/answer` |
| Duel | `POST /api/duels {user_id, topic, key_points}`, `/api/duels/{id}/submit` |
| Detective (defaults to your latest gap) | `POST /api/challenges/detective {user_id}`, then `POST /api/challenges/{id}/answer` |
| Interview (defaults to your latest gap) | `POST /api/interviews {user_id, mode, pressure}`, `POST /api/interviews/{id}/answer`, `/end` |
| Leaderboards | `GET /api/leaderboard?scope=individual|group&days=7` (individual is opt-in: `PATCH /api/users/{id} {leaderboard_opt_in: true}`) |
| Delete a room and its recordings | `DELETE /api/sessions/{code}?user_id=` |

While a chain is running, other players' transcripts, recordings and the DNA stay hidden. You see only your
own turn and the handoff. The owner sees everything, and everyone does once repair starts.

## XP and badges

| Activity | XP | Counted per day |
|---|---|---|
| Whisper Chain turn | 30 | up to 5 |
| Successful knowledge repair | 50 | up to 5 |
| Group challenge completed, or co-op boss defeated | 100 | up to 5 |
| Daily challenge or detective solved | 20 | once |
| Boss defeated solo | 60 | up to 5 |
| Mock interview completed | 50 | up to 5 |
| Better than last time (interview or duel) | 40 | up to 5 |
| Every 7-day streak | 150 | once |

Badges mark the first time you earn each kind of XP.

## ElevenLabs tutor agent

Create a Conversational AI agent and put its ID in `ELEVENLABS_AGENT_ID`. Turn on authentication so only
signed URLs from `GET /api/tutor/signed-url` work. The tutor endpoint returns `agent_variables` to pass as
dynamic variables: `student_name`, `topic`, `student_claim`, `correct_fact`, `misconception_summary`,
`lecture_source`.

Suggested prompt:
```
You are a warm, patient tutor helping {{student_name}} with {{topic}}.
In a study game they said: "{{student_claim}}". What changed: {{misconception_summary}}.
The lecture's key points: {{correct_fact}}. Lecture: {{lecture_source}}
Help them find the difference themselves, one short question at a time. Never shame them.
```

## Tests

From `backend/` with the virtual environment active. All run offline on a throwaway database:
```bash
python smoke_test.py
python auth_test.py
python merge_test.py
python consent_test.py
```
Or run `./test.sh` from the top folder.
Type checks: `npm run build` in `web/`, `npm run typecheck` in `mastra/`.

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
| Microphone doesn't work | Allow mic access in the browser. Anywhere other than `localhost` the site must use HTTPS |

## Deploying (Vultr and Tiger Data)

- Database: sign up for Tiger Data through MLH at https://www.mlh.com/partners/tigerdata, create a service and set
  `TIGER_DATABASE_URL` in `backend/.env` to its `postgres://` string (or set `DATABASE_URL` directly). Tables are
  created on startup, and on Tiger Data the `egress_log` and `xp_events` tables become TimescaleDB hypertables
  automatically. If the Tiger host cannot be reached the backend logs one line and runs on the local SQLite file
  instead. Check the connection with `python -m app.check` from `backend/` (the storage row reports the database,
  hypertables and write-read-delete round trip, with passwords scrubbed) or `python -m app.check_db`. SQLite stays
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
| `INTERVIEW_PROVIDER` | backend | Same choices. Interviews, detective, tutor notes, AI participants |
| `*_API_KEY`, `*_MODEL` | backend | Per provider, see AI and voice providers. Defaults are the models tested live in Whisper Chain v4.6.1 |
| `CORS_ORIGINS` | backend | Allowed web origins, default `http://localhost:5173` |
| `YOUTUBE_API_KEY` | backend | YouTube Data API v3 for tutor videos, with search links as the fallback |
| `AUTH0_DOMAIN`, `AUTH0_AUDIENCE` | backend and mastra | Your tenant, for example `whisper-chain.us.auth0.com`, and the Auth0 API identifier. When both are set, every `/api` route except `/api/health` needs a valid Auth0 access token. Mastra reads the same values, requires a token for every call and forwards it to the backend so the agents act as the signed-in user |
| `WHISPER_OFFLINE_ONLY` | backend | Set to `1` (`OFFLINE_ONLY` also works) to block every cloud call, whatever consent says |
| `REQUIRE_CLOUD_CONSENT` | backend | Set to `1` so that no provider is called for a session or user until consent for it is recorded |
| `VITE_API_URL` | web | Leave empty in development, because Vite proxies `/api` to localhost:8000 |
| `VITE_MASTRA_URL` | web | The Mastra server, default `http://localhost:4111` |
| `VITE_AUTH0_DOMAIN`, `VITE_AUTH0_CLIENT_ID` | web | An Auth0 Single Page Application. Leave empty to run with local dev sign-in |
| `VITE_AUTH0_AUDIENCE` | web | The Auth0 API that the backend and Mastra both trust, the same value as their `AUTH0_AUDIENCE` |
| `WHISPER_API_URL` | mastra | The Python backend, start it first, default `http://localhost:8000` |
| `MASTRA_MODEL` | mastra | `provider/model` for the conversational agents. `google/gemini-3.8-flash` needs `GOOGLE_GENERATIVE_AI_API_KEY`, `openai/gpt-6.1-sol` needs `OPENAI_API_KEY`, `anthropic/claude-opus-5.5` needs `ANTHROPIC_API_KEY` |

## Consent and the data log

With `REQUIRE_CLOUD_CONSENT=1`, the backend refuses to send anything to a provider until consent is recorded. On a session page the owner enters who agreed and ticks the providers they agreed to, and can withdraw at any time. Individual use has the same thing at `/api/consent`. Each call that does leave the server is logged with the provider, a short purpose and the number of bytes, never the content, and the owner and the people in the room can read it on the session page (`GET /api/sessions/{code}/data-log`).

| Provider | What is sent |
|---|---|
| Gemini, OpenAI, Claude, OpenRouter, Groq, Mistral, Cloudflare | transcripts and key points for a comparison, or the interview text |
| Cohere | key points and transcript sentences, for the paraphrase check |
| ElevenLabs | audio to transcribe, or the text to be spoken |
| YouTube | the topic, to look for tutor videos |

`WHISPER_OFFLINE_ONLY=1` blocks all of it. Offline rooms are blocked the same way for that room. `/api/health` reports both switches.

The consent record is kept in memory as well as the database, so run the backend as a single process (the Dockerfile does).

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

The ElevenLabs flows, Auth0 sign-in, Gemini, OpenAI, Claude, Tiger Data and Vultr were not exercised against the real services in this merge. The Groq, Mistral, OpenRouter, Cloudflare and Cohere calls, the consent rules and the data log are tested against a local fake server. In an earlier standalone build, Gemini, Groq, Cohere and OpenRouter were called live. ElevenLabs was refused for "unusual activity", Mistral answered HTTP 402 for billing, and the Cloudflare token was rejected. Check the ElevenLabs voice and agent IDs on first use.

The offline comparison is word matching. It misses paraphrases that keep the meaning and can miss a wrong idea that reuses the same words, so treat it as a fallback and a second opinion. There is no local speech recognition, so offline transcripts are typed. Chrome's MediaRecorder is the only recording path tested.

## Standalone build

`standalone/` holds Whisper Chain v4.6.1 (keyless), the stdlib-only build (Python 3.10 standard library, plain JavaScript front end, SQLite) with its own Mastra layer and tests. It is a complete second implementation of the same idea, kept unchanged so nothing is lost. See `standalone/README.md`, `standalone/BUILD.md`, `standalone/DEMO.md` and `standalone/TECHSTACK.md`. Run it with `python3 -m whisperchain serve` from that folder, which serves on port 8470. Its own Tiger Data store is `TIGER_DATABASE_URL` with `requirements-tiger.txt` (psycopg), and `standalone/deploy/` has its Dockerfile and Vultr notes. The Tiger Data support in the main app goes through `DATABASE_URL` and asyncpg instead, with the unreachable-host fallback and the `sslmode` handling ported from that store.


## Responsible AI notes

- Audio uploads require `consent=true`. Owners can delete a room with all its recordings.
- Transcription doubts are reported separately (`transcription_concerns`) from conceptual errors.
- Knowledge gaps are visible only on the learner's own profile. Leaderboards rank XP, never errors.
- The class dashboard counts drift per idea, never per person.
- Upload fingerprints are stored per user, as hashes, outside the folder that serves recordings.
- Model output is fallible: lecturers approve the key points, and the DNA shows the evidence quote for each judgement.

## Named seats, live facilitator and server-side sign-in

- **Named seats:** pick Named seats when creating a room. Each turn belongs to a named seat, taken from its own device or by passing one laptop round. Only the person in a seat, or the guide, can speak for it. The guide can fill every empty seat with AI participants. API: `POST /api/sessions/{code}/seats {user_id, name}`, `DELETE /api/sessions/{code}/seats/{index}?user_id=`, `POST /api/sessions/{code}/fill-ai {user_id}`.
- **Live voice facilitator:** run `python -m app.facilitator` once in `backend/` to create the ElevenLabs agent, or set `ELEVENLABS_FACILITATOR_AGENT_ID`. It needs `ELEVENLABS_API_KEY` and the room's cloud consent for ElevenLabs. Offline rooms and non-members are refused. API: `POST /api/sessions/{code}/facilitator {user_id}`, `GET /api/sessions/{code}/brief?user_id=`.
- **Server-side Auth0 sign-in:** set `AUTH0_DOMAIN`, `AUTH0_CLIENT_ID`, `AUTH0_CLIENT_SECRET` and `WHISPER_SESSION_SECRET` in `backend/.env`, with a Regular Web Application in Auth0 whose callback is `http://localhost:5173/auth/callback`. The session lives in an HttpOnly cookie and cross-site writes are refused.
- **Email allowlist:** set `AUTH0_ALLOWED_EMAILS=ada@example.ac.uk,bo@example.ac.uk` in `backend/.env` and `mastra/.env`. Only those accounts, with an email Auth0 has verified, get in, for cookies and bearer tokens alike.
- **Mastra compare-chain workflow:** judges every turn against every key point with the offline rules and no model call. `npm test` in `mastra/` checks the port against saved Python results.

None of these were run against real Auth0 or ElevenLabs. The tests use test keys and mocked responses.
