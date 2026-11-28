import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { compareChain, judge, parseKeyPoint } from "../src/core/analysis.ts";
import { bossTurn, duelScore } from "../src/core/arena.ts";
import { scoreAnswer } from "../src/core/interview.ts";

const data = JSON.parse(readFileSync(new URL("./parity.json", import.meta.url), "utf8"));

test("key point judgements match the Python backend", () => {
  for (const c of data.judged) {
    assert.deepEqual(parseKeyPoint(c.line), { text: c.point, wrong: c.wrong }, c.line);
    assert.deepEqual(judge(c.point, c.text, c.wrong, c.reference), c.expected, JSON.stringify(c));
  }
});

test("interview scoring matches the Python backend", () => {
  for (const c of data.answers) {
    assert.deepEqual(scoreAnswer(c.question, c.keywords, c.followUp, c.text), c.expected, JSON.stringify(c));
  }
});

test("duel and boss scoring match the Python backend", () => {
  for (const c of data.duels) {
    const duel = duelScore(c.lines, c.text);
    assert.equal(duel.score, c.score, JSON.stringify(c));
    assert.deepEqual(duel.rows.map((r) => r.status), c.statuses);
    const boss = bossTurn(c.lines, [], c.text);
    assert.deepEqual([boss.cleared, boss.hp], [c.hit, c.hp], JSON.stringify(c));
  }
});

test("a chain reports where a point first changed", () => {
  const [row] = compareChain(["A heat pump moves heat | wrong: creates heat"], "A heat pump moves heat.",
    ["A heat pump moves heat.", "A heat pump creates heat."]);
  assert.equal(row.firstChange?.turn, 2);
  assert.equal(row.firstChange?.status, "distorted");
});

test("a verb elsewhere in the turn does not flip an unrelated key point", () => {
  const ox = "Oxygen is released as a by-product";
  assert.equal(judge(ox, "Plants use sunlight and water to make sugar, and they give off oxygen.").status, "retained");
  assert.equal(judge(ox, "Plants make oxygen as a by-product.").status, "distorted");
  assert.equal(judge(ox, "Plants make sugar and release oxygen.").status, "retained");
});
