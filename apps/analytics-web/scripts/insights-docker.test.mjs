import assert from "node:assert/strict";
import childProcess from "node:child_process";
import { syncBuiltinESMExports } from "node:module";
import test from "node:test";

const retained = "analytics-test-task16-browser";

function fixture(t, failedService) {
  const resources = new Map([
    [retained, new Set(["postgres", "volume", "network"])],
  ]);
  const calls = [];
  const listeners = (event) => new Set(process.listeners(event));
  const before = new Map(
    ["exit", "SIGINT", "SIGTERM"].map((event) => [event, listeners(event)]),
  );
  const hooks = (event) =>
    [...listeners(event)].filter(
      (listener) => !before.get(event).has(listener),
    );

  function docker(file, args) {
    assert.equal(file, "docker");
    assert.equal(args[0], "compose");
    if (args.includes("logs")) return { status: 0 };
    const project = args[args.indexOf("-p") + 1];
    const action = args.find((arg) => ["up", "down"].includes(arg));
    const service = action === "up" ? args.at(-1) : null;
    calls.push({
      action,
      project,
      service,
      cleanupRegistered: [...before.keys()].every(
        (event) => hooks(event).length === 1,
      ),
    });
    if (service) {
      assert.ok(
        args.includes("--wait"),
        "startup waits for the service to become healthy",
      );
      if (service === "tests") assert.ok(args.includes("--no-deps"));
      if (!resources.has(project)) resources.set(project, new Set());
      for (const resource of [service, "volume", "network"])
        resources.get(project).add(resource);
    } else {
      assert.ok(args.includes("--volumes"));
      assert.ok(args.includes("--remove-orphans"));
      resources.delete(project);
    }
    return { status: failedService === service ? 1 : 0 };
  }

  t.mock.method(childProcess, "spawnSync", docker);
  t.mock.method(process, "exit", (code) => {
    for (const hook of hooks("exit")) hook(code);
    throw new Error("Process exit " + code);
  });
  syncBuiltinESMExports();
  t.after(() => {
    for (const event of before.keys()) {
      for (const hook of hooks(event)) process.removeListener(event, hook);
    }
    t.mock.restoreAll();
    syncBuiltinESMExports();
  });

  function assertOnlyRetained() {
    assert.deepEqual(
      resources,
      new Map([[retained, new Set(["postgres", "volume", "network"])]]),
    );
  }
  return { calls, hooks, assertOnlyRetained };
}

async function setup() {
  const { default: config } = await import("../playwright.insights.config.ts");
  assert.equal(config.globalSetup, "./scripts/insights-test-api.mjs");
  assert.equal(config.webServer.url, "http://127.0.0.1:3000");
  const launcher = await import("./insights-test-api.mjs");
  return launcher.default();
}

for (const service of ["postgres", "tests"]) {
  test(`Insights cleans partial ${service} startup failure`, async (t) => {
    const state = fixture(t, service);
    await assert.rejects(setup, new RegExp(service + " failed"));
    state.assertOnlyRetained();
    assert.ok(
      state.calls[0].cleanupRegistered,
      "register owner cleanup before starting PostgreSQL",
    );
    assert.deepEqual(
      state.calls.map(({ action, service }) => service ?? action),
      service === "postgres"
        ? ["postgres", "down"]
        : ["postgres", "tests", "down"],
    );
    assert.equal(state.hooks("exit").length, 0);
  });
}

for (const [event, code] of [
  ["SIGINT", 130],
  ["SIGTERM", 143],
]) {
  test(`Insights cleans an acquired project on ${event}`, async (t) => {
    const state = fixture(t);
    const cleanup = await setup();
    const [terminate] = state.hooks(event);
    assert.equal(typeof terminate, "function");
    assert.doesNotThrow(() => terminate()); // runner keeps ownership of signal/report finalization
    state.assertOnlyRetained();
    cleanup();
    assert.deepEqual(
      state.calls.map(({ action }) => action),
      ["up", "up", "down"],
    );
  });
}

test("Insights normal and repeated cleanup leave unrelated resources alone", async (t) => {
  const state = fixture(t);
  const acquired = new Set();
  for (let invocation = 0; invocation < 2; invocation++) {
    const cleanup = await setup();
    const [postgres, api] = state.calls.splice(0);
    assert.equal(postgres.action, "up");
    assert.ok(postgres.cleanupRegistered);
    assert.equal(api.service, "tests");
    assert.equal(api.project, postgres.project);
    assert.notEqual(postgres.project, retained);
    assert.ok(
      !acquired.has(postgres.project),
      "each invocation owns a new project",
    );
    acquired.add(postgres.project);
    cleanup();
    cleanup();
    assert.deepEqual(
      state.calls.splice(0).map(({ action, project }) => ({ action, project })),
      [{ action: "down", project: postgres.project }],
    );
    state.assertOnlyRetained();
  }
});
