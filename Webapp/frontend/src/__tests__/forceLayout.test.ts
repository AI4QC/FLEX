/* The cloud's layout, which has produced two defects that looked like nothing.
 *
 * The first blob rendered every label on top of every other because a hub was
 * dragged to the centroid of its own crowd. The second flung one node a thousand
 * units clear because two nodes shared a name and the index kept only one.
 */

import { describe, expect, it } from "vitest";

import { CloudEdge, CloudNode, bounds, buildIndex, seed, step } from "../knowledge/forceLayout";

function node(id: string, kind: "concept" | "property", degree = 1): CloudNode {
  return { id, name: id.split(":")[1] ?? id, kind, weight: 10, degree, x: 0, y: 0, vx: 0, vy: 0, pinned: false };
}

function settle(nodes: CloudNode[], edges: CloudEdge[]): number {
  const index = buildIndex(nodes);
  let alpha = 1;
  let steps = 0;
  while (alpha > 0 && steps < 3000) {
    alpha = step(nodes, edges, index, alpha);
    steps += 1;
  }
  return steps;
}

describe("seed", () => {
  it("is deterministic, so the same graph looks the same on every reload", () => {
    // Seeded from a hash of the id, never Math.random: a reader should come back
    // to a shape they recognise, and a screenshot should keep meaning something.
    const a = [node("concept:diluent", "concept"), node("property:viscosity", "property")];
    const b = [node("concept:diluent", "concept"), node("property:viscosity", "property")];
    seed(a);
    seed(b);
    expect(a.map((n) => [n.x, n.y])).toEqual(b.map((n) => [n.x, n.y]));
  });

  it("does not stack two nodes on the same spot", () => {
    const nodes = [node("concept:a", "concept"), node("concept:b", "concept")];
    seed(nodes);
    expect([nodes[0].x, nodes[0].y]).not.toEqual([nodes[1].x, nodes[1].y]);
  });
});

describe("step", () => {
  it("cools to a stop rather than jittering forever", () => {
    const nodes = [node("concept:a", "concept"), node("property:p", "property", 1)];
    seed(nodes);
    const steps = settle(nodes, [{ source: "concept:a", target: "property:p", weight: 5, direction: "lowers", raises: 0, lowers: 5 }]);
    expect(steps).toBeGreaterThan(0);
    expect(steps).toBeLessThan(3000);
  });

  it("keeps hubs apart instead of collapsing them together", () => {
    // The defect this pins: ten properties each pulled toward the centroid of an
    // overlapping crowd all arrived in the middle, and the first render was one
    // unreadable blob.
    const hubs = ["property:v", "property:f", "property:c"].map((id) => node(id, "property", 8));
    const leaves = Array.from({ length: 24 }, (_, i) => node(`concept:c${i}`, "concept", 1));
    const nodes = [...hubs, ...leaves];
    const edges: CloudEdge[] = leaves.map((leaf, i) => ({
      source: leaf.id,
      target: hubs[i % hubs.length].id,
      weight: 5,
      direction: "unclear",
      raises: 0,
      lowers: 0,
    }));
    seed(nodes);
    settle(nodes, edges);

    let closest = Infinity;
    for (let i = 0; i < hubs.length; i += 1) {
      for (let j = i + 1; j < hubs.length; j += 1) {
        closest = Math.min(closest, Math.hypot(hubs[i].x - hubs[j].x, hubs[i].y - hubs[j].y));
      }
    }
    expect(closest).toBeGreaterThan(50);
  });

  it("leaves a pinned node where the reader dropped it", () => {
    const dragged = { ...node("concept:a", "concept"), x: 123, y: -45, pinned: true };
    const other = node("property:p", "property");
    const nodes = [dragged, other];
    settle(nodes, []);
    expect([dragged.x, dragged.y]).toEqual([123, -45]);
  });

  it("indexes by id, so two nodes sharing a name stay distinct", () => {
    // `porosity` is both a design concept and a measured property. Keyed by name,
    // the property overwrote the concept; every edge touching the concept then
    // resolved to the property, so it received repulsion and no attraction and was
    // pushed a thousand units clear of the graph.
    const nodes = [node("concept:porosity", "concept"), node("property:porosity", "property", 2)];
    const index = buildIndex(nodes);
    expect(index.size).toBe(2);
    expect(index.get("concept:porosity")?.kind).toBe("concept");
    expect(index.get("property:porosity")?.kind).toBe("property");
  });

  it("keeps a node with a shared name inside the graph", () => {
    const nodes = [
      node("concept:porosity", "concept"),
      node("property:porosity", "property", 2),
      node("concept:other", "concept"),
    ];
    const edges: CloudEdge[] = [
      { source: "concept:porosity", target: "property:porosity", weight: 4, direction: "unclear", raises: 0, lowers: 0 },
      { source: "concept:other", target: "property:porosity", weight: 4, direction: "unclear", raises: 0, lowers: 0 },
    ];
    seed(nodes);
    settle(nodes, edges);

    const box = bounds(nodes);
    const span = Math.max(box.maxX - box.minX, box.maxY - box.minY);
    const centre = { x: (box.minX + box.maxX) / 2, y: (box.minY + box.maxY) / 2 };
    const stray = nodes.find((n) => n.id === "concept:porosity")!;
    expect(Math.hypot(stray.x - centre.x, stray.y - centre.y)).toBeLessThan(span);
  });
});

describe("bounds", () => {
  it("survives an empty graph rather than returning infinities", () => {
    expect(bounds([])).toEqual({ minX: -1, maxX: 1, minY: -1, maxY: 1 });
  });
});
