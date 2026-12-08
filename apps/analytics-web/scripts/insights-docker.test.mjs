import assert from "node:assert/strict";
import childProcess from "node:child_process";
import { syncBuiltinESMExports } from "node:module";
import test from "node:test";

test("Insights fixture setup and teardown leave the retained project alone", async (t) => {
  const retained = "analytics-test-task16-browser";
  const projects = new Set([retained]);
  const apiContainers = new Set();
  const calls = [];

  function docker(file, args) {
    assert.equal(file, "docker");
    assert.equal(args[0], "compose");
    const project = args[args.indexOf("-p") + 1];
    const action = args.find((arg) => ["up", "run", "down"].includes(arg));
    calls.push({ action, project });
    if (action === "run") apiContainers.add(project);
    if (action === "down") {
      projects.delete(project);
      if (args.includes("--remove-orphans")) apiContainers.delete(project);
    }
    if (action === "up") projects.add(project);
    return { status: 0, on() {} };
  }

  t.mock.method(childProcess, "spawnSync", docker);
  t.mock.method(childProcess, "spawn", docker);
  syncBuiltinESMExports();
  t.after(() => {
    t.mock.restoreAll();
    syncBuiltinESMExports();
  });

  const { default: teardown } =
    await import("../tests/e2e/insights-teardown.ts");
  const acquired = new Set();
  for (const run of [1, 2]) {
    await import("../playwright.insights.config.ts?run=" + run);
    await import("./insights-test-api.mjs?run=" + run);
    const [start, api] = calls.splice(0);
    assert.equal(
      start.action,
      "up",
      "setup must not delete a project before acquiring it",
    );
    assert.equal(api.action, "run");
    assert.equal(api.project, start.project);
    assert.notEqual(start.project, retained);
    assert.ok(
      !acquired.has(start.project),
      "each invocation owns a new project",
    );
    acquired.add(start.project);
    teardown();
    assert.deepEqual(calls.splice(0), [
      { action: "down", project: start.project },
    ]);
    assert.deepEqual(projects, new Set([retained]));
    assert.equal(apiContainers.size, 0);
  }
});
