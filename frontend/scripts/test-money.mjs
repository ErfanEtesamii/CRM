// Frontend half of the "totals equality" test (SPEC 6.5): runs lib/money.ts against the shared fixture
// that the backend test uses, so the two implementations can never drift apart.
import { readFileSync } from "node:fs";
import ts from "typescript";
import assert from "node:assert/strict";
import { test } from "node:test";

const src = readFileSync(new URL("../lib/money.ts", import.meta.url), "utf8");
const js = ts.transpileModule(src, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } }).outputText;
const mod = await import("data:text/javascript;base64," + Buffer.from(js).toString("base64"));
const cases = JSON.parse(readFileSync(new URL("../../backend/tests/fixtures/totals_cases.json", import.meta.url), "utf8"));

for (const c of cases) {
  test(`totals: ${c.name}`, () => {
    assert.deepEqual(mod.docTotals(c.lines, c.shipping, c.doc_discount), c.expected);
  });
}
test("half-up rounding", () => {
  assert.equal(mod.rnd(10.5), 11);
  assert.equal(mod.rnd(1.5), 2);
  assert.equal(mod.rnd(2.5), 3);
  assert.deepEqual(mod.lineAmounts({ qty: 1, unit_price: 105, tax_percent: 10 }), { net: 105, tax: 11, total: 116 });
});
test("max discount percent", () => {
  assert.equal(mod.maxDiscountPercent([{ qty: 2, unit_price: 1000, discount_type: "percent", discount_value: 25 }]), 25);
  assert.equal(Math.round(mod.maxDiscountPercent([{ qty: 1, unit_price: 1000 }], 250) * 100) / 100, 20);
});
