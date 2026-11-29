# Whisper Chain: find where understanding gets lost

A voice-first, gamified learning platform. A lecturer records a short explanation and approves its key
points. Students pass it along the chain, each hearing only the previous recording. The backend
transcribes every turn and builds a **Knowledge DNA** showing how each key point survives each link
(retained, partial, omitted or distorted), and where it first changed. It then narrates a voiced replay
of those changes, checks the group's repair, and turns each learner's gaps into detective challenges
and interview questions. Learners can rate their confidence before answering and see how it compares with
their accuracy, and work through an idea with a Socratic tutor by typing or by voice. Lecturers get a
dashboard of what the class as a whole misunderstands.

## Run it locally

Three parts, one terminal each. Start them in this order: **backend, then Mastra, then the web app**.

| Part | Folder | Address | What it does |
|---|---|---|---|
| Backend (Python, FastAPI) | `backend/` | http://localhost:8000 | Sessions, scoring, Knowledge DNA, recordings, games, XP |
| Agent server (Mastra) | `mastra/` | http://localhost:4111 | The chat agents (session host, tutor, interviewer, case coach) |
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
2. Or use **Set up a new chain**. You're the lecturer. Tick **Offline room** to keep it off cloud services.
3. Record or type a short explanation (or load it from a file), then approve the key points. To catch a specific
   misconception, write a point as `A heat pump moves heat | wrong: creates heat`.
4. Open the same session code in a second browser, or a private window, as another person to take a turn.
   Or press **Add AI turn** to fill the slots with AI students.
5. When the chain finishes you get the **Knowledge DNA** report, the replay and the repair step. Question
   any finding, record a group verdict, summon a boss from the lost ideas, or download the report.
6. Also try **Arena** (detective, daily challenge, boss battle, duel), **Interview**, **Class** and **Assistants**.
7. **Confidence:** pick a question under **Check yourself**, rate how sure you are, then answer. A confident miss
   appears under **Targeted revision**.
8. **Class:** signed in as an **Educator** (choose it on the sign-in screen), press **Show example class** to see the lecturer dashboard filled with made-up Thermodynamics data.
   To try sharing, get a module code there, then join it from **Confidence** as three other users.
9. **Tutor:** pick the resistor question and answer `Because the resistor consumes current.` The tutor replies
   with questions until you reach the idea yourself.

## Lecturer intelligence dashboard

Sign in as an Educator and open **Class**. The dashboard adds up your own finished chains, plus the practice that students choose to share
with your modules: how many students took part, how many different misconceptions appeared, the repair rate, the
most misunderstood concepts, confidence against accuracy, mistakes that several students share, explanations that
may be confusing, and a recommendation for the next lecture.

Give rooms a **module** (such as Thermodynamics) when you create them, or later under **Group rooms into
modules**, then filter by it. Rooms that use the same key point wording are added together.

### Practice, games and interviews

1. On **Class**, under **Collect practice, game and interview results**, name a module and press **Get a module
   code**. Use the same name as your rooms to see both together.
2. A student opens **Confidence**, enters the code under **Share with a module**, ticks the agreement and joins.
3. From then on their quiz answers, checks, tutor questions, daily challenges, boss battles, duels, detective cases and
   technical or viva interviews count in that module, with the confidence rating where they gave one.

Earlier results stay private. A student in several modules picks which one receives new results, or none. Leaving
a module, or the lecturer pressing **Stop collecting**, removes those results from the totals; the student keeps
their own history. Behavioural and graduate interviews have no accuracy score, so they are not counted.

| Figure | How it is worked out |
|---|---|
| Students | people with a turn in a counted (finished) chain or a shared practice result. Your own turns and results are left out |
| AI participants | left out unless you tick **Include AI participants**. The screen then says Participants and warns that the figures do not describe a real class |
| Misunderstood | share of the students assessed on a concept who changed its meaning. In a chain, a student is assessed only if they heard the concept intact |
| Misconceptions | different (concept, mistake) pairs. A mistake gets its own name when it matches a `\| wrong: …` phrase on the key point; the rest, including the built-in questions, count once per concept |
| Repair rate | of the ideas lost in chains, the share recovered in a repair attempt, over chains that tried one |
| Practice accuracy | per topic, each student's average, then the average of those |
| Confidence and Raters' accuracy | the same averages over students who rated that topic |
| Sure but wrong | of the students who rated a topic, the share with at least one answer at 70% confidence or more and accuracy under 60% |
| Recurring misconceptions | named or unnamed mistakes shared by at least the minimum number of students |
| Teaching materials | per lecturer explanation in chains, the share of ideas lost at the first listen and overall |
| Recommendation | built-in rules from the top concept and topic. With an AI key, **Ask AI for a recommendation** has a model write one |

Concept rows use only ideas written by you or built into the app: your rooms' key points, the built-in questions,
the daily challenge and the built-in boss. Ideas that students typed (own topics, duels, detective cases) and
questions made by a model count towards the topic figures only.

- **Privacy:** totals only, never names, answers or per-student results. Nothing is shown until 3 students have
  results, and each concept, topic, confidence figure, shared mistake and material needs 3 students of its own.
  Raise this with `INSIGHTS_MIN_STUDENTS`; it cannot go below 3. A topic name that a student typed appears once
  3 students share it. Small groups can still give things away: 100% of 3 students means all three, and someone
  who watches the totals while one student joins or leaves could work out that student's result. The existing
  room pages still show the lecturer each turn with the speaker's name.
- **AI recommendation:** sends only concept wording, counts, percentages, the common mistake you listed, and
  topic figures for your own or built-in material. No student words or names, and nothing from offline rooms or
  offline practice. An answer that quotes a percentage which is not in the results is discarded and the built-in
  rules are shown. That check covers percentages only, so read the advice before acting on it. With
  `REQUIRE_CLOUD_CONSENT=1` your own consent is needed.
- **Check it with your key:** `python -m app.check recommendation` (in `backend/`) sends the made-up example class
  to the first configured provider, prints the answer, and fails if the reply is unreadable or invents a
  percentage. It sends no real data.
- **Show example class** is made-up data (48 students, 12 misconceptions, 83% repair rate) run through the same
  calculation. It is labelled on screen and nothing is saved.
- **Limits:** accuracy depends on how each answer was marked, so check the source before acting on a surprising
  figure. The latest 200 rooms are counted. In named-seat rooms players are names without accounts, so someone
  who also practises is counted twice. Anyone with a module code can join it.

## Organisations and billing

**Class → Open organisation** lets lecturers group together.

- The person who creates an organisation is its admin and shares an invite code. A lecturer belongs to one
  organisation. Admins can issue a new code, remove people and make other admins.
- Each lecturer decides which of their modules to share. Members then see one row per shared module (lecturer,
  students, misconceptions, repair rate, top concept, sure but wrong) and totals. A module under the minimum
  group size shows no figures and is left out of the totals. Leaving takes your modules with you.
- The free plan has 3 lecturer seats and the institution plan 100 (`FREE_SEATS` and `PAID_SEATS` in
  `backend/app/routers/orgs.py`). Seats are the only paid limit. If a subscription lapses, members stay and new
  joins stop at the free limit.

Billing uses Stripe Checkout and the Stripe customer portal. No price is set in the code. Start in Stripe test mode:

1. Create a recurring price, and turn on the customer portal in the Stripe dashboard.
2. Add a webhook to `https://your-server/api/billing/webhook` with the events `checkout.session.completed`,
   `checkout.session.async_payment_succeeded`, `customer.subscription.updated` and
   `customer.subscription.deleted`. On your own computer, `stripe listen --forward-to
   localhost:8000/api/billing/webhook` prints the signing secret.
3. Set `STRIPE_SECRET_KEY`, `STRIPE_PRICE_ID`, `STRIPE_WEBHOOK_SECRET` and `WHISPER_BASE_URL` in `backend/.env`.
4. Run `python -m app.check billing`. It reads the price and makes no checkout or charge.
5. Upgrade from the organisation page, pay with a Stripe test card, then press **Refresh**.

The plan changes only when a correctly signed event arrives. Card details are entered on Stripe's pages and never
reach this app, which sends the price id, the organisation id and, once there is one, the Stripe customer id.
**This has been tested with a mocked Stripe and locally signed events, never against a Stripe account.** Not
handled here: invoices, tax, refunds, and two admins paying separate checkouts (cancel the extra one in Stripe).
Use sign-in (Auth0) before taking real payments, because without it anyone who knows a user id can act as them.

## Confidence vs competence

Before an answer, the learner rates their confidence from 0 to 100%. The answer is then marked, and the two
numbers are compared. Nothing is guessed from voice, tone or typing behaviour.

| Result | Rule |
|---|---|
| Overconfident | confidence is at least 15 points above accuracy |
| Underconfident | accuracy is at least 15 points above confidence |
| Well calibrated | the two are less than 15 points apart |
| Flagged for revision | confidence 70% or more and accuracy under 60% on a question |

For example, Thermodynamics at 95% confidence and 40% accuracy is overconfident and flagged, Electronics at
50% and 90% is underconfident, and Mechanics at 85% and 85% is well calibrated.

- **Accuracy** is the share of the key ideas the answer got right (a partly covered idea counts half). The
  detective gives 50% for finding the error and 50% for explaining it. Interviews use the technical accuracy
  score, mapped from 1-5 to 0-100%.
- **Per topic** figures are the average of the last 5 rated answers. A revision item stays until your latest
  rated answer to that question is no longer a confident miss.
- **Where the rating is asked:** Check yourself (required), the tutor, detective, daily challenge, boss battle,
  duel, and technical or viva interviews (all optional, with **Answer without rating**). Chain turns and
  behavioural or graduate interviews are not rated.
- The daily challenge counts only your first try of the day. A duel counts once both people have explained. The
  tutor compares your rating with your first, unaided answer.
- Check yourself hides the missed ideas, so you can still work them out. **Work it out with the tutor** opens
  the missed question in the tutor.
- Results are visible on your own Confidence page. If you join a module there, later results also count in that
  module's totals (see Lecturer intelligence dashboard). Results from offline rooms are not shared with the chat
  agents, and deleting a room deletes its results.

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
`REQUIRE_CLOUD_CONSENT=1`, tick ElevenLabs in the consent box on the Tutor or Confidence page (or on the room
page for a chain turn). Offline questions and offline rooms never connect. Each connection appears in the data
log. A single conversation question accepts at most 30 answers.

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
  test/                Vitest tests for the screens, hooks and clients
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
    socratic_agent.py  python -m app.socratic_agent: creates the Socratic voice agent
    db.py              SQLAlchemy models (SQLite locally, Tiger Data/Postgres in production)
    datalog.py         offline rooms, cloud consent and the log of what left the server
    check_db.py        python -m app.check_db: which database was reached
    check.py           live checks: provider keys, storage, the AI recommendation, Stripe
    ai/                structured outputs routed per task, and the JSON schemas models must return
    services/          knowledge_dna, participants, interview, detective, tutor, socratic, calibration,
                       courses, insights, billing, xp, voice, storage, heuristics, realtime
    routers/           users, sessions, interviews, arena, games (daily, boss, duels), learning
                       (confidence and Socratic tutor), insights (lecturer dashboard), modules (sharing),
                       orgs (organisations and billing), extras (sample, lecture-to-chain, drift table,
                       upload check)
    wc/                the Whisper Chain engine: meaning-flip rules, translation glossary, upload check,
                       question bank, Socratic questions, game content, sample voices, example class
  smoke_test.py        the demo flow end to end, offline
  auth_test.py         sign-in and cross-user rules
  merge_test.py        scoring rules, class tools, games and upload check
  consent_test.py      consent, offline switch, data log, database fallback, provider calls against a fake server
  learning_test.py     confidence comparison, Socratic tutor, voice setup and consent
  insights_test.py     lecturer dashboard figures, privacy rules, modules, AI recommendation
  sharing_test.py      module sharing, practice figures, AI participants, the recommendation check
  orgs_test.py         organisations, seats, shared modules, Stripe checkout and webhook

standalone/ Whisper Chain v4.6.1 (stdlib Python, plain JS front end), with its own tests
test.sh     runs every test with coverage, the web build and the type checks
```

## What's implemented

| Proposal phase | Status |
|---|---|
| 1. Core MVP | Rooms with codes, lecturer reference (audio or text), key-point extraction and approval, sequential turns that each hear only the previous one, speech-to-text (ElevenLabs, Gemini fallback), Knowledge DNA with first change and checked evidence quote per key point, voiced replay, group repair |
| 2. Engagement | Labelled AI participants (6 styles), Whisper Interview with feedback, pressure mode and answer timer, Misconception Detective, daily challenge, XP with daily caps, streaks, badges, opt-in individual and group-normalised leaderboards, Postgres (Tiger Data) support, Docker for Vultr |
| 3. Extensions | Reverse Whisper (with recovery comparison), adaptive memory (gaps feed detective and interviews), individual mode, boss battles (solo and co-op), explanation duels, lecture notes to chain, file upload check, class dashboard. **Not built:** revision planner, skill tree |
| 4. Stretch | Spanish, French and German turns. Not built: guilds, university wars, peer teaching, library, Solana |

Also built:

- **Group verdicts and Ask the tutor:** the group can overrule a Knowledge DNA cell (with a reason, undoable) and
  question any finding.
- **Offline rooms:** the backend uses no cloud AI, voice or search service for that room, and the web app and
  agent tools don't hand its content to the chat agents.
- **Data log:** each cloud call the backend makes (service, purpose, size, never content). Download it with the
  chain report.
- **Read aloud:** the browser's own voice reads handoffs and replays when there is no cloud narration.
- **Confidence vs competence:** a rating before answers, per-topic comparison and targeted revision.
- **AI Socratic tutor:** guided questions by text or ElevenLabs voice.
- **Lecturer intelligence dashboard:** class totals, misunderstood concepts, confidence against accuracy and a
  teaching recommendation, with opt-in sharing from students.
- **Organisations:** shared module totals across lecturers, with Stripe subscription billing (not yet run against
  Stripe).

The last four are in the main app (`backend/` and `web/`) only, not in `standalone/` or the Mastra chat agents.

Not done yet: retention limits, and restricting Mastra memory threads to their owner (thread ids are random, but
any signed-in user who knew one could read it).

## Confidence quiz

Open **Quiz** in the top bar (`#/quiz`). It is a separate multiple-choice check next to the Confidence page above. Pick Thermodynamics, Electronics or Mechanics (five multiple-choice questions each).
Before each answer the student sets a confidence slider from 0 to 100. The backend grades the answer and keeps the
confidence and the result together, then compares average confidence with accuracy for each topic once three
answers are in.

| Reading | Rule |
|---|---|
| Possible misconception | Confidence 70% or more with accuracy 50% or less. The topic gets a button into the scripted lessons for targeted revision |
| Overconfident | Confidence at least 20 points above accuracy |
| Underconfident | Confidence at least 20 points below accuracy |
| Well calibrated | Anything closer than that |

Example readings, shown on the page as examples: Thermodynamics 95% confidence and 40% accuracy (possible
misconception), Electronics 50% and 90% (underconfident), Mechanics 85% and 85% (well calibrated). Questions answered
with 70% confidence or more and wrong are listed as "sure but wrong". Nothing is inferred from the student's voice or
emotion, only from the numbers they enter and the answers they give.

API: `GET /api/calibration/topics`, `GET /api/calibration/questions?topic=`, `POST /api/calibration/answer`,
`GET /api/calibration/report`, `DELETE /api/calibration/answers`. Questions live in `backend/app/wc/calibration_bank.py`,
the rules in `backend/app/services/calibration.py`. Students see only their own results, and they can clear them. Answers count in a lecturer's totals only while the student shares with one of that lecturer's modules.

## Lecturer practice insights

The chain-based class dashboard sits at the top of **Class** (see Lecturer intelligence dashboard above). In addition, lecturer accounts get a **Practice insights** item in the top bar (`#/insights`), which also draws on duels, boss fights, and the confidence ratings and quiz answers that students share with the lecturer's modules. Students who open the address see a short refusal.

For each topic the page shows how many students took part, how many misconceptions surfaced and the repair rate, then a ranked bar list of the most misunderstood concepts with the percentage of students affected, and a short teaching recommendation for the next lecture.

- Cohort: students in chain sessions the lecturer owns, the lecturer's finished duels, boss fights played in those sessions, and, from those students only, the confidence ratings and quiz answers given while sharing with one of the lecturer's modules. Joining a chain shares nothing by itself, and leaving the module or **Stop collecting** removes them. Quiz answers saved by an earlier version have no module and are not counted.
- A misconception is one student and one concept with a distorted or confidently wrong event. It counts as repaired when a later event on that concept is correct, or the last repair attempt was retained.
- Privacy: only aggregates are returned, never names or ids. Any topic or concept with fewer than 3 students is hidden.
- The recommendation comes from rules, and is reworded by the AI model when a key is configured. The panel says which one produced it. Offline rooms and offline games are counted on the page but never sent to the model.
- With no real data yet, the page shows a card labelled **Example data** (Thermodynamics, 48 students, 12 misconceptions, 83% repair). Once real results exist, the example is behind a checkbox.

Both dashboards refuse student accounts (403). The Class dashboard API is `/api/insights`. API: `GET /api/lecturer/insights?user_id=` (403 for non-lecturers). Code: `backend/app/services/insight.py`, `backend/app/routers/insight.py`, `web/src/pages/InsightsPage.tsx`.

## Fixes from the coverage pass

Found while writing tests, and each now has a test:

**Web app**
- The voice lesson could start the microphone while the tutor was still talking, or play two replies over each other.
- Stopping the ElevenLabs voice left the reply waiting for ever and never released its audio.
- A chat agent's reply could be lost when a line ending was split between two network packets.
- The live facilitator's "highlight on screen" never found the key point.
- **New chat** kept the old chat's pending approval and error on screen.
- Two facilitator challenges raised in the same millisecond shared an ID, and a fractional recording number crashed playback.
- A failed **Clear my results** on the Quiz page showed nothing.
- Lessons that can use the ElevenLabs voice now show the cloud consent box.

**Backend**
- Server sign-in error messages lost their brackets, and `/api/health` listed one key twice.
- The upload check could fail on a damaged file, and dropped a PDF's details when its text could not be read.

**Standalone build**
- A second click while the browser was still asking for the microphone started a second recording, and leaving
  screen-free mode at that moment left the microphone on.
- Opening another chain during a recording saved the audio to the wrong chain, and a live voice conversation stayed
  attached to the old one.
- In the Arena, a refused turn, answer or attack wiped what you had typed. Several other failed actions showed nothing.
- Interview answers after a timed interview reported the wrong time taken.
- Screen-free mode erased its own error messages, and starting twice left two **Fill the example transcripts** buttons.
- The upload check had gaps in its handling of unsafe XML and kept PDF details it should not.
- A Gemini reply could show a quote that nobody said.
- The database fallback crashed instead of using the local store.
- The TypeScript engine disagreed with Python on half-way rounding, unusual spaces and line breaks, emoji and sort order.
- The agent server answered a stray cookie or badly formed request with a server error.

**Mastra agent server**
- The offline comparison treated some unusual space characters differently from Python.

## Earlier fixes

- Socratic matching checks the common mistakes before the good answers, works clause by clause, and understands negation and direction ("heat does not flow hot to cold" is no longer praised). Covered for every lesson and step in `backend/calibration_socratic_test.py`.
- Two replies sent at once no longer lose a turn: turn storage is locked per conversation and the row is read with a database lock.
- Confidence checks count each question once, using the latest attempt, and need three distinct questions before giving a verdict. Boolean, float and string values for confidence and choice are rejected.
- An unfinished scripted lesson is restored after a reload. "Go again" starts a new one.

## Scripted Socratic lessons

Open **Lessons** in the top bar (`#/socratic`). This is the offline, keyless tutor with ready-made conversations next to the AI tutor above. Pick a conversation (current through a resistor, heat and cold, force and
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

With sign-in on, the live-update websocket needs it too (the web app sends the token as its first message, or the
browser sends the sign-in cookie), and a recording is served only to someone who may hear it: the people entitled to the
room's results, the speaker for their own turn, the next speaker for the handoff, and the owner of an interview.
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
| Socratic voice tutor | ElevenLabs | `ELEVENLABS_API_KEY`, `ELEVENLABS_SOCRATIC_AGENT_ID` (or `python -m app.socratic_agent`) |
| Voiced replay, voice tutor, scripted lessons voice | ElevenLabs | `ELEVENLABS_API_KEY`, `ELEVENLABS_AGENT_ID`, `ELEVENLABS_VOICE_ID` |

If the preferred provider has no key or fails, the next configured one is tried, then the offline rules.
Set the model variables to models your keys can use, and check a key with one tiny call:

```bash
python -m app.check gemini
python -m app.check recommendation
python -m app.check billing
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

**Class** and the lecturer setup can load `.pptx`, `.docx`, `.pdf`, text and image files (up to 25 MB). This is
copyright-risk and image screening, not a verdict. Each file ends in one of four states:

| State | Meaning | Text |
|---|---|---|
| `passed` | nothing flagged and every picture found was checked | loaded into the box |
| `flagged` | copyright notices or rights metadata, a match with a page found online (web search ticked), or a picture the model scored as not safe for work | withheld |
| `partial` | nothing flagged, but one or more pictures could not be checked (unreadable, an unsupported format, or over the limits) | loaded only if you press **Load the text anyway** |
| `unchecked` | nothing flagged, but no picture was checked, usually because the model is not installed | the same |

Overlap with an earlier upload by the same person under another file name is shown as a notice and no longer flags the
file. Only the first 30,000 characters are returned (12,000 on **Class**), and the screen says when text was cut.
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
| Leave or enter pressure mode | `PATCH /api/interviews/{id} {user_id, pressure}` |
| Sample chain / notes to chain | `POST /api/sample {user_id}`, `POST /api/lecture {user_id, title, notes, students, points}` |
| Turn in another language | add `lang=` to the turn form: `en es fr de zh hi ar bn pt ru ur` |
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
| Lecturer dashboard | `GET /api/insights?user_id=&course=&include_ai=`, `/api/insights/example` |
| Teaching recommendation | `POST /api/insights/advice {user_id, course, example, include_ai}` |
| Module sharing | `GET`, `POST /api/modules {user_id, name}`, `DELETE /api/modules/{id}?user_id=` |
| Join, choose, leave | `POST /api/modules/join {user_id, code, agree}`, `PUT /api/modules/current {user_id, module_id}`, `DELETE /api/modules/{id}/membership?user_id=` |
| Organisations | `GET`, `POST /api/orgs {user_id, name}`, `POST /api/orgs/join {user_id, code}`, `/api/orgs/{id}/invite-code` |
| Members and shared modules | `PUT`, `DELETE /api/orgs/{id}/members/{member_id}`, `PUT /api/orgs/{id}/modules/{module_id} {user_id, shared}` |
| Organisation totals | `GET /api/orgs/{id}/insights?user_id=` |
| Billing | `POST /api/orgs/{id}/billing/checkout`, `/billing/portal {user_id}`; Stripe calls `POST /api/billing/webhook` |
| Set a room's module | `course` when creating, or `PUT /api/sessions/{code}/course {user_id, course}` |
| Confidence report | `GET /api/confidence?user_id=` |
| Rate a game answer | add `confidence` (0-100) to the detective, daily, boss, duel or interview answer |
| Built-in questions | `GET /api/practice/questions` |
| Start a check or tutor question | `POST /api/practice {user_id, mode: check|tutor, bank_id}` (or `topic` + `fact`, `record_id`, `session_code` + `turn_id`; `offline`) |
| Rate, then answer a check | `PUT /api/practice/{id}/confidence`, `POST /api/practice/{id}/answer {user_id, text}` |
| Talk to the tutor | `POST /api/practice/{id}/reply {user_id, text}`, `/reveal` |
| Voice conversation | `POST /api/practice/{id}/voice {user_id}` → signed URL and agent variables |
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

## XP and badges

| Activity | XP | Counted per day |
|---|---|---|
| Whisper Chain turn that touches at least one key point | 30 | up to 5 |
| Successful knowledge repair | 50 | up to 5 |
| Group challenge completed (two or more people), or co-op boss defeated | 100 | up to 5 |
| Daily challenge or detective solved | 20 | once |
| Boss defeated solo | 60 | up to 5 |
| Mock interview completed | 50 | up to 5 |
| Better than last time (interview or duel) | 40 | up to 5 |
| Every 7-day streak | 150 | once |

The group leaderboard lists open rooms where at least two people earned XP. Streak days are counted in UTC. On
Postgres a per-person lock keeps awards that arrive at the same moment inside these limits.

Badges mark the first time you earn each kind of XP. A group repair counts as a group challenge when the people who
spoke in the chain and the person repairing it add up to at least two. Named speakers sharing one screen count
separately.

## ElevenLabs tutor agent

This is the tutor on a chain's results page (the Socratic tutor above has its own agent). Create a
Conversational AI agent and put its ID in `ELEVENLABS_AGENT_ID`. Turn on authentication so only signed URLs from
`GET /api/tutor/signed-url?user_id=&code=` work. With `code` the room's consent applies and offline rooms are
refused; without it your own consent applies. With `code` the signed URL is given once the chain has finished (the room
owner can have it at any time). The tutor endpoint returns `agent_variables` to pass as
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

`./test.sh` from the top folder runs everything and fails if any part drops below 100% coverage. At the last run the
backend had 231 pytest tests plus the 18 scripts, the web app 420 tests, `mastra/` 59, the standalone Python 508
(1 skipped with `psycopg` installed, 8 without it), its TypeScript 75 and its page scripts 107. The scripts have been run on Linux
only. On Windows, try them from Git Bash with the virtual environment active.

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
| `backend/` | `bash cov.sh` | the 18 `*_test.py` scripts and the pytest tests in `tests/` | lines and branches of `app/` |
| `web/` | `npm run coverage` | Vitest and Testing Library in jsdom | statements, branches, functions and lines of `src/` |
| `mastra/` | `npm run coverage` | Node's test runner | lines, branches and functions of `src/` |
| `standalone/` | `bash cov.sh` | `unittest` in `tests/` and `tests_extra/` | lines and branches of `whisperchain/` |
| `standalone/mastra/` | `npm run coverage` | Node's test runner | lines, branches and functions of `src/` and `web/` |
| `standalone/ui_tests/` | `npm run coverage` | Vitest in jsdom | statements, branches, functions and lines of `app.js` and `arena.js` in `standalone/whisperchain/static/` |

With `google-chrome` on the PATH, `test.sh` also runs the two browser click-throughs (`standalone/tests/run_browser.py`
and `standalone/mastra/test/browser.ts`). Without it they are skipped and the script says so.

Not part of the coverage figures:
- `web/src/types.ts` holds type declarations only.
- `standalone/whisperchain/static/vendor/` is the third-party ElevenLabs browser library.
- HTML, CSS and shell scripts.
- Build and helper scripts, such as `build.mjs` and the `make_parity.py` fixture generators.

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
`backend/scan_libraries/`. They're recreated on the next start. An existing database gains the two new tables
(`confidence_records`, `practice_items`) and the room `course` column on startup, with nothing to migrate by hand.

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
| `AUTH0_DOMAIN`, `AUTH0_AUDIENCE` | backend and mastra | Your tenant, for example `whisper-chain.us.auth0.com`, and the Auth0 API identifier. When both are set, every `/api` route except `/api/health` needs a valid Auth0 access token. Mastra reads the same values, requires a token for every call and forwards it to the backend so the agents act as the signed-in user. A partly filled-in set of `AUTH0_` settings stops the server at start-up instead of running with sign-in off |
| `WHISPER_OFFLINE_ONLY` | backend | Set to `1` (`OFFLINE_ONLY` also works) to block every cloud call, whatever consent says |
| `REQUIRE_CLOUD_CONSENT` | backend | Set to `1` so that no provider is called for a session or user until consent for it is recorded, and nothing is sent if the data log cannot be written |
| `AUTH0_ALLOWED_EMAILS` | backend and mastra | Optional. Only these verified addresses can sign in |
| `AUTH0_LECTURER_EMAILS` | backend | Optional. When set, only these verified addresses can become lecturer accounts. Accounts that are already lecturers stay so |
| `VITE_API_URL` | web | Leave empty in development, because Vite proxies `/api` and `/auth` to localhost:8000 |
| `VITE_MASTRA_URL` | web | The Mastra server, default `http://localhost:4111` |
| `VITE_AUTH0_DOMAIN`, `VITE_AUTH0_CLIENT_ID` | web | An Auth0 Single Page Application. Leave empty to run with local dev sign-in |
| `VITE_AUTH0_AUDIENCE` | web | The Auth0 API that the backend and Mastra both trust, the same value as their `AUTH0_AUDIENCE` |
| `ELEVENLABS_SOCRATIC_AGENT_ID` | backend | Optional. An existing Socratic voice agent; otherwise the one saved by `python -m app.socratic_agent` is used |
| `INSIGHTS_MIN_STUDENTS` | backend | Smallest group the lecturer dashboard will show, default and minimum 3 |
| `STRIPE_SECRET_KEY`, `STRIPE_PRICE_ID`, `STRIPE_WEBHOOK_SECRET` | backend | All three turn organisation billing on. See Organisations and billing |
| `WHISPER_API_URL` | mastra | The Python backend, start it first, default `http://localhost:8000` |
| `MASTRA_MODEL` | mastra | `provider/model` for the conversational agents. `google/gemini-3.8-flash` needs `GOOGLE_GENERATIVE_AI_API_KEY`, `openai/gpt-6.1-sol` needs `OPENAI_API_KEY`, `anthropic/claude-opus-5.5` needs `ANTHROPIC_API_KEY` |

## Consent and the data log

With `REQUIRE_CLOUD_CONSENT=1`, the backend refuses to send anything to a provider until consent is recorded. On a session page the owner enters who agreed and ticks the providers they agreed to, and can withdraw at any time. Individual use (Arena, interviews, the tutor) has the same thing at `/api/consent`, with a consent box on the Tutor and Confidence pages. Each call that does leave the server is logged with the provider, a short purpose and the number of bytes, never the content, and the owner and the people in the room can read it on the session page (`GET /api/sessions/{code}/data-log`).

| Provider | What is sent |
|---|---|
| Gemini, OpenAI, Claude, OpenRouter, Groq, Mistral, Cloudflare | transcripts and key points for a comparison, or the interview text |
| Cohere | key points and transcript sentences, for the paraphrase check |
| ElevenLabs | audio to transcribe, or the text to be spoken |
| YouTube | the topic, to look for tutor videos |
| Stripe | the price id, organisation id and customer id, only when an admin opens checkout or billing. It is logged but is not covered by the AI consent box |

`WHISPER_OFFLINE_ONLY=1` blocks all of it. Offline rooms are blocked the same way for that room. `/api/health` reports both switches.

Without `REQUIRE_CLOUD_CONSENT`, a log entry that cannot be written is only reported in the server output. With it, the
cloud call is not made: the feature falls back to its offline behaviour where it has one, and otherwise answers 503.

The backend runs as one process (the Dockerfile does), because room locks, the consent record, live updates and rate
limits are held in memory. It locks `.server.lock` in `STORAGE_DIR`, and a second process using the same folder fails to
start with a message saying so. Asked for several workers, uvicorn stops altogether. The lock cannot see a copy on
another machine, or one with a different storage folder, so never point two backends at one database.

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

**Confidence and Socratic tutor.** `learning_test.py` covers the comparison rules, 36 sample answers to the six
built-in questions, the dialogue above, reveal, own topics, every rated game, offline rooms, consent, the data
log and room deletion. The AI path is tested with a fake model and the ElevenLabs calls with a mocked server.
The web screens and the voice conversation were walked through in Chrome against a stand-in ElevenLabs
websocket. **No live ElevenLabs conversation and no live AI model was run**, so how natural the voice sounds and
how well a real agent follows its instructions still need checking with your keys. Offline marking matches
wording: it can mark a correct answer wrong or accept a wrong one, especially outside the sample phrasings, and
treats a very short answer cautiously. Its figures are an early signal, not a grade.

**Lecturer dashboard.** `insights_test.py` and `sharing_test.py` cover the figures from chains and from every
kind of practice, opting in and out, the minimum group size, module filtering, ownership, offline rooms and
practice, AI participants, consent, what is sent to a model, the invented-percentage check and room deletion. The
screens were walked through in Chrome, and 48 simulated students submitting at once ran without errors on SQLite
and Postgres. The AI recommendation is tested with a fake model only: run `python -m app.check recommendation`
with your key. **The dashboard has not been tried with a real class**, and a simulation cannot stand in for one.

**Organisations and billing.** `orgs_test.py` covers roles, seats, sharing, hidden small groups, what checkout
sends, webhook signatures, event order and downgrades. Stripe is mocked. **No Stripe account, test mode included,
has been used.**

**The web app and the standalone page.** Their coverage tests run in jsdom with a stand-in backend. The microphone,
speech recognition, browser voice and ElevenLabs SDK are replaced with fakes, so layout, styling and real devices are
not tested by them.

**Access, limits and screening.** `tests/test_audit.py` covers private results, the handoff, hidden comparisons,
recording access, websocket sign-in, the lecturer list, copyright notices in typed text, recording limits and cleanup,
replay reuse, XP rules, the data log and slow listeners, with Auth0 replaced by a fake token check. The XP lock was also
tried once by hand on Postgres 16: 12 awards sent at once gave 5 (the daily limit) and 12 for the same turn gave 1;
with the lock removed all 12 were granted each time.

`tests/test_participation.py` covers who can add AI turns, repair, replay, open a tutor and speak
in a solo room, the group reward, offline rooms in lists, consent removal, and requests arriving at the same moment
(turn and finish, repairs, interview answers, detective and daily answers). The same-moment tests ran on SQLite.

**Known limits left as they are.**
- A room code is the invitation: anyone who has it can join a running group chain, which puts them in the room and
  gives them its results when it finishes. There is no invite list or way to lock a room.
- One person can claim several named seats, so one laptop can be passed round.
- Without Auth0 the server believes the `user_id` it is sent and serves recordings to anyone who has the address. Dev
  mode is for your own machine only.
- The `X-Whisper-Client: agent` header that keeps offline rooms from the chat agents is sent by the app's own tools. It
  is not a security boundary against a client that leaves it off.
- Locks, the consent cache and live updates are per process, so run one backend process.
- Results show the lecturer's original explanation, so someone in the room can paste it as their repair.
- A player who joins a co-op boss battle and never answers still gets the reward.
- Calls that can cost money (tutor, ask, replay, lesson speech, interview marking) have no rate limit.
- Any signed-in user with a room code can listen for its live updates, which carry only the status and turn count.
- Calibration questions can be answered again after the answer has been shown.
- The duel's "better than last time" XP can be earned by reusing a topic with easier key points.

With Auth0 on, the standalone agent server asks for sign-in on its scoring routes too, so the Python app then
scores locally. `facilitator.py` and `socratic_agent.py` in `backend/app/` now share their setup through `voiceagent.py`.

**The rest of the app.**

The ElevenLabs flows, Auth0 sign-in, Gemini, OpenAI, Claude, Tiger Data and Vultr were not exercised against the real services in this merge. The Groq, Mistral, OpenRouter, Cloudflare and Cohere calls, the consent rules and the data log are tested against a local fake server. In an earlier standalone build, Gemini, Groq, Cohere and OpenRouter were called live. ElevenLabs was refused for "unusual activity", Mistral answered HTTP 402 for billing, and the Cloudflare token was rejected. Check the ElevenLabs voice and agent IDs on first use.

The offline comparison is word matching. It misses paraphrases that keep the meaning and can miss a wrong idea that reuses the same words, so treat it as a fallback and a second opinion. There is no local speech recognition, so offline transcripts are typed. Chrome's MediaRecorder is the only recording path tested.

## Standalone build

`standalone/` holds Whisper Chain v4.6.1 (keyless), the stdlib-only build (Python 3.10 standard library, plain JavaScript front end, SQLite) with its own Mastra layer and tests. It is a complete second implementation of the same idea. See `standalone/README.md`, `standalone/BUILD.md`, `standalone/DEMO.md` and `standalone/TECHSTACK.md`. Run it with `python3 -m whisperchain serve` from that folder, which serves on port 8470. Its own Tiger Data store is `TIGER_DATABASE_URL` with `requirements-tiger.txt` (psycopg), and `standalone/deploy/` has its Dockerfile and Vultr notes. It has no accounts: whoever types a name is treated as that person, so run it only for people you trust. In a room chain, only a name that holds a seat can submit a reverse whisper. The Tiger Data support in the main app goes through `DATABASE_URL` and asyncpg instead, with the unreachable-host fallback and the `sslmode` handling ported from that store.


## Responsible AI notes

- Audio uploads require `consent=true`. Owners can delete a room with all its recordings.
- Transcription doubts are reported separately (`transcription_concerns`) from conceptual errors.
- Knowledge gaps are visible only on the learner's own profile. Leaderboards rank XP, never errors.
- The class dashboard counts drift per idea, never per person. Practice reaches a lecturer only after the student
  agrees, and only as group totals.
- Upload fingerprints are stored per user, as hashes, outside the folder that serves recordings.
- Model output is fallible: lecturers approve the key points, and the DNA shows the evidence quote for each judgement.

## Named seats, live facilitator and server-side sign-in

- **Named seats:** pick Named seats when creating a room. Each turn belongs to a named seat, taken from its own device or by passing one laptop round. Only the person in a seat, or the lecturer, can speak for it. The lecturer can fill every empty seat with AI participants. API: `POST /api/sessions/{code}/seats {user_id, name}`, `DELETE /api/sessions/{code}/seats/{index}?user_id=`, `POST /api/sessions/{code}/fill-ai {user_id}`.
- **Live voice facilitator:** run `python -m app.facilitator` once in `backend/` to create the ElevenLabs agent, or set `ELEVENLABS_FACILITATOR_AGENT_ID`. It needs `ELEVENLABS_API_KEY` and the room's cloud consent for ElevenLabs. Offline rooms and non-members are refused. API: `POST /api/sessions/{code}/facilitator {user_id}`, `GET /api/sessions/{code}/brief?user_id=`.
- **Server-side Auth0 sign-in:** set `AUTH0_DOMAIN`, `AUTH0_CLIENT_ID`, `AUTH0_CLIENT_SECRET` and `WHISPER_SESSION_SECRET` in `backend/.env`, with a Regular Web Application in Auth0 whose callback is `http://localhost:5173/auth/callback`. The session lives in an HttpOnly cookie and cross-site writes are refused.
- **Email allowlist:** set `AUTH0_ALLOWED_EMAILS=ada@example.ac.uk,bo@example.ac.uk` in `backend/.env` and `mastra/.env`. Only those accounts, with an email Auth0 has verified, get in, for cookies and bearer tokens alike. When Mastra has the list, it lets someone in only if the backend says it is applying one too (`GET /api/me/access`).
- **Mastra compare-chain workflow:** judges every turn against every key point with the offline rules and no model call. `npm test` in `mastra/` checks the port against saved Python results.

None of these were run against real Auth0 or ElevenLabs. The tests use test keys and mocked responses.

## Merged build notes

This build merges two independent implementations of the same two features. The Confidence page, the AI tutor (**Tutor**), confidence ratings inside the Arena games and interviews, the Targeted revision list, per-user cloud consent and the ElevenLabs tutor agent (`python -m app.socratic_agent`) come from one side. The multiple-choice **Quiz**, the scripted **Lessons** with the negation-aware matcher, the Lecturer practice insights page and the concurrency fixes come from the other. The chain-based Lecturer intelligence dashboard on the Class page (module filter, recurring mistakes, materials, advice with consent) is from the first side, and the practice insights page adds duels, boss fights and confidence data. Both sets of routes are live (`/api/confidence`, `/api/practice` and `/api/calibration`, `/api/socratic`) and the lecturer dashboard reads from all of them.

## Round notes

- The scripted Socratic lessons now recognise "Heat flows from hot to cold" and an explicit denial such as "It is false that resistors use up current", while wrong ideas such as "Cold flows into the drink" or "False, resistors use up current" are still challenged. Traps can carry an `except` list of phrases that mean the heat-flow idea is being stated correctly.
- The top bar wraps onto a second row below 1520px wide, and wraps its links onto more rows whenever they would not fit, so every link, including the lecturer ones, stays visible.

## Hardening notes

- Organisation endpoints are for lecturer accounts only, and so are opening and closing a module. Students get 403 on creating or joining an organisation, reading organisation insights and billing, but can still join a module with its code to share their results.
- Wrong organisation and module codes are throttled in memory: 5 per user and 20 per address in 10 minutes, then 429 with Retry-After. Each attempt is counted before the code is looked up, so guesses sent all at once are limited too. The counters reset on restart and are per server process.
- The per-address limit uses the address the backend sees. Behind a reverse proxy everyone shares the proxy's address unless uvicorn is told to trust it: set `FORWARDED_ALLOW_IPS` to the proxy's IP. In development the Vite proxy makes every browser look like the same address.
- A person chooses student or lecturer when signing up. With Auth0, `AUTH0_LECTURER_EMAILS` limits who can choose lecturer; without it, and in dev mode, the lecturer-only checks separate the two roles but do not prove anyone is a lecturer. In local mode `POST /api/users` creates educator accounts with no check at all, so set the list before a real deployment.
- Reading a private room's results, adding an AI turn, repairing, replaying a chain and opening a tutor need the caller to be in the room, and only the person who may speak next gets the handoff. See "Who can do what in a room".
- A rejected or failed turn, explanation or repair leaves no recording behind, a replaced explanation's recording is deleted, and a room's files are removed only after the room is deleted from the database.
- An interview keeps only the words: each answer's recording is deleted as soon as it has been transcribed. Recordings saved by earlier builds stay in `storage/interview-*` until you remove them.
- A live-update listener that stops reading is dropped after 3 seconds, so it does not hold up the others.
- Turns, repairs, finishing, deleting and setting up a room are handled one at a time per room, and so are the answers to one interview or detective case. The locks live in the server process, so only one may run.
- Stripe events: a different subscription cannot replace a live one (it is accepted only once the current one has ended), older events by event time are ignored, and ids over 64 characters are refused instead of cut short.
- JSON bodies nested deeper than 64 levels get 422 and bodies over 1 MiB get 413, before the request reaches a route.
- A turn sent from the page says which turn it was written for. If someone else took that turn first, the server answers 409 and nothing is added, so two people shown the same handoff can no longer fill two slots. The check only runs when `turn_index` is sent, which the page always does; a script that leaves it out takes the next slot.
- Offline rooms: the file check never offers the web search, and the recorder asks for the typed fallback transcript because offline rooms are never sent for transcription. Switching from Record to Type stops the microphone.
- Interview recordings are transcribed and then deleted, even if transcription fails, and ending an interview clears any that are left. Only the transcript is kept. `POST /api/scan` takes an `offline` field from the caller: it can only switch the web search off, and the server cannot tell which room a loose upload belongs to.
- Standalone: a room's chain is closed to the generic session routes while the room runs, and once it is done its voices can be read, but its voices, consent and analysis cannot be rewritten.

Typed text limits: 30,000 characters for explanations, turns and notes, 500 for each key point, 1,000 for a detective
fact and 4,000 for a detective answer.

## Voice delivery

Spoken replies are tuned to sound less like a reading machine. With an ElevenLabs key, replay and read-aloud lines are sent with voice settings: stability 0.4, similarity 0.75, style 0.3, speaker boost on, and normal speed. Change them with `ELEVENLABS_STABILITY`, `ELEVENLABS_SIMILARITY`, `ELEVENLABS_STYLE` and `ELEVENLABS_SPEED` in `backend/.env` (each between 0 and 1, speed between 0.7 and 1.2). The facilitator and the Socratic tutor use the same stability, similarity and speed, and their prompts ask for short, plain, varied spoken turns that pick up what the person just said. Changing them does not make existing agents unavailable, but the agents only pick up the new stability, similarity and speed after `python -m app.facilitator --recreate` and `python -m app.socratic_agent --recreate`.

Without a key, the browser voice is used. It prefers a natural, neural, enhanced or online voice in the right language and speaks slightly slower than the default. The standalone build has the same settings through the same variable names. The voices themselves vary by browser and device, and none of this was judged by ear in this build.

## Role dashboards

Lecturers and students no longer share a landing page. A lecturer's dashboard is the lecturer desk: finished chains, the turn where ideas usually drift, how many ideas are drifting, the new-chain form, the notes-to-chain shortcut, the class dashboard and links to class tools, practice insights and the organisation. A student's dashboard has their XP, streak and topics to revisit, the join box, quick links to the quiz, confidence check, lessons and tutor, and the new-chain form tucked behind a fold. The Class page follows the same split: lecturers get insights, organisation and the class dashboard, students get their own progress and the notes-to-chain tool, with the chains they have guided behind a fold.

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

