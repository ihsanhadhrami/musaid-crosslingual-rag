import assert from "node:assert/strict";
import test from "node:test";
import { figuresIn, split } from "./evidence.ts";

const marks = (answer: string, source: string) =>
  split(source, figuresIn(answer))
    .filter((n) => n.tagName === "mark")
    .map((n) => n.children![0].value);

test("marks the figure across languages and digit styles", () => {
  assert.deepEqual(marks("الحد 60,000 جنيه مصري", "SAR 20,000 or EGP 60,000"), ["EGP 60,000"]);
  assert.deepEqual(marks("خلال ٤٥ يومًا تقويميًا", "within 45 calendar days"), ["45 calendar days"]);
});

test("does not mark another currency or a percentage with the same number", () => {
  assert.deepEqual(marks("الحد الأدنى 15 ريالاً", "SAR 15, AED 15, VAT 15%"), ["SAR 15"]);
  assert.deepEqual(marks("a fee of 1.5%", "1.5% with a 1.5 minimum"), ["1.5%"]);
});

test("does not match inside longer numbers, and skips bare single digits", () => {
  assert.deepEqual(marks("5,000 pounds", "EGP 15,000 and EGP 5,000"), ["EGP 5,000"]);
  assert.deepEqual(marks("2 أيام عمل", "Step 2 takes 2 business days"), ["2 business days"]);
});
