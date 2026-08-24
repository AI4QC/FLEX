/*
 * Molecular-space explorer: a UMAP scatter of every molecule in a space.
 *
 * Rendered on a single canvas (not SVG/DOM per point) because the space holds
 * ~24k points - one DOM node each would make click handling and any resize
 * or pan/zoom sluggish. The canvas is the only element in the hit-testing
 * path, so a click just walks the point list once to find the nearest.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { CSSProperties, MouseEvent, WheelEvent } from "react";

import { onThemeChange } from "../theme";
import {
  ApiError,
  ClusterSummary,
  DftLabel,
  MoleculeDetail,
  ProjectionPoint,
  getMolecule,
  getMoleculeDft,
  listClusters,
  listPoints,
  moleculeStructureUrl,
} from "../api";

const NOISE_LABEL = -1;
const POINT_RADIUS = 1.5;
const NOISE_RADIUS = 1.0;
/* 8px, not 14. At 24k points a 14px radius swallows dozens of neighbours in the
 * dense regions, so the selection was effectively arbitrary. Even 8 is ambiguous
 * when zoomed out, which is why the hover readout reports how many other points
 * are in range instead of hiding the ambiguity. */
const HIT_RADIUS_PX = 8;

interface Hit {
  point: ProjectionPoint;
  distance: number;
  contenders: number;
}

/* Canvas fillStyle needs a resolved colour, not a raw `var(...)` string -
 * the CSS custom-property syntax is only resolved when applied through an
 * actual stylesheet/inline style, not when assigned to a canvas 2D context. */
let colorCache = new Map<string, string>();

/* Dropped whenever the theme changes: these are literal colours resolved from CSS
 * variables, so a cached value survives a theme switch and the canvas keeps
 * drawing in the old palette. */
export function clearColorCache(): void {
  colorCache = new Map();
}

function resolveVar(name: string): string {
  let value = colorCache.get(name);
  if (!value) {
    value = getComputedStyle(document.documentElement).getPropertyValue(name).trim() || "#888";
    colorCache.set(name, value);
  }
  return value;
}

/* This space has 29 clusters. Cycling a handful of brand tokens gives several
 * clusters the same colour, which is the one thing a categorical scatter must not
 * do, so hues are generated instead: the golden angle spreads 29 of them about as
 * far apart as a circle allows, and alternating lightness separates neighbours
 * that still land close. Brand colours stay for chrome; data gets its own scale. */
const GOLDEN_ANGLE = 137.508;

function colorAt(index: number): string {
  const hue = (index * GOLDEN_ANGLE) % 360;
  const lightness = index % 2 === 0 ? 42 : 58;
  const saturation = index % 3 === 0 ? 68 : 52;
  return `hsl(${hue.toFixed(1)} ${saturation}% ${lightness}%)`;
}

/* Built once per cluster set. The previous version called Array.indexOf inside
 * the per-point draw loop, which is 24,327 x 29 lookups on every frame - enough
 * to lock the tab up during a wheel zoom. */
function buildPalette(order: number[]): Map<number, string> {
  return new Map(order.map((label, index) => [label, colorAt(index)]));
}

interface Transform {
  minX: number;
  minY: number;
  scale: number;
  padding: number;
  width: number;
  height: number;
}

/* Zoom/pan applied after the fit transform, so resetting is just view = IDENTITY
 * and the fit never has to be recomputed. */
interface View {
  zoom: number;
  panX: number;
  panY: number;
}

const IDENTITY_VIEW: View = { zoom: 1, panX: 0, panY: 0 };
const MIN_ZOOM = 1;
const MAX_ZOOM = 60;

function buildTransform(points: ProjectionPoint[], width: number, height: number): Transform {
  const padding = 24;
  if (points.length === 0) {
    return { minX: 0, minY: 0, scale: 1, padding, width, height };
  }
  let minX = Infinity;
  let maxX = -Infinity;
  let minY = Infinity;
  let maxY = -Infinity;
  for (const p of points) {
    if (p.x < minX) minX = p.x;
    if (p.x > maxX) maxX = p.x;
    if (p.y < minY) minY = p.y;
    if (p.y > maxY) maxY = p.y;
  }
  const spanX = maxX - minX || 1;
  const spanY = maxY - minY || 1;
  const scale = Math.min((width - 2 * padding) / spanX, (height - 2 * padding) / spanY);
  return { minX, minY, scale, padding, width, height };
}

function toPixel(t: Transform, v: View, x: number, y: number): [number, number] {
  const baseX = t.padding + (x - t.minX) * t.scale;
  const baseY = t.height - (t.padding + (y - t.minY) * t.scale);
  return [baseX * v.zoom + v.panX, baseY * v.zoom + v.panY];
}

function findHit(
  points: ProjectionPoint[],
  hidden: Set<number>,
  transform: Transform,
  view: View,
  cursorX: number,
  cursorY: number,
): Hit | null {
  let nearest: ProjectionPoint | null = null;
  let nearestDist = Infinity;
  let contenders = 0;
  for (const point of points) {
    if (hidden.has(point.cluster_label)) continue;
    const [px, py] = toPixel(transform, view, point.x, point.y);
    const dist = Math.hypot(px - cursorX, py - cursorY);
    if (dist <= HIT_RADIUS_PX) contenders += 1;
    if (dist < nearestDist) {
      nearestDist = dist;
      nearest = point;
    }
  }
  if (!nearest || nearestDist > HIT_RADIUS_PX) return null;
  // contenders counts the winner too; report only the others.
  return { point: nearest, distance: nearestDist, contenders: Math.max(0, contenders - 1) };
}

function fmt(value: number | null | undefined, digits = 2): string {
  return value === null || value === undefined ? "—" : value.toFixed(digits);
}

export default function SpaceExplorer({
  space,
  onOpenMolecule,
}: {
  space: string;
  onOpenMolecule: (analysisId: string) => void;
}) {
  const [points, setPoints] = useState<ProjectionPoint[]>([]);
  const [clusters, setClusters] = useState<ClusterSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [hidden, setHidden] = useState<Set<number>>(new Set());

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<MoleculeDetail | null>(null);
  const [dft, setDft] = useState<DftLabel | null>(null);
  const [detailError, setDetailError] = useState<string | null>(null);

  const [view, setView] = useState<View>(IDENTITY_VIEW);
  const [hover, setHover] = useState<(Hit & { cursorX: number; cursorY: number }) | null>(null);
  const dragRef = useRef<{ x: number; y: number; panX: number; panY: number } | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const transformRef = useRef<Transform | null>(null);

  useEffect(() => {
    let live = true;
    setLoading(true);
    setError(null);
    setSelectedId(null);
    setDetail(null);
    setDft(null);
    setHidden(new Set());
    Promise.all([listPoints(space), listClusters(space)])
      .then(([nextPoints, nextClusters]) => {
        if (!live) return;
        setPoints(nextPoints);
        setClusters(nextClusters);
      })
      .catch((cause) => {
        if (live) setError(cause instanceof ApiError ? cause.message : "Could not load the space.");
      })
      .finally(() => {
        if (live) setLoading(false);
      });
    return () => {
      live = false;
    };
  }, [space]);

  useEffect(() => {
    setView(IDENTITY_VIEW);
  }, [space]);

  const clusterOrder = useMemo(
    () =>
      clusters
        .map((c) => c.cluster_label)
        .filter((label) => label !== NOISE_LABEL)
        .sort((a, b) => a - b),
    [clusters],
  );

  const palette = useMemo(() => buildPalette(clusterOrder), [clusterOrder]);

  const draw = useCallback(() => {
    const canvas = canvasRef.current;
    const container = containerRef.current;
    if (!canvas || !container) return;
    const dpr = window.devicePixelRatio || 1;
    const width = container.clientWidth;
    const height = 520;
    canvas.width = width * dpr;
    canvas.height = height * dpr;
    canvas.style.width = `${width}px`;
    canvas.style.height = `${height}px`;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, width, height);
    ctx.fillStyle = resolveVar("--surface");
    ctx.fillRect(0, 0, width, height);

    const transform = buildTransform(points, width, height);
    transformRef.current = transform;

    const noiseColor = resolveVar("--text-muted");
    for (const point of points) {
      if (hidden.has(point.cluster_label)) continue;
      const isNoise = point.cluster_label === NOISE_LABEL;
      const [px, py] = toPixel(transform, view, point.x, point.y);
      if (px < -8 || px > width + 8 || py < -8 || py > height + 8) continue;
      ctx.beginPath();
      // Grow dots a little when zoomed in, but sub-linearly so a deep zoom does
      // not turn a cluster into one solid blob.
      const radius = (isNoise ? NOISE_RADIUS : POINT_RADIUS) * Math.min(2.2, view.zoom ** 0.35);
      ctx.arc(px, py, radius, 0, Math.PI * 2);
      ctx.fillStyle = isNoise ? noiseColor : palette.get(point.cluster_label) ?? noiseColor;
      ctx.globalAlpha = isNoise ? 0.35 : 0.85;
      ctx.fill();
    }
    ctx.globalAlpha = 1;

    if (hover) {
      const [px, py] = toPixel(transform, view, hover.point.x, hover.point.y);
      ctx.beginPath();
      ctx.arc(px, py, POINT_RADIUS * Math.min(2.2, view.zoom ** 0.35) + 5, 0, Math.PI * 2);
      ctx.strokeStyle = resolveVar("--text");
      ctx.lineWidth = 1;
      ctx.stroke();
    }

    if (selectedId) {
      const selected = points.find((p) => p.analysis_id === selectedId);
      if (selected) {
        const [px, py] = toPixel(transform, view, selected.x, selected.y);
        ctx.beginPath();
        ctx.arc(px, py, POINT_RADIUS * Math.min(2.2, view.zoom ** 0.35) + 4, 0, Math.PI * 2);
        ctx.strokeStyle = resolveVar("--brand");
        ctx.lineWidth = 2;
        ctx.stroke();
      }
    }
  }, [points, hidden, palette, selectedId, view, hover]);

  useEffect(() => {
    // Wheel events arrive faster than a 24k-point redraw completes, so collapse
    // whatever piles up into a single frame.
    const handle = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(handle);
  }, [draw]);

  useEffect(() => {
    const onResize = () => draw();
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, [draw]);

  useEffect(
    () =>
      onThemeChange(() => {
        clearColorCache();
        draw();
      }),
    [draw],
  );

  useEffect(() => {
    if (!selectedId) {
      setDetail(null);
      setDft(null);
      setDetailError(null);
      return;
    }
    let live = true;
    setDetailError(null);
    setDetail(null);
    setDft(null);
    getMolecule(selectedId)
      .then((result) => live && setDetail(result))
      .catch((cause) => {
        if (live) setDetailError(cause instanceof ApiError ? cause.message : "Could not load molecule.");
      });
    getMoleculeDft(selectedId)
      .then((result) => live && setDft(result))
      .catch((cause) => {
        if (live && !(cause instanceof ApiError && cause.status === 404)) {
          setDetailError(cause instanceof ApiError ? cause.message : "Could not load DFT label.");
        }
      });
    return () => {
      live = false;
    };
  }, [selectedId]);

  function handleWheel(event: WheelEvent<HTMLCanvasElement>) {
    event.preventDefault();
    const rect = event.currentTarget.getBoundingClientRect();
    const cursorX = event.clientX - rect.left;
    const cursorY = event.clientY - rect.top;
    setView((current) => {
      const next = Math.min(
        MAX_ZOOM,
        Math.max(MIN_ZOOM, current.zoom * Math.exp(-event.deltaY * 0.0015)),
      );
      const ratio = next / current.zoom;
      // Keep whatever sits under the cursor fixed while the scale changes.
      return {
        zoom: next,
        panX: cursorX - (cursorX - current.panX) * ratio,
        panY: cursorY - (cursorY - current.panY) * ratio,
      };
    });
  }

  function handleMouseDown(event: MouseEvent<HTMLCanvasElement>) {
    dragRef.current = { x: event.clientX, y: event.clientY, panX: view.panX, panY: view.panY };
  }

  function handleMouseMove(event: MouseEvent<HTMLCanvasElement>) {
    const drag = dragRef.current;
    if (drag) {
      setHover(null);
      setView((current) => ({
        ...current,
        panX: drag.panX + (event.clientX - drag.x),
        panY: drag.panY + (event.clientY - drag.y),
      }));
      return;
    }
    const transform = transformRef.current;
    if (!transform) return;
    const rect = event.currentTarget.getBoundingClientRect();
    const cursorX = event.clientX - rect.left;
    const cursorY = event.clientY - rect.top;
    const hit = findHit(points, hidden, transform, view, cursorX, cursorY);
    setHover(hit ? { ...hit, cursorX, cursorY } : null);
  }

  function endDrag() {
    dragRef.current = null;
  }

  function handleMouseLeave() {
    dragRef.current = null;
    setHover(null);
  }

  function handleCanvasClick(event: MouseEvent<HTMLCanvasElement>) {
    // A drag that moved more than a few pixels was a pan, not a selection.
    const drag = dragRef.current;
    if (drag && Math.abs(event.clientX - drag.x) + Math.abs(event.clientY - drag.y) > 4) return;
    const transform = transformRef.current;
    if (!transform) return;
    const rect = event.currentTarget.getBoundingClientRect();
    const hit = findHit(
      points,
      hidden,
      transform,
      view,
      event.clientX - rect.left,
      event.clientY - rect.top,
    );
    if (hit) setSelectedId(hit.point.analysis_id);
  }

  function toggleCluster(label: number) {
    setHidden((prev) => {
      const next = new Set(prev);
      if (next.has(label)) next.delete(label);
      else next.add(label);
      return next;
    });
  }

  if (loading) return <p style={{ color: "var(--text-muted)" }}>Loading space…</p>;
  if (error) return <p style={{ color: "var(--flex-danger)" }}>{error}</p>;

  return (
    <div style={{ display: "grid", gap: "var(--space-4)" }}>
      <div ref={containerRef} style={{ width: "100%" }}>
        {points.length === 0 ? (
          <p style={{ color: "var(--text-muted)" }}>No points in this space.</p>
        ) : (
          <>
          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: "var(--space-3)",
              marginBottom: "var(--space-2)",
              fontSize: 13,
              color: "var(--text-muted)",
            }}
          >
            <span>Scroll to zoom, drag to pan. Hover shows the point a click would select.</span>
            <span style={{ marginLeft: "auto" }}>{view.zoom.toFixed(1)}x</span>
            <button
              type="button"
              onClick={() => setView(IDENTITY_VIEW)}
              disabled={view.zoom === 1 && view.panX === 0 && view.panY === 0}
              style={{
                border: "1px solid var(--border)",
                borderRadius: "var(--radius)",
                background: "var(--surface)",
                color: "var(--brand)",
                font: "inherit",
                fontSize: 13,
                padding: "2px var(--space-2)",
                cursor: "pointer",
              }}
            >
              Reset view
            </button>
          </div>
          <div style={{ position: "relative" }}>
          <canvas
            ref={canvasRef}
            onClick={handleCanvasClick}
            onWheel={handleWheel}
            onMouseDown={handleMouseDown}
            onMouseMove={handleMouseMove}
            onMouseUp={endDrag}
            onMouseLeave={handleMouseLeave}
            style={{
              cursor: dragRef.current ? "grabbing" : "grab",
              display: "block",
              width: "100%",
              height: 520,
              border: "1px solid var(--border)",
              borderRadius: "var(--radius-card)",
            }}
          />
          {hover ? (
            <div
              style={{
                position: "absolute",
                left: Math.min(hover.cursorX + 12, 520),
                top: hover.cursorY + 12,
                pointerEvents: "none",
                background: "var(--surface)",
                border: "1px solid var(--border-strong)",
                borderRadius: "var(--radius)",
                padding: "var(--space-1) var(--space-2)",
                fontSize: 12,
                lineHeight: 1.5,
                boxShadow: "0 1px 4px rgba(0,0,0,0.12)",
                maxWidth: 240,
              }}
            >
              <div className="mono">{hover.point.analysis_id}</div>
              <div style={{ color: "var(--text-muted)" }}>
                {hover.point.electrolyte_family ?? "unclassified"} ·{" "}
                {hover.point.cluster_label === NOISE_LABEL
                  ? "noise"
                  : `c${hover.point.cluster_label}`}
              </div>
              {hover.contenders > 0 ? (
                <div style={{ color: "var(--flex-warn)" }}>
                  {hover.contenders} other point{hover.contenders > 1 ? "s" : ""} within 8px — zoom
                  in to be sure
                </div>
              ) : null}
            </div>
          ) : null}
          </div>
          </>
        )}
      </div>

      <div style={{ display: "flex", flexWrap: "wrap", gap: "var(--space-2)" }}>
        {clusters
          .slice()
          .sort((a, b) => a.cluster_label - b.cluster_label)
          .map((cluster) => {
            const isNoise = cluster.cluster_label === NOISE_LABEL;
            const isHidden = hidden.has(cluster.cluster_label);
            const swatch = isNoise
              ? "var(--flex-ink-400)"
              : palette.get(cluster.cluster_label) ?? "var(--flex-ink-400)";
            return (
              <button
                key={cluster.cluster_label}
                type="button"
                onClick={() => toggleCluster(cluster.cluster_label)}
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: "var(--space-1)",
                  padding: "2px var(--space-2)",
                  borderRadius: "var(--radius)",
                  border: "1px solid var(--border)",
                  background: "var(--surface)",
                  color: isHidden ? "var(--text-muted)" : "var(--text)",
                  opacity: isHidden ? 0.5 : 1,
                  fontSize: 13,
                  cursor: "pointer",
                }}
              >
                <span
                  style={{
                    width: 10,
                    height: 10,
                    borderRadius: "50%",
                    background: swatch,
                    display: "inline-block",
                  }}
                />
                {isNoise ? "noise" : `c${cluster.cluster_label}`} · {cluster.size}
              </button>
            );
          })}
      </div>

      {selectedId ? (
        <section
          style={{
            border: "1px solid var(--border)",
            borderRadius: "var(--radius-card)",
            padding: "var(--space-4)",
            background: "var(--surface-sunken)",
            display: "grid",
            gap: "var(--space-2)",
          }}
        >
          {detailError ? (
            <p style={{ color: "var(--flex-danger)", margin: 0 }}>{detailError}</p>
          ) : !detail ? (
            <p style={{ color: "var(--text-muted)", margin: 0 }}>Loading molecule…</p>
          ) : (
            <>
              <h3 style={{ margin: 0, fontSize: 16 }} className="mono">
                {detail.analysis_id}
              </h3>
              <p style={{ margin: 0 }} className="mono">
                {detail.smiles_canonical}
              </p>
              <button
                type="button"
                onClick={() => onOpenMolecule(detail.analysis_id)}
                style={{
                  justifySelf: "start",
                  border: "1px solid var(--border)",
                  borderRadius: "var(--radius)",
                  background: "var(--surface)",
                  color: "var(--brand)",
                  font: "inherit",
                  fontSize: 13,
                  padding: "2px var(--space-3)",
                  cursor: "pointer",
                  marginBottom: "var(--space-2)",
                }}
              >
                Open full page
              </button>
              <img
                src={moleculeStructureUrl(detail.analysis_id)}
                alt={`Structure of ${detail.analysis_id}`}
                width={320}
                height={240}
                style={{
                  display: "block",
                  border: "1px solid var(--border)",
                  borderRadius: "var(--radius)",
                  background: "var(--surface)",
                }}
              />
              <DetailGrid
                rows={[
                  ["origin", detail.origin],
                  ["family", detail.electrolyte_family ?? "—"],
                  ["cluster", String(points.find((p) => p.analysis_id === selectedId)?.cluster_label ?? "—")],
                  ["MW", fmt(detail.mw)],
                  ["fluorine", detail.n_fluorine ?? "—"],
                  ["roles", detail.roles ?? "—"],
                ]}
              />
              <div>
                <h4
                  style={{ margin: "var(--space-2) 0 4px", fontSize: 14, color: "var(--text-muted)" }}
                >
                  Literature source
                </h4>
                {detail.origin !== "seed" ? (
                  <p style={{ margin: 0, color: "var(--text-muted)", fontSize: 13 }}>
                    Generated molecule — no literature source by construction.
                  </p>
                ) : !detail.dois ? (
                  <p style={{ margin: 0, color: "var(--text-muted)", fontSize: 13 }}>
                    No DOI recorded.
                  </p>
                ) : (
                  <ul style={{ margin: 0, paddingLeft: "var(--space-4)", fontSize: 13 }}>
                    {detail.dois
                      .split(";")
                      .map((doi) => doi.trim())
                      .filter(Boolean)
                      .slice(0, 12)
                      .map((doi) => (
                        <li key={doi}>
                          <a
                            href={`https://doi.org/${doi}`}
                            className="mono"
                            style={{ color: "var(--brand)" }}
                          >
                            {doi}
                          </a>
                        </li>
                      ))}
                    {(detail.doi_count ?? 0) > 12 ? (
                      <li style={{ color: "var(--text-muted)", listStyle: "none" }}>
                        + {(detail.doi_count ?? 0) - 12} more of {detail.doi_count} papers
                      </li>
                    ) : null}
                  </ul>
                )}
              </div>
              <div>
                <h4 style={{ margin: "var(--space-2) 0 4px", fontSize: 14, color: "var(--text-muted)" }}>
                  DFT descriptors
                </h4>
                {!dft ? (
                  <p style={{ margin: 0, color: "var(--text-muted)" }}>No DFT label for this molecule.</p>
                ) : (
                  <DetailGrid
                    rows={[
                      ["HOMO (eV)", fmt(dft.homo_ev)],
                      ["LUMO (eV)", fmt(dft.lumo_ev)],
                      ["gap (eV)", fmt(dft.gap_ev)],
                      ["dipole (D)", fmt(dft.dipole_debye)],
                      ["ESP min", fmt(dft.esp_min_kcal_mol)],
                      ["ESP max", fmt(dft.esp_max_kcal_mol)],
                    ]}
                  />
                )}
              </div>
            </>
          )}
        </section>
      ) : (
        <p style={{ color: "var(--text-muted)" }}>Click a point to inspect it.</p>
      )}
    </div>
  );
}

const gridStyle: CSSProperties = {
  display: "grid",
  gridTemplateColumns: "repeat(auto-fill, minmax(140px, 1fr))",
  gap: "var(--space-2)",
};

function DetailGrid({ rows }: { rows: [string, string | number][] }) {
  return (
    <div style={gridStyle}>
      {rows.map(([label, value]) => (
        <div key={label} style={{ fontSize: 13 }}>
          <div style={{ color: "var(--text-muted)" }}>{label}</div>
          <div>{value}</div>
        </div>
      ))}
    </div>
  );
}
