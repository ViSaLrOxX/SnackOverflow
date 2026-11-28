# Extra offline tests

These tests sit beside the main suite and add edge cases for offline scoring. They need no API keys, no network and no installs. Only the Python standard library is used.

## Run

From the project root:

    python3 -m unittest discover -s tests_extra -t .

Or one file at a time:

    python3 -m unittest tests_extra.test_scoring_edges
    python3 -m unittest tests_extra.test_api_edges
    python3 -m unittest tests_extra.test_lecture_edges
    python3 -m unittest tests_extra.test_setup_edges

The API tests start a local server on a random port, the same way tests/test_api.py does, and import its Base class. Each test takes about a second because of server shutdown, so the full run takes about a minute.

## What is covered

test_scoring_edges.py calls analysis.py and textutil.py directly.

- Paraphrase misses: word matching marks a full paraphrase as lost, the paraphrase callback rescues a lost step, and it never hides a known mistake.
- Coverage thresholds: 70 percent survives, 34 percent weakens, below that is lost.
- Key point parsing: empty input, blank lines, 200 and 500 characters, five points, sequential ids.
- Known mistakes: the wrong: prefix, optional prefix, case, empty entries, extra pipes, negation, word order.
- Chains: a lecturer who missed the point, recovery after a change, earliest change wins, negation used by the lecturer.

test_api_edges.py goes through the HTTP API.

- Limits: zero, one, five and six key points, 200 and 201 characters, student counts 1 to 6, title trimming.
- Analysis: five points, known mistake location and quote, empty transcripts blocking the run, unknown engine and session.
- Multilingual flag: list length, unknown language, empty text, unknown word ratio, uncertain findings, mixed languages.
- Duel codes and room codes: id shape and uniqueness, unknown codes, duplicate names, third player, scores, case-insensitive room lookup, full rooms, public and private listing.
- Daily challenge: rotation, month and year boundaries, once-a-day XP, wrong day, no name, streak reset, seven-day bonus.

test_lecture_edges.py covers the lecture endpoint, sentence picking and the evidence check.

- Lecture requests: student bounds, point count clamping, non-text and fragment notes, generated steps marked as such, title trimming, dashboard counts.
- Evidence: quote verification ignores case and spacing, survived steps get no row, known-mistake quotes come from the transcript, unverified quotes are counted.

test_setup_edges.py covers the .env loader and the Gemini check, using a local fake server only.

- Parsing: Windows line endings, spaces around the equals sign, export prefix, quotes, duplicates, unterminated quotes.
- Loading: first file wins, shell values win, empty shell values are replaced, directories are ignored.
- Live check: success, fallback on 404, stop on other errors, key removed from error text, no request when offline-only or keyless, unreachable host.

## Open expected failures

Five tests are marked as expected failures. Each describes behaviour that looks right but does not happen today. When one is fixed, unittest reports an unexpected success and the marker should be removed.

1. A .env file saved with a byte order mark loses its first variable, because the mark stays on the name. Windows Notepad can save files this way.
2. A trailing comment on an unquoted value, as in A=1 # note, becomes part of the value.
3. POST /api/lecture with students set to null returns a 500 instead of a 400.
4. POST /api/lecture with points set to a word returns the raw Python message about int().
5. Notes that repeat a sentence produce duplicate key points.

## Fixed defects

The class FixedDefects in test_scoring_edges.py holds the four tests that used to be expected failures. They found these defects in 4.2, all fixed in 4.3 in both the Python code and the TypeScript port:

1. A correct answer such as "does not create heat, it moves heat" was marked distorted, because a negation within two words of a key word counted as a negated key word. A key word now counts as negated only when every occurrence of it in the text is negated.
2. "does not really makes heat" was treated as the known mistake, because negation was only checked on the one word before it. The check now looks at the two words before, the same window as for key words.
3. Accented letters split words, so "café" became "caf". Tokens now keep any Unicode letter or digit.
4. A key point made only of stop words survived even when the student said nothing. It now survives only when something was said.

The class KnownLimits records current behaviour that is a design limit rather than a defect: no synonym matching.

## Credit

These tests and this document were written by Sristee's side (her Instinct) while testing versions 4.2 to 4.4, offline and against mocks. The fixes and the edits that turned the expected failures into normal tests were made on our side.
