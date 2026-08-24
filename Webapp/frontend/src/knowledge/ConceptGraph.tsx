/*
 * The concept-property layer: which design concepts the literature says bear on
 * which measurable properties, and in which direction.
 *
 * This is a different layer from the target-descriptor graph above it. That one
 * counts co-occurrence between two extracted term lists. This one reads inside the
 * free-text structure-property statements, recognizes a controlled vocabulary in
 * them, and reads the verb: "fluorination reduces flammability" becomes a directed
 * edge, not a string match.
 *
 * Direction is drawn with arrows and counts, never with colour. Raising and
 * lowering are not good and bad - lower viscosity is desirable, lower conductivity
 * is not - so a red/green encoding would assert a judgement the papers do not make.
 */

import { useEffect, useState } from "react";

import {
  Concept,
  ConceptLink,
  ConceptSummary,
  conceptLinks,
  concepts,
  conceptSummary,
} from "../api";

type Centre = { name: string; kind: "concept" | "property" };

const GLYPH: Record<string, string> = { raises: "↑", lowers: "↓", unclear: "?" };

function DirectedGraph({
  centre,
  edges,
  onPick,
}: {
  centre: Centre;
  edges: ConceptLink[];
  onPick: (next: Centre) => void;
}) {
  const width = 720;
  const height = Math.max(220, 60 + edges.length * 34);
  const cx = 190;
  const cy = height / 2;
  const nodeX = 470;
  const heaviest = edges[0]?.n_papers ?? 1;
  // Centred on a concept, the far nodes are the properties it acts on; centred on a
  // property, they are the concepts acting on it. The arrow always runs
  // concept -> property, so it flips with the centre.
  const outward = centre.kind === "concept";

  return (
    <svg
      viewBox={`0 0 ${width} ${height}`}
      role="img"
      aria-label={`Properties linked to ${centre.name}`}
      style={{
        width: "100%",
        border: "1px solid var(--border)",
        borderRadius: "var(--radius-card)",
        background: "var(--surface)",
      }}
    >
      <defs>
        <marker
          id="concept-arrow"
          viewBox="0 0 8 8"
          refX={7}
          refY={4}
          markerWidth={5}
          markerHeight={5}
          orient="auto-start-reverse"
        >
          <path d="M 0 0 L 8 4 L 0 8 z" fill="var(--flex-green-500)" />
        </marker>
      </defs>

      {edges.map((edge, index) => {
        const span = Math.max(1, edges.length - 1);
        const t = edges.length === 1 ? 0.5 : index / span;
        const y = 28 + t * (height - 56);
        const known = edge.direction !== "unclear";
        const far = outward ? edge.property : edge.concept;
        return (
          <g
            key={far}
            onClick={() => onPick({ name: far, kind: outward ? "property" : "concept" })}
            style={{ cursor: "pointer" }}
          >
            <line
              x1={outward ? cx + 10 : nodeX - 8}
              y1={outward ? cy : y}
              x2={outward ? nodeX - 8 : cx + 10}
              y2={outward ? y : cy}
              stroke={known ? "var(--flex-green-500)" : "var(--text-muted)"}
              strokeWidth={1 + (edge.n_papers / heaviest) * 4}
              strokeOpacity={known ? 0.55 : 0.3}
              strokeDasharray={known ? undefined : "5 4"}
              markerEnd="url(#concept-arrow)"
            />
            <circle
              cx={nodeX}
              cy={y}
              r={4 + (edge.n_papers / heaviest) * 4}
              fill={known ? "var(--flex-green-600)" : "var(--text-muted)"}
            />
            <text x={nodeX + 14} y={y + 4} style={{ fontSize: 12, fill: "var(--text)" }}>
              {GLYPH[edge.direction] ?? "?"} {far}
            </text>
            <text
              x={nodeX + 14}
              y={y + 17}
              style={{ fontSize: 10, fill: "var(--text-muted)" }}
            >
              {edge.n_papers} papers · {edge.direction}
              {edge.raises + edge.lowers > 0 ? ` (+${edge.raises}/-${edge.lowers})` : ""}
            </text>
          </g>
        );
      })}

      <circle cx={cx} cy={cy} r={11} fill="var(--brand)" />
      <text
        x={cx}
        y={cy - 20}
        textAnchor="middle"
        style={{ fontSize: 13, fontWeight: 500, fill: "var(--text)" }}
      >
        {centre.name}
      </text>
      <text
        x={cx}
        y={cy + 30}
        textAnchor="middle"
        style={{ fontSize: 11, fill: "var(--text-muted)" }}
      >
        {centre.kind}
      </text>
    </svg>
  );
}

export default function ConceptGraph() {
  const [summary, setSummary] = useState<ConceptSummary | null>(null);
  const [terms, setTerms] = useState<Concept[]>([]);
  const [centre, setCentre] = useState<Centre | null>(null);
  // Centre and edges move together. A far node is read as concept-or-property from
  // the centre's kind, so holding them in separate state renders one frame of the
  // old edges under the new centre - every node comes out with the same name, and
  // React sees a dozen children keyed alike. Clearing the edges does not help: that
  // runs in an effect, which is after the render that already went wrong.
  const [view, setView] = useState<{ centre: Centre; edges: ConceptLink[] } | null>(null);
  const [trail, setTrail] = useState<Centre[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([conceptSummary(), concepts(28)])
      .then(([nextSummary, nextTerms]) => {
        setSummary(nextSummary);
        setTerms(nextTerms);
        if (nextTerms.length) setCentre({ name: nextTerms[0].name, kind: "concept" });
      })
      .catch(() => setError("Could not load the concept graph."));
  }, []);

  useEffect(() => {
    if (!centre) return;
    let live = true;
    const params =
      centre.kind === "concept" ? { concept: centre.name } : { property: centre.name };
    conceptLinks({ ...params, limit: 12 })
      .then((next) => live && setView({ centre, edges: next }))
      .catch(() => live && setView({ centre, edges: [] }));
    return () => {
      live = false;
    };
  }, [centre]);

  function recentre(next: Centre) {
    if (centre) setTrail((prev) => [...prev.slice(-4), centre]);
    setCentre(next);
  }

  if (error) return <p style={{ color: "var(--flex-danger)" }}>{error}</p>;
  if (!summary || !centre) return null;

  return (
    <section style={{ display: "grid", gap: "var(--space-3)" }}>
      <div>
        <h3 style={{ fontSize: 15, fontWeight: 500, margin: "0 0 var(--space-1)" }}>
          Concept → property, with direction
        </h3>
        <p style={{ margin: 0, fontSize: 13, color: "var(--text-muted)" }}>
          {summary.n_concepts} concepts and {summary.n_edges} edges read out of the statements
          below. {summary.n_raises} edges assert a raise and {summary.n_lowers} a drop; the
          remaining {summary.n_unclear} are drawn dashed because the wording hedges. Unclear is
          not a missing value to fill in - the paper did not claim a direction, and guessing one
          would invent a result.
        </p>
      </div>

      <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
        {terms.map((term) => (
          <button
            key={term.name}
            type="button"
            onClick={() => recentre({ name: term.name, kind: "concept" })}
            style={{
              padding: "3px 9px",
              fontSize: 12,
              cursor: "pointer",
              color: "var(--text)",
              border: "1px solid var(--border)",
              borderRadius: 999,
              background:
                centre.name === term.name ? "var(--flex-green-100)" : "var(--surface)",
            }}
          >
            {term.name}{" "}
            <span style={{ color: "var(--text-muted)" }}>{term.n_papers}</span>
          </button>
        ))}
      </div>

      {trail.length > 0 && (
        <button
          type="button"
          onClick={() =>
            setTrail((prev) => {
              const previous = prev[prev.length - 1];
              if (previous) setCentre(previous);
              return prev.slice(0, -1);
            })
          }
          style={{
            justifySelf: "start",
            padding: "3px 9px",
            fontSize: 12,
            cursor: "pointer",
            color: "var(--text)",
            border: "1px solid var(--border)",
            borderRadius: "var(--radius-card)",
            background: "var(--surface)",
          }}
        >
          ← back to {trail[trail.length - 1].name}
        </button>
      )}

      {view && view.edges.length ? (
        <DirectedGraph centre={view.centre} edges={view.edges} onPick={recentre} />
      ) : (
        <p style={{ margin: 0, fontSize: 13, color: "var(--text-muted)" }}>
          Loading edges for {centre.name}…
        </p>
      )}
    </section>
  );
}
