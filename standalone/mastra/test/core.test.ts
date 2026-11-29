import { test } from "node:test";
import assert from "node:assert/strict";
import { analyzeOffline, judge, locate, narrationLine, parseKeyPoints, wordDelta, wrongPresent } from "../src/core/analysis.ts";
import { bossTurn } from "../src/core/arena.ts";
import { clarity, interviewFeedback } from "../src/core/interview.ts";
import { lines, pyRound, sentences, stem } from "../src/core/text.ts";

test("halves round to the nearest even digit, like Python", () => {
  assert.deepEqual([0.5, 1.5, 2.5, 2.4, 2.6].map((n) => pyRound(n)), [0, 2, 2, 2, 3]);
  assert.equal(pyRound(0.125, 2), 0.12);
  assert.equal(pyRound(0.375, 2), 0.38);
  assert.equal(pyRound(12.25, 1), 12.2);
  assert.equal(clarity("a b c d e f g h i j k l m n o p q r s t u v w x y. ".repeat(1)).average_sentence_words, 25);
});

test("text is split the way Python splits it", () => {
  assert.deepEqual(lines("a\r\nb c\x85 \n"), ["a", "b", "c"]);
  assert.deepEqual(sentences("One.\x1cTwo!  Three"), ["One.", "Two!", "Three"]);
  assert.deepEqual(sentences("   "), []);
  assert.equal(stem("\u{1D41A}\u{1D41B}s"), "\u{1D41A}\u{1D41B}s");
});

test("a known mistake made of filler words never matches", () => {
  assert.equal(wrongPresent("the the", "the"), false);
  assert.equal(parseKeyPoints("Heat moves | makes heat")[0].wrong[0], "makes heat");
  assert.equal(judge({ id: "p", text: "the", keywords: [], wrong: [] }, "").status, "lost");
});

test("quotes are only located when the phrase is really there", () => {
  assert.deepEqual(locate("Heat moves.", "creates"), [null, null]);
  assert.deepEqual(locate("Heat moves.", "  "), [null, null]);
  assert.deepEqual(locate("First one. Then not warm here. Last.", "not warm"), ["Then not warm here.", 0.556]);
});

test("each kind of change is narrated", () => {
  const base = { dropped: ["moves"], introduced: ["creates"], to_phrase: "" };
  assert.match(narrationLine(2, { ...base, to: "distorted" }), /'moves' became 'creates'/);
  assert.match(narrationLine(2, { ...base, to: "distorted", dropped: [] }), /turned the idea into 'creates'/);
  assert.match(narrationLine(2, { ...base, to: "weakened" }), /lost 'moves'/);
  assert.match(narrationLine(2, { to: "weakened", dropped: [], introduced: [], to_phrase: "" }), /changed the idea/);
});

test("dropped words are listed once, in the order of the key point", () => {
  const [point] = parseKeyPoints("move heat move warm air");
  assert.deepEqual(wordDelta("move heat warm air", "nothing here", point)[0], ["move", "heat"]);
});

test("a chain reports intact points and source problems", () => {
  const points = parseKeyPoints("Pumps move heat\nCompressors need electricity");
  const out = analyzeOffline(points, ["Pumps move heat.", "Pumps move heat."]);
  assert.equal(out.summary, "Every key point survived the chain.");
  assert.deepEqual(out.points.map((p) => p.source_issue), [false, true]);
  assert.match(analyzeOffline(points, ["Pumps move heat.", "Nothing."]).summary, /Meaning first changed at student 1/);
});

test("a defeated boss has no hint left", () => {
  const points = parseKeyPoints("Pumps move heat");
  const out = bossTurn({ points, cleared: [], hp: 100, max_hp: 100 }, "Pumps move heat");
  assert.deepEqual([out.won, out.hint, out.damage], [true, null, 100]);
  assert.equal(bossTurn(out.state, "anything").damage, 0);
});

test("a keyword that is not in the point's own wording is named as it is", () => {
  assert.deepEqual(judge({ id: "p", text: "Heat", keywords: ["zebra"], wrong: [] }, "Heat").missing, ["zebra"]);
});

test("a boss takes partial damage and hears which claim was wrong", () => {
  const points = parseKeyPoints("Pumps move heat | wrong: creates cold\nCompressors need electricity\nValves lower pressure");
  const first = bossTurn({ points, cleared: [], hp: 100, max_hp: 100 }, "Valves lower pressure. It creates cold.");
  assert.deepEqual([first.state.hp, first.wrong, first.hit], [67, ["Pumps move heat"], ["Valves lower pressure"]]);
  assert.match(first.hint!, /^Still standing: Pumps /);
});

test("boss health follows the ideas still standing, one hit at a time", () => {
  const lines = ["Pumps move heat", "Compressors need electricity", "Valves lower pressure"];
  let state = { points: parseKeyPoints(lines.join("\n")), cleared: [] as string[], hp: 100, max_hp: 100 };
  const seen = lines.map((line) => {
    const turn = bossTurn(state, line);
    state = turn.state;
    return [turn.state.hp, turn.damage];
  });
  assert.deepEqual(seen, [[67, 33], [33, 34], [0, 33]]);
});

test("long sentences and fillers lower clarity", () => {
  const long = interviewFeedback({ q: "?", kw: ["heat"], follow: "" }, "um uh like basically " + "heat ".repeat(40));
  assert.equal(long.scores.clarity, 1);
});
