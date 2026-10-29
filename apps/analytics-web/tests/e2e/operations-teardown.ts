import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
export default function teardown() {
  const root = fileURLToPath(new URL("../../../../", import.meta.url));
  const result = spawnSync(
    "docker",
    [
      "compose",
      "-p",
      "analytics-test-task14-browser",
      "-f",
      "compose.analytics-test.yml",
      "-f",
      "compose.analytics-operations-test.yml",
      "down",
      "--volumes",
      "--remove-orphans",
    ],
    { cwd: root, stdio: "inherit", windowsHide: true },
  );
  if (result.status !== 0) throw new Error("Isolated Task14 cleanup failed");
}
