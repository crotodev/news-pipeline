import { spawnSync } from "node:child_process";
import { randomUUID } from "node:crypto";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../../../", import.meta.url));

export default function setup() {
  const project = "analytics-test-insights-" + randomUUID().replaceAll("-", "");
  const args = [
    "compose",
    "-p",
    project,
    "-f",
    "compose.analytics-test.yml",
    "-f",
    "compose.analytics-insights-test.yml",
  ];

  if (process.env.ANALYTICS_TEST_SERVING === "1")
    args.push("-f", "compose.analytics-serving-test.yml");
  process.env.ANALYTICS_INSIGHTS_PROJECT = project;
  function compose(options, timeout) {
    const result = spawnSync("docker", [...args, ...options], {
      cwd: root,
      stdio: "inherit",
      windowsHide: true,
      timeout,
    });
    if (result.status !== 0) {
      throw new Error(
        `Insights ${options.join(" ")} failed for ${project} (${result.status ?? result.signal ?? "could not start"})`,
        { cause: result.error },
      );
    }
  }

  let cleaned = false;
  function cleanup() {
    if (cleaned) return;
    compose(["down", "--volumes", "--remove-orphans"], 60_000);
    cleaned = true;
    process.removeListener("exit", onExit);
    process.removeListener("SIGINT", onInterrupt);
    process.removeListener("SIGTERM", onTerminate);
  }

  function onExit(code) {
    try {
      cleanup();
    } catch (error) {
      console.error(error);
      if (code === 0) process.exitCode = 1;
    }
  }

  const onInterrupt = () => onExit(130);
  const onTerminate = () => onExit(143);
  // The Playwright runner owns cleanup even if startup is interrupted or a subprocess exits.
  process.once("exit", onExit);
  process.once("SIGINT", onInterrupt);
  process.once("SIGTERM", onTerminate);

  try {
    compose(["up", "-d", "--wait", "--wait-timeout", "30", "postgres"], 45_000);
    if (process.env.ANALYTICS_TEST_SERVING === "1")
      compose(
        [
          "up",
          "-d",
          "--wait",
          "--wait-timeout",
          "90",
          "news-model-api",
          "prometheus",
        ],
        120_000,
      );
    compose(
      [
        "up",
        "-d",
        "--build",
        "--no-deps",
        "--wait",
        "--wait-timeout",
        "45",
        "tests",
      ],
      180_000,
    );
  } catch (startupError) {
    spawnSync("docker", [...args, "logs", "--tail", "80", "tests"], {
      cwd: root,
      stdio: "inherit",
      windowsHide: true,
    });
    try {
      cleanup();
    } catch (cleanupError) {
      throw new AggregateError(
        [startupError, cleanupError],
        `Insights startup and cleanup failed for ${project}`,
      );
    }
    throw startupError;
  }
  return cleanup;
}
