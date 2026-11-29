# Whisper Chain: find where understanding gets lost

A gamified learning platform. A lecturer writes a short explanation and approves its key points. Students pass
it along the chain, each seeing only the turn before theirs and rewriting it in their own words. The backend
builds a **Knowledge DNA** showing how each key point survives each link (retained, partial, omitted or
distorted) and where it first changed. The group then repairs the explanation, and each learner's gaps feed
detective cases and a Socratic tutor. Learners can rate their confidence before answering and see how it compares
with their accuracy. Lecturers get a dashboard of where ideas drift across their chains.

Whisper Chain is our entry for the HackSheffield 11 hackathon in Sheffield.

## Run it locally

Three parts, one terminal each. Start them in this order: **backend, then Mastra, then the web app**.

| Part | Folder | Address | What it does |
|---|---|---|---|
| Backend (Python, FastAPI) | `backend/` | http://localhost:8000 | Sessions, scoring, Knowledge DNA, games, XP |
| Agent server (Mastra) | `mastra/` | http://localhost:4111 | The chat agents (session host, tutor, arena coach) |
| Web app (React, Vite) | `web/` | http://localhost:5173 | The website you open in the browser |

You need:

- **Python 3.11 or newer** (3.13 recommended): `python --version`
- **Node.js 22.13 or newer**: `node --version`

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

Run one backend process only. Don't use `--workers` above 1 or set `WEB_CONCURRENCY` (see **One process** below).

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
OpenAI and Anthropic work too: use `openai/<model>` or `anthropic/<model>` with `OPENAI_API_KEY` or
`ANTHROPIC_API_KEY`. Without a key the server still starts, but chatting with an agent shows "Could not find API
key". The tools, the workflows and the rest of the app work without one.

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
you sign in with just a name and choose Student or Educator.

## Trying it

1. Sign in as an **Educator**. For a quick look, press **Load the sample chain** under **Try a finished chain**: a
   finished heat pump chain.
2. Or use **Set up a new chain**. You're the lecturer. Tick **Offline room** to keep it off cloud services.
3. Type a short explanation (or load it from a file), then approve the key points. To catch a specific
   misconception, write a point as `A heat pump moves heat | wrong: creates heat`.
4. Open the same session code in a second browser, or a private window, as a student to take a turn. Or press
   **Add AI turn** to fill the slots with AI students.
5. When the chain finishes you get the **Knowledge DNA** report, the replay and the repair step. Question any
   finding, record a group verdict, summon a boss from the lost ideas, or download the report.
6. Also try **Arena** (detective, daily challenge, boss battle, duel, leaderboards) and **Tutor**.
7. **Tutor:** pick the resistor question and answer `Because the resistor consumes current.` The tutor replies
   with questions until you reach the idea yourself.

## Features

### Chains

- **Room modes:** group (anyone with the code takes turns, but not two in a row), individual (a solo study room;
  only the person who opened it takes turns) and **named seats** (each turn belongs to a named seat, taken on its
  own device or by passing one laptop round; the lecturer can fill every empty seat with AI participants).
- **Lecturer setup:** type or upload the explanation, then edit and approve the suggested key points. They lock
  once the chain starts. A room can be given a **module** name to group it on the dashboard.
- **Turns:** each player sees only the turn passed to them, with the browser's **Read aloud** button, then writes
  it in their own words. A turn that repeats the previous one almost word for word is sent back to be reworded.
- **What gets passed on:** the next player gets the most recent turn that got nothing wrong. A turn with a
  distorted key point, or one that kept none of the key points, is skipped, and the next player gets the turn
  before it (or the lecturer's original). Partial and omitted points are normal losses and are passed on.
- **Labelled AI participants:** six styles (faithful, oversimplifier, leaves things out, jargon-heavy, wrong
  assumption, sceptic). What each one changed on purpose is revealed after the chain ends.
- **Languages:** see **Languages** below.
- **Hidden until the end:** while a chain runs, how each turn compared stays hidden so nobody sees the original
  early. The lecturer sees every turn.

### Results

- **Knowledge DNA:** a grid of key points against turns, with the first change and a checked evidence quote for
  each point. Select a cell to see the evidence.
- **Group verdicts and Ask about a finding:** the group can overrule a cell (with a reason, undoable) and ask
  about any finding.
- **Replay:** a short line for each place an idea changed, with a question to think about, and **Read aloud**.
- **Repair:** **Group repair** (write the corrected explanation together) or **Reverse whisper** (rebuild the
  original from the final turn alone, then compare how many points were recovered).
- **Boss battle from the chain:** turns the lost and distorted ideas into a boss for the group.
- **Tutor for a turn:** notes, a check question and video links for an idea your turn changed, plus a chat with
  the Tutor agent (not in offline rooms).
- **Report and data log:** download the report as JSON, and see every cloud call made for the room.

### Lecturer home

Educator accounts land on the teaching desk:

- **Set up a new chain** and **Lecture to chain:** paste lecture notes (up to 12,000 characters); key sentences
  become the key points and 2 to 5 labelled AI students run the chain.
- **Class dashboard:** totals over your own finished chains: how many, the turn where ideas usually drift, and
  which key points drift most and at which turn.
- Recent and open sessions, the sample chain and a service status panel.

Student accounts land on their XP, streak and **Topics to revisit** (gaps from their own chains, each with a
detective case or tutor link), plus a box to join a session.

### Arena

- **Misconception Detective:** find and explain the error in a case. Defaults to your latest gap.
- **Daily challenge:** one case a day; only your first try counts.
- **Boss battle:** solo or co-op, from built-in content or a chain's lost ideas.
- **Explanation duel:** two people explain the same key points; share the ID to invite someone.
- **Leaderboards:** opt-in individual and group leaderboards. They rank XP, never errors.

### Tutor and confidence

Open **Tutor**, choose a built-in question (two each for Electronics, Thermodynamics and Mechanics) or your own
topic, and answer by typing. From a topic to revisit, **Work through it with the tutor** starts on that idea.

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
  rules. Your own topic then also needs the correct idea, optionally as `idea | wrong: common mistake`.
- **With an AI key** (`INTERVIEW_PROVIDER` for the questions, `ANALYSIS_PROVIDER` for marking) the model writes
  the guiding questions and can make a question for any topic. A reply that gives an unreached idea away is
  replaced with a built-in question.

**Confidence vs competence.** Before answering in the tutor, a detective case, the daily challenge or a boss
battle, the learner can rate their confidence from 0 to 100% (or answer without rating). The answer is marked
and the two numbers compared. Nothing is guessed from tone or typing behaviour.

| Result | Rule |
|---|---|
| Overconfident | confidence is at least 15 points above accuracy |
| Underconfident | accuracy is at least 15 points above confidence |
| Well calibrated | the two are less than 15 points apart |
| Flagged for revision | confidence 70% or more and accuracy under 60% |

Accuracy is the share of the key ideas the answer got right (a partly covered idea counts half). The detective
gives 50% for finding the error and 50% for explaining it. The tutor compares your rating with your first,
unaided answer.

### XP and badges

| Activity | XP | Counted per day |
|---|---|---|
| Whisper Chain turn that touches at least one key point | 30 | up to 5 |
| Successful knowledge repair | 50 | up to 5 |
| Group challenge completed (two or more people), or co-op boss defeated | 100 | up to 5 |
| Daily challenge or detective solved | 20 | once |
| Boss defeated solo | 60 | up to 5 |
| Better than last time (duel) | 40 | up to 5 |
| Every 7-day streak | 150 | once |

Streak days are counted in UTC. On Postgres a per-person lock keeps awards that arrive at the same moment inside
these limits. Badges mark the first time you earn each kind of XP.

## Chat agents (Mastra)

The agents run in the app's chat panels and in Mastra Studio (http://localhost:4111):

| Agent | What it does |
|---|---|
| **Whisper Chain Host** | Registers you, creates or joins a session. As lecturer: saves your explanation and has you approve the key points. As a student: gives you only the turn passed to you and submits your paraphrase word for word. After the chain: Knowledge DNA, replay, group repair or reverse whisper |
| **Tutor** | Talks you through an idea your turn changed, one question at a time, using the tutor pack |
| **Whisper Arena** | Detective cases (your latest gap by default), daily challenge, boss battles, XP, streak, leaderboards |

Workflows (Studio → Workflows):

- **solo-chain:** individual mode in one run: create session → reference → key points → labelled AI participants
  pass it along → Knowledge DNA summary.
- **compare-chain:** judges every turn against every key point with the offline rules and no model call.

The backend enforces the rules: an agent can only see what the backend returns, and offline rooms are never handed
to the agents. `delete-session` asks for approval before it runs. Conversation memory is stored in
`mastra/src/mastra/mastra.db`.

## Project layout

```
web/       React + Vite web app
  src/
    auth.tsx           Auth0 sign-in (or a labelled dev sign-in when Auth0 isn't configured)
    api.ts             typed client for the Python backend
    mastra.ts          small fetch/SSE client for Mastra
    pages/             Home (lecturer and student), Session (setup -> turns -> results), Arena, Tutor, Sign in
    components/        DNA grid, findings, games, seats, upload check, tutor panel, agent chat, consent
  test/                Vitest tests
mastra/    Mastra (TypeScript): the chat agents and workflows
  src/mastra/
    agents/            host.ts (Whisper Chain Host), coaches.ts (Tutor, Arena), shared.ts (rules)
    tools/             one tool per backend route (users, chain, learning, games)
    workflows/         solo-chain.ts, compare-chain.ts
    lib/backend.ts     HTTP client for the Python backend
backend/   Python FastAPI: data, scoring and the rules
  app/
    main.py            app setup, health
    config.py          env settings
    db.py              SQLAlchemy models (SQLite locally, Tiger Data/Postgres in production)
    datalog.py         offline rooms, cloud consent and the log of what left the server
    check.py, check_db.py   live checks: provider keys, storage, which database was reached
    ai/                structured outputs routed per task, and the JSON schemas models must return
    services/          knowledge_dna, participants, detective, tutor, guided, confidence, xp, heuristics, ...
    routers/           users, sessions, arena, games (daily, boss, duels), learning (tutor), consent,
                       extras (sample, lecture-to-chain, dashboard, upload check, data log)
    wc/                the Whisper Chain engine: meaning-flip rules, translation glossary, upload check,
                       question bank, Socratic questions, game content
  *_test.py, tests/    backend tests
standalone/ Whisper Chain v4.6.1 (stdlib Python, plain JS front end), with its own tests
test.sh     runs every test with coverage, the web build and the type checks
```

## AI providers

Every key goes in `backend/.env` and is optional. Without keys the whole flow runs on offline rules, which are
good for demos but weak on subtle paraphrases.

| Task | Default | Env |
|---|---|---|
| Key points, Knowledge DNA, replay lines, repair checks, translation | Gemini | `ANALYSIS_PROVIDER`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `GEMINI_FALLBACK_MODEL` |
| Detective, tutor notes and questions, AI participants | OpenAI | `INTERVIEW_PROVIDER`, `OPENAI_API_KEY`, `OPENAI_MODEL` |
| Either, as an alternative | Claude, Groq, Mistral, OpenRouter, Cloudflare | `ANTHROPIC_*`, `GROQ_*`, `MISTRAL_*`, `OPENROUTER_*`, `CLOUDFLARE_API_TOKEN` + `CLOUDFLARE_ACCOUNT_ID` |
| Paraphrase check for the offline comparison | off | `COHERE_API_KEY`, `COHERE_THRESHOLD` |
| Tutor videos | search links | `YOUTUBE_API_KEY` |

If the preferred provider has no key or fails, the next configured one is tried, then the offline rules. Check a
key with one tiny call from `backend/`:

```bash
python -m app.check gemini
python -m app.check storage
```

`WHISPER_OFFLINE_ONLY=1` (or `OFFLINE_ONLY=1`) blocks every outbound AI and search call from the **backend**. It
does not control Mastra, which calls its own model; leave `mastra/.env` without a key if nothing may leave the
machine.

## How the offline comparison works

It matches words. On top of that it marks a point distorted when a listed wrong claim appears, when a word's
meaning is flipped ("transfers" to "creates"), or when a new "not" lands on the point. Quotes shown as evidence
are checked against the turn. It misses heavy paraphrase and can be wrong, which is why the group can overrule it.
Translations without an AI key use a small glossary and are always flagged for review.

## Upload check

The lecturer setup and **Lecture to chain** can load `.pptx`, `.docx`, `.pdf`, text and image files (up to
25 MB). This is copyright-risk and image screening, not a verdict. Each file ends in one of four states:

| State | Meaning | Text |
|---|---|---|
| `passed` | nothing flagged and every picture found was checked | loaded into the box |
| `flagged` | copyright notices or rights metadata, a match with a page found online (web search ticked), or a picture the model scored as not safe for work | withheld |
| `partial` | nothing flagged, but one or more pictures could not be checked | loaded only if you press **Load the text anyway** |
| `unchecked` | nothing flagged, but no picture was checked, usually because the model is not installed | the same |

Typed text (the explanation, turns, repairs and lecture notes) is refused when it carries a "copyright ... year"
or "all rights reserved" notice without an open licence. There is no classifier for unsuitable **text**.

Pictures are only checked if you install the optional local model (Falconsai ViT, Apache 2.0, int8 ONNX, about
87 MB):

```bash
pip install onnxruntime numpy
python -m app.wc.fetch_nsfw
```

The command downloads one fixed revision of the model and saves it only if its SHA-256 matches. A pass is not
legal clearance.

## Main flow (API)

| Step | Call |
|---|---|
| Create users | `POST /api/users {name, role}` → keep the `id` |
| Signed-in user (Auth0) | `POST /api/me {name?, role?}`: gets or creates the user for the token |
| Lecturer creates a room | `POST /api/sessions {owner_id, topic, mode, visibility, max_turns}` → `code` |
| Lecturer sets the explanation | `POST /api/sessions/{code}/reference` (form: `user_id`, `text`) → suggested key points |
| Lecturer approves the key points | `PUT /api/sessions/{code}/key-points {user_id, key_points}` → chain opens |
| Next player reads the handoff | `GET /api/sessions/{code}/handoff?user_id=` |
| Player submits a paraphrase | `POST /api/sessions/{code}/turns` (form: `user_id`, `text`, optional `lang`) |
| Fill a slot with AI | `POST /api/sessions/{code}/ai-turns {user_id, style}`, or `/fill-ai {user_id}` for every empty seat |
| Named seats | `POST /api/sessions/{code}/seats {user_id, name}`, `DELETE /api/sessions/{code}/seats/{index}?user_id=` |
| Chain ends (at `max_turns`, or the owner calls `/finish`) | status → `repair` |
| Knowledge DNA | `GET /api/sessions/{code}/dna?user_id=` |
| Replay | `POST /api/sessions/{code}/replay {user_id}` |
| Repair | `POST /api/sessions/{code}/repairs` (form: `user_id`, `kind=group_repair|reverse_whisper`, `text`) |
| Group verdict | `PUT /api/sessions/{code}/verdicts {user_id, turn_id, key_point_id, status, reason}` (`status: null` undoes) |
| Ask about a finding | `POST /api/sessions/{code}/ask {user_id, key_point_id, question}` |
| Tutor for a turn | `POST /api/sessions/{code}/turns/{turn_id}/tutor {user_id}` |
| Report and data log | `GET /api/sessions/{code}/report?user_id=`, `/data-log` |
| Set a room's module | `course` when creating, or `PUT /api/sessions/{code}/course {user_id, course}` |
| Delete a room | `DELETE /api/sessions/{code}?user_id=` |
| Live updates | `WS /ws/sessions/{code}`: `session_updated` events, then re-fetch with your `user_id` |
| Profile, XP, streak, gaps | `GET /api/users/{id}`, `/api/users/{id}/gaps` |
| Sample chain / notes to chain | `POST /api/sample {user_id}`, `POST /api/lecture {user_id, title, notes, students, points}` |
| Class dashboard | `GET /api/dashboard?user_id=` (your own finished chains) |
| Upload check | `POST /api/scan` (form: `user_id`, `file`, `web_consent`) |
| Detective | `POST /api/challenges/detective {user_id}`, then `POST /api/challenges/{id}/answer` |
| Daily challenge | `GET /api/daily`, `POST /api/daily/answer {user_id, text}` |
| Boss battle | `POST /api/boss {user_id, session_code?}`, `/api/boss/{id}/join`, `/answer` |
| Duel | `POST /api/duels {user_id, topic, key_points}`, `/api/duels/{id}/submit` |
| Leaderboards | `GET /api/leaderboard?scope=individual|group&days=7` (individual is opt-in: `PATCH /api/users/{id} {leaderboard_opt_in: true}`) |
| Tutor questions | `GET /api/practice/questions`, `POST /api/practice {user_id, mode: tutor, bank_id}` (or `topic` + `fact`; `offline`) |
| Rate, talk to the tutor, reveal | `PUT /api/practice/{id}/confidence`, `POST /api/practice/{id}/reply {user_id, text}`, `/reveal` |
| Consent | `GET`, `PUT`, `DELETE /api/sessions/{code}/consent` (room) and `/api/consent` (individual) |

### Who can do what in a room

You are **in** a room if you opened it, have taken a turn in it, or hold a seat in it. The server enforces this.

| Action | Who |
|---|---|
| Open a room and see its name, status and who has taken a turn | anyone with the code |
| Read the results of a finished room | people in the room; anyone with the code if the room is open (public) |
| Take a turn or a seat in a group or named-seat room | anyone with the code, which is how you join |
| Read the handoff | whoever may take the next turn: not the last player in a group room, only the named person in a seat room |
| Take a turn in a solo room | the person who opened it |
| Add an AI turn, repair, replay, verdicts, ask about a finding, report, boss from the chain | people in the room |
| Tutor for a turn | once the chain has finished: the player, or anyone in the room |
| Explanation, key points, module, fill with AI, finish, consent, data log, delete | the person who opened it |

## Auth0 sign-in (optional)

With Auth0 configured, one access token secures all three parts: the web app signs the user in (Universal
Login), the backend checks the token on every `/api` route and maps it to a Whisper Chain user, and Mastra
checks it too. The agents' tools forward that same token to the backend, so an agent can only act as, and see
what is visible to, the person chatting with it.

1. Create a free tenant at auth0.com.
2. **Applications → APIs → Create API.** Identifier e.g. `https://api.whisperchain.dev` (this is the
   *audience*), signing algorithm RS256. Turn on **Allow Offline Access**.
3. **Applications → Create Application → Single Page Application.** Set Allowed Callback URLs, Allowed Logout
   URLs and Allowed Web Origins to `http://localhost:5173` (add your deployed URL later), and turn on **Refresh
   Token Rotation**.
4. Put the values in each `.env`:

| File | Settings |
|---|---|
| `web/.env.local` | `VITE_AUTH0_DOMAIN`, `VITE_AUTH0_CLIENT_ID` (from the SPA), `VITE_AUTH0_AUDIENCE` |
| `backend/.env` | `AUTH0_DOMAIN`, `AUTH0_AUDIENCE` |
| `mastra/.env` | `AUTH0_DOMAIN`, `AUTH0_AUDIENCE` |

The sign-in screen offers **Sign in** (keeps your current role; a new account is a student), **Join as a
student** and **Join as a lecturer**. Anyone signed in can choose to be a lecturer unless `AUTH0_LECTURER_EMAILS`
lists who may. `AUTH0_ALLOWED_EMAILS` (backend and mastra) limits sign-in to those verified addresses.

**Server-side sign-in:** alternatively set `AUTH0_DOMAIN`, `AUTH0_CLIENT_ID`, `AUTH0_CLIENT_SECRET` and
`WHISPER_SESSION_SECRET` in `backend/.env`, with a Regular Web Application whose callback is
`http://localhost:5173/auth/callback`. The session lives in an HttpOnly cookie and cross-site writes are refused.

Without these values everything runs in dev mode: the web app shows a "dev sign-in" that creates an unprotected
local account, and the backend trusts the `user_id` it is sent. Never deploy that.

## Consent and the data log

With `REQUIRE_CLOUD_CONSENT=1`, the backend refuses to send anything to a provider until consent is recorded. On
a session page the owner enters who agreed and ticks the providers they agreed to, and can withdraw at any time.
Individual use (Arena, the tutor) has the same thing at `/api/consent`, with a consent box on the Tutor page. Each
call that leaves the server is logged with the provider, a short purpose and the number of bytes, never the
content, and the people in the room can read it on the session page.

| Provider | What is sent |
|---|---|
| Gemini, OpenAI, Claude, OpenRouter, Groq, Mistral, Cloudflare | turns and key points for a comparison, or the tutor and game text |
| Cohere | key points and turn sentences, for the paraphrase check |
| YouTube | the topic, to look for tutor videos |

`WHISPER_OFFLINE_ONLY=1` blocks all of it. Offline rooms are blocked the same way for that room. `/api/health`
reports both switches.

**One process.** The backend runs as one process (the Dockerfile does), because room locks, the consent record,
live updates and rate limits are held in memory. It locks `.server.lock` in `STORAGE_DIR`, and a second process
using the same folder fails to start. Never point two backends at one database.

## Languages

A turn can be given in English, Spanish, French, German, Mandarin Chinese, Hindi, Standard Arabic, Bengali,
Portuguese, Russian or Urdu. Pick the language on the session page, or leave English selected and the app tries
to detect it.

- **Detection:** non-Latin scripts are recognised by their characters, Latin-script languages by their common
  words. Romanized Hindi, Urdu and Bengali are detected from common words; romanized Hindi and Urdu cannot be told
  apart, so they are recorded as Hindi unless Urdu is selected.
- **Translation:** the turn is translated to English for scoring and flagged for a person to check, and the next
  person gets the English text. With no AI key a small built-in glossary does the translation and keeps the
  original wording when it knows fewer than half the words; **Read aloud** then asks the browser for a voice in
  that language.
- **Limits:** detection is a word-list heuristic. A short Spanish, French, German or Portuguese sentence typed
  without accents can be taken for English, so pick the language for those.
- Text takes its reading direction from its content, so Arabic and Urdu show right to left.

## Tests

`./test.sh` from the top folder runs everything and fails if any part drops below 100% coverage. The scripts have
been run on Linux only. On Windows, try them from Git Bash with the virtual environment active.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements-dev.txt -r standalone/requirements-dev.txt
(cd web && npm ci)
(cd mastra && npm ci)
(cd standalone/mastra && npm ci)
(cd standalone/ui_tests && npm ci)
./test.sh
```

| Part | Command, from its folder | What runs |
|---|---|---|
| `backend/` | `bash cov.sh` | the `*_test.py` scripts and the pytest tests in `tests/` |
| `web/` | `npm run coverage` | Vitest and Testing Library in jsdom |
| `mastra/` | `npm run coverage` | Node's test runner |
| `standalone/` | `bash cov.sh` | `unittest` in `tests/` and `tests_extra/` |
| `standalone/mastra/` | `npm run coverage` | Node's test runner |
| `standalone/ui_tests/` | `npm run coverage` | Vitest in jsdom |

The tests replace outside services (AI providers, Auth0, the browser's speech voice) with fakes. 100% coverage
means every line ran in a test, not that every behaviour is right.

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

## Deploying (Vultr and Tiger Data)

- **Database:** create a Tiger Data service and set `TIGER_DATABASE_URL` in `backend/.env` to its `postgres://`
  string (or set `DATABASE_URL` directly). Tables are created on startup. If the host cannot be reached the
  backend logs one line and runs on the local SQLite file instead. Check with `python -m app.check storage` or
  `python -m app.check_db` from `backend/`.
- **Backend:** build `backend/Dockerfile`, mount a volume at `/data`, set the keys and `CORS_ORIGINS`, and serve
  it over HTTPS. This build has not been deployed to Vultr.
- **Mastra:** `npm run build` in `mastra/`, then `npm start` with `WHISPER_API_URL` pointing at the backend and the
  model key set. Studio is a developer console, so for a public demo put it behind access control.

## Settings reference

Copy `backend/.env.example` to `backend/.env`, `web/.env.example` to `web/.env.local`, and `mastra/.env.example`
to `mastra/.env`. Every key is optional, and a missing one switches that feature to an offline fallback.

| Variable | Where | Meaning |
|---|---|---|
| `TIGER_DATABASE_URL` | backend | Tiger Data `postgres://` string, tried first at startup |
| `DATABASE_URL` | backend | Empty means a local SQLite file |
| `SQLITE_PATH` | backend | Where the local SQLite file lives, default `backend/whisper.db` |
| `STORAGE_DIR` | backend | Where the backend keeps its files, default `backend/storage` |
| `ANALYSIS_PROVIDER` | backend | `gemini`, `openai`, `anthropic`, `openrouter`, `groq`, `mistral` or `cloudflare`. Key points, Knowledge DNA, replay, repair checks |
| `INTERVIEW_PROVIDER` | backend | Same choices. Detective, tutor, AI participants |
| `*_API_KEY`, `*_MODEL` | backend | Per provider, see **AI providers** |
| `CORS_ORIGINS` | backend | Allowed web origins, default `http://localhost:5173` |
| `YOUTUBE_API_KEY` | backend | YouTube Data API v3 for tutor videos, with search links as the fallback |
| `AUTH0_DOMAIN`, `AUTH0_AUDIENCE` | backend and mastra | When both are set, every `/api` route except `/api/health` needs a valid Auth0 access token |
| `AUTH0_ALLOWED_EMAILS` | backend and mastra | Optional. Only these verified addresses can sign in |
| `AUTH0_LECTURER_EMAILS` | backend | Optional. Only these verified addresses can become lecturer accounts |
| `WHISPER_OFFLINE_ONLY` | backend | `1` blocks every cloud call, whatever consent says |
| `REQUIRE_CLOUD_CONSENT` | backend | `1` means no provider is called for a session or user until consent is recorded |
| `VITE_API_URL` | web | Leave empty in development, because Vite proxies `/api` and `/auth` to localhost:8000 |
| `VITE_MASTRA_URL` | web | The Mastra server, default `http://localhost:4111` |
| `VITE_AUTH0_DOMAIN`, `VITE_AUTH0_CLIENT_ID`, `VITE_AUTH0_AUDIENCE` | web | An Auth0 Single Page Application. Leave empty for local dev sign-in |
| `WHISPER_API_URL` | mastra | The Python backend, default `http://localhost:8000` |
| `MASTRA_MODEL` | mastra | `provider/model` for the chat agents, with the matching provider key |

## Standalone build

`standalone/` holds Whisper Chain v4.6.1 (keyless), a separate stdlib-only build (Python standard library, plain
JavaScript front end, SQLite) with its own Mastra layer and tests. See `standalone/README.md`. Run it with
`python3 -m whisperchain serve` from that folder (port 8470). It has no accounts, so run it only for people you
trust.

## Known limits

- The offline comparison is word matching. It misses paraphrases that keep the meaning and can miss a wrong idea
  that reuses the same words, so treat it as a fallback and a second opinion.
- A room code is the invitation: anyone who has it can join a running group chain. There is no invite list.
- One person can claim several named seats, so one laptop can be passed round.
- Without Auth0 the server believes the `user_id` it is sent. Dev mode is for your own machine only.
- Results show the lecturer's original explanation, so someone in the room can paste it as their repair.
- A player who joins a co-op boss battle and never answers still gets the reward.
- Calls that can cost money (tutor, ask, replay) have no rate limit.
- The AI providers, Auth0, Tiger Data and Vultr have not been exercised against the real services in this build.
- **Voice is not working.** The code for the ElevenLabs integrations (voice tutor, live facilitator, cloud
  narration) is still in the repo but does not work, so leave `ELEVENLABS_API_KEY` empty.

## Responsible AI notes

- Knowledge gaps are visible only on the learner's own home page. Leaderboards rank XP, never errors.
- The class dashboard counts drift per idea, never per person.
- Owners can delete a room and everything in it.
- Model output is fallible: lecturers approve the key points, the DNA shows the evidence quote for each
  judgement, and the group can overrule it.
