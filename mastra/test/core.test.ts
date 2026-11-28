import assert from "node:assert/strict";
import test from "node:test";
import { compareChain, judge, wrongPresent } from "../src/core/analysis.ts";
import { pyRound } from "../src/core/text.ts";

test("halves round to the nearest even digit, like Python", () => {
  assert.deepEqual([0.5, 1.5, 2.5].map((n) => pyRound(n)), [0, 2, 2]);
  assert.equal(pyRound(0.125, 2), 0.12);
  assert.equal(pyRound(0.375, 2), 0.38);
});

test("a chain kept intact has no first change", () => {
  const [row] = compareChain(["Heat moves"], "Heat moves.", ["Heat moves.", "Heat moves."]);
  assert.equal(row.firstChange, null);
});

test("a change at the first turn is compared with the reference", () => {
  const [row] = compareChain(["Heat moves from cold to warm"], "The reference.", ["Nothing relevant."]);
  assert.equal(row.firstChange?.turn, 1);
  assert.equal(row.firstChange?.before, "The reference.");
});

test("a stricter threshold can leave only part of the point to name", () => {
  const out = judge("Heat moves", "Heat moves.", [], "", 1.1);
  assert.deepEqual([out.status, out.note], ["partial", "Missing: part of the point."]);
});

test("a known mistake made only of filler words never matches", () => {
  assert.equal(wrongPresent("the the", "the"), false);
});
