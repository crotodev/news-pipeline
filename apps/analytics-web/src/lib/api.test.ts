import { describe, it, expect, vi } from "vitest";
import { ApiClient, ApiProblem, articleParams } from "./api";
import { queryKeys } from "./queryKeys";
describe("authenticated API boundary", () => {
  it("sends cookies, memory-only CSRF, and exact abort signal", async () => {
    const fetcher = vi
      .fn()
      .mockResolvedValue(new Response(JSON.stringify({ status: "ok" })));
    const api = new ApiClient(fetcher);
    api.setCsrf("memory-token");
    const signal = new AbortController().signal;
    await api.logout(signal);
    expect(fetcher).toHaveBeenCalledWith(
      "/api/v1/auth/logout",
      expect.objectContaining({
        credentials: "same-origin",
        signal,
        headers: expect.any(Headers),
      }),
    );
    expect(fetcher.mock.calls[0][1].headers.get("X-CSRF-Token")).toBe(
      "memory-token",
    );
  });
  it("preserves typed problems and emits expiry", async () => {
    const expired = vi.fn();
    const api = new ApiClient(
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            type: "urn:news-analytics:problem:expired",
            detail: "Session expired",
            request_id: "req-1",
          }),
          { status: 401 },
        ),
      ),
    );
    api.onExpired = expired;
    api.setCsrf("old");
    await expect(api.me()).rejects.toBeInstanceOf(ApiProblem);
    expect(expired).toHaveBeenCalledOnce();
    expect(api.csrfToken).toBeNull();
  });
  it("preserves cancellation without substituting sample rows", async () => {
    const api = new ApiClient(
      vi.fn().mockRejectedValue(new DOMException("Aborted", "AbortError")),
    );
    await expect(
      api.articles({}, new AbortController().signal),
    ).rejects.toMatchObject({ name: "AbortError" });
  });
  it("encodes bracketed lists and includes every filter in keys", () => {
    expect(
      articleParams({
        sources: ["A", "B"],
        q: "world",
        has_error: false,
      }).getAll("sources[]"),
    ).toEqual(["A", "B"]);
    expect(queryKeys.articles({ q: "a" })).not.toEqual(
      queryKeys.articles({ q: "b" }),
    );
    expect(queryKeys.articles({ sources: ["A"], cursor: "next" })).not.toEqual(
      queryKeys.articles({ sources: ["A"] }),
    );
  });
});

describe("cancellation during error-body consumption", () => {
  it.each([401, 503])(
    "preserves an aborted %i body without expiring the session",
    async (status) => {
      const controller = new AbortController();
      const abort = new DOMException("Body read canceled", "AbortError");
      let started!: () => void;
      const bodyStarted = new Promise<void>((resolve) => {
        started = resolve;
      });
      const body = new ReadableStream<Uint8Array>({
        start(stream) {
          controller.signal.addEventListener(
            "abort",
            () => stream.error(abort),
            { once: true },
          );
        },
      });
      const response = new Response(body, { status });
      const consume = response.json.bind(response);
      vi.spyOn(response, "json").mockImplementation(() => {
        started();
        return consume();
      });
      const api = new ApiClient(vi.fn().mockResolvedValue(response));
      const expired = vi.fn();
      api.onExpired = expired;
      api.setCsrf("current-session");
      const request = api.me(controller.signal);
      const canceled = expect(request).rejects.toBe(abort);
      await bodyStarted;
      controller.abort(abort);
      await canceled;
      expect(expired).not.toHaveBeenCalled();
      expect(api.csrfToken).toBe("current-session");
    },
  );
  it.each(["malformed", "parsed"])(
    "checks the signal before handling a %s error body",
    async (kind) => {
      const controller = new AbortController();
      const abort = new DOMException("Stale response canceled", "AbortError");
      const response = new Response(null, { status: 401 });
      vi.spyOn(response, "json").mockImplementation(async () => {
        controller.abort(abort);
        if (kind === "malformed") throw new SyntaxError("Incomplete JSON");
        return { detail: "Session required" };
      });
      const api = new ApiClient(vi.fn().mockResolvedValue(response));
      api.onExpired = vi.fn();
      api.setCsrf("current-session");
      await expect(api.me(controller.signal)).rejects.toBe(abort);
      expect(api.onExpired).not.toHaveBeenCalled();
      expect(api.csrfToken).toBe("current-session");
    },
  );
  it("preserves a body AbortError even when no signal was supplied", async () => {
    const abort = new DOMException("Body canceled", "AbortError");
    const response = new Response(null, { status: 401 });
    vi.spyOn(response, "json").mockRejectedValue(abort);
    const api = new ApiClient(vi.fn().mockResolvedValue(response));
    api.onExpired = vi.fn();
    await expect(api.me()).rejects.toBe(abort);
    expect(api.onExpired).not.toHaveBeenCalled();
  });
});

it("uses the canonical operational read routes and opaque batch IDs", async () => {
  const fetcher = vi.fn(
      async (_input: RequestInfo | URL) => new Response("{}"),
    ),
    api = new ApiClient(fetcher);
  await api.operations("overview");
  await api.operations("batches");
  await api.operations("sources");
  await api.operations("events");
  await api.batch("batch_v1_WyJnZW4xIiw3XQ");
  await api.run("run1");
  expect(fetcher.mock.calls.map((call) => String(call[0]))).toEqual([
    "/api/v1/overview?",
    "/api/v1/streaming?",
    "/api/v1/sources?",
    "/api/v1/events?",
    "/api/v1/batches/batch_v1_WyJnZW4xIiw3XQ",
    "/api/v1/runs/run1",
  ]);
});
