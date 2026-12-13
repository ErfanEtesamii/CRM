// Fails when a component uses a raw Tailwind palette colour instead of a semantic token (see tailwind.config.ts / app/tokens.css).
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
const RAW = /\b(?:hover:|focus:|dark:|disabled:|group-hover:)*(?:bg|text|border|ring|divide|from|to|via|fill|stroke|outline|decoration|shadow)-(?:stone|slate|gray|zinc|neutral|red|orange|amber|yellow|lime|green|emerald|cyan|sky|blue|indigo|violet|fuchsia|pink|rose|white|black)(?:-\d{2,3})?(?:\/\d+)?\b/g;
const hits = [];
const walk = (d) => {
  for (const f of readdirSync(d)) {
    const p = join(d, f);
    if (statSync(p).isDirectory()) { if (!["node_modules", ".next"].includes(f)) walk(p); continue; }
    if (!/\.(tsx|ts)$/.test(f)) continue;
    readFileSync(p, "utf8").split("\n").forEach((line, i) => { for (const m of line.matchAll(RAW)) hits.push(`${p}:${i + 1}  ${m[0]}`); });
  }
};
["app", "components"].forEach(walk);
if (hits.length) { console.error(`Raw palette colours found (${hits.length}) — use semantic tokens:\n` + hits.join("\n")); process.exit(1); }
console.log("no raw palette colours");
