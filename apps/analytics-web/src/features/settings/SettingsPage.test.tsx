import { expect, it } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { mountOperations } from "../operations/testFixtures";
import { AuditPage } from "./AuditPage";
import { RetentionSettings } from "./RetentionSettings";
import { StorageSettings } from "./SettingsPage";

const reply = (v: unknown) => new Response(JSON.stringify(v));
it("shows a stale measurement and unknown backup evidence", async () => {
  mountOperations(<StorageSettings />, "/settings", (url) =>
    url.endsWith("/me")
      ? undefined
      : reply({
          items: [
            {
              id: "checkpoint",
              name: "Checkpoint",
              state: "stale",
              value: null,
              detail: "Collector stale",
              observed_at: "2026-01-01T00:00:00Z",
            },
            {
              id: "backup",
              name: "Latest backup",
              state: "unavailable",
              value: null,
              detail: "Backup evidence unavailable",
              observed_at: null,
            },
          ],
        }),
  );
  expect(await screen.findByText("stale")).toBeVisible();
  expect(screen.getByText("No observation")).toBeVisible();
});
it("submits policy edits with the observed version and reason", async () => {
  const calls: unknown[] = [],
    user = userEvent.setup();
  mountOperations(<RetentionSettings admin />, "/settings", (url, options) => {
    if (url.endsWith("/me")) return undefined;
    if (options?.method === "PUT") {
      calls.push(JSON.parse(String(options.body)));
      return reply({});
    }
    if (url.endsWith("/snapshots")) return reply({ items: [] });
    return reply({
      source: "startup",
      version: 3,
      minimum_raw_payload_days: 7,
      artifact_expiry_permitted: false,
      policy: {
        raw_payload: "enabled",
        raw_payload_days: 7,
        artifacts: "disabled",
        chunk_rows: 2,
        retained: "Metadata remains available.",
      },
    });
  });
  const input = await screen.findByLabelText(
    "Raw payload age in days (blank disables)",
  );
  expect(
    screen.getByLabelText("Expire eligible artifact bytes"),
  ).toBeDisabled();
  await user.clear(input);
  await user.type(screen.getByLabelText("Reason for change"), "maintenance");
  await user.click(
    screen.getByRole("button", { name: "Save retention policy" }),
  );
  await waitFor(() =>
    expect(calls).toEqual([
      {
        version: 3,
        raw_payload_days: null,
        artifacts: false,
        reason: "maintenance",
      },
    ]),
  );
});
it("resets paging and binds actor, action and target filters", async () => {
  const user = userEvent.setup(),
    calls: string[] = [];
  mountOperations(<AuditPage />, "/settings", (url) => {
    if (url.endsWith("/me")) return undefined;
    calls.push(url);
    return reply({ items: [], next_cursor: "test-page" });
  });
  await user.click(await screen.findByRole("button", { name: "Next page" }));
  await user.type(screen.getByLabelText("Actor ID"), "operator");
  await user.type(
    screen.getByLabelText("Action", { exact: true }),
    "job.cancel",
  );
  await user.type(
    screen.getByLabelText("Target", { exact: true }),
    "job:fixed",
  );
  await user.click(screen.getByRole("button", { name: "Apply audit filters" }));
  await waitFor(() =>
    expect(calls.at(-1)).toBe(
      "/api/v1/audit?actor_id=operator&action=job.cancel&target=job%3Afixed",
    ),
  );
});
