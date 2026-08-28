/*
 * A small force-directed layout for the concept cloud.
 *
 * Hand-rolled rather than pulled from a library: at 106 nodes and 250 edges the
 * whole simulation is a nested loop, and the repo already renders its scatter on a
 * bare canvas, so a graph-layout dependency would be the only one of its kind.
 *
 * Seeded from a hash of the node name, never from Math.random. The same graph then
 * lays out the same way on every reload, so a reader can come back to a shape they
 * recognize and a screenshot keeps meaning something.
 */

export interface CloudNode {
  /* Kind-qualified, because a name alone is not unique: "porosity" is both a design
   * concept and a measured property, and keying the node index by name let the
   * property overwrite the concept. Every edge touching the concept then resolved to
   * the property, so the concept node received no attraction at all - only
   * repulsion - and was pushed a thousand units clear of the graph. */
  id: string;
  name: string;
  kind: "concept" | "property";
  weight: number;
  degree: number;
  x: number;
  y: number;
  vx: number;
  vy: number;
  pinned: boolean;
}

export interface CloudEdge {
  source: string;
  target: string;
  weight: number;
  direction: string;
  raises: number;
  lowers: number;
}

/* Fruchterman-Reingold, with two departures the shape of this graph forces.
 *
 * It is bipartite and very unevenly weighted: 89 concepts hang off the 65
 * properties that carry an edge, and the distribution is long-tailed - `ionic
 * conductivity` and `viscosity` carry crowds of dozens while most properties hold
 * two or three. Plain FR drags a hub
 * toward the centroid of everything it touches, and with several hubs pulling on
 * overlapping crowds they all arrive at the middle - the first pass rendered one
 * unreadable blob with the labels stacked on each other. So attraction is divided
 * by the endpoints' degree, and repulsion multiplied by it: a hub claims room in
 * proportion to its crowd instead of being dragged into everyone else's. Nothing
 * here is tuned to a particular property count; the seed ring divides by
 * properties.length.
 *
 * Displacement is capped per step by a cooling temperature rather than integrated
 * with velocity and damping. It converges in a few hundred frames and cannot
 * explode, which matters because this runs in the render loop.
 */
const IDEAL = 78;
const GRAVITY = 0.09;
// Below this a step moves every node by well under a pixel, which reads as jitter.
const MIN_ALPHA = 0.012;

function hash(text: string): number {
  let value = 2166136261;
  for (let i = 0; i < text.length; i += 1) {
    value ^= text.charCodeAt(i);
    value = Math.imul(value, 16777619);
  }
  return (value >>> 0) / 4294967295;
}

/** Properties start spread on a wide ring and concepts inside it, so the layout
 *  begins near the shape it is looking for instead of untangling a knot. */
export function seed(nodes: CloudNode[]): void {
  const properties = nodes.filter((n) => n.kind === "property");
  properties.forEach((node, index) => {
    const angle = (index / Math.max(1, properties.length)) * Math.PI * 2;
    node.x = Math.cos(angle) * 260;
    node.y = Math.sin(angle) * 260;
  });
  nodes
    .filter((n) => n.kind === "concept")
    .forEach((node) => {
      const angle = hash(node.id) * Math.PI * 2;
      const radius = 40 + hash(`${node.id}r`) * 180;
      node.x = Math.cos(angle) * radius;
      node.y = Math.sin(angle) * radius;
    });
}

function room(node: CloudNode): number {
  return Math.sqrt(1 + node.degree);
}

/** Nodes by id, which is the only key that is unique.
 *
 * Keyed by name instead, "porosity" - both a design concept and a measured
 * property - had the property overwrite the concept. Every edge touching the
 * concept then resolved to the property, so the concept received repulsion and no
 * attraction at all and was pushed a thousand units clear of the graph.
 *
 * The decision lives here rather than in each caller, because a caller that builds
 * its own map is a caller that can make that mistake again.
 */
export function buildIndex(nodes: CloudNode[]): Map<string, CloudNode> {
  return new Map(nodes.map((node) => [node.id, node]));
}


/** One integration step. Returns the cooled alpha. */
export function step(
  nodes: CloudNode[],
  edges: CloudEdge[],
  index: Map<string, CloudNode>,
  alpha: number,
): number {
  for (const node of nodes) {
    node.vx = 0;
    node.vy = 0;
  }

  for (let i = 0; i < nodes.length; i += 1) {
    const a = nodes[i];
    for (let j = i + 1; j < nodes.length; j += 1) {
      const b = nodes[j];
      let dx = a.x - b.x;
      let dy = a.y - b.y;
      let distance = Math.hypot(dx, dy);
      if (distance < 0.5) {
        // Coincident nodes have no direction to separate along. Nudge them apart by
        // name so the frame stays reproducible - never with Math.random.
        dx = hash(a.id) - 0.5;
        dy = hash(b.id) - 0.5;
        distance = Math.max(0.01, Math.hypot(dx, dy));
      }
      const force = ((IDEAL * IDEAL) / distance) * room(a) * room(b) * 0.11;
      const fx = (dx / distance) * force;
      const fy = (dy / distance) * force;
      a.vx += fx;
      a.vy += fy;
      b.vx -= fx;
      b.vy -= fy;
    }
  }

  for (const edge of edges) {
    const a = index.get(edge.source);
    const b = index.get(edge.target);
    if (!a || !b) continue;
    const dx = b.x - a.x;
    const dy = b.y - a.y;
    const distance = Math.max(0.5, Math.hypot(dx, dy));
    // Heavier edges pull harder, but logarithmically: 58 papers should sit closer
    // than 3, not twenty times closer.
    const weight = 0.55 + Math.log1p(edge.weight) * 0.22;
    const force = ((distance * distance) / IDEAL) * weight / (room(a) * room(b));
    const fx = (dx / distance) * force;
    const fy = (dy / distance) * force;
    a.vx += fx;
    a.vy += fy;
    b.vx -= fx;
    b.vy -= fy;
  }

  const temperature = IDEAL * alpha * 0.55;
  for (const node of nodes) {
    if (node.pinned) continue;
    node.vx -= node.x * GRAVITY;
    node.vy -= node.y * GRAVITY;
    const magnitude = Math.hypot(node.vx, node.vy);
    if (magnitude > 0) {
      const limit = Math.min(magnitude, temperature) / magnitude;
      node.x += node.vx * limit;
      node.y += node.vy * limit;
    }
  }

  const cooled = alpha * 0.975;
  return cooled < MIN_ALPHA ? 0 : cooled;
}

export function bounds(nodes: CloudNode[]): { minX: number; maxX: number; minY: number; maxY: number } {
  let minX = Infinity;
  let maxX = -Infinity;
  let minY = Infinity;
  let maxY = -Infinity;
  for (const node of nodes) {
    if (node.x < minX) minX = node.x;
    if (node.x > maxX) maxX = node.x;
    if (node.y < minY) minY = node.y;
    if (node.y > maxY) maxY = node.y;
  }
  if (!Number.isFinite(minX)) return { minX: -1, maxX: 1, minY: -1, maxY: 1 };
  return { minX, maxX, minY, maxY };
}
