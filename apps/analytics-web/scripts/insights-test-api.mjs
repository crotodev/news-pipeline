import { spawn, spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
const project = process.env.ANALYTICS_INSIGHTS_PROJECT;
if (!/^analytics-test-insights-[a-f0-9]{32}$/.test(project ?? "")) {
  throw new Error(
    "Start the Insights API through the Playwright Insights config",
  );
}
const root = fileURLToPath(new URL("../../../", import.meta.url));
const args = [
  "compose",
  "-p",
  project,
  "-f",
  "compose.analytics-test.yml",
  "-f",
  "compose.analytics-insights-test.yml",
];
function run(extra) {
  const result = spawnSync("docker", [...args, ...extra], {
    cwd: root,
    stdio: "inherit",
    windowsHide: true,
  });
  if (result.status !== 0)
    throw new Error(`Insights isolated setup failed (${result.status})`);
}
run(["up", "-d", "--wait", "postgres"]);
const child = spawn(
  "docker",
  [
    ...args,
    "run",
    "--build",
    "--no-deps",
    "--rm",
    "--service-ports",
    "tests",
    "python",
    "serve_insights_api.py",
  ],
  { cwd: root, stdio: "inherit", windowsHide: true },
);
child.on("exit", (code) => process.exit(code ?? 1));
