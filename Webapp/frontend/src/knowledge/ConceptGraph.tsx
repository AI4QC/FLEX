/*
 * The concept-property layer: which design concepts the literature says bear on
 * which measurable properties, and in which direction.
 *
 * A different layer from the target-descriptor graph above it. That one counts
 * co-occurrence between two extracted term lists. This one reads inside the
 * free-text structure-property statements, recognizes a controlled vocabulary in
 * them, and takes the verb along: "fluorination reduces flammability" becomes a
 * directed edge, not a string match.
 *
 * Shown whole, as a cloud, because the interesting structure is between concepts
 * rather than around any one of them - viscosity and flammability pull apart into
 * separate neighbourhoods, and an ego view can only ever show one of them at a
 * time. Clicking a node focuses it without dropping the rest of the shape.
 */

import { useEffect, useMemo, useState } from "react";

import { ConceptGraphData, conceptGraph } from "../api";
import ConceptCloud, { CloudSelection } from "./ConceptCloud";

const GLYPH: Record<string, string> = { raises: "↑", lowers: "↓", unclear: "?" };

export default function ConceptGraph() {
  const [graph, setGraph] = useState<ConceptGraphData | null>(null);
  const [selected, setSelected] = useState<CloudSelection | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    conceptGraph()
      .then(setGraph)
      .catch(() => setError("Could not load the concept graph."));
  }, []);

  const edges = useMemo(
    () =>
      (graph?.edges ?? []).map((edge) => ({
        source: `concept:${edge.concept}`,
        target: `property:${edge.property}`,
        weight: edge.n_papers,
        direction: edge.direction,
        raises: edge.raises,
        lowers: edge.lowers,
      })),
    [graph],
  );

  const detail = useMemo(() => {
    if (!selected || !graph) return [];
    const mine = graph.edges.filter((edge) =>
      selected.kind === "concept"
        ? edge.concept === selected.name
        : edge.property === selected.name,
    );
    return mine.sort((a, b) => b.n_papers - a.n_papers);
  }, [selected, graph]);

  // Counted here rather than fetched: every number below is already in the payload
  // the cloud needs, so asking the server for them again is a round trip that can
  // only ever agree with what is on screen.
  const tally = useMemo(() => {
    const properties = new Set((graph?.nodes ?? []).filter((n) => n.kind === "property").map((n) => n.name));
    const counts = { raises: 0, lowers: 0, unclear: 0 };
    for (const edge of graph?.edges ?? []) {
      if (edge.direction === "raises") counts.raises += 1;
      else if (edge.direction === "lowers") counts.lowers += 1;
      else counts.unclear += 1;
    }
    return { ...counts, properties: properties.size };
  }, [graph]);

  if (error) return <p style={{ color: "var(--flex-danger)" }}>{error}</p>;
  if (!graph) return null;

  return (
    <section style={{ display: "grid", gap: "var(--space-3)" }}>
      <div>
        <h3 style={{ fontSize: 15, fontWeight: 500, margin: "0 0 var(--space-1)" }}>
          Concept → property, with direction
        </h3>
        <p style={{ margin: 0, fontSize: 13, color: "var(--text-muted)" }}>
          {graph.nodes.length - tally.properties} concepts around {tally.properties}{" "}
          properties, joined by {graph.edges.length} edges read out of the statements below.
          Solid edges carry an arrow because the wording commits to a direction —{" "}
          {tally.raises} assert a raise and {tally.lowers} a drop. The other {tally.unclear}{" "}
          are dashed: the paper did not claim a direction, and guessing
          one would invent a result. Nothing is coloured by direction, because raising and
          lowering are not good and bad — lower viscosity is wanted, lower conductivity is
          not.
        </p>
      </div>

      <div
        style={{
          display: "grid",
          gap: "var(--space-3)",
          gridTemplateColumns: "minmax(0, 1fr) 260px",
          alignItems: "start",
        }}
      >
        <ConceptCloud
          nodes={graph.nodes}
          edges={edges}
          selected={selected}
          onSelect={setSelected}
        />

        <div
          style={{
            border: "1px solid var(--border)",
            borderRadius: "var(--radius-card)",
            padding: "var(--space-2) var(--space-3)",
            minHeight: 120,
          }}
        >
          {!selected ? (
            <p style={{ margin: 0, fontSize: 13, color: "var(--text-muted)" }}>
              Click a node to read its claims. Big filled nodes are properties; the ring
              around them is the concepts the literature says move them.
            </p>
          ) : (
            <>
              <div style={{ fontSize: 14, fontWeight: 500, color: "var(--text)" }}>
                {selected.name}
              </div>
              <div
                style={{ fontSize: 11, color: "var(--text-muted)", marginBottom: "var(--space-2)" }}
              >
                {selected.kind} · {detail.length} edges
              </div>
              <div style={{ display: "grid", gap: 6 }}>
                {detail.map((edge) => {
                  const far = selected.kind === "concept" ? edge.property : edge.concept;
                  return (
                    <button
                      key={far}
                      type="button"
                      onClick={() =>
                        setSelected({
                          name: far,
                          kind: selected.kind === "concept" ? "property" : "concept",
                        })
                      }
                      style={{
                        display: "block",
                        width: "100%",
                        textAlign: "left",
                        padding: "2px 0",
                        fontSize: 12,
                        cursor: "pointer",
                        color: "var(--text)",
                        background: "none",
                        border: "none",
                      }}
                    >
                      {GLYPH[edge.direction] ?? "?"} {far}
                      <div style={{ fontSize: 10, color: "var(--text-muted)" }}>
                        {edge.n_papers} papers · {edge.direction} (+{edge.raises}/-{edge.lowers})
                      </div>
                    </button>
                  );
                })}
              </div>
            </>
          )}
        </div>
      </div>
    </section>
  );
}
