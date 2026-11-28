import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { judge, parseKeyPoints } from "../src/core/analysis.ts";

const fx = JSON.parse(fs.readFileSync(new URL("./parity.json", import.meta.url), "utf8"));

test("key point parsing matches Python", () => {
  assert.deepEqual(parseKeyPoints(fx.kp), fx.points);
});

test("judge matches Python on every fixture", () => {
  for (const c of fx.cases) {
    assert.deepEqual(judge(c.point, c.text, c.ref), c.judge, JSON.stringify(c.text));
  }
});

import { analyzeOffline } from "../src/core/analysis.ts";

const chain = JSON.parse(fs.readFileSync(new URL("./parity_chain.json", import.meta.url), "utf8"));

test("offline chain analysis matches Python", () => {
  for (const c of chain.chains) {
    const got = JSON.parse(JSON.stringify(analyzeOffline(c.points, c.transcripts)));
    assert.deepEqual(got, c.result);
  }
});

import { interviewFeedback } from "../src/core/interview.ts";

const iv = JSON.parse(fs.readFileSync(new URL("./parity_interview.json", import.meta.url), "utf8"));

test("interview feedback matches Python", () => {
  assert.ok(iv.length > 0);
  for (const c of iv) assert.deepEqual(interviewFeedback(c.q, c.text), c.result);
});

import { duelScore, bossTurn } from "../src/core/arena.ts";

const ar = JSON.parse(fs.readFileSync(new URL("./parity_arena.json", import.meta.url), "utf8"));

test("duel scoring matches Python", () => {
  for (const c of ar.duel) assert.deepEqual(JSON.parse(JSON.stringify(duelScore(c.points, c.text))), c.result);
});

test("boss turns match Python", () => {
  for (const c of ar.boss) {
    const r = bossTurn(c.before, c.text);
    assert.deepEqual(r.state.cleared, c.after.cleared);
    assert.equal(r.state.hp, c.after.hp);
    assert.deepEqual(r.hit, c.hit);
    assert.deepEqual(r.wrong, c.wrong);
    assert.equal(r.hint, c.hint);
    assert.equal(r.damage, c.damage);
  }
});

const defects = JSON.parse(fs.readFileSync(new URL("./parity_defects.json", import.meta.url), "utf8"));

test("negation, accents and keyword-free points match Python", () => {
  for (const c of defects) assert.deepEqual(parseKeyPoints(c.line)[0], c.point);
  for (const c of defects) assert.deepEqual(JSON.parse(JSON.stringify(judge(c.point, c.text, c.reference))), c.result);
});
