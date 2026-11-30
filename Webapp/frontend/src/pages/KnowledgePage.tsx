/*
 * Literature design knowledge, in three layers of increasing commitment.
 *
 * Targets and descriptors co-occur: pick a performance target and see which
 * computed descriptors the papers pursuing it reported, weighted by document
 * count. That is an association, not a claim.
 *
 * Concepts and properties are directed: the middle layer reads a controlled
 * vocabulary out of the statement text and takes the verb with it, so an edge says
 * fluorination *lowers* flammability. The raw feature strings could not be graphed
 * at all - 97% appear in exactly one paper - which is what the vocabulary step
 * exists to fix.
 *
 * The statements themselves stay searchable underneath, because both graphs are
 * summaries and the sentence is the evidence.
 */

import { useEffect, useState } from "react";

import ConceptGraph from "../knowledge/ConceptGraph";

import {
  ApiError,
  GraphLink,
  GraphSummary,
  GraphTerm,
  StructureInsight,
  graphLinks,
  graphSummary,
  graphTerms,
  structureInsights,
} from "../api";

type NodeKind = "target" | "descriptor";

interface EgoNode {
  name: string;
  kind: NodeKind;
  weight: number;
  x: number;
  y: number;
}

/* Laid out deterministically rather than force-simulated: the centre node plus its
 * neighbours on an arc is legible at this fan-out and needs no dependency or
 * animation loop. Clicking a neighbour re-centres on it and flips the direction,
 * so target -> descriptor -> other targets is a real traversal. */
function EgoGraph({
  centre,
  centreKind,
  neighbours,
  onPick,
}: {
  centre: string;
  centreKind: NodeKind;
  neighbours: { name: string; weight: number }[];
  onPick: (name: string, kind: NodeKind) => void;
}) {
  const width = 720;
  const height = 400;
  const cx = 160;
  const cy = height / 2;
  const heaviest = neighbours[0]?.weight ?? 1;
  const neighbourKind: NodeKind = centreKind === "target" ? "descriptor" : "target";

  const nodes: EgoNode[] = neighbours.map((entry, index) => {
    const span = Math.max(1, neighbours.length - 1);
    const t = neighbours.length === 1 ? 0.5 : index / span;
    return {
      name: entry.name,
      kind: neighbourKind,
      weight: entry.weight,
      x: 470,
      y: 34 + t * (height - 68),
    };
  });

  return (
    <svg
      viewBox={`0 0 ${width} ${height}`}
      role="img"
      aria-label={`Concepts linked to ${centre}`}
      style={{
        width: "100%",
        border: "1px solid var(--border)",
        borderRadius: "var(--radius-card)",
        background: "var(--surface)",
      }}
    >
      {nodes.map((node) => (
        <line
          key={`edge-${node.name}`}
          x1={cx + 8}
          y1={cy}
          x2={node.x - 6}
          y2={node.y}
          stroke="var(--flex-green-500)"
          strokeWidth={1 + (node.weight / heaviest) * 5}
          strokeOpacity={0.45}
        />
      ))}

      <circle cx={cx} cy={cy} r={11} fill="var(--brand)" />
      <text
        x={cx}
        y={cy - 20}
        textAnchor="middle"
        style={{ fontSize: 13, fontWeight: 500, fill: "var(--text)" }}
      >
        {centre}
      </text>
      <text
        x={cx}
        y={cy + 30}
        textAnchor="middle"
        style={{ fontSize: 11, fill: "var(--text-muted)" }}
      >
        {centreKind}
      </text>

      {nodes.map((node) => (
        <g
          key={node.name}
          onClick={() => onPick(node.name, node.kind)}
          style={{ cursor: "pointer" }}
        >
          <circle
            cx={node.x}
            cy={node.y}
            r={4 + (node.weight / heaviest) * 5}
            fill="var(--flex-green-600)"
          />
          <text x={node.x + 14} y={node.y + 4} style={{ fontSize: 12, fill: "var(--text)" }}>
            {node.name}
          </text>
          <text
            x={node.x + 14}
            y={node.y + 17}
            style={{ fontSize: 10, fill: "var(--text-muted)" }}
          >
            {node.weight} papers
          </text>
        </g>
      ))}
    </svg>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div
      style={{
        padding: "var(--space-2) var(--space-3)",
        border: "1px solid var(--border)",
        borderRadius: "var(--radius-card)",
        minWidth: 108,
      }}
    >
      <div style={{ fontSize: 19, fontWeight: 500, color: "var(--brand)" }}>{value}</div>
      <div style={{ fontSize: 12, color: "var(--text-muted)" }}>{label}</div>
    </div>
  );
}

export default function KnowledgePage() {
  const [summary, setSummary] = useState<GraphSummary | null>(null);
  const [targets, setTargets] = useState<GraphTerm[]>([]);
  // The graph centre: either a target or a descriptor, so traversal can go both
  // ways rather than only target -> descriptor.
  const [centre, setCentre] = useState<{ name: string; kind: NodeKind } | null>(null);
  // Centre and links move together: a neighbour name is read as target-or-descriptor
  // from the centre's kind, so separate state renders one frame of the old links
  // under the new centre and every neighbour comes out with the same name. Clearing
  // the links in an effect does not prevent that frame - the effect runs after it.
  const [view, setView] = useState<{
    centre: { name: string; kind: NodeKind };
    links: GraphLink[];
  } | null>(null);
  const [trail, setTrail] = useState<{ name: string; kind: NodeKind }[]>([]);
  const [query, setQuery] = useState("");
  const [insights, setInsights] = useState<StructureInsight[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([graphSummary(), graphTerms("target", 24)])
      .then(([nextSummary, nextTargets]) => {
        setSummary(nextSummary);
        setTargets(nextTargets);
        if (nextTargets.length) setCentre({ name: nextTargets[0].name, kind: "target" });
      })
      .catch((cause) =>
        setError(cause instanceof ApiError ? cause.message : "Could not load the graph."),
      );
  }, []);

  useEffect(() => {
    if (!centre) return;
    let live = true;
    const params =
      centre.kind === "target" ? { target: centre.name } : { descriptor: centre.name };
    graphLinks({ ...params, limit: 12 })
      .then((next) => live && setView({ centre, links: next }))
      .catch(() => live && setView({ centre, links: [] }));
    return () => {
      live = false;
    };
  }, [centre]);

  function recentre(name: string, kind: NodeKind) {
    if (centre) setTrail((prev) => [...prev.slice(-4), centre]);
    setCentre({ name, kind });
  }

  function stepBack() {
    setTrail((prev) => {
      const previous = prev[prev.length - 1];
      if (previous) setCentre(previous);
      return prev.slice(0, -1);
    });
  }

  useEffect(() => {
    let live = true;
    const handle = setTimeout(() => {
      structureInsights({ q: query.trim() || undefined, limit: 15 })
        .then((next) => live && setInsights(next))
        .catch(() => live && setInsights([]));
    }, 250);
    return () => {
      live = false;
      clearTimeout(handle);
    };
  }, [query]);

  if (error) return <p style={{ color: "var(--flex-danger)" }}>{error}</p>;
  if (!summary) return <p style={{ color: "var(--text-muted)" }}>Loading knowledge graph…</p>;

  return (
    <div style={{ display: "grid", gap: "var(--space-5)" }}>
      <section style={{ display: "flex", flexWrap: "wrap", gap: "var(--space-2)" }}>
        <Stat label="papers mined" value={summary.n_documents.toLocaleString()} />
        <Stat label="targets" value={String(summary.n_targets)} />
        <Stat label="descriptors" value={String(summary.n_descriptors)} />
        <Stat label="links" value={summary.n_links.toLocaleString()} />
        <Stat label="insight statements" value={summary.n_structure_insights.toLocaleString()} />
      </section>

      <p style={{ margin: 0, fontSize: 13, color: "var(--text-muted)" }}>
        Terms are kept when at least {summary.min_term_documents} papers mention them and edges
        when at least {summary.min_link_documents} papers share both. That drops{" "}
        {summary.dropped_target_terms.toLocaleString()} target and{" "}
        {summary.dropped_descriptor_terms.toLocaleString()} descriptor strings, most of which
        appear once and are extraction noise rather than vocabulary. Edge weights are document
        counts: they say which descriptors papers pursuing a target reported, not that one causes
        the other.
      </p>

      <section
        style={{
          display: "grid",
          gridTemplateColumns: "minmax(200px, 260px) minmax(0, 1fr)",
          gap: "var(--space-4)",
          alignItems: "start",
        }}
      >
        <div style={{ display: "grid", gap: 3 }}>
          <h3 style={{ fontSize: 15, fontWeight: 500, margin: "0 0 var(--space-1)" }}>
            Performance targets
          </h3>
          {targets.map((term) => {
            const active = centre?.kind === "target" && term.name === centre.name;
            return (
              <button
                key={term.name}
                type="button"
                onClick={() => recentre(term.name, "target")}
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  gap: "var(--space-2)",
                  padding: "3px var(--space-2)",
                  border: "1px solid",
                  borderColor: active ? "var(--brand)" : "transparent",
                  borderRadius: "var(--radius)",
                  background: active ? "var(--flex-green-100)" : "transparent",
                  color: active ? "var(--flex-green-900)" : "var(--text)",
                  font: "inherit",
                  fontSize: 13,
                  textAlign: "left",
                  cursor: "pointer",
                }}
              >
                <span>{term.name}</span>
                <span style={{ color: "var(--text-muted)" }}>{term.n_documents}</span>
              </button>
            );
          })}
        </div>

        <div style={{ display: "grid", gap: "var(--space-2)" }}>
          <div style={{ display: "flex", alignItems: "baseline", gap: "var(--space-3)" }}>
            <h3 style={{ fontSize: 15, fontWeight: 500, margin: 0 }}>
              {centre ? `${centre.name} (${centre.kind})` : "—"}
            </h3>
            {trail.length ? (
              <button
                type="button"
                onClick={stepBack}
                style={{
                  border: "1px solid var(--border)",
                  borderRadius: "var(--radius)",
                  background: "var(--surface)",
                  color: "var(--brand)",
                  font: "inherit",
                  fontSize: 12,
                  padding: "1px var(--space-2)",
                  cursor: "pointer",
                }}
              >
                Back
              </button>
            ) : null}
            <span style={{ fontSize: 12, color: "var(--text-muted)" }}>
              Click a node to walk the graph
            </span>
          </div>
          {!view || !view.links.length ? (
            <p style={{ color: "var(--text-muted)", fontSize: 13 }}>
              Nothing shares enough papers with this concept.
            </p>
          ) : (
            <EgoGraph
              centre={view.centre.name}
              centreKind={view.centre.kind}
              neighbours={view.links.map((link) => ({
                name: view.centre.kind === "target" ? link.descriptor : link.target,
                weight: link.n_documents,
              }))}
              onPick={recentre}
            />
          )}
        </div>
      </section>

      <ConceptGraph />

      <section style={{ display: "grid", gap: "var(--space-3)" }}>
        <div style={{ display: "flex", alignItems: "baseline", gap: "var(--space-3)" }}>
          <h3 style={{ fontSize: 15, fontWeight: 500, margin: 0 }}>Structure-property statements</h3>
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="search a structural feature, e.g. fluorination"
            style={{
              flex: 1,
              maxWidth: 380,
              padding: "var(--space-1) var(--space-2)",
              border: "1px solid var(--border)",
              borderRadius: "var(--radius)",
              background: "var(--surface)",
              color: "var(--text)",
              font: "inherit",
              fontSize: 13,
            }}
          />
        </div>
        <p style={{ margin: 0, fontSize: 12, color: "var(--text-muted)" }}>
          Free text, not a vocabulary: 97% of the extracted feature strings appear in exactly one
          paper, so these are shown as evidence with their source rather than as graph nodes.
        </p>
        {!insights.length ? (
          <p style={{ color: "var(--text-muted)", fontSize: 13 }}>No statement matches.</p>
        ) : (
          <div style={{ display: "grid", gap: "var(--space-2)" }}>
            {insights.map((insight, index) => (
              <article
                key={`${insight.doi}-${index}`}
                style={{
                  padding: "var(--space-2) var(--space-3)",
                  border: "1px solid var(--border)",
                  borderRadius: "var(--radius-card)",
                  fontSize: 13,
                }}
              >
                <div style={{ fontWeight: 500 }}>{insight.structural_feature}</div>
                {insight.effect_on_property ? (
                  <div style={{ color: "var(--text-muted)" }}>{insight.effect_on_property}</div>
                ) : null}
                <div style={{ marginTop: 4, fontSize: 12, color: "var(--text-muted)" }}>
                  {insight.doi ? (
                    <a
                      href={`https://doi.org/${insight.doi}`}
                      className="mono"
                      style={{ color: "var(--brand)" }}
                    >
                      {insight.doi}
                    </a>
                  ) : null}
                  {insight.application ? ` · ${insight.application}` : ""}
                  {insight.electrolyte_type ? ` · ${insight.electrolyte_type}` : ""}
                </div>
              </article>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
