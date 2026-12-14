/*
 * Aggregated review results. No login.
 *
 * Means and decision tallies only - never who voted which way. Attribution is the
 * part that would break mutual blindness, so it stays on the authenticated
 * routes. While a round is still blinded, an item's aggregate stays withheld
 * until enough distinct reviewers have scored it, because an average over one
 * reviewer is that reviewer's score.
 */

import { useEffect, useState } from "react";

import {
  ApiError,
  ItemAggregate,
  ReviewByReviewer,
  ReviewResults,
  ReviewRound,
  listRounds,
  reviewByReviewer,
  reviewResults,
} from "../api";

export function publishedPriority(
  results: Pick<ReviewResults, "blinded" | "is_open" | "n_items" | "n_reviewers_submitted"> & {
    items: Pick<ItemAggregate, "withheld" | "mean_overall_priority" | "n_reviewers">[];
  },
): number | null {
  if (results.blinded || results.is_open || !results.n_items || !results.n_reviewers_submitted ||
      results.items.length !== results.n_items) {
    return null;
  }
  let total = 0;
  for (const { withheld, mean_overall_priority: priority, n_reviewers } of results.items) {
    if (n_reviewers !== results.n_reviewers_submitted) return null;
    if (withheld || priority === null || !Number.isFinite(priority)) return null;
    total += priority;
  }
  return total / results.n_items;
}

const SCORE_COLUMNS: { key: keyof ItemAggregate; label: string }[] = [
  // Labels follow the review form, not the column names - see FIELD_LABELS in
  // ReviewScoring.tsx for why the two differ and why the columns stay put.
  { key: "mean_plausibility", label: "Structure" },
  { key: "mean_oxidative_stability", label: "Additive" },
  { key: "mean_interphase_forming", label: "Interface" },
  { key: "mean_synthetic_accessibility", label: "Synthesis" },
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

function ByReviewer({ data }: { data: ReviewByReviewer }) {
  const reviewers = data.reviewers.map((entry) => entry.reviewer);
  return (
    <div style={{ display: "grid", gap: "var(--space-3)" }}>
      <div style={{ display: "flex", flexWrap: "wrap", gap: "var(--space-2)" }}>
        {data.reviewers.map((entry) => (
          <span
            key={entry.reviewer}
            style={{
              padding: "var(--space-1) var(--space-2)",
              border: "1px solid var(--border)",
              borderRadius: "var(--radius)",
              fontSize: 13,
            }}
          >
            <strong style={{ fontWeight: 500 }}>{entry.reviewer}</strong> · {entry.n_scored} scored ·
            mean priority {entry.mean_overall_priority ?? "—"} · {entry.accept}A/{entry.reject}R/
            {entry.uncertain}U
          </span>
        ))}
      </div>
      <table style={{ borderCollapse: "collapse", width: "100%", fontSize: 13 }}>
        <thead>
          <tr>
            <th style={{ ...cell, textAlign: "left" }}>Item</th>
            {reviewers.map((reviewer) => (
              <th key={reviewer} style={cell}>
                {reviewer}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {data.items.map((item) => (
            <tr key={item.blind_label}>
              <td style={{ ...cell, textAlign: "left" }} className="mono">
                {item.blind_label}
              </td>
              {reviewers.map((reviewer) => {
                const scored = item.scores.find((entry) => entry.reviewer === reviewer);
                if (!scored) {
                  return (
                    <td key={reviewer} style={{ ...cell, color: "var(--text-muted)" }}>
                      —
                    </td>
                  );
                }
                const tone =
                  scored.decision === "accept"
                    ? "var(--flex-ok)"
                    : scored.decision === "reject"
                      ? "var(--flex-danger)"
                      : "var(--flex-warn)";
                return (
                  <td key={reviewer} style={cell} title={scored.notes ?? undefined}>
                    <span style={{ color: tone }}>{scored.overall_priority ?? "—"}</span>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
      <p style={{ margin: 0, fontSize: 12, color: "var(--text-muted)" }}>
        Cells show overall priority, coloured by decision: green accept, amber uncertain, red
        reject. Hover a cell for that reviewer's notes.
      </p>
    </div>
  );
}

export default function ReviewResultsPage({
  onOpenMolecule,
}: {
  onOpenMolecule: (analysisId: string) => void;
}) {
  const [rounds, setRounds] = useState<ReviewRound[] | null>(null);
  const [selected, setSelected] = useState<string>("");
  const [response, setResults] = useState<ReviewResults | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [byReviewer, setByReviewer] = useState<ReviewByReviewer | null>(null);
  const [byReviewerNote, setByReviewerNote] = useState<string | null>(null);

  useEffect(() => {
    listRounds({ publishedNames: true })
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
    setError(null);
    reviewResults(selected)
      .then((next) => live && setResults(next))
      .catch((cause) =>
        live && setError(cause instanceof ApiError ? cause.message : "Could not load results."),
      );
    return () => {
      live = false;
    };
  }, [selected]);

  useEffect(() => {
    if (!selected) return;
    let live = true;
    setByReviewer(null);
    setByReviewerNote(null);
    // 401 and 403 just mean "not an admin", 409 means the round is still
    // blinded. None of those are errors worth a red banner on a public page.
    reviewByReviewer(selected)
      .then((next) => live && setByReviewer(next))
      .catch((cause) => {
        if (!live) return;
        if (cause instanceof ApiError && cause.status === 409) {
          setByReviewerNote("Per-reviewer comparison unlocks once an admin unblinds this round.");
        }
      });
    return () => {
      live = false;
    };
  }, [selected]);

  if (!rounds && error) return <p role="alert" style={{ color: "var(--flex-danger)" }}>{error}</p>;
  if (!rounds) return <p role="status">Loading reviews…</p>;
  if (!rounds.length) return <p style={{ color: "var(--text-muted)" }}>No review rounds yet.</p>;

  const results = response?.round === selected ? response : null;
  const meanPriority = results ? publishedPriority(results) : null;
  const withheldCount = results?.items.filter((item) => item.withheld).length ?? 0;

  return (
    <div style={{ display: "grid", gap: "var(--space-4)" }}>
      <div style={{ display: "flex", alignItems: "center", gap: "var(--space-3)", flexWrap: "wrap" }}>
        <label style={{ display: "grid", gap: "var(--space-1)", fontSize: 14 }}>
          Round
          <select
            value={selected}
            onChange={(event) => {
              setError(null);
              setByReviewer(null);
              setByReviewerNote(null);
              setSelected(event.target.value);
            }}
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
                {round.published_name ?? round.name}
              </option>
            ))}
          </select>
        </label>
        {results ? (
          <p style={{ margin: 0, fontSize: 14, color: "var(--text-muted)" }}>
            {results.n_items} candidates · {results.n_reviewers_submitted} reviewer
            {results.n_reviewers_submitted === 1 ? "" : "s"} ·{" "}
            {meanPriority !== null && <>Mean testing priority {meanPriority.toFixed(2)} · </>}
            {results.blinded ? "blinded" : "unblinded"} · {results.is_open ? "open" : "closed"}
          </p>
        ) : null}
      </div>

      {results && withheldCount ? (
        <p style={{ margin: 0, fontSize: 13, color: "var(--flex-warn)" }}>
          {withheldCount} of {results.n_items} items have aggregates withheld until at least{" "}
          {results.min_reviewers_for_release} distinct reviewers score each item. Identity and
          per-reviewer details remain hidden while the round is blinded.
        </p>
      ) : null}

      {error ? (
        <p role="alert" style={{ color: "var(--flex-danger)" }}>{error}</p>
      ) : !results ? (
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
                  {/* Linked only once the round is unblinded: while blinded, the
                      label is all there is, and a link would publish the map. */}
                  {item.analysis_id ? (
                    <button
                      type="button"
                      onClick={() => onOpenMolecule(item.analysis_id as string)}
                      style={{
                        border: "none",
                        background: "transparent",
                        color: "var(--brand)",
                        font: "inherit",
                        padding: 0,
                        cursor: "pointer",
                        textDecoration: "underline",
                      }}
                    >
                      {item.published_name ?? item.blind_label}
                    </button>
                  ) : (
                    item.blind_label
                  )}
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

      {byReviewer ? (
        <section style={{ display: "grid", gap: "var(--space-2)" }}>
          <h2 style={{ fontSize: 18, fontWeight: 500, margin: 0 }}>By reviewer</h2>
          <ByReviewer data={byReviewer} />
        </section>
      ) : byReviewerNote ? (
        <p style={{ margin: 0, fontSize: 13, color: "var(--text-muted)" }}>{byReviewerNote}</p>
      ) : null}
    </div>
  );
}
