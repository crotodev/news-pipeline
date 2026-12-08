import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { setTimeout as delay } from "node:timers/promises";
const root = fileURLToPath(new URL("../../../", import.meta.url));
const web = fileURLToPath(new URL("../", import.meta.url));
const project = "analytics-test-task29-browser-" + process.pid;
const api = project + "-api";
const verifyReplay = process.argv.includes("--release-replay");
const image = process.env.ANALYTICS_CONSOLE_TEST_IMAGE;
if (image && !/^[a-zA-Z0-9][a-zA-Z0-9/_.:-]*$/.test(image))
  throw Error("Invalid test image name");
const override = `services:
  tests:
    ${image ? "image: " + image : ""}
    volumes:
      - ./services/news-analytics/app:/workspace/services/news-analytics/app:ro
      - ./services/news-analytics/migrations:/workspace/services/news-analytics/migrations:ro
      - ./contracts:/workspace/contracts:ro
      - ./apps/analytics-web/tests/e2e/serve_console_api.py:/workspace/services/news-analytics/serve_console_api.py:ro
      - ./apps/analytics-web/tests/e2e/verify_console_replay.py:/workspace/services/news-analytics/verify_console_replay.py:ro
`;
function docker(args, input) {
  const r = spawnSync("docker", args, {
    cwd: root,
    input,
    encoding: "utf8",
    windowsHide: true,
  });
  if (r.stdout) process.stdout.write(r.stdout);
  if (r.stderr) process.stderr.write(r.stderr);
  if (r.status !== 0) throw Error("Docker command failed");
  return r.stdout.trim();
}
function compose(args) {
  return docker(
    [
      "compose",
      "-p",
      project,
      "-f",
      "compose.analytics-test.yml",
      "-f",
      "compose.analytics-web-test.yml",
      "-f",
      "-",
      ...args,
    ],
    override,
  );
}
for (const [command, format] of [
  ["ps", "{{.ID}}"],
  ["volume", "{{.Name}}"],
  ["network", "{{.ID}}"],
]) {
  const list = command === "ps" ? ["ps", "-a"] : [command, "ls"];
  if (
    docker([
      ...list,
      "--filter",
      "label=com.docker.compose.project=" + project,
      "--format",
      format,
    ])
  )
    throw Error("Fixture project already exists");
}
console.log("Owned fixture project", project);
try {
  compose(["up", "-d", "--wait", "postgres", ...(verifyReplay ? ["kafka"] : [])]);
  if (!image) compose(["build", "tests"]);
  compose([
    "run",
    "--no-deps",
    "--detach",
    "--service-ports",
    "--name",
    api,
    "tests",
    "python",
    "serve_console_api.py",
  ]);
  let ready = false;
  for (let n = 0; n < 80; n++) {
    const state = docker(["inspect", "-f", "{{.State.Status}}", api]);
    if (state !== "running") break;
    try {
      if (
        (
          await fetch("http://127.0.0.1:8000/ready", {
            signal: AbortSignal.timeout(500),
          })
        ).ok
      ) {
        ready = true;
        break;
      }
    } catch {}
    await delay(500);
  }
  if (!ready) {
    docker(["logs", api]);
    throw Error("Console API did not become ready");
  }
  const cli = fileURLToPath(
    new URL("../node_modules/@playwright/test/cli.js", import.meta.url),
  );
  const result = spawnSync(
    process.execPath,
    [
      cli,
      "test",
      "--config",
      "playwright.console.config.ts",
      "tests/e2e/operations.spec.ts",
    ],
    { cwd: web, stdio: "inherit", windowsHide: true },
  );
  process.exitCode = result.status ?? 1;
  if (result.status === 0 && verifyReplay) {
    docker(["exec", api, "python", "verify_console_replay.py"]);
  }
} finally {
  compose(["down", "--volumes", "--remove-orphans"]);
}
