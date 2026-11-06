import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
export default function teardown() {
  const root = fileURLToPath(new URL("../../../../", import.meta.url));
  const owned = spawnSync(
    "docker",
    [
      "inspect",
      "analytics-task22-browser-api",
      "--format",
      '{{ index .Config.Labels "com.docker.compose.project" }}',
    ],
    { encoding: "utf8", windowsHide: true },
  );
  if (
    owned.status === 0 &&
    owned.stdout.trim() === "analytics-test-task22-browser"
  )
    spawnSync("docker", ["rm", "-f", "analytics-task22-browser-api"], {
      stdio: "inherit",
      windowsHide: true,
    });
  const result = spawnSync(
    "docker",
    [
      "compose",
      "-p",
      "analytics-test-task22-browser",
      "-f",
      "compose.analytics-test.yml",
      "-f",
      "compose.analytics-reports-test.yml",
      "down",
      "--volumes",
      "--remove-orphans",
    ],
    { cwd: root, stdio: "inherit", windowsHide: true },
  );
  if (result.status !== 0)
    throw new Error("Isolated report API cleanup failed");
}
