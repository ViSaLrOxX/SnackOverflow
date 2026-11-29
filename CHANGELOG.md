# Changelog: bug-fix and Arena pass

## Main app: Arena

**Bugs fixed**

| Problem | Now |
|---|---|
| A new player could not start a detective case | Falls back to a built-in case when there are no gaps |
| Solving a detective case used up the daily challenge's XP | Cases have their own XP, paid once per idea |
| Without an AI key, "That is wrong", repeating the statement, or asserting the opposite of the correct idea could count | The answer must deny the planted claim and state what really happens |
| A topic typed without a fact was ignored | Picks the built-in case for that topic, otherwise asks for the fact |
| Blank duel topics and whitespace-only answers were accepted | Refused |
| A boss player who never landed a hit still got XP | Only players who landed a hit are rewarded |
| A boss could not be lost | 5 shared hearts, a lost state that shows the missing ideas |
| One sentence cleared two of the Entropy Dragon's ideas | The third idea is worded separately |
| Games finishing at the same moment could pass a daily XP cap | A per-person lock covers the check and the save |
| A slow background refresh could overwrite a newer move on screen | Older replies are ignored |
| The daily challenge could mark yesterday's answer against today's statement | The page sends the day and loads the new statement |
| "database is locked" server errors (500) when many people played at once on SQLite | Write-ahead logging and a 30 second wait for the write lock (`app/db.py`) |

**Added**

- An Arena hub with level, XP, streak, solved cases, weekly rank, badges and recent games.
- Detective: choose the source of a case, resume an unanswered one, give up and see the answer, three more built-in cases.
- Boss: three bosses to choose from, up to 6 players, repeated wording refused.
- Duel: four built-in topics, off-grid option, a note of who wrote a custom checklist.
- Invite links that can be copied and pasted, live refresh, and a message for a missing game.
- XP for a solved case and a finished duel, with two new badges.
- `GET /api/arena/catalog`, `GET /api/arena/summary`, `GET /api/challenges/detective/open`, `POST /api/challenges/{id}/skip`.
- Load test: `backend/tools/arena_stress.py`.

**API changes** if you call the backend yourself: detective answers need at least 3 characters; `POST /api/daily/answer`
accepts `day` and answers 409 if it is out of date.

## Main app: elsewhere

- With an AI key, approving key points on SQLite could drop the opening turn's data-log entry (database lock). The
  room is now saved before the model is called.
- An AI opener with no other turn could be "finished" as a chain.
- The first handoff lacked the language fields that later handoffs have.
- Deleting a room now waits for a voiced replay that is being made, so none is left behind.
- Whitespace-only tutor replies were accepted.
- A malformed YouTube response could break the tutor notes.
- The new-chain form said the module name groups results on the dashboard. It does not, and the label now says so.
- `.gitignore` covers the extra SQLite files.

## Agent server (`mastra/`)

- Tools follow the new Arena routes, with new ones for the catalog, progress, resume and give up, boss status and duels.
- Daily challenge answers carry the day and the optional confidence rating.
- The agents' instructions describe the AI opener and which turn is handed on.
- The solo-chain workflow now includes the opening turn in its result.
- The chat window's progress labels cover the new tools.

## Standalone build

- Leaderboards stopped counting, and a private room's seat check could be skipped, past 200 records.
- Listing one name twice ("Ana, ana") earned the larger group reward alone.
- Boss players who never landed a hit earned XP. A team reward now needs two or more people who did.
- Boss health could be off by one after some hits (fixed in the Python scoring and its TypeScript copy).
- Names with accents lost letters, so different people could share a profile, and names or duel topics in non-Latin
  scripts were refused or left a duel stuck. Profiles saved under the old keys are still found when the name matches.
- A correct daily answer showed the false statement as its "answer". It now shows what is true.
- A voice challenge with a malformed verdict caused a server error.

## Tests

- Line and branch coverage is back to 100% in every part (`./test.sh`).
- The uploaded tests also covered features whose code is not in this copy: Interview, the Confidence page and Quiz,
  scripted Lessons, module sharing and practice insights, organisations and billing, and join-code throttling. Those
  tests were removed or rewritten for the code that exists, and the originals are in `docs/tests-for-missing-features/`.
- The README was rewritten to describe only what is in the code.
