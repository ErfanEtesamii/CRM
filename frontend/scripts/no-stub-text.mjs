#!/usr/bin/env node
// Lint guard (review 1, part C item 3): no user-facing "(بخش N)" / "Part N" stub text, and no disabled control
// whose label/title promises a later part. Mirrors the style of no-middot.mjs / no-raw-colors.mjs.
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";

const ROOTS = ["app", "components"];
const SKIP_DIRS = new Set(["node_modules", ".next"]);
const STUB = /(بخش\s*[۰-۹0-9]+|Part\s*\d+)/;

function walk(dir, out = []) {
  for (const name of readdirSync(dir)) {
    if (SKIP_DIRS.has(name)) continue;
    const p = join(dir, name);
    const st = statSync(p);
    if (st.isDirectory()) walk(p, out);
    else if (/\.(tsx|ts)$/.test(name)) out.push(p);
  }
  return out;
}

let hits = 0;
for (const root of ROOTS) {
  for (const file of walk(root)) {
    const text = readFileSync(file, "utf8");
    const lines = text.split("\n");
    lines.forEach((line, i) => {
      if (STUB.test(line)) {
        console.error(`${file}:${i + 1}: stub reference — ${line.trim().slice(0, 120)}`);
        hits++;
      }
    });
  }
}

if (hits) {
  console.error(`\n${hits} stub reference(s) found — remove "(بخش N)" / "Part N" placeholders from user-facing text.`);
  process.exit(1);
}
console.log("no stub \"بخش N\" / \"Part N\" text");
