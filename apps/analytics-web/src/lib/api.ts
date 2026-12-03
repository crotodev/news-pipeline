import type { components } from "./generated/api";
type Schema = components["schemas"];
export type AnalyticsQuery = Omit<Schema["AnalyticsQuery"], "filters"> & {
  filters?: Partial<Schema["ArticleFilters"]>;
};
export type AnalyticsResponse = Schema["AnalyticsResponse"];
export type AnalyticsPoint = Schema["AnalyticsPoint"];
export type AnalyticsPeriod = Schema["AnalyticsPeriod"];
export type AnalyticsCatalog = Schema["CatalogResponse"];
export type Identity = Schema["IdentityResponse"];
export type ArticleQuery = Partial<
  Schema["ArticleFilters"] & Schema["ArticlePage"]
>;
export type ArticleList = Schema["ArticleListResponse"];
export type ModelsResponse = Schema["ModelsResponse"];
export type ModelDetailResponse = Schema["ModelDetailResponse"];
export type ModelItem = Schema["ModelItem"];
export type TrainingRunsResponse = Schema["TrainingRunsResponse"];
export type DriftResponse = Schema["DriftResponse"];
export type EvaluationResponse = Schema["EvaluationResponse"];
export type ReviewSelection = Schema["ReviewSelection"];
export type QualityResponse = Schema["QualityResponse"];
export type ReviewSample = Omit<Schema["ReviewSample"], "filters"> & {
  filters: ArticleQuery;
};
export type ReviewWrite = Omit<Schema["ReviewWrite"], "sample"> & {
  sample: ReviewSample;
};
export type ArticleDetail = Schema["ArticleDetailResponse"];
export type Problem = Schema["ProblemBody"];
export type OperationsQuery = Partial<Schema["OperationsFilters"]>;
export type OperationsPages = {
  overview: Schema["OverviewView"];
  batches: Schema["BatchPage"];
  sources: Schema["RunPage"];
  events: Schema["EventPage"];
};
export type BatchDetail = Schema["BatchDetail"];
export type RunDetail = Schema["RunDetail"];
export type EventView = Schema["EventView"];
export type MetricsView = Schema["MetricsView"];
// Capabilities is an unmodelled server response: validate its advertised fields at runtime.
export interface Capabilities {
  auth_mode: "local" | "oidc";
  supported_fields: string[];
  unavailable_features: string[];
  integrations: string[];
  llm_analysis?: "retained_article_detail";
}
export class ApiProblem extends Error {
  constructor(public readonly problem: Partial<Problem> & { status: number }) {
    super(problem.detail || "The request failed.");
    this.name = "ApiProblem";
  }
}
export function articleParams(filters: ArticleQuery): URLSearchParams {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) {
    if (value === undefined || value === null || value === "") continue;
    if (key === "cohort") params.set(key, JSON.stringify(value));
    else if (Array.isArray(value))
      for (const entry of value) params.append(key + "[]", String(entry));
    else params.set(key, String(value));
  }
  return params;
}
export class ApiClient {
  signInMode: "local" | "oidc" | "oidc-emergency" = "local";
  csrfToken: string | null = null;
  onExpired?: () => void;
  constructor(
    private readonly fetcher: typeof fetch = globalThis.fetch.bind(globalThis),
  ) {}
  setCsrf(token: string | null) {
    this.csrfToken = token;
  }
  async request<T>(
    path: string,
    options: RequestInit = {},
    expire = true,
  ): Promise<T> {
    const headers = new Headers(options.headers);
    headers.set("Accept", "application/json, application/problem+json");
    if (options.body) headers.set("Content-Type", "application/json");
    if (
      options.method &&
      !["GET", "HEAD"].includes(options.method) &&
      this.csrfToken
    )
      headers.set("X-CSRF-Token", this.csrfToken);
    const response = await this.fetcher("/api/v1" + path, {
      ...options,
      headers,
      credentials: "same-origin",
      cache: "no-store",
    });
    options.signal?.throwIfAborted();
    if (path === "/me" && (response.ok || response.status === 401)) {
      const mode = response.headers.get("X-Analytics-Sign-In");
      this.signInMode =
        mode === "oidc" || mode === "oidc-emergency" ? mode : "local";
    }
    if (!response.ok) {
      let body: Partial<Problem> = {};
      try {
        body = await response.json();
      } catch (error) {
        if (
          error &&
          typeof error === "object" &&
          "name" in error &&
          error.name === "AbortError"
        )
          throw error;
        options.signal?.throwIfAborted();
        /* Redacted generic message for non-JSON gateway errors. */
      }
      options.signal?.throwIfAborted();
      if (response.status === 401 && expire) {
        this.setCsrf(null);
        this.onExpired?.();
      }
      throw new ApiProblem({
        ...body,
        status: response.status,
        request_id:
          body.request_id || response.headers.get("X-Request-ID") || undefined,
      });
    }
    return response.json() as Promise<T>;
  }
  quality(filters: ArticleQuery, signal?: AbortSignal) {
    return this.request<QualityResponse>("/quality?" + articleParams(filters), {
      signal,
    });
  }
  quarantine(id: string, signal?: AbortSignal) {
    return this.request<Schema["QuarantineResponse"]>(
      "/quality/quarantine/" + encodeURIComponent(id),
      { signal },
    );
  }
  reviews(revisionId: string, signal?: AbortSignal) {
    return this.request<Schema["ReviewHistoryResponse"]>(
      "/reviews?" + new URLSearchParams({ revision_id: revisionId }),
      { signal },
    );
  }
  saveReview(spec: ReviewWrite, signal?: AbortSignal) {
    return this.request<Schema["ReviewResponse"]>("/reviews", {
      method: "POST",
      body: JSON.stringify(spec),
      signal,
    });
  }
  analyticsCatalog(signal?: AbortSignal) {
    return this.request<AnalyticsCatalog>("/analytics/catalog", { signal });
  }
  analyticsQuery(spec: AnalyticsQuery, signal?: AbortSignal) {
    return this.request<AnalyticsResponse>("/analytics/query", {
      method: "POST",
      body: JSON.stringify(spec),
      signal,
    });
  }
  me(signal?: AbortSignal) {
    return this.request<Identity>("/me", { signal });
  }
  async login(body: Schema["LoginRequest"], signal?: AbortSignal) {
    const response = await this.request<Schema["SessionResponse"]>(
      "/auth/login",
      { method: "POST", body: JSON.stringify(body), signal },
      false,
    );
    this.setCsrf(response.csrf_token);
    return response;
  }
  async logout(signal?: AbortSignal) {
    const response = await this.request<Schema["LogoutResponse"]>(
      "/auth/logout",
      { method: "POST", signal },
    );
    this.setCsrf(null);
    return response;
  }
  async capabilities(signal?: AbortSignal): Promise<Capabilities> {
    const value = await this.request<unknown>("/capabilities", { signal });
    if (!value || typeof value !== "object")
      throw new Error("Capability response is invalid.");
    const data = value as Record<string, unknown>;
    for (const field of [
      "supported_fields",
      "unavailable_features",
      "integrations",
    ])
      if (
        !Array.isArray(data[field]) ||
        !(data[field] as unknown[]).every((entry) => typeof entry === "string")
      )
        throw new Error("Capability response is invalid.");
    if (data.auth_mode !== "local" && data.auth_mode !== "oidc")
      throw new Error("Capability response is invalid.");
    if (
      data.llm_analysis !== undefined &&
      data.llm_analysis !== "retained_article_detail"
    )
      throw new Error("Capability response is invalid.");
    return data as unknown as Capabilities;
  }
  models(signal?: AbortSignal) {
    return this.request<ModelsResponse>("/models", { signal });
  }
  model(id: string, signal?: AbortSignal) {
    return this.request<ModelDetailResponse>(
      "/models/" + encodeURIComponent(id),
      { signal },
    );
  }
  trainingRuns(signal?: AbortSignal) {
    return this.request<TrainingRunsResponse>("/training-runs", { signal });
  }
  modelDrift(id: string, filters: ArticleQuery, signal?: AbortSignal) {
    return this.request<DriftResponse>(
      "/models/" + encodeURIComponent(id) + "/drift?" + articleParams(filters),
      { signal },
    );
  }
  modelEvaluation(
    id: string,
    selection: ReviewSelection[],
    signal?: AbortSignal,
  ) {
    return this.request<EvaluationResponse>(
      "/models/" +
        encodeURIComponent(id) +
        "/evaluation?" +
        new URLSearchParams({ selection: JSON.stringify(selection) }),
      { signal },
    );
  }
  articles(filters: ArticleQuery = {}, signal?: AbortSignal) {
    return this.request<ArticleList>("/articles?" + articleParams(filters), {
      signal,
    });
  }
  article(id: string, signal?: AbortSignal) {
    return this.request<ArticleDetail>("/articles/" + encodeURIComponent(id), {
      signal,
    });
  }
  history(
    id: string,
    kind: "lineage" | "revisions",
    filters: ArticleQuery = {},
    signal?: AbortSignal,
  ) {
    return this.request<ArticleList>(
      "/articles/" +
        encodeURIComponent(id) +
        "/" +
        kind +
        "?" +
        articleParams(filters),
      { signal },
    );
  }
  operations<K extends keyof OperationsPages>(
    kind: K,
    filters: OperationsQuery = {},
    signal?: AbortSignal,
  ) {
    return this.request<OperationsPages[K]>(
      "/" +
        (
          {
            overview: "overview",
            batches: "streaming",
            sources: "sources",
            events: "events",
          } as const
        )[kind] +
        "?" +
        articleParams(filters),
      { signal },
    );
  }
  batch(id: string, signal?: AbortSignal) {
    return this.request<BatchDetail>("/batches/" + encodeURIComponent(id), {
      signal,
    });
  }

  run(id: string, signal?: AbortSignal) {
    return this.request<RunDetail>("/runs/" + encodeURIComponent(id), {
      signal,
    });
  }
}
