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
      vi
        .fn()
        .mockResolvedValue(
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
