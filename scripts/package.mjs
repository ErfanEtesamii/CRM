// npm run package -> dist/Faraz-CRM-<date>.zip with the project source only
// (no node_modules, .next, caches, .env, .git, wheels, test output).
import { execFileSync } from "node:child_process";
import { mkdirSync, rmSync, existsSync, statSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const d = new Date();
const stamp = `${d.getFullYear()}${String(d.getMonth() + 1).padStart(2, "0")}${String(d.getDate()).padStart(2, "0")}-${String(d.getHours()).padStart(2, "0")}${String(d.getMinutes()).padStart(2, "0")}`;
const out = join(root, "dist", `Faraz-CRM-${stamp}.zip`);
mkdirSync(join(root, "dist"), { recursive: true });
if (existsSync(out)) rmSync(out);

const dirs = ["node_modules", ".next", "__pycache__", ".pytest_cache", ".venv", "test-results", "playwright-report", "dist", ".git", "out"];
const files = [".env", "*.pyc", "*.log", "*.whl", "*.tsbuildinfo", ".DS_Store", "Thumbs.db"];
const excludes = [...dirs, ...files];

function run(cmd, args) { execFileSync(cmd, args, { cwd: root, stdio: "inherit" }); }
try {
  if (process.platform === "win32" || process.platform === "darwin") {
    // Windows 10+ and macOS ship bsdtar, which writes zip with -a
    run("tar", ["-a", "-cf", out, ...excludes.flatMap((e) => ["--exclude", e]), "."]);
  } else {
    run("zip", ["-rq", out, ".", ...excludes.flatMap((e) => ["-x", dirs.includes(e) ? `*/${e}/*` : `*${e.replace("*", "")}`])]);
  }
} catch (e) {
  console.error("Could not create the zip:", e.message);
  process.exit(1);
}
console.log(`\nDone: ${out} (${(statSync(out).size / 1048576).toFixed(1)} MB)`);
