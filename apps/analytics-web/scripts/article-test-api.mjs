import { spawn, spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
const root = fileURLToPath(new URL("../../../", import.meta.url));
const args = [
  "compose",
  "-p",
  "analytics-test-task08",
  "-f",
  "compose.analytics-test.yml",
  "-f",
  "compose.analytics-web-test.yml",
];
function run(extra) {
  const result = spawnSync("docker", [...args, ...extra], {
    cwd: root,
    stdio: "inherit",
    windowsHide: true,
  });
  if (result.status !== 0)
    throw new Error(`Isolated API setup failed (${result.status})`);
}
// A dedicated project makes reset and teardown safe; no production volumes are touched.
run(["down", "--volumes", "--remove-orphans"]);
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
    "--name",
    "analytics-task08-api",
    "tests",
    "python",
    "serve_web_test_api.py",
  ],
  { cwd: root, stdio: "inherit", windowsHide: true },
);
// Playwright globalTeardown owns cleanup even on Windows process-tree shutdown.
child.on("exit", (code) => process.exit(code ?? 1));
