import { spawn, spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
const root = fileURLToPath(new URL("../../../", import.meta.url));
const args = [
  "compose",
  "-p",
  "analytics-test-task17-browser",
  "-f",
  "compose.analytics-test.yml",
  "-f",
  "compose.analytics-quality-test.yml",
];
function run(extra) {
  const result = spawnSync("docker", [...args, ...extra], {
    cwd: root,
    stdio: "inherit",
    windowsHide: true,
  });
  if (result.status !== 0)
    throw new Error(`Task17 isolated setup failed (${result.status})`);
}
run(["down", "--volumes", "--remove-orphans"]);
run(["up", "-d", "--wait", "postgres"]);
const child = spawn(
  "docker",
  [
    ...args,
    "run",
    "--no-deps",
    "--rm",
    "--service-ports",
    "tests",
    "python",
    "serve_quality_api.py",
  ],
  { cwd: root, stdio: "inherit", windowsHide: true },
);
child.on("exit", (code) => process.exit(code ?? 1));
