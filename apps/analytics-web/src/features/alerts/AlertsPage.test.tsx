import {
  act,
  cleanup,
  screen,
  fireEvent,
  waitFor,
  within,
} from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import { mountOperations } from "../operations/testFixtures";
import { AlertsPage } from "./AlertsPage";
import { OverviewPage } from "../overview/OverviewPage";
const evidence = {
  definition: "Ready probes",
  definition_version: "alert-scalar-v1",
  unit: "ratio",
  stage: "model_api",
  value: null,
  sample_count: 0,
  eligible_count: 0,
  coverage: "unknown",
  reason: "probe_unreachable",
  window_from: "2026-11-13T10:00:02Z",
  window_to: "2026-11-13T10:05:02Z",
  observed_at: null,
  collector_observed_at: "2026-11-13T10:05:02Z",
  selected_model_versions: [],
};
const spec = {
  title: "Model readiness",
  severity: "warning",
  signal: { kind: "operational", metric: "model_availability" },
  direction: "below",
  threshold: 0.5,
  recovery_threshold: 1,
  window_seconds: 300,
  persistence_seconds: 0,
  minimum_samples: 1,
  no_data_policy: "fire",
  enabled: true,
  destinations: [],
};
const evaluation = {
  state: "no_data",
  evaluated_at: "2026-11-13T10:05:30Z",
  evidence,
  rule_version: 1,
};
const rule = {
  id: "a".repeat(32),
  owner_id: "u",
  version: 2,
  spec,
  evaluation,
  state: "no_data",
};
let incident = {
  id: "b".repeat(32),
  rule_id: rule.id,
  rule_version: 1,
  state: "firing",
  cause: "no_data",
  acknowledged_at: null as string | null,
  acknowledged_by: null,
  resolved_at: null,
  active_silence_until: null,
  trigger: { rule: spec, evidence },
  latest_evaluation: evaluation,
};
const catalog = {
  operational: [
    {
      id: "model_availability",
      unit: "ratio",
      stage: "model_api",
      definition: "Ready probes",
    },
  ],
  analytics: [
    {
      id: "count",
      unit: "articles",
      denominator: "Selected rows",
      fields: [],
      requires_label: false,
    },
  ],
  sources: ["alpha"],
  destinations: [],
  cadence_seconds: 30,
};
function mount(
  operate = true,
  override?: (
    url: string,
    opts?: RequestInit,
  ) => Response | Promise<Response> | undefined,
  path = "/alerts",
) {
  incident = { ...incident, acknowledged_at: null };
  return mountOperations(<AlertsPage />, path, (url, opts) => {
    const changed = override?.(url, opts);
    if (changed) return changed;
    const page = (items: unknown[]) =>
      Response.json({
        items,
        next_cursor: null,
        refresh_required: false,
        warnings: [],
        as_of: "2026-11-13T11:00:00Z",
      });
    if (url.endsWith("/me"))
      return Response.json({
        user: { id: "u", role: "operator" },
        permissions: operate ? ["read", "operate"] : ["read"],
        csrf_token: "c",
        timezone: "UTC",
      });
    if (url.endsWith("/catalog")) return Response.json(catalog);
    if (url.endsWith("/preview")) return Response.json({ evaluation });
    if (url.endsWith("/ack")) {
      incident = { ...incident, acknowledged_at: "2026-11-13T10:06:00Z" };
      return Response.json({ item: incident });
    }
    if (url.endsWith("/notes")) return Response.json({ item: { id: "note" } });
    if (url.includes("/events"))
      return page([
        {
          id: "n",
          kind: "note",
          created_at: "2026-11-13T10:06:00Z",
          note: "<script>private()</script>",
          actor_id: "u",
        },
      ]);
    if (url.includes("/deliveries"))
      return page([
        {
          id: "d",
          state: "suppressed",
          destination: "test",
          attempts: 0,
          error_code: null,
        },
      ]);
    if (url.includes("/silences"))
      return page([
        {
          id: "s",
          reason: "Maintenance",
          ends_at: "2020-01-01T00:00:00Z",
          revoked_at: null,
        },
      ]);
    if (url.includes("/incidents/")) return Response.json({ item: incident });
    if (url.includes("/incidents")) return page([incident]);
    if (url.includes("/alert-rules/")) return Response.json({ item: rule });
    if (url.includes("/alert-rules")) return page([rule]);
  });
}
describe("alert management", () => {
  it("previews catalog units and returned effective window without inventing zero", async () => {
    const calls = mount();
    fireEvent.click(
      await screen.findByRole("button", { name: "Edit Model readiness" }),
    );
    fireEvent.click(screen.getByRole("button", { name: "Preview rule" }));
    expect(await screen.findByText("probe_unreachable")).toBeInTheDocument();
    expect(
      screen.getByText("2026-11-13T10:05:02Z", { selector: "time" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Unknown value · ratio")).toBeInTheDocument();
    expect(
      calls.mock.calls.some(([url]) => String(url).endsWith("/preview")),
    ).toBe(true);
  });
  it("validates hysteresis and preserves typed edits when preview fails", async () => {
    mount(true, (url) =>
      url.endsWith("/preview")
        ? Response.json({ detail: "Evidence unavailable" }, { status: 503 })
        : undefined,
    );
    fireEvent.click(
      await screen.findByRole("button", { name: "Edit Model readiness" }),
    );
    fireEvent.change(screen.getByLabelText("Recovery threshold (ratio)"), {
      target: { value: ".1" },
    });
    expect(screen.getByRole("button", { name: "Preview rule" })).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Recovery threshold (ratio)"), {
      target: { value: "1" },
    });
    fireEvent.change(screen.getByLabelText("Rule title"), {
      target: { value: "Keep this draft" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Preview rule" }));
    expect(await screen.findByText("Evidence unavailable")).toBeInTheDocument();
    expect(screen.getByLabelText("Rule title")).toHaveValue("Keep this draft");
  });
  it("sends the quoted current version and retains conflict drafts", async () => {
    const calls = mount(true, (url, opts) =>
      opts?.method === "PUT"
        ? Response.json(
            {
              detail: "Rule changed; reload its current version before saving",
            },
            { status: 409 },
          )
        : undefined,
    );
    fireEvent.click(
      await screen.findByRole("button", { name: "Edit Model readiness" }),
    );
    fireEvent.click(screen.getByRole("button", { name: "Save rule" }));
    await screen.findByText(
      "Rule changed; reload its current version before saving",
    );
    const call = calls.mock.calls.find(([, opts]) => opts?.method === "PUT")!;
    expect(new Headers(call[1]?.headers).get("If-Match")).toBe('"2"');
    expect(screen.getByLabelText("Rule title")).toHaveValue("Model readiness");
  });
  it("keeps firing, acknowledgement, frozen rule and delivery separate", async () => {
    mount();
    fireEvent.click(
      await screen.findByRole("link", { name: "Model readiness · firing" }),
    );
    expect(
      await screen.findByText("Frozen triggering rule · version 1"),
    ).toBeInTheDocument();
    expect(
      await screen.findByText("Current editable rule · version 2"),
    ).toBeInTheDocument();
    fireEvent.click(
      screen.getByRole("button", { name: "Acknowledge incident" }),
    );
    expect(await screen.findByText(/Acknowledged at/)).toBeInTheDocument();
    expect(screen.getByText("Condition: firing")).toBeInTheDocument();
    expect(
      screen.getByText("suppressed · test · 0 attempts"),
    ).toBeInTheDocument();
  });
  it("renders plaintext notes and expired silence without active suppression", async () => {
    const calls = mount();
    fireEvent.click(
      await screen.findByRole("link", { name: "Model readiness · firing" }),
    );
    expect(
      await screen.findByText("<script>private()</script>"),
    ).toBeInTheDocument();
    expect(await screen.findByText("Expired silence")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Incident note"), {
      target: { value: "Investigating" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Add note" }));
    await waitFor(() =>
      expect(
        calls.mock.calls.some(
          ([url, opts]) =>
            String(url).endsWith("/notes") &&
            opts?.body === '{"note":"Investigating"}',
        ),
      ).toBe(true),
    );
  });
  it("reflects read-only permissions for create and triage", async () => {
    mount(false);
    expect(
      await screen.findByRole("button", { name: "New rule" }),
    ).toBeDisabled();
    fireEvent.click(
      await screen.findByRole("link", { name: "Model readiness · firing" }),
    );
    expect(
      await screen.findByRole("button", { name: "Acknowledge incident" }),
    ).toBeDisabled();
    expect(
      screen.getByRole("button", { name: "Silence notifications" }),
    ).toBeDisabled();
  });
  it("shows unavailable lists with retry instead of zero incidents", async () => {
    mount(true, (url) =>
      url.endsWith("/incidents")
        ? Response.json(
            { detail: "Incident store unavailable" },
            { status: 503 },
          )
        : undefined,
    );
    expect(
      await screen.findByText("Incident store unavailable"),
    ).toBeInTheDocument();
    expect(
      screen.queryByText("No incidents in this scope."),
    ).not.toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Refresh incidents" }),
    ).toBeEnabled();
  });
  it("does not silently restart a stale signed page", async () => {
    mount(true, (url) =>
      url.endsWith("/incidents")
        ? Response.json({
            items: [],
            next_cursor: "signed",
            refresh_required: true,
            warnings: [],
          })
        : undefined,
    );
    expect(
      await screen.findByText(
        "Results changed while paging. Refresh to start again.",
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Next incidents" }),
    ).toBeDisabled();
  });
});

it("ignores superseded preview responses after a draft edit", async () => {
  let finish!: (value: Response) => void;
  mount(true, (url) =>
    url.endsWith("/preview")
      ? new Promise<Response>((resolve) => {
          finish = resolve;
        })
      : undefined,
  );
  fireEvent.click(
    await screen.findByRole("button", { name: "Edit Model readiness" }),
  );
  fireEvent.click(screen.getByRole("button", { name: "Preview rule" }));
  fireEvent.change(screen.getByLabelText("Rule title"), {
    target: { value: "Newer draft" },
  });
  finish(Response.json({ evaluation }));
  await waitFor(() =>
    expect(screen.getByRole("button", { name: "Preview rule" })).toBeEnabled(),
  );
  expect(
    screen.queryByRole("heading", { name: "Preview · no_data" }),
  ).not.toBeInTheDocument();
  expect(screen.getByLabelText("Rule title")).toHaveValue("Newer draft");
});
it("preserves exact analytics drilldown filters and frozen bounds", async () => {
  const filters = {
    from: evidence.window_from,
    to: evidence.window_to,
    grain: "receipt",
    time_basis: "received",
    sources: ["alpha"],
    model_version_ids: ["version-42"],
    cohort: [
      {
        kind: "labels",
        field: "category_label",
        operator: "not_in",
        values: ["politics"],
        include_null: true,
      },
    ],
  };
  mount(
    true,
    (url) =>
      url.endsWith("/incidents/" + incident.id)
        ? Response.json({
            item: {
              ...incident,
              trigger: {
                rule: spec,
                evidence: { ...evidence, query: { metric: "count", filters } },
              },
            },
          })
        : undefined,
    "/alerts?incident=" + incident.id,
  );
  const link = await screen.findByRole("link", {
    name: "Explore exact affected window ↗",
  });
  const params = new URL(link.getAttribute("href")!, "http://localhost")
    .searchParams;
  expect(params.get("from")).toBe(evidence.window_from);
  expect(params.get("to")).toBe(evidence.window_to);
  expect(params.get("grain")).toBe("receipt");
  expect(params.getAll("model_version_ids[]")).toEqual(["version-42"]);
  expect(JSON.parse(params.get("cohort")!)).toEqual(filters.cohort);
});
it("requires a reason before creating silence and keeps rejected reason", async () => {
  mount(
    true,
    (url, opts) =>
      url.endsWith("/silences") && opts?.method === "POST"
        ? Response.json({ detail: "Silence unavailable" }, { status: 503 })
        : undefined,
    "/alerts?incident=" + incident.id,
  );
  fireEvent.click(
    await screen.findByRole("button", { name: "Silence notifications" }),
  );
  expect(screen.getByRole("button", { name: "Create silence" })).toBeDisabled();
  fireEvent.change(screen.getByLabelText("Silence reason"), {
    target: { value: "Keep reason" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Create silence" }));
  expect(await screen.findByText("Silence unavailable")).toBeInTheDocument();
  expect(screen.getByLabelText("Silence reason")).toHaveValue("Keep reason");
});
it("continues with the returned cursor and requires explicit refresh on cursor errors", async () => {
  const calls = mount(true, (url) =>
    url.endsWith("/incidents")
      ? Response.json({
          items: [],
          next_cursor: "signed+cursor",
          refresh_required: false,
          warnings: [],
        })
      : url.includes("/incidents?cursor=")
        ? Response.json(
            { detail: "Cursor expired; refresh explicitly" },
            { status: 409 },
          )
        : undefined,
  );
  fireEvent.click(
    await screen.findByRole("button", { name: "Next incidents" }),
  );
  expect(
    await screen.findByText("Cursor expired; refresh explicitly"),
  ).toBeInTheDocument();
  expect(
    calls.mock.calls.filter(([url]) => String(url).endsWith("/incidents")),
  ).toHaveLength(1);
  expect(
    calls.mock.calls.some(([url]) =>
      String(url).includes("cursor=signed%2Bcursor"),
    ),
  ).toBe(true);
});

it("refreshes cached silence history after creating a silence", async () => {
  let created = false;
  mount(
    true,
    (url, opts) => {
      if (url.endsWith("/silences") && opts?.method === "POST") {
        created = true;
        return Response.json({ item: { id: "new-silence" } });
      }
      if (url.includes("/silences?") && created)
        return Response.json({
          items: [
            {
              id: "new-silence",
              reason: "Maintenance reason",
              ends_at: new Date(Date.now() + 3600000).toISOString(),
              revoked_at: null,
            },
          ],
          next_cursor: null,
          refresh_required: false,
          warnings: [],
        });
    },
    "/alerts?incident=" + incident.id,
  );
  await screen.findByText("Expired silence");
  fireEvent.click(
    screen.getByRole("button", { name: "Silence notifications" }),
  );
  fireEvent.change(screen.getByLabelText("Silence reason"), {
    target: { value: "Maintenance reason" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Create silence" }));
  expect(await screen.findByText("Active silence")).toBeInTheDocument();
});

it("synchronizes the incident register and latest rule evidence after acknowledgement", async () => {
  let acknowledged = false;
  mount(true, (url) => {
    if (url.endsWith("/ack")) {
      acknowledged = true;
      incident = { ...incident, acknowledged_at: "2026-11-13T10:06:00Z" };
      return Response.json({ item: incident });
    }
    if (url.endsWith("/alert-rules"))
      return Response.json({
        items: [
          {
            ...rule,
            state: acknowledged ? "firing" : "no_data",
            evaluation: acknowledged ? evaluation : null,
          },
        ],
        next_cursor: null,
        refresh_required: false,
        warnings: [],
        as_of: evidence.window_to,
      });
  });
  fireEvent.click(
    await screen.findByRole("link", { name: "Model readiness · firing" }),
  );
  await screen.findByText("Awaiting first evaluation · unknown evidence");
  fireEvent.click(
    await screen.findByRole("button", { name: "Acknowledge incident" }),
  );
  await screen.findByText(/Acknowledged at/);
  const register = screen
    .getByRole("heading", { name: "Incidents" })
    .closest("section")!;
  await waitFor(() =>
    expect(
      within(register).getByText("No-data condition · Acknowledged"),
    ).toBeInTheDocument(),
  );
  expect(
    screen.queryByText("Awaiting first evaluation · unknown evidence"),
  ).not.toBeInTheDocument();
  expect(screen.getByText(/Latest evidence: unknown/)).toBeInTheDocument();
});

it("links available Overview incident capability without claiming unavailable", async () => {
  mountOperations(<OverviewPage />, "/overview", (url) =>
    url.includes("/overview")
      ? Response.json({
          incidents_available: true,
          as_of: evidence.window_to,
          observed_at: evidence.window_to,
          warnings: [],
          coverage: { status: "unknown" },
          metrics: { state: "empty", observed_at: null, series: [] },
          failures: [],
          stages: [],
          backlog: null,
          analytics_lag: null,
        })
      : undefined,
  );
  expect(
    await screen.findByRole("link", {
      name: "Investigate pipeline incidents ↗",
    }),
  ).toHaveAttribute("href", "/alerts");
  expect(
    screen.queryByText(/incident evaluation is not yet enabled/),
  ).not.toBeInTheDocument();
});

it("preserves the signed incident page after acknowledgement and shows its refresh fence", async () => {
  let acknowledged = false;
  const calls = mount(true, (url) => {
    if (url.endsWith("/ack")) {
      acknowledged = true;
      incident = { ...incident, acknowledged_at: "2026-11-13T10:06:00Z" };
      return Response.json({ item: incident });
    }
    if (url.endsWith("/incidents"))
      return Response.json({
        items: [incident],
        next_cursor: "signed-page2",
        refresh_required: false,
        warnings: [],
      });
    if (url.includes("/incidents?cursor="))
      return Response.json({
        items: [incident],
        next_cursor: null,
        refresh_required: acknowledged,
        warnings: [],
      });
  });
  fireEvent.click(
    await screen.findByRole("button", { name: "Next incidents" }),
  );
  await waitFor(() =>
    expect(
      calls.mock.calls.some(([url]) =>
        String(url).includes("cursor=signed-page2"),
      ),
    ).toBe(true),
  );
  fireEvent.click(
    await screen.findByRole("link", { name: "Model readiness · firing" }),
  );
  fireEvent.click(
    await screen.findByRole("button", { name: "Acknowledge incident" }),
  );
  expect(
    await screen.findByText(
      "Results changed while paging. Refresh to start again.",
    ),
  ).toBeInTheDocument();
  const register = screen
    .getByRole("heading", { name: "Incidents" })
    .closest("section")!;
  expect(within(register).getByText("Page 2")).toBeInTheDocument();
  expect(
    calls.mock.calls.filter(([url]) => String(url).endsWith("/incidents")),
  ).toHaveLength(1);
});

it.each(["acknowledge", "note", "create silence", "revoke silence"])(
  "preserves nested signed pages after %s until explicit refresh",
  async (mutation) => {
    let changed = false;
    const calls = mount(
      true,
      (url, opts) => {
        if (
          url.endsWith("/ack") ||
          url.endsWith("/notes") ||
          (url.endsWith("/silences") && opts?.method === "POST") ||
          opts?.method === "DELETE"
        ) {
          changed = true;
          return Response.json({ item: { id: "mutation" } });
        }
        const endpoint = new URL(url, "http://localhost");
        const kind = endpoint.pathname.endsWith("/events")
          ? "timeline"
          : endpoint.pathname.endsWith("/deliveries")
            ? "deliveries"
            : endpoint.pathname.endsWith("/silences")
              ? "silences"
              : null;
        if (!kind) return;
        const later = endpoint.searchParams.has("cursor");
        return Response.json({
          items:
            kind === "silences"
              ? [
                  {
                    id: "active-silence",
                    reason: "Scheduled maintenance",
                    ends_at: "2099-01-01T00:00:00Z",
                    revoked_at: null,
                  },
                ]
              : [],
          next_cursor: later ? null : "signed-" + kind,
          refresh_required: later && changed,
          warnings: [],
        });
      },
      "/alerts?incident=" + incident.id,
    );
    for (const label of ["timeline", "deliveries", "silences"]) {
      fireEvent.click(
        await screen.findByRole("button", { name: "Next " + label }),
      );
      await waitFor(() => {
        const pages = screen.getByRole("navigation", {
          name: label + " pages",
        });
        expect(within(pages).getByText("Page 2")).toBeInTheDocument();
        expect(
          within(pages).getByRole("button", { name: "Refresh " + label }),
        ).toBeEnabled();
      });
    }
    const firstPageReads = () =>
      calls.mock.calls.filter(([url, opts]) => {
        const endpoint = new URL(String(url), "http://localhost");
        return (
          !opts?.method &&
          !endpoint.searchParams.has("cursor") &&
          /\/(events|deliveries|silences)$/.test(endpoint.pathname)
        );
      }).length;
    const before = firstPageReads();
    if (mutation === "note") {
      fireEvent.change(screen.getByLabelText("Incident note"), {
        target: { value: "Investigating page 2" },
      });
      fireEvent.click(screen.getByRole("button", { name: "Add note" }));
    } else if (mutation === "create silence") {
      fireEvent.click(
        screen.getByRole("button", { name: "Silence notifications" }),
      );
      fireEvent.change(screen.getByLabelText("Silence reason"), {
        target: { value: "Maintenance" },
      });
      fireEvent.click(screen.getByRole("button", { name: "Create silence" }));
    } else {
      fireEvent.click(
        screen.getByRole("button", {
          name:
            mutation === "acknowledge"
              ? "Acknowledge incident"
              : "Revoke silence",
        }),
      );
    }
    const affected = mutation.includes("silence")
      ? ["timeline", "deliveries", "silences"]
      : ["timeline", "deliveries"];
    for (const label of affected) {
      const pages = screen.getByRole("navigation", { name: label + " pages" });
      expect(await within(pages).findByRole("status")).toHaveTextContent(
        "Results changed while paging",
      );
      expect(within(pages).getByText("Page 2")).toBeInTheDocument();
      expect(
        within(pages).getByRole("button", { name: "Next " + label }),
      ).toBeDisabled();
    }
    expect(firstPageReads()).toBe(before);
    for (const label of affected) {
      const pages = screen.getByRole("navigation", { name: label + " pages" });
      fireEvent.click(
        within(pages).getByRole("button", { name: "Refresh " + label }),
      );
      await waitFor(() => {
        expect(within(pages).getByText("Page 1")).toBeInTheDocument();
        expect(within(pages).queryByRole("status")).not.toBeInTheDocument();
        expect(
          within(pages).getByRole("button", { name: "Next " + label }),
        ).toBeEnabled();
      });
    }
    expect(firstPageReads()).toBeGreaterThan(before);
  },
);

it("expires the main silence status and history together without refetch and cleans up its clock", async () => {
  vi.useFakeTimers();
  vi.setSystemTime(new Date("2026-11-14T10:00:00Z"));
  const endsAt = "2026-11-14T10:00:02Z";
  const timersBefore = vi.getTimerCount();
  try {
    const calls = mount(
      true,
      (url) => {
        if (url.endsWith("/incidents/" + incident.id))
          return Response.json({
            item: { ...incident, active_silence_until: endsAt },
          });
        if (url.includes("/silences?"))
          return Response.json({
            items: [
              {
                id: "expiring",
                reason: "Short maintenance",
                ends_at: endsAt,
                revoked_at: null,
              },
            ],
            next_cursor: null,
            refresh_required: false,
            warnings: [],
          });
      },
      "/alerts?incident=" + incident.id,
    );
    await act(async () => {
      await vi.advanceTimersByTimeAsync(100);
    });
    expect(screen.getByText("Active silence")).toBeInTheDocument();
    expect(
      screen.getByText("Notifications silenced until " + endsAt),
    ).toBeInTheDocument();
    const reads = calls.mock.calls.length;
    await act(async () => {
      await vi.advanceTimersByTimeAsync(2000);
    });
    expect(screen.getByText("Expired silence")).toBeInTheDocument();
    expect(screen.getByText("No active silence")).toBeInTheDocument();
    expect(
      screen.queryByText(/Notifications silenced until/),
    ).not.toBeInTheDocument();
    expect(calls.mock.calls.length).toBe(reads);
    cleanup();
    // Drain query-cache garbage collection; an uncleaned interval would survive.
    await act(async () => {
      await vi.advanceTimersByTimeAsync(300001);
    });
    expect(vi.getTimerCount()).toBe(timersBefore);
  } finally {
    cleanup();
    vi.useRealTimers();
  }
});
