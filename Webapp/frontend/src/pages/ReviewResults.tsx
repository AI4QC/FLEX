/*
 * Aggregated review results. No login.
 *
 * Means and decision tallies only - never who voted which way. Attribution is the
 * part that would break mutual blindness, so it stays on the authenticated
 * routes. While a round is still blinded, items with too few submissions come
 * back withheld, because an average over one reviewer is that reviewer's score.
 */

import { useEffect, useState } from "react";

import { ApiError, ItemAggregate, ReviewResults, ReviewRound, listRounds, reviewResults } from "../api";

const SCORE_COLUMNS: { key: keyof ItemAggregate; label: string }[] = [
  { key: "mean_plausibility", label: "Plaus." },
  { key: "mean_oxidative_stability", label: "Ox. stab." },
  { key: "mean_interphase_forming", label: "Interphase" },
  { key: "mean_synthetic_accessibility", label: "Synth." },
  { key: "mean_safety_concern", label: "Safety" },
  { key: "mean_overall_priority", label: "Priority" },
];

const cell: React.CSSProperties = {
  padding: "var(--space-2)",
  borderBottom: "1px solid var(--border)",
  textAlign: "right",
  fontVariantNumeric: "tabular-nums",
};

function Bar({ accept, reject, uncertain }: { accept: number; reject: number; uncertain: number }) {
  const total = accept + reject + uncertain;
  if (!total) return <span style={{ color: "var(--text-muted)" }}>—</span>;
  const segments: [number, string][] = [
    [accept, "var(--flex-ok)"],
    [uncertain, "var(--flex-warn)"],
    [reject, "var(--flex-danger)"],
  ];
  return (
    <span style={{ display: "inline-flex", width: 84, height: 10, borderRadius: 3, overflow: "hidden" }}>
      {segments.map(([count, colour], index) =>
        count ? (
          <span key={index} style={{ width: `${(count / total) * 100}%`, background: colour }} />
        ) : null,
      )}
    </span>
  );
}

export default function ReviewResultsPage() {
  const [rounds, setRounds] = useState<ReviewRound[]>([]);
  const [selected, setSelected] = useState<string>("");
  const [results, setResults] = useState<ReviewResults | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    listRounds()
      .then((next) => {
        setRounds(next);
        if (next.length) setSelected(next[0].name);
      })
      .catch((cause) =>
        setError(cause instanceof ApiError ? cause.message : "Could not load rounds."),
      );
  }, []);

  useEffect(() => {
    if (!selected) return;
    let live = true;
    setResults(null);
    reviewResults(selected)
      .then((next) => live && setResults(next))
      .catch((cause) =>
        live && setError(cause instanceof ApiError ? cause.message : "Could not load results."),
      );
    return () => {
      live = false;
    };
  }, [selected]);

  if (error) return <p style={{ color: "var(--flex-danger)" }}>{error}</p>;
  if (!rounds.length) return <p style={{ color: "var(--text-muted)" }}>No review rounds yet.</p>;

  const withheldCount = results?.items.filter((item) => item.withheld).length ?? 0;

  return (
    <div style={{ display: "grid", gap: "var(--space-4)" }}>
      <div style={{ display: "flex", alignItems: "center", gap: "var(--space-3)" }}>
        <label style={{ display: "grid", gap: "var(--space-1)", fontSize: 14 }}>
          Round
          <select
            value={selected}
            onChange={(event) => setSelected(event.target.value)}
            style={{
              padding: "var(--space-2)",
              border: "1px solid var(--border)",
              borderRadius: "var(--radius)",
              background: "var(--surface)",
              color: "var(--text)",
              font: "inherit",
            }}
          >
            {rounds.map((round) => (
              <option key={round.name} value={round.name}>
                {round.name}
              </option>
            ))}
          </select>
        </label>
        {results ? (
          <p style={{ margin: 0, fontSize: 14, color: "var(--text-muted)" }}>
            {results.n_reviewers_submitted} reviewer
            {results.n_reviewers_submitted === 1 ? "" : "s"} submitted ·{" "}
            {results.blinded ? "blinded" : "unblinded"} · {results.is_open ? "open" : "closed"}
          </p>
        ) : null}
      </div>

      {results && withheldCount ? (
        <p style={{ margin: 0, fontSize: 13, color: "var(--flex-warn)" }}>
          {withheldCount} of {results.n_items} items are withheld: while a round is blinded, an
          average needs at least {results.min_reviewers_for_release} reviewers, or it would just
          restate one reviewer's score.
        </p>
      ) : null}

      {!results ? (
        <p style={{ color: "var(--text-muted)" }}>Loading results…</p>
      ) : (
        <table style={{ borderCollapse: "collapse", width: "100%", fontSize: 13 }}>
          <thead>
            <tr>
              <th style={{ ...cell, textAlign: "left" }}>Item</th>
              <th style={cell}>Reviewers</th>
              {SCORE_COLUMNS.map((column) => (
                <th key={String(column.key)} style={cell}>
                  {column.label}
                </th>
              ))}
              <th style={{ ...cell, textAlign: "left" }}>Decisions</th>
            </tr>
          </thead>
          <tbody>
            {results.items.map((item) => (
              <tr key={item.blind_label} style={{ opacity: item.withheld ? 0.5 : 1 }}>
                <td style={{ ...cell, textAlign: "left" }} className="mono">
                  {item.blind_label}
                </td>
                <td style={cell}>{item.n_reviewers}</td>
                {SCORE_COLUMNS.map((column) => {
                  const value = item[column.key];
                  return (
                    <td key={String(column.key)} style={cell}>
                      {typeof value === "number" ? value.toFixed(1) : "—"}
                    </td>
                  );
                })}
                <td style={{ ...cell, textAlign: "left" }}>
                  {item.withheld ? (
                    <span style={{ color: "var(--text-muted)" }}>withheld</span>
                  ) : (
                    <Bar accept={item.accept} reject={item.reject} uncertain={item.uncertain} />
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
