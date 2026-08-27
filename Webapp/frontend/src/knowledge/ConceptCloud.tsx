/*
 * The concept-property graph as a cloud you can move around in.
 *
 * Canvas rather than SVG: 106 nodes and 250 edges is nothing to draw, but the
 * simulation retargets every node every frame, and reconciling 350 DOM elements at
 * 60fps to move them is work the canvas simply does not do.
 *
 * Direction is drawn with arrowheads and dash patterns, never with colour. Raising
 * and lowering are not good and bad - lower viscosity is desirable, lower ionic
 * conductivity is not - so a red/green encoding would assert a judgement none of
 * these papers made.
 */

import { useEffect, useMemo, useRef, useState } from "react";

import { clearColorCache, resolveVar } from "../space/geometry";
import { onThemeChange } from "../theme";
import { CloudEdge, CloudNode, bounds, seed, step } from "./forceLayout";

export interface CloudSelection {
  name: string;
  kind: "concept" | "property";
}

const MIN_ZOOM = 0.25;
const MAX_ZOOM = 6;
// Wider than the discs on purpose: they are now small enough that hitting one
// exactly would be fiddly, and the nearest-node search keeps the pick unambiguous.
const HIT_RADIUS_PX = 12;

/* Small. The cloud's shape is carried by where the nodes sit and which edges run
 * between them; a disc wide enough to read a weight off is a disc wide enough to
 * cover its own neighbours. Weight is log-scaled on top of that, because viscosity
 * has 611 papers against a tail concept's 3 and a linear map would make one node
 * swallow the graph. */
function radiusOf(node: CloudNode): number {
  const scale = Math.log1p(node.weight);
  return node.kind === "property" ? 2.4 + scale * 0.8 : 1.1 + scale * 0.42;
}

export default function ConceptCloud({
  nodes: input,
  edges,
  selected,
  onSelect,
  height = 460,
}: {
  nodes: { name: string; kind: string; n_papers: number; n_edges: number }[];
  edges: CloudEdge[];
  selected: CloudSelection | null;
  onSelect: (next: CloudSelection | null) => void;
  height?: number;
}) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const viewRef = useRef({ zoom: 1, panX: 0, panY: 0 });
  const dragRef = useRef<{ node: CloudNode | null; x: number; y: number } | null>(null);
  const alphaRef = useRef(1);
  const frameRef = useRef(0);
  // Painted only when something changed. Once the cloud settles the simulation has
  // nothing to integrate and the picture nothing to move, so redrawing 106 nodes
  // and 250 edges sixty times a second is heat and no pixels.
  const dirtyRef = useRef(true);
  const [hover, setHover] = useState<CloudNode | null>(null);
  const [, forceRedraw] = useState(0);

  const nodes = useMemo<CloudNode[]>(() => {
    const built = input.map((n) => ({
      id: `${n.kind}:${n.name}`,
      name: n.name,
      kind: n.kind === "property" ? ("property" as const) : ("concept" as const),
      weight: n.n_papers,
      degree: n.n_edges,
      x: 0,
      y: 0,
      vx: 0,
      vy: 0,
      pinned: false,
    }));
    seed(built);
    return built;
  }, [input]);

  const index = useMemo(() => new Map(nodes.map((n) => [n.id, n])), [nodes]);

  // Which nodes and edges the current focus touches. Everything else is drawn
  // faint rather than hidden, so the focus keeps its place in the whole shape.
  const focus = hover?.id ?? (selected ? `${selected.kind}:${selected.name}` : null);
  const lit = useMemo(() => {
    if (!focus) return null;
    const ids = new Set<string>([focus]);
    for (const edge of edges) {
      if (edge.source === focus) ids.add(edge.target);
      else if (edge.target === focus) ids.add(edge.source);
    }
    return ids;
  }, [focus, edges]);

  useEffect(() => {
    alphaRef.current = 1;
  }, [nodes]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    function draw() {
      const element = canvasRef.current;
      if (!element) return;
      const context = element.getContext("2d");
      if (!context) return;

      const ratio = window.devicePixelRatio || 1;
      const width = element.clientWidth;
      const tall = element.clientHeight;
      if (element.width !== Math.round(width * ratio)) {
        element.width = Math.round(width * ratio);
        element.height = Math.round(tall * ratio);
      }
      context.setTransform(ratio, 0, 0, ratio, 0, 0);
      context.clearRect(0, 0, width, tall);

      const box = bounds(nodes);
      const spanX = Math.max(1, box.maxX - box.minX);
      const spanY = Math.max(1, box.maxY - box.minY);
      const fit = Math.min((width - 90) / spanX, (tall - 60) / spanY);
      const { zoom, panX, panY } = viewRef.current;
      const scale = fit * zoom;
      const originX = width / 2 - ((box.minX + box.maxX) / 2) * scale + panX;
      const originY = tall / 2 - ((box.minY + box.maxY) / 2) * scale + panY;
      const px = (node: CloudNode): [number, number] => [
        node.x * scale + originX,
        node.y * scale + originY,
      ];

      // green-600 rather than 500: the lighter step reads well on the dark surface
      // but measures 2.5:1 against the light one, and these discs are the graph's
      // content, not chrome. 600 clears 4:1 on both.
      const edgeColor = resolveVar("--flex-green-600");
      const mutedColor = resolveVar("--text-muted");
      const textColor = resolveVar("--text");
      const brandColor = resolveVar("--brand");

      for (const edge of edges) {
        const a = index.get(edge.source);
        const b = index.get(edge.target);
        if (!a || !b) continue;
        const on = !lit || (lit.has(edge.source) && lit.has(edge.target));
        const [ax, ay] = px(a);
        const [bx, by] = px(b);
        const known = edge.direction !== "unclear";
        context.save();
        context.globalAlpha = on ? (known ? 0.5 : 0.24) : 0.05;
        context.strokeStyle = known ? edgeColor : mutedColor;
        context.lineWidth = Math.min(4, 0.5 + Math.log1p(edge.weight) * 0.55);
        context.setLineDash(known ? [] : [4, 4]);
        context.beginPath();
        context.moveTo(ax, ay);
        context.lineTo(bx, by);
        context.stroke();
        context.restore();

        // Arrowheads only on the focused edges: 250 of them at once is a texture,
        // not information.
        if (on && lit && known) {
          const angle = Math.atan2(by - ay, bx - ax);
          const stop = radiusOf(b) * Math.max(0.7, Math.min(1.25, zoom));
          const tipX = bx - Math.cos(angle) * (stop + 3);
          const tipY = by - Math.sin(angle) * (stop + 3);
          context.save();
          context.globalAlpha = 0.8;
          context.fillStyle = edgeColor;
          context.beginPath();
          context.moveTo(tipX, tipY);
          context.lineTo(
            tipX - Math.cos(angle - 0.4) * 8,
            tipY - Math.sin(angle - 0.4) * 8,
          );
          context.lineTo(
            tipX - Math.cos(angle + 0.4) * 8,
            tipY - Math.sin(angle + 0.4) * 8,
          );
          context.closePath();
          context.fill();
          context.restore();
        }
      }

      for (const node of nodes) {
        const on = !lit || lit.has(node.id);
        const [x, y] = px(node);
        const radius = radiusOf(node) * Math.max(0.7, Math.min(1.25, zoom));
        context.save();
        context.globalAlpha = on ? 1 : 0.18;
        context.fillStyle = node.kind === "property" ? brandColor : edgeColor;
        context.beginPath();
        context.arc(x, y, radius, 0, Math.PI * 2);
        context.fill();
        if (selected && node.id === `${selected.kind}:${selected.name}`) {
          context.strokeStyle = textColor;
          context.lineWidth = 1.5;
          context.stroke();
        }
        context.restore();
      }

      /* Labels are placed last and greedily: properties first, then whatever the
       * reader is pointing at, then the heaviest concepts, and each one is skipped
       * if its box overlaps a box already taken. Drawing them all put five property
       * names on top of each other in the dense middle, which is worse than showing
       * four of them - an unreadable label is not information, it is ink over the
       * graph. Zooming in frees the space and the rest appear. */
      const taken: { x0: number; y0: number; x1: number; y1: number }[] = [];
      const ranked = [...nodes].sort((a, b) => {
        const priority = (n: CloudNode) =>
          (n.kind === "property" ? 1e9 : 0) + (lit?.has(n.id) ? 1e6 : 0) + n.weight;
        return priority(b) - priority(a);
      });
      for (const node of ranked) {
        const on = !lit || lit.has(node.id);
        if (!on && node.kind !== "property") continue;
        const isProperty = node.kind === "property";
        if (!isProperty && !lit && node.weight < 30 / Math.max(1, zoom)) continue;

        const [x, y] = px(node);
        const radius = radiusOf(node) * Math.max(0.7, Math.min(1.25, zoom));
        context.font = `${isProperty ? 600 : 400} ${isProperty ? 11 : 10}px system-ui, sans-serif`;
        const width = context.measureText(node.name).width;
        const half = width / 2 + 2;

        // Above is preferred, but a property that loses the spot should move rather
        // than vanish: these ten are the graph's spine, and an unnamed hub makes the
        // cloud unreadable in a way a missing tail concept does not.
        const slots: { dx: number; dy: number; align: CanvasTextAlign }[] = [
          { dx: 0, dy: -radius - 4, align: "center" },
        ];
        if (isProperty) {
          slots.push(
            { dx: 0, dy: radius + 12, align: "center" },
            { dx: radius + 5, dy: 4, align: "left" },
            { dx: -radius - 5, dy: 4, align: "right" },
          );
        }
        let placed: { dx: number; dy: number; align: CanvasTextAlign } | null = null;
        let box = { x0: 0, y0: 0, x1: 0, y1: 0 };
        for (const slot of slots) {
          const centreX = slot.align === "center" ? x : slot.align === "left" ? x + slot.dx + half : x + slot.dx - half;
          const candidate = {
            x0: centreX - half,
            y0: y + slot.dy - 9,
            x1: centreX + half,
            y1: y + slot.dy + 3,
          };
          const clash = taken.some(
            (other) =>
              candidate.x0 < other.x1 &&
              candidate.x1 > other.x0 &&
              candidate.y0 < other.y1 &&
              candidate.y1 > other.y0,
          );
          if (!clash) {
            placed = slot;
            box = candidate;
            break;
          }
        }
        if (!placed) continue;
        taken.push(box);
        context.save();
        context.globalAlpha = on ? 0.95 : 0.25;
        context.fillStyle = textColor;
        context.textAlign = placed.align;
        context.fillText(node.name, x + placed.dx, y + placed.dy);
        context.restore();
      }
    }

    function tick() {
      const moving = alphaRef.current > 0;
      if (moving) alphaRef.current = step(nodes, edges, index, alphaRef.current);
      if (moving || dirtyRef.current) {
        draw();
        dirtyRef.current = false;
      }
      frameRef.current = requestAnimationFrame(tick);
    }
    dirtyRef.current = true;
    frameRef.current = requestAnimationFrame(tick);

    // A canvas mounted in a hidden tab never gets a frame, so it would keep the
    // 300x150 default size until something else forced a redraw.
    const onVisible = () => {
      dirtyRef.current = true;
      forceRedraw((n) => n + 1);
    };
    // The canvas resolves CSS variables to literal colours because a 2D context
    // cannot parse var(...), and those literals are cached. Nothing else on this
    // page clears that cache - SpaceCanvas does, but it is on another tab - so
    // without this the labels stay near-white after a switch into the light theme.
    const dropTheme = onThemeChange(() => {
      clearColorCache();
      dirtyRef.current = true;
    });
    document.addEventListener("visibilitychange", onVisible);
    window.addEventListener("resize", onVisible);
    return () => {
      cancelAnimationFrame(frameRef.current);
      dropTheme();
      document.removeEventListener("visibilitychange", onVisible);
      window.removeEventListener("resize", onVisible);
    };
  }, [nodes, edges, index, lit, selected]);

  function locate(event: React.MouseEvent<HTMLCanvasElement>): CloudNode | null {
    const element = canvasRef.current;
    if (!element) return null;
    const rect = element.getBoundingClientRect();
    const mx = event.clientX - rect.left;
    const my = event.clientY - rect.top;
    const box = bounds(nodes);
    const spanX = Math.max(1, box.maxX - box.minX);
    const spanY = Math.max(1, box.maxY - box.minY);
    const fit = Math.min((rect.width - 90) / spanX, (rect.height - 60) / spanY);
    const { zoom, panX, panY } = viewRef.current;
    const scale = fit * zoom;
    const originX = rect.width / 2 - ((box.minX + box.maxX) / 2) * scale + panX;
    const originY = rect.height / 2 - ((box.minY + box.maxY) / 2) * scale + panY;

    let best: CloudNode | null = null;
    let bestDistance = HIT_RADIUS_PX;
    for (const node of nodes) {
      const dx = node.x * scale + originX - mx;
      const dy = node.y * scale + originY - my;
      const distance = Math.hypot(dx, dy);
      if (distance < bestDistance) {
        bestDistance = distance;
        best = node;
      }
    }
    return best;
  }

  return (
    <div style={{ position: "relative" }}>
      <canvas
        ref={canvasRef}
        style={{
          width: "100%",
          height,
          display: "block",
          border: "1px solid var(--border)",
          borderRadius: "var(--radius-card)",
          background: "var(--surface)",
          cursor: hover ? "pointer" : dragRef.current ? "grabbing" : "grab",
          touchAction: "none",
        }}
        onMouseDown={(event) => {
          const node = locate(event);
          if (node) node.pinned = true;
          dragRef.current = { node, x: event.clientX, y: event.clientY };
          dirtyRef.current = true;
        }}
        onMouseMove={(event) => {
          const drag = dragRef.current;
          if (!drag) {
            setHover(locate(event));
            return;
          }
          const dx = event.clientX - drag.x;
          const dy = event.clientY - drag.y;
          drag.x = event.clientX;
          drag.y = event.clientY;
          if (drag.node) {
            const rect = event.currentTarget.getBoundingClientRect();
            const box = bounds(nodes);
            const fit = Math.min(
              (rect.width - 90) / Math.max(1, box.maxX - box.minX),
              (rect.height - 60) / Math.max(1, box.maxY - box.minY),
            );
            const scale = fit * viewRef.current.zoom;
            drag.node.x += dx / scale;
            drag.node.y += dy / scale;
            // Dragging a node disturbs its neighbours, so let the cloud settle again.
            alphaRef.current = Math.max(alphaRef.current, 0.25);
          } else {
            viewRef.current.panX += dx;
            viewRef.current.panY += dy;
          }
          dirtyRef.current = true;
        }}
        onMouseUp={(event) => {
          const drag = dragRef.current;
          dragRef.current = null;
          if (!drag) return;
          const moved = Math.abs(event.clientX - drag.x) + Math.abs(event.clientY - drag.y);
          if (drag.node && moved < 3) {
            const id = `${drag.node.kind}:${drag.node.name}`;
            onSelect(
              selected && `${selected.kind}:${selected.name}` === id
                ? null
                : { name: drag.node.name, kind: drag.node.kind },
            );
          }
          if (!drag.node && moved < 3) onSelect(null);
        }}
        onMouseLeave={() => {
          dragRef.current = null;
          setHover(null);
        }}
        onWheel={(event) => {
          const next = viewRef.current.zoom * (event.deltaY < 0 ? 1.12 : 1 / 1.12);
          viewRef.current.zoom = Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, next));
          dirtyRef.current = true;
        }}
      />

      <div
        style={{
          position: "absolute",
          left: 10,
          bottom: 10,
          fontSize: 11,
          color: "var(--text-muted)",
          pointerEvents: "none",
        }}
      >
        {hover
          ? `${hover.name} · ${hover.kind} · ${hover.weight} papers · ${hover.degree} edges`
          : "drag to pan, wheel to zoom, drag a node to move it, click to focus"}
      </div>
    </div>
  );
}
