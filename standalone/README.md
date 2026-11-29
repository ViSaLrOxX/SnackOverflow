# Whisper Chain

Find where understanding gets lost.

An AI-powered, voice-first, gamified learning platform for students, educators and aspiring professionals. Inspired by Chinese whispers, it traces how academic ideas change as they pass between learners, helps them repair misconceptions and turns those gaps into personalised practice.

Hackathon concept and proposed architecture. Features and integrations described in the proposal sections below are planned, not verified as implemented. The section "What this build runs" says what actually exists.

## The problem

Traditional assessments reveal incorrect answers but rarely show how an explanation changed along the way. Students also need opportunities to practise communicating knowledge, not just recalling it.

## Our approach

Combine collaborative explanation, AI-powered feedback, adaptive interviews and game mechanics into one continuous learning experience. Reward improvement and participation, not the absence of mistakes.

| Product pillar | Purpose |
| --- | --- |
| Whisper Chain | Trace and repair misconceptions in individual or group sessions. |
| Whisper Interview | Practise technical, behavioural and academic interviews. |
| Whisper Arena | Compete, complete challenges and earn learning rewards. |

The initial audience is university and STEM students, with scope to expand across disciplines.

## Core learning experience

### Whisper Chain

1. A lecturer records a 30-second explanation and approves its essential key points.
2. Student 1 listens and records a paraphrase.
3. Each subsequent student hears only the preceding recording.
4. Gemini compares transcripts against the verified reference and identifies the first observed change for each concept.
5. ElevenLabs narrates the changes and asks targeted questions.
6. The group reconstructs the explanation and checks the repaired version.

Illustrative heat pump explanation:

| Stage | Explanation |
| --- | --- |
| Lecturer | Transfers heat from a colder region to a warmer region using external work. |
| Student 1 | Uses energy to move heat from cold to warm. |
| Student 2 | Uses energy to produce heat in a warmer place. |
| Student 3 | Generates heat using electricity. |
| Student 4 | Converts electricity directly into heat. |

### Knowledge DNA

A concept-by-concept timeline marks retained, partial, omitted or distorted key points. It highlights the first recorded change and the outcome of group repair. Accurate paraphrasing is not penalised.

### Voice replay

Example: "At the second recording, moving heat became producing heat. What is the difference between heat transfer and heat generation?" The system traces recorded evidence, not a learner's private thoughts.

### Reverse Whisper

Students reconstruct the original concept from the final distorted recording, then compare their reconstruction with the verified reference.

## Participation and interview modes

### Individual mode

Practise independently through AI-generated chains, daily challenges, revision tasks and mock interviews. Earn XP and track personal progress without needing a live group.

### Group mode

Create or join public or private rooms using a session code. Participate in sequential recordings, collaborative repair, team challenges and group leaderboards. Support asynchronous turns as a proposed extension.

### AI Doppelganger

Clearly labelled AI participants fill empty chain slots and simulate different explanation patterns: oversimplification, omissions, excessive jargon, incorrect assumptions or sceptical questions. Deliberately incorrect content is revealed and corrected during feedback.

### Whisper Interview

Select technical, behavioural, graduate recruitment or academic viva practice. Respond verbally to adaptive questions and follow-ups. Receive feedback on clarity, relevance, reasoning and technical accuracy, with targeted exercises based on identified gaps.

### Interview Pressure Mode

Optional timed responses, challenging follow-ups and simulated interruptions. Users choose difficulty and can exit pressure mode at any time. Feedback is formative, not a prediction of hiring outcomes.

### Whisper Duels

Two learners explain the same concept independently and receive constructive comparative feedback on conceptual accuracy and clarity. Reward improvement rather than publicly exposing mistakes.

### Multilingual Whisper

Allow explanations to pass between languages while checking whether the original meaning survives. Translation uncertainty and transcription errors should be flagged for review.

## Whisper Arena: gamification

### Progression and competition

Individual and group leaderboards, daily streaks, XP, achievement badges, daily challenges, private rooms, public challenges and interview milestones encourage repeat engagement. Knowledge repair bonuses reward correcting misunderstandings.

| Activity | Illustrative XP |
| --- | --- |
| Daily challenge | 20 |
| Whisper Chain participation | 30 |
| Successful knowledge repair | 50 |
| Completed mock interview | 50 |
| Improvement on previous attempt | 40 |
| Group challenge | 100 |
| Seven-day streak | 150 |

### AI Boss Battles

Students face a themed boss whose health decreases when they correctly explain concepts or answer adaptive follow-ups. Solo and cooperative battles target known learning gaps. Example: the Entropy Dragon asks why a heat pump can have a coefficient of performance above one.

### Misconception Detective

Identify, explain and correct deliberately planted errors. Example: "Resistors consume current in a series circuit." The learner explains that current is conserved and resistors dissipate energy.

### Knowledge Skill Tree

Unlock connected topics by demonstrating prerequisite understanding, such as fundamentals, mechanics, electronics, circuits and robotics. Mastery requires evidence, not XP alone.

### Fair competition

Use opt-in rankings, comparable challenge difficulty, anti-spam limits and group-size-normalised scores. Avoid ranking students by the number of errors introduced into a chain.

## Personalised learning and community

### Adaptive AI memory

Maintain a learning profile based on prior sessions and verified knowledge gaps. A misconception detected on Monday can become Tuesday's daily challenge, Wednesday's interview question, Thursday's boss battle and Friday's reassessment. Track whether the learner can explain and apply the concept independently.

### AI Revision Planner

Generate a personalised revision schedule based on recurring misconceptions, confidence and reassessment results. Use spaced practice and allow students to edit their plans.

### Lecture-to-Game

Convert uploaded lecture notes or slides into key points, challenges, detective exercises and boss battles. Educators review generated reference answers before use in formal sessions.

### Study Guilds

Persistent teams with collective XP, weekly goals, achievements and collaborative study challenges.

### University Wars

Opt-in inter-university competitions using common topics and fair scoring rules. Start with private campus competitions before expanding.

### Peer Teaching

Reward learners for helping peers repair explanations, subject to feedback quality checks and anti-abuse controls.

### Knowledge Marketplace

A moderated community library where students and educators create and share learning challenges. No paid marketplace is assumed for the MVP.

### Blockchain achievements

Optional verifiable completion credentials through Solana. Keep ordinary XP, streaks and leaderboards in the database; never publish recordings, transcripts or personal learning results on-chain.

## Proposed technology stack

| Technology | Proposed responsibility |
| --- | --- |
| ElevenLabs | Speech-to-text, voiced misconception replays, text-to-speech and conversational interview audio. |
| Google Gemini API | Reference extraction, semantic comparison, Knowledge DNA and misconception detection. |
| Tiger Data | PostgreSQL-backed session records, time-series learning analytics, XP, streaks, leaderboards and optional vector retrieval. |
| Vultr | Cloud deployment, backend hosting and application infrastructure. |
| OpenAI API (GPT) | Adaptive interview questions, personalised feedback, revision planning and challenge generation. |
| DeepSeek API | Optional independent technical review of flagged misconceptions; disagreements go to human review. |
| Solana | Optional verifiable achievement credentials; stretch goal. |

### System architecture

Client (recording, playback, rooms, games) → Vultr-hosted backend (authentication, session orchestration, scoring) → ElevenLabs transcription → Gemini analysis / OpenAI interview engine / optional DeepSeek review → Tiger Data persistence → ElevenLabs voiced feedback → client. Optional Solana credential issuance follows verified completion.

### Data model

Users, groups, sessions, reference key points, chain turns, transcripts, concept changes, repair attempts, interview turns, challenges, XP events, streaks and achievements. Store audio separately with access controls and retention limits.

### Implementation notes

Keep API keys server-side; use structured model outputs, validate responses, handle rate limits and retries. Frontend, backend framework and audio storage provider remain to be selected.

## Hackathon delivery and responsible AI

| Phase | Deliverables |
| --- | --- |
| 1 / Core MVP | Room creation, lecturer reference, sequential recordings, ElevenLabs, Gemini analysis, Knowledge DNA and group repair. |
| 2 / Engagement | Individual AI participants, OpenAI interviews, Misconception Detective, XP, streaks, individual and group leaderboards, Tiger Data and Vultr deployment. |
| 3 / Extensions | Boss battles, reverse whisper, duels, pressure mode, revision planner, lecture uploads, adaptive memory and skill tree. |
| 4 / Stretch | DeepSeek review, multilingual chains, guilds, university competitions, peer teaching, community library and Solana credentials. |

### Demo flow

Create a heat pump session; pass the explanation through four turns; reveal the first semantic distortion in Knowledge DNA; play the voiced replay; repair the concept; earn XP; then demonstrate an adaptive interview or detective challenge targeting the same gap.

### Responsible AI and privacy

Obtain recording consent, restrict access to rooms and recordings, provide deletion and retention controls, and avoid public individual misconception histories. Treat model outputs as fallible; distinguish transcription uncertainty from factual errors and allow lecturer review. Model agreement is not proof of correctness.

### Success measures

Evaluate key-point detection against human-labelled examples, false positives on accurate paraphrases, improvement after repair, session completion, feedback latency and user experience. These are proposed evaluation metrics, not measured results.

## What this build runs

This zip is a working local build. It runs on Python 3.10 or newer with nothing to install, offline first. Start it with:

    python3 -m whisperchain serve

then open http://127.0.0.1:8470. Press Try the demo for a ready-made four-voice chain (the voices are synthetic speech, not recordings). Recordings and sessions stay in `data/` on the laptop.

Built and covered by automated tests (Python API tests and a real Chrome click-through):

- Whisper Chain: lecturer key points (up to five, 200 characters each), three to five recorded students, first-change finding per key point with a quote and an approximate "play from" position, challenge and replay, group verdicts, group repair, screen-free recording.
- Knowledge DNA: the concept-by-concept timeline, labelled retained, partial, omitted and distorted, with the first change and the repair outcome.
- Voice replay: a voiced debrief through ElevenLabs or the browser voice, and a live two-way voice guide on ElevenLabs Agents.
- Reverse Whisper: rebuild the original from the final recording and compare it with the reference.
- Group mode: public or private rooms with a session code. Each seat can only hear the voice before it, and results open when the chain is complete. Each seat belongs to the browser that took it, so use the same browser to return to a seat. Seat keys are stored only as hashes and the cookie is marked Secure when the request arrives over https (via `X-Forwarded-Proto` or an https Origin). Seats taken before keys existed are locked and cannot be reclaimed. A lost cookie means a lost seat; there is no host reset. Creating or joining rooms is limited to 30 attempts a minute per address (429 after that); behind a trusted proxy set `WHISPER_TRUST_PROXY=1` so the last `X-Forwarded-For` entry is used instead of the proxy's address. Seat cookies last 30 days and are not rotated; browsers share cookies across ports on one host, but the cookie name includes the room code and seat. The Secure flag is set for an https Origin, or for `X-Forwarded-Proto: https` only when `WHISPER_TRUST_PROXY=1`. Creating and joining rooms have separate rate buckets. Room codes are drawn without bias. In LAN mode the same-origin check only compares the Origin header with the Host header, so it stops other websites from writing but is no protection against a hostile device on the network. On a LAN or container bind (0.0.0.0) set `WHISPER_ALLOWED_HOSTS=name1,name2` (listed in `.env.example`, and settable with `-e` on the Docker image) to accept only those Host names, which blocks DNS rebinding; without it any Host name is accepted there. Only the host's browser can delete a finished room's chain.
- AI Doppelganger: empty seats can be filled with labelled AI participants using oversimplification, omission, jargon, incorrect assumption or sceptical question. The planted error is revealed after the chain.
- Whisper Duels: two players explain the same concept, each gets private feedback on the same checked points.
- Whisper Interview: technical, behavioural, graduate and viva questions with follow-ups, a feedback score for clarity, relevance, reasoning and accuracy, and practice exercises. Pressure mode adds a timer, an interruption and an exit button. Feedback is formative.
- Multilingual Whisper: English, Spanish, French and German voices are read through a small offline glossary and compared. Steps with unknown words or machine transcripts are flagged for review, and a first change at a flagged step is marked uncertain.
- Whisper Arena: the XP table above, daily streaks with the seven-day bonus, badges, opt-in individual and group leaderboards (groups score XP per member, and a private room is shown without its code), a cooperative or solo boss battle, a boss built from the gaps in a real chain, and Misconception Detective with a daily challenge. Boss defeat pays 60 XP solo and the group challenge amount in a cooperative battle.
- Consent: every cloud call needs recorded consent for that service, is written to a log, and `WHISPER_OFFLINE_ONLY=1` blocks them all.

Everything else in this document is still planned and is not in this build: individual mode AI-generated chains, revision tasks, the Knowledge Skill Tree, adaptive memory, the revision planner, Lecture-to-Game, Study Guilds, University Wars, Peer Teaching, the Knowledge Marketplace, Vultr hosting as a tested deployment, OpenAI, DeepSeek, Solana, and moving to a hosted deployment with accounts.

What the tests do not show:

- Every provider is covered by tests against local fakes. Live, one cheap call each: Gemini (text, JSON, transcription), Groq (text, JSON) and Cohere (embeddings) worked, and so did OpenRouter (deepseek/deepseek-v4.1-flash). Mistral's key is valid but its chat endpoint answers HTTP 402 until a billing budget is set in the Mistral console, so Mistral was never reached live either. ElevenLabs was never reached live: the free key was refused with an unusual activity notice, so text to speech, Scribe transcription and the voice agent are untested against the real service. Cloudflare Workers AI was never reached live: the token was rejected and the stored account id was not an account id. The live voice conversation was never run.
- The offline comparison, interview scoring, boss damage, detective and duel feedback are word matching and rules. They miss paraphrase and can misjudge a correct answer in different words.
- The offline translation covers a small glossary built around the heat pump example. Other topics will be flagged for review, which is the intended behaviour.
- A real Auth0 sign in with a person's password has not been run. `./smoke.sh` checks the redirect to your tenant and that the tenant accepts the request, and the tests run the rest against a fake identity provider.
- Recording was tried only in Chrome. Other browsers are untested, and a real microphone was never used in automated tests (they feed a recorded sample).
- Rooms were tested through the API with concurrent players on one server, including through the host's network address. They were not tried from separate physical machines. Start the server with `--host 0.0.0.0` to let others on the same network reach it. There is no login, so only do that on a network you trust.
- Interview feedback, duel coaching, boss follow-ups and translation checks can optionally use Gemini, only when the group ticks consent and names who agrees, and they fall back to the offline rules. That path was tested against a fake Gemini only. OpenRouter is not used for them. Groq and Cloudflare can be ticked there as well.
- XP, streaks and leaderboards live in the local database, with no accounts, so names are not authenticated.

Keys are read from environment variables only and are never written to disk by the app:

    GEMINI_API_KEY
    GROQ_API_KEY                  optional text provider, default model openai/gpt-oss-120b
    CLOUDFLARE_API_TOKEN          optional text provider, also needs CLOUDFLARE_ACCOUNT_ID
    COHERE_API_KEY                optional paraphrase check using embeddings
    ELEVENLABS_API_KEY
    OPENROUTER_API_KEY            optional text provider, needs consent to be ticked per session
    WHISPER_OPENROUTER_MODEL      default deepseek/deepseek-v4.1-flash
    WHISPER_LLM=groq              prefer one text provider when several keys are set (gemini, groq, cloudflare, openrouter)

Settings, the cloud table, test commands and more detail are in `BUILD.md`.

## Check that your copy works

Run `./smoke.sh` from the folder you unzipped. It starts the app by itself and runs, in order: offline mode with no keys, the upload scan, a live check of every key found in `.env`, and the Mastra page (it runs `npm install` the first time, so it needs the internet and Node 22.13 or newer). It prints PASS, FAIL or SKIP for each step and ends with SMOKE PASS or SMOKE FAIL. SKIP means the step needs something that is not there, such as a key. WARN means a provider answered with a 4xx error for your key or account (an unpaid plan, for example), which is the provider's doing and not the app's. `./smoke.sh offline` runs only the first part and needs nothing but Python. The full Auth0 sign in needs a person and a browser, so the smoke test stops at the redirect to Auth0.

## Tech stack in this build

| Part | What it is | What it does here |
| --- | --- | --- |
| App server | Python 3 standard library only, `http.server` with threads, SQLite for storage by default, optional Tiger Cloud (Postgres) through `psycopg` | Sessions, rooms, XP and leaderboards, duels, interviews, the consent record and data log, upload scanning, and every call to a model provider. Port 8470. |
| Front end | Plain HTML, CSS and JavaScript, no framework and no build step | Recording with the browser's MediaRecorder, playback, the timeline, rooms and the Arena. Served by the Python server. |
| Agent layer | TypeScript on Node 22 with Mastra (`@mastra/core`) and zod, built with esbuild, type-checked with `tsc` | Facilitator, interview, boss and duel agents with tools, the `compare-chain` workflow, a TypeScript port of the scoring engine, and Auth0 sign in. Port 4111. |
| Sign in | Auth0, OIDC authorization code flow | Optional. Off unless the three AUTH0 values are in `.env`. |
| Scoring base layer | Offline word matching in Python, with a TypeScript port that is checked against it | Always runs and always gives the score. Model text never replaces it. It misses paraphrase, which is what the Cohere option and the model comparison are for. |
| Upload scan | Python rules, optional ONNX Runtime with an open NSFW classifier, web search through Wikipedia and DuckDuckGo | Flags likely copyright and NSFW uploads. See the upload section. |
| Voice | ElevenLabs (speech, transcription, live agent) with the browser's own speech synthesis as the fallback | The browser voice is what runs when ElevenLabs is not usable. |
| Tests | Python `unittest`, headless Chrome through the DevTools protocol, Node's test runner, `tsc` | `./test.sh` runs all of them. |

Model providers, and what was reached live when this cut was built (28 November 2026):

| Provider | Used for | Live status |
| --- | --- | --- |
| Gemini | Comparison, transcription, JSON analysis, key check | Works. |
| Groq | Text comparison and arena answers | Works. |
| Cohere | Embeddings for paraphrase matching | Works. |
| OpenRouter | Text comparison, default model `deepseek/deepseek-v4.1-flash` | Works. |
| Mistral | Text comparison, default model `mistral-small-latest` | The key is valid but Mistral answers HTTP 402, a billing budget is not set up on the account. |
| ElevenLabs | Speech, transcription, live agent | The key is accepted but speech is refused with "detected unusual activity" and the free tier is switched off for the account. It may work from your own network. Only tested against fakes. |
| Cloudflare Workers AI | Text comparison | The token was rejected and no account id is stored, so it is not working. |

Every provider is read from `.env`, needs recorded consent before anything is sent, appears in the data log when it is used, and drops back to the offline score when it is missing or fails. Order when several are ticked: Gemini, Groq, Mistral, OpenRouter, Cloudflare.

## Setting up your keys (version 4.4)

No key ships in this project, on purpose. Without one the app runs fully offline. To use Gemini:

    cp .env.example .env
    # open .env and put your key after GEMINI_API_KEY=

Then start it with `./run.sh` and, for the Mastra page, `cd mastra && npm install && npm start`. Both read `.env` themselves, a value already set in your shell wins over the file, and `.env` is git-ignored so it never gets committed.

To test the key with one tiny call (the single word "ok" is all that is sent), either press "Check the Gemini key" under the capability line on the home page, or run `python3 -m whisperchain check`. It prints ok with the model used, or the exact status and message Gemini returned. It does nothing in offline-only mode. If a key is missing, the terminal at start up and the page both say which one and where to put it. Groq, Cohere, ElevenLabs and Cloudflare use the same file, see `.env.example`. The key check is Gemini only.

## Signing in with Auth0 (version 4.5)

The Mastra server can require sign in with Auth0, using the authorization code flow with the scopes `openid profile email`. It is off unless `AUTH0_DOMAIN`, `AUTH0_CLIENT_ID` and `AUTH0_CLIENT_SECRET` are all set in `.env`, so the offline demo and the Python app on port 8470 stay open as before. If only some of the Auth0 settings are filled in, the Mastra server refuses to start; set `WHISPER_AUTH=off` to run it open on purpose. When it is on, the page, `/api`, `/agents` and `/engine` need a session: `/login` starts it, `/callback` finishes it, `/logout` ends it and `/me` shows who is signed in. The id token is checked for its RS256 signature against the tenant's keys, the issuer, the audience, the expiry and the nonce, and the state value is checked on the way back. The session is a signed cookie that lasts up to eight hours. Set `WHISPER_SESSION_SECRET` to keep sessions across restarts, otherwise a random one is made at each start.

The tenant must list `http://localhost:4111/callback` as an allowed callback URL. Open the page at `http://localhost:4111`, not `127.0.0.1`, or Auth0 will refuse the redirect. Set `WHISPER_BASE_URL` if you use another address. The tests run the whole flow against a fake identity provider, including a wrong state, a wrong nonce, a bad signature and an expired token. A real round trip through Auth0 needs a browser login and has not been run from here.

What Auth0 does not cover, so nobody assumes more than is there:

- Do not put real student or lecturer data into this app because Auth0 is switched on. Treat it as a local demo tool: recordings and transcripts sit unencrypted in the `data` folder on whoever runs it.
- It guards the Mastra page on port 4111 only. The Python app on port 8470 has no sign in at all and is not behind Auth0, so anyone who can reach that port can read and change every chain through its API, the Auth0 page does not stop them. Keep it on `127.0.0.1` (the default), or on a network you trust, and do not put it on the open internet.
- By default any account in your Auth0 tenant is let in. To limit it, set `AUTH0_ALLOWED_EMAILS=ana@school.org,ben@school.org` in `.env`. Only those addresses get a session, and only when Auth0 reports the email as verified. Leave it empty to allow every account in the tenant.
- The session cookie is `HttpOnly` and `SameSite=Lax`. It is also `Secure` whenever `WHISPER_BASE_URL` is not `localhost`, so serve the page over https if you move it off your own machine. On localhost it is not marked `Secure`, because browsers would drop it over plain http.
- Sessions are signed cookies with no server-side list, so logging out clears the cookie in that browser but does not cancel a copy of it before it expires (at most eight hours).

## Storing sessions in Tiger Cloud (version 4.6)

SQLite in the `data` folder is still the default and needs nothing installed. If you set `TIGER_DATABASE_URL` in `.env` to a Tiger Cloud connection string (`postgres://user:password@host:port/tsdb?sslmode=require`) and install the driver with `pip install -r requirements-tiger.txt`, the app keeps its sessions, steps, rooms, profiles, duels, interviews and the egress log in that Postgres database instead. If the variable is empty, the driver is missing or the database cannot be reached, the app prints one line saying so and uses SQLite, so a bad URL never stops the demo. If the connection drops while the app is running, it reconnects once, and if that fails it prints one line and carries on with SQLite from then on. Sessions that lived in Tiger do not show up in that run. What is written to SQLite while Tiger cannot be reached is copied to Tiger at the next start that reaches it, and then removed from SQLite. Where the same chain, room or other record exists in both, the SQLite copy replaces the Tiger one, except that profiles are merged. In such a run, deleting a chain that Tiger holds is refused with an error, so delete it again once the database is reachable. Saving a session writes its row and its steps in one transaction, and deleting a session also removes the rooms and other records that point at it.

Tables are prefixed `wc_`. When the TimescaleDB extension is present, as it is on Tiger Cloud, `wc_egress` and `wc_steps` are made hypertables partitioned by time. On plain Postgres they stay ordinary tables. Recordings are not uploaded: audio stays as files in the local `data` folder whichever backend you use, in line with the local-first recording rule. The transcript text of each step does go to the database, so treat the database as holding student speech.

`python3 -m whisperchain check-storage` writes and reads one session, its steps and an egress row, and deletes them again. `./smoke.sh` runs it when the URL is in `.env`.

What was reached: this code was run against a free Tiger Cloud service created for this build (the connection string is only in the keyed copies, this keyless zip has none and uses SQLite until you set your own) (shared compute, free plan, no card was asked for), and `check-storage` passed with hypertables on, and a session made through the app was stored there. The tests also run the same backend against a local Postgres, and a missing driver and an unreachable database are tested as fallbacks. Not done: vector retrieval, XP and streak analytics queries, and the leaderboards on Tiger, which the product plan lists. They still run from the local store. Tiger Cloud's free plan is limited to shared compute and 750 MB, and the trial credit is not needed for it.

## Partner services in this build

| Partner | Status |
| --- | --- |
| Gemini | Used for chain analysis, with consent. Live checked. |
| ElevenLabs | Voiced replay and the voice tool, with consent. The key supplied for this build was refused by ElevenLabs with an unusual activity error, so the live path has not been shown working from here. |
| Mastra | The TypeScript agent layer on port 4111. Run live against Gemini. |
| Auth0 | Optional sign in for the Mastra page. The redirect is checked, a full password login has not been run. |
| Tiger Data | Optional storage backend, described above. Reached live. |
| Vultr | Deployment notes and a Dockerfile in `deploy/`. Not run on a Vultr server. |
| Entire | Not built in. It is a developer tool that records coding agent sessions in a git repository, so it has no place in the running app. |
| Solana | Not built in. Nothing in this build issues credentials, so there is nothing for it to do yet. |

## Checking uploads for copyright and NSFW material (version 4.5)

Slides and documents that people upload are scanned before their text is used. The scan raises a flag. It does not give a verdict: it cannot tell fair use from infringement, a licence you hold, or your own work.

1. Local scan, on this laptop only. It reads pptx, docx, pdf, txt, md, html and image files and looks for copyright notices, "all rights reserved", do-not-copy lines, licence strings and rights fields in the file metadata. It compares the wording (five-word shingles) with earlier uploads kept in `data/scan_library.json` and shows an overlap with a differently named one as a notice, without flagging the file. Creative Commons and similar open licences are not flagged. Pictures, including those inside docx, pptx and pdf files, go through an open NSFW classifier if it is installed; pictures inside PDFs need `pypdf` to be read and are reported as unchecked without it. Every frame of an animated picture is scored, up to 300 extra frames and 20 seconds per file; a longer animation counts as unchecked unless a frame is flagged first. If any picture could not be checked the file is marked partly checked or unchecked and its text loads only on request. Pasted lecture notes carrying a copyright or "all rights reserved" notice are refused.
2. Web search for the source, only when the person ticks the box on the upload (or the session consent has it) and offline-only mode is off. Three distinctive sentences are searched on Wikipedia and DuckDuckGo, the top pages are fetched, and the overlap is measured. The found pages are fetched directly so that their addresses can be checked; `HTTP_PROXY` and `HTTPS_PROXY` are used only for the search services themselves. Every request is written to the egress log. DuckDuckGo often answers scripted requests with a challenge page, so in practice most hits come from Wikipedia.
3. Final scan, which merges the results. Files are read with limits (no XML entity declarations, at most 8 MB per part, 300,000 elements and five seconds), so a crafted file is refused instead of eating the CPU. A flagged upload is not loaded and the person sees why, with the closest source found. A clean upload fills the notes box.

The NSFW check is the Falconsai ViT classifier (Apache 2.0) as an int8 ONNX file, about 87 MB. It is not bundled. To install it: `python3 -m pip install onnxruntime numpy pillow` and then `python3 -m whisperchain fetch-nsfw`, which downloads one fixed revision and saves it only if its SHA-256 matches. Without it the image check is skipped and the result says so.

What was measured, in `tests/scan_eval.py` (output in `docs/scan_eval_output.txt`): on 26 flag cases and 16 clean cases that I wrote alongside the rules, nothing was missed and nothing was wrongly flagged, and all 5 light rewordings of an earlier upload were noted as overlaps. That says the rules do what they are meant to, not how they behave on real files. The four hard cases are more honest: copied text with no notice and no web search was missed, a heavy paraphrase of a known upload was missed, and a lecture about copyright law and notes that quote a licence line were both wrongly flagged. The NSFW classifier was checked on generated images and slides, all scoring under 1 percent. It was not tested on explicit images, so its miss rate is unmeasured.

## Added in 4.3

- Lecture to chain: paste lecture notes on the Record tab. The app picks the sentences that carry the most repeated ideas as key points, then builds a practice chain by running the Arena drift patterns (omission, oversimplification, planted mistake, jargon, doubt) one student after another, and compares it. This is extractive and rule based, no model call, and the student texts are generated, not recorded. `POST /api/lecture`.
- Class tab: reads the saved chains and shows, per key point, how often it drifted, at which student it usually first changed and how (lost, weakened, distorted). It reads the 50 newest chains on this machine. Room chains count towards the totals, including their key point wording, but are not listed by title or ID. `GET /api/dashboard`.
- Evidence check: each finding that is not "survived" now carries the quote it rests on and whether that quote appears word for word in that step's transcript. A model-made quote that is not found is flagged as unverified on the page. When no word of a step matched a key point there is nothing to quote and the page says so. This checks that the quote exists, not that the model's reading of it is right.
- Python scoring can now be answered by the TypeScript engine: start the Mastra server and set `WHISPER_ENGINE_URL=http://127.0.0.1:4111` for the Python app. Judge, chain analysis and interview feedback are then asked over local HTTP, and any failure or an unset URL falls back to the Python code. `GET /api/engine` shows how many calls each side answered. A test runs both and checks the results are the same.

## Mastra agent layer (version 4.4)

The `mastra/` folder is a TypeScript layer on Mastra (`@mastra/core`). It holds four agents: the facilitator (tool `get-trace`) and the interview coach, boss master and duel coach (tool `get-activity`), all reading from the Python API. For interviews, bosses and duels, `POST /agents/interview|boss|duel` first sends the answer to the Python app, which scores it with the offline rules, and then, only with consent for Gemini on that activity, a key and no offline-only switch, asks the agent for coaching, a boss follow-up or duel coaching about that player's own answer. The agent text is returned next to the offline result and never replaces the score. A small TypeScript server serves a page built from TypeScript with esbuild, proxies `/api/*` to the Python app and exposes `POST /agents/facilitator`. It listens on `127.0.0.1` and, like the Python app, refuses requests that come from another website. With sign in off it also refuses any address other than `localhost`, `127.0.0.1` or `[::1]`.

What it does and does not do:

- Before the agent runs, the server reads the session's recorded consent. Without Gemini consent, without a key, or with `WHISPER_OFFLINE_ONLY=1`, the Python offline guide answers and the agent is never called. A failed agent call falls back to the offline guide with a note. Each agent call is written to the data log as `mastra-gemini`.
- The model is `google/gemini-3.1-flash-lite` through Mastra's model router (`WHISPER_MASTRA_MODEL` changes it). Mastra reads the key from `GOOGLE_GENERATIVE_AI_API_KEY`, and the server copies `GEMINI_API_KEY` into it in memory.
- Run it with the Python app already running: `cd mastra && npm install && npm start`, then open http://127.0.0.1:4111. Node 22.13 or newer.
- It was run live once against Gemini with the tool call. The automated tests use a stub in place of the model.
- Moved to TypeScript in 4.2: key point parsing, the offline judge, the full chain analysis with first change, interview feedback, duel scoring and the boss damage turn (`mastra/src/core/`). The chain comparison also runs as a Mastra workflow (`compare-chain`, two steps). They are served at `POST /engine/compare|interview|duel|boss` on the TypeScript server. Each is checked against the Python output on stored fixtures (`mastra/test/parity.test.ts`, regenerated with `python3 mastra/test/make_parity.py`), and they match on all of them.
- Still Python, on purpose: rooms, XP and profiles, the store, the recording pages, the consent log and every provider call. The browser pages score through the Python app, which asks the TypeScript engine when `WHISPER_ENGINE_URL` is set (see Added in 4.3) and answers itself otherwise. Mastra is an agent framework, not a UI library, so the page itself is plain TypeScript. Agent memory is in-process and is lost on restart.

## Repository and setup

Suggested repository: whisper-chain. Licence, team credits and live demo link will be added once implementation decisions are confirmed.

Run it:

    ./run.sh
    open http://127.0.0.1:8470

Python 3.10 or newer (built and tested on 3.10), nothing to install. `./run.sh --host 0.0.0.0` lets others on the same network join a room, and there is no login, so only do that on a trusted network.

Test it:

    pip install -r requirements-dev.txt
    ./test.sh
    ./cov.sh

`./test.sh` runs the Python suite, then drives Google Chrome through the whole page (Node 22 and Chrome needed), then runs `npm test` in `mastra/` if `npm install` has been run there. `./cov.sh` runs the Python suite under coverage and fails below 100% of lines and branches of `whisperchain/`. The page scripts have their own tests: `cd ui_tests && npm install && npm run coverage` fails below 100% of `whisperchain/static/app.js` and `arena.js`.

For the Mastra layer, `cd mastra && npm install && npm test` builds the page bundle first (a pretest step), then runs the server tests and the Chrome check. `npm run coverage` runs the server and page tests and fails below 100% of lines, branches and functions of `src/` and `web/`. Running the app needs nothing beyond the Python standard library. The test packages are only for testing.

Layout: `whisperchain/` is the server and logic, `whisperchain/static/` the page, `tests/` the tests, `BUILD.md` the build notes and `DEMO.md` the six minute demo script.
