// Fails when "·" (U+00B7) sits in JSX text right next to a {expr} — a Persian digit run through faDigits()/money()
// reorders visually against the middot under the bidi algorithm (review 1, issue 8). Use <Num> + a separate
// divider element instead of "{n} · {m}" in one text node.
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
// Only flags an expression that actually renders a number (faDigits/money/toLocaleString/pct/Num, or a bare
// numeric-looking field access) touching "·" — a name, label or already-isolated date is not the bug this guards.
const NUMERIC = /(faDigits|money|toLocaleString|pct\()|\.(count|total|amount|points?|parts?|qty|remaining|redeemed|revenue|free|comments|steps?|current_step|orders_today|orders|failed|nps|csat_avg|responses|wallet_rials|point_value_rials|liability)\b/;
const NEAR_EXPR = /\{([^{}]*)\}\s*·|·\s*\{([^{}]*)\}/g;
const hits = [];
const walk = (d) => {
  for (const f of readdirSync(d)) {
    const p = join(d, f);
    if (statSync(p).isDirectory()) { if (!["node_modules", ".next"].includes(f)) walk(p); continue; }
    if (!/\.(tsx|ts)$/.test(f)) continue;
    readFileSync(p, "utf8").split("\n").forEach((line, i) => {
      for (const m of line.matchAll(NEAR_EXPR)) if (NUMERIC.test(m[1] ?? m[2] ?? "")) hits.push(`${p}:${i + 1}  ${m[0]}`);
    });
  }
};
["app", "components"].forEach(walk);
if (hits.length) { console.error(`"·" next to a {expr} found (${hits.length}) — wrap numbers in <Num> and use a separate divider:\n` + hits.join("\n")); process.exit(1); }
console.log("no middot next to an expression");
