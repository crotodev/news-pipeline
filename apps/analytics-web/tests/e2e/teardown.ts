import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
export default function teardown() {
  const root = fileURLToPath(new URL("../../../../", import.meta.url));
  const ownership = spawnSync(
    "docker",
    [
      "inspect",
      "analytics-task08-api",
      "--format",
      '{{ index .Config.Labels "com.docker.compose.project" }}',
    ],
    { encoding: "utf8", windowsHide: true },
  );
  if (
    ownership.status === 0 &&
    ownership.stdout.trim() === "analytics-test-task08"
  )
    spawnSync("docker", ["rm", "-f", "analytics-task08-api"], {
      stdio: "inherit",
      windowsHide: true,
    });
  const result = spawnSync(
    "docker",
    [
      "compose",
      "-p",
      "analytics-test-task08",
      "-f",
      "compose.analytics-test.yml",
      "-f",
      "compose.analytics-web-test.yml",
      "down",
      "--volumes",
      "--remove-orphans",
    ],
    { cwd: root, stdio: "inherit", windowsHide: true },
  );
  if (result.status !== 0)
    throw new Error("Isolated article API cleanup failed");
}
