/*
 * Molecular-space explorer: a UMAP scatter of every molecule in a space.
 *
 * Rendered on a single canvas (not SVG/DOM per point) because the space holds
 * ~24k points - one DOM node each would make click handling and any resize
 * or pan/zoom sluggish. The canvas is the only element in the hit-testing
 * path, so a click just walks the point list once to find the nearest.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { CSSProperties, MouseEvent } from "react";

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
} from "../api";

const CLUSTER_PALETTE = [
  "--flex-green-700",
  "--flex-accent-amber",
  "--flex-accent-violet",
  "--flex-accent-rose",
  "--flex-green-500",
  "--flex-green-900",
  "--flex-green-300",
  "--flex-green-600",
];

const NOISE_LABEL = -1;
const POINT_RADIUS = 2.4;
const NOISE_RADIUS = 1.3;
const HIT_RADIUS_PX = 14;

/* Canvas fillStyle needs a resolved colour, not a raw `var(...)` string -
 * the CSS custom-property syntax is only resolved when applied through an
 * actual stylesheet/inline style, not when assigned to a canvas 2D context. */
const colorCache = new Map<string, string>();
function resolveVar(name: string): string {
  let value = colorCache.get(name);
  if (!value) {
    value = getComputedStyle(document.documentElement).getPropertyValue(name).trim() || "#888";
    colorCache.set(name, value);
  }
  return value;
}

function clusterVar(label: number, order: number[]): string {
  const index = order.indexOf(label);
  return CLUSTER_PALETTE[index % CLUSTER_PALETTE.length];
}

interface Transform {
  minX: number;
  minY: number;
  scale: number;
  padding: number;
  width: number;
  height: number;
}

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

function toPixel(t: Transform, x: number, y: number): [number, number] {
  const px = t.padding + (x - t.minX) * t.scale;
  const py = t.height - (t.padding + (y - t.minY) * t.scale);
  return [px, py];
}

function fmt(value: number | null | undefined, digits = 2): string {
  return value === null || value === undefined ? "—" : value.toFixed(digits);
}

export default function SpaceExplorer({ space }: { space: string }) {
  const [points, setPoints] = useState<ProjectionPoint[]>([]);
  const [clusters, setClusters] = useState<ClusterSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [hidden, setHidden] = useState<Set<number>>(new Set());

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<MoleculeDetail | null>(null);
  const [dft, setDft] = useState<DftLabel | null>(null);
  const [detailError, setDetailError] = useState<string | null>(null);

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

  const clusterOrder = useMemo(
    () =>
      clusters
        .map((c) => c.cluster_label)
        .filter((label) => label !== NOISE_LABEL)
        .sort((a, b) => a - b),
    [clusters],
  );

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
      const [px, py] = toPixel(transform, point.x, point.y);
      ctx.beginPath();
      ctx.arc(px, py, isNoise ? NOISE_RADIUS : POINT_RADIUS, 0, Math.PI * 2);
      ctx.fillStyle = isNoise ? noiseColor : resolveVar(clusterVar(point.cluster_label, clusterOrder));
      ctx.globalAlpha = isNoise ? 0.35 : 0.85;
      ctx.fill();
    }
    ctx.globalAlpha = 1;

    if (selectedId) {
      const selected = points.find((p) => p.analysis_id === selectedId);
      if (selected) {
        const [px, py] = toPixel(transform, selected.x, selected.y);
        ctx.beginPath();
        ctx.arc(px, py, POINT_RADIUS + 4, 0, Math.PI * 2);
        ctx.strokeStyle = resolveVar("--brand");
        ctx.lineWidth = 2;
        ctx.stroke();
      }
    }
  }, [points, hidden, clusterOrder, selectedId]);

  useEffect(() => {
    draw();
  }, [draw]);

  useEffect(() => {
    const onResize = () => draw();
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, [draw]);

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

  function handleCanvasClick(event: MouseEvent<HTMLCanvasElement>) {
    const transform = transformRef.current;
    if (!transform) return;
    const rect = event.currentTarget.getBoundingClientRect();
    const clickX = event.clientX - rect.left;
    const clickY = event.clientY - rect.top;

    let nearest: ProjectionPoint | null = null;
    let nearestDist = Infinity;
    for (const point of points) {
      if (hidden.has(point.cluster_label)) continue;
      const [px, py] = toPixel(transform, point.x, point.y);
      const dist = Math.hypot(px - clickX, py - clickY);
      if (dist < nearestDist) {
        nearestDist = dist;
        nearest = point;
      }
    }
    if (nearest && nearestDist <= HIT_RADIUS_PX) {
      setSelectedId(nearest.analysis_id);
    }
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
          <canvas
            ref={canvasRef}
            onClick={handleCanvasClick}
            style={{
              display: "block",
              width: "100%",
              height: 520,
              border: "1px solid var(--border)",
              borderRadius: "var(--radius-card)",
              cursor: "crosshair",
            }}
          />
        )}
      </div>

      <div style={{ display: "flex", flexWrap: "wrap", gap: "var(--space-2)" }}>
        {clusters
          .slice()
          .sort((a, b) => a.cluster_label - b.cluster_label)
          .map((cluster) => {
            const isNoise = cluster.cluster_label === NOISE_LABEL;
            const isHidden = hidden.has(cluster.cluster_label);
            const swatch = isNoise ? "var(--flex-ink-400)" : `var(${clusterVar(cluster.cluster_label, clusterOrder)})`;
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
              <DetailGrid
                rows={[
                  ["origin", detail.origin],
                  ["family", detail.electrolyte_family ?? "—"],
                  ["cluster", String(points.find((p) => p.analysis_id === selectedId)?.cluster_label ?? "—")],
                  ["MW", fmt(detail.mw)],
                  ["fluorine", detail.n_fluorine ?? "—"],
                ]}
              />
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
