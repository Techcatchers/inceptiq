// Fails on high and critical npm advisories that security/audit-accepted.txt doesn't list.
// npm audit has no per-advisory ignore, so `make audit-web` pipes its JSON through this:
//   npm audit --omit=dev --json | node ../scripts/npm_audit_gate.mjs ../security/audit-accepted.txt
import { readFileSync } from "node:fs";

const accepted = new Set(
  readFileSync(process.argv[2], "utf8")
    .split("\n")
    .map((line) => line.split(/\s+/)[0]),
);
const report = JSON.parse(readFileSync(0, "utf8"));
if (report.error) {
  console.error(`npm audit failed: ${report.error.summary ?? JSON.stringify(report.error)}`);
  process.exit(1);
}
const fresh = new Set();
for (const vuln of Object.values(report.vulnerabilities ?? {})) {
  for (const via of vuln.via) {
    // a string `via` names another vulnerable package, whose own entry carries the advisory
    if (typeof via !== "object" || !["high", "critical"].includes(via.severity)) continue;
    const id = via.url.split("/").pop();
    if (!accepted.has(id)) fresh.add(`${id}  ${via.name} (${via.severity}): ${via.title}`);
  }
}
if (fresh.size) {
  console.error(`High or critical npm advisories not in security/audit-accepted.txt:\n${[...fresh].join("\n")}`);
  process.exit(1);
}
console.log("npm audit: no high or critical advisories beyond security/audit-accepted.txt");
