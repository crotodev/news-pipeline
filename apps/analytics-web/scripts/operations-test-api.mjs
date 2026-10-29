import { spawnSync, spawn } from "node:child_process";
import { fileURLToPath } from "node:url";
const root = fileURLToPath(new URL("../../../", import.meta.url));
const args = [
  "compose",
  "-p",
  "analytics-test-task14-browser",
  "-f",
  "compose.analytics-test.yml",
  "-f",
  "compose.analytics-operations-test.yml",
];
function run(extra) {
  const result = spawnSync("docker", [...args, ...extra], {
    cwd: root,
    stdio: "inherit",
    windowsHide: true,
  });
  if (result.status !== 0) throw new Error("Task14 browser setup failed");
}
run(["down", "--volumes", "--remove-orphans"]);
run([
  "up",
  "-d",
  "--wait",
  "postgres",
  "kafka",
  "news-model-api",
  "prometheus",
  "analytics-collector",
]);
const child = spawn("docker", [...args, "up", "--no-deps", "tests"], {
  cwd: root,
  stdio: "inherit",
  windowsHide: true,
});
child.on("exit", (code) => process.exit(code ?? 1));
