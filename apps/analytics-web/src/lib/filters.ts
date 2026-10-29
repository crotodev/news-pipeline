export type TimeBasis = "scraped" | "published" | "received" | "observed";
export function validTimezone(value: string) {
  try {
    new Intl.DateTimeFormat("en", { timeZone: value });
    return value;
  } catch {
    return "UTC";
  }
}
export function formatInstant(instant: string, timezone: string) {
  return new Intl.DateTimeFormat("en-GB", {
    timeZone: validTimezone(timezone),
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).format(new Date(instant));
}
export function readFilters(
  params: URLSearchParams,
  pathname: string,
  preferredZone = "UTC",
) {
  const operation =
    /^\/(overview|sources|streaming|events|alerts|operations|settings)/.test(
      pathname,
    );
  const basis = params.get("time_basis");
  return {
    range:
      params.get("range") ||
      (params.has("from") || params.has("to") ? "custom" : "7d"),
    timeBasis: (["scraped", "published", "received", "observed"].includes(
      basis || "",
    )
      ? basis
      : operation
        ? "observed"
        : params.get("grain") === "receipt"
          ? "received"
          : "scraped") as TimeBasis,
    timezone: validTimezone(params.get("timezone") || preferredZone),
    sources: params.has("source")
      ? params.getAll("source")
      : [...params.getAll("sources[]"), ...params.getAll("sources")],
    compare: params.get("compare") === "previous" ? "previous" : "none",
    from: params.get("from") || "",
    to: params.get("to") || "",
  };
}
export function resolveWindow(
  range: string,
  from: string,
  to: string,
  now = new Date(),
) {
  if (range === "custom") {
    if (
      !/T.*(Z|[+-]\d{2}:\d{2})$/i.test(from) ||
      !/T.*(Z|[+-]\d{2}:\d{2})$/i.test(to)
    )
      throw new Error("Use timezone-aware ISO8601 instants.");
    for (const value of [from, to]) {
      const m =
        /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2})(?:\.\d{1,6})?)?(Z|([+-])(\d{2}):(\d{2}))$/i.exec(
          value,
        );
      if (!m) throw new Error("Use timezone-aware ISO8601 instants.");
      const [, y, mo, d, h, mi, se] = m;
      const year = Number(y),
        month = Number(mo),
        day = Number(d);
      const leap = year % 4 === 0 && (year % 100 !== 0 || year % 400 === 0);
      const days = [31, leap ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
      if (
        year < 1 ||
        month < 1 ||
        month > 12 ||
        day < 1 ||
        day > days[month - 1] ||
        Number(h) > 23 ||
        Number(mi) > 59 ||
        Number(se || 0) > 59 ||
        Number(m[9] || 0) > 23 ||
        Number(m[10] || 0) > 59
      )
        throw new Error("Choose valid calendar dates and times.");
    }
    const start = new Date(from),
      end = new Date(to);
    if (!Number.isFinite(+start) || !Number.isFinite(+end) || start >= end)
      throw new Error("Choose a valid UTC start before the end.");
    if (+end - +start > 366 * 86400000)
      throw new Error("Use a window of at most 366 days.");
    return { from: start.toISOString(), to: end.toISOString() };
  }
  const days =
    range === "24h" ? 1 : range === "30d" ? 30 : range === "7d" ? 7 : null;
  if (days === null) throw new Error("Choose a supported time range.");
  return {
    from: new Date(+now - days * 86400000).toISOString(),
    to: now.toISOString(),
  };
}

// Continuation tokens are bound to an endpoint and cannot cross workspaces.
export function navigationSearch(search: string) {
  const params = new URLSearchParams(search);
  params.delete("cursor");
  return params.toString();
}
