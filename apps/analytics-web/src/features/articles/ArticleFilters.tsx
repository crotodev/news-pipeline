import { useState } from "react";
import { patchFilters } from "./filterCodec";
const fields = [
  ["category_labels", "Categories"],
  ["sentiment_labels", "Sentiments"],
  ["quality_flags", "Quality flags"],
  ["model_version_ids", "Model versions"],
] as const;
export function ArticleFilters({
  params,
  onChange,
}: {
  params: URLSearchParams;
  onChange: (p: URLSearchParams) => void;
}) {
  const [draft, setDraft] = useState(() =>
    Object.fromEntries(
      [
        "q",
        "has_error",
        ...fields.map(([k]) => k),
        "sentiment_score_min",
        "sentiment_score_max",
        "category_score_min",
        "category_score_max",
      ].map((k) => [
        k,
        fields.some(([key]) => key === k)
          ? [...params.getAll(k), ...params.getAll(k + "[]")].join(", ")
          : (params.get(k) ?? ""),
      ]),
    ),
  );
  return (
    <form
      className="article-filters"
      onSubmit={(e) => {
        e.preventDefault();
        const patch: Record<string, string | string[]> = { ...draft };
        for (const [key] of fields)
          patch[key] = draft[key]
            .split(",")
            .map((v) => v.trim())
            .filter(Boolean);
        onChange(patchFilters(params, patch));
      }}
    >
      <label className="search-field">
        Search articles
        <input
          name="q"
          value={draft.q}
          maxLength={256}
          placeholder="Search titles and article text…"
          onChange={(e) => setDraft({ ...draft, q: e.target.value })}
        />
      </label>
      <button type="submit">Apply filters</button>
      <details className="advanced-filters">
        <summary>Refine cohort</summary>
        <div className="filter-grid">
          {fields.map(([key, label]) => (
            <label key={key}>
              {label}
              <input
                value={draft[key]}
                placeholder="Comma-separated values"
                onChange={(e) => setDraft({ ...draft, [key]: e.target.value })}
              />
            </label>
          ))}
          {["sentiment", "category"].flatMap((prefix) =>
            ["min", "max"].map((bound) => (
              <label key={prefix + bound}>
                {prefix} score {bound}
                <input
                  type="number"
                  min="0"
                  max="1"
                  step="0.01"
                  value={draft[`${prefix}_score_${bound}`]}
                  onChange={(e) =>
                    setDraft({
                      ...draft,
                      [`${prefix}_score_${bound}`]: e.target.value,
                    })
                  }
                />
              </label>
            )),
          )}
          <label>
            Errors
            <select
              value={draft.has_error}
              onChange={(e) =>
                setDraft({ ...draft, has_error: e.target.value })
              }
            >
              <option value="">All outcomes</option>
              <option value="true">Has errors</option>
              <option value="false">No errors</option>
            </select>
          </label>
        </div>
      </details>
    </form>
  );
}
