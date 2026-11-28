# Tech stack

This is the stack of the code in this folder. The stack proposed in the product README (Tiger Data, Vultr, OpenAI, Solana and so on) is a plan, and most of it is not built.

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

The full README has the same section with the surrounding context.
