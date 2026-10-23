import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { execFileSync } from "node:child_process";
import openapiTS, { astToString } from "openapi-typescript";
const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const repo = path.resolve(root, "../..");
const localPython = path.join(
  repo,
  ".venv",
  process.platform === "win32" ? "Scripts/python.exe" : "bin/python",
);
const python = process.env.ANALYTICS_PYTHON || localPython;
const snapshot =
  execFileSync(python, [path.join(root, "scripts/export-openapi.py")], {
    encoding: "utf8",
  })
    .replaceAll("\r\n", "\n")
    .trim() + "\n";
const types = astToString(await openapiTS(JSON.parse(snapshot)));
for (const [relative, content] of [
  ["openapi/analytics-v1.json", snapshot],
  ["src/lib/generated/api.ts", types],
]) {
  const target = path.join(root, relative);
  if (process.argv.includes("--check")) {
    if (
      (await fs.readFile(target, "utf8")).replaceAll("\r\n", "\n") !== content
    )
      throw new Error(
        relative +
          " is stale. Run npm run api:generate against the service environment.",
      );
  } else {
    await fs.mkdir(path.dirname(target), { recursive: true });
    await fs.writeFile(target, content);
  }
}
console.log(
  process.argv.includes("--check")
    ? "OpenAPI snapshot and generated types match service."
    : "Generated OpenAPI snapshot and TypeScript.",
);
