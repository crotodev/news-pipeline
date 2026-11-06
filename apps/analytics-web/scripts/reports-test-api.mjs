import { spawn, spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
const root = fileURLToPath(new URL("../../../", import.meta.url));
const args = [
  "compose",
  "-p",
  "analytics-test-task22-browser",
  "-f",
  "compose.analytics-test.yml",
  "-f",
  "compose.analytics-reports-test.yml",
];
function run(extra) {
  const result = spawnSync("docker", [...args, ...extra], {
    cwd: root,
    stdio: "inherit",
    windowsHide: true,
  });
  if (result.status !== 0) throw new Error("Isolated report API setup failed");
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
    "--name",
    "analytics-task22-browser-api",
    "tests",
    "python",
    "serve_reports_api.py",
  ],
  { cwd: root, stdio: "inherit", windowsHide: true },
);
child.on("exit", (code) => process.exit(code ?? 1));
