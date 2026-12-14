/*
 * Landing page, no login.
 *
 * Space-level counts, the family distribution, and the shape of the projection.
 * Reads are public throughout the app; this page is the overview, and the space
 * explorer tab next to it gives the same data per molecule.
 */

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { onThemeChange } from "../theme";

import {
  ApiError,
  FamilyCount,
  ProjectionPoint,
  SpaceSummary,
  listFamilies,
  listPoints,
  spaceSummary,
} from "../api";

/* Same generated scale the explorer uses, so a family keeps one colour across
 * both views. Golden-angle hues stay distinguishable well past the eight or so
 * that cycling brand tokens can offer. */
const GOLDEN_ANGLE = 137.508;

function familyColor(index: number): string {
  const hue = (index * GOLDEN_ANGLE) % 360;
  return `hsl(${hue.toFixed(1)} ${index % 3 === 0 ? 68 : 52}% ${index % 2 === 0 ? 42 : 58}%)`;
}

function cssVar(name: string, fallback: string): string {
  const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return value || fallback;
}

function Scatter({
  points,
  colorFor,
}: {
  points: ProjectionPoint[];
  colorFor: (point: ProjectionPoint) => string | null;
}) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !points.length) return;
    const context = canvas.getContext("2d");
    if (!context) return;

    // Canvas cannot parse var(...), so resolve the tokens to literal colours first.
    // Fallback only fires if the token is missing; kept mid-grey so it is
    // visible on either surface rather than invisible on one.
    const dimColour = cssVar("--flex-ink-200", "#8a9a97");

    const draw = () => {
      const cssWidth = canvas.clientWidth;
      const cssHeight = canvas.clientHeight;
      const dpr = window.devicePixelRatio || 1;
      canvas.width = Math.round(cssWidth * dpr);
      canvas.height = Math.round(cssHeight * dpr);
      context.setTransform(dpr, 0, 0, dpr, 0, 0);
      context.clearRect(0, 0, cssWidth, cssHeight);

      const xs = points.map((point) => point.x);
      const ys = points.map((point) => point.y);
      const minX = Math.min(...xs);
      const maxX = Math.max(...xs);
      const minY = Math.min(...ys);
      const maxY = Math.max(...ys);
      const pad = 16;
      const scale = Math.min(
        (cssWidth - 2 * pad) / (maxX - minX || 1),
        (cssHeight - 2 * pad) / (maxY - minY || 1),
      );

      const offsetX = (cssWidth - (maxX - minX) * scale) / 2;
      const offsetY = (cssHeight - (maxY - minY) * scale) / 2;

      // Two passes so selected families are not buried under dimmed points.
      for (const pass of ["dim", "highlight"] as const) {
        for (const point of points) {
          const colour = colorFor(point);
          const isDim = colour === null;
          if ((pass === "dim") !== isDim) continue;
          const px = offsetX + (point.x - minX) * scale;
          // Flip y so the plot reads the same way round as the published figures.
          const py = cssHeight - offsetY - (point.y - minY) * scale;
          context.globalAlpha = isDim ? 0.18 : 0.7;
          context.fillStyle = isDim ? dimColour : colour;
          context.beginPath();
          context.arc(px, py, isDim ? 0.9 : 1.6, 0, Math.PI * 2);
          context.fill();
        }
      }
      context.globalAlpha = 1;
    };

    draw();
    window.addEventListener("resize", draw);
    // cssVar() is read at draw time here, so a redraw is all the theme needs.
    const unsubscribe = onThemeChange(draw);
    // Same reason as the explorer canvas: a mount in a hidden tab never paints.
    const onVisible = () => {
      if (document.visibilityState === "visible") draw();
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      window.removeEventListener("resize", draw);
      document.removeEventListener("visibilitychange", onVisible);
      unsubscribe();
    };
  }, [points, colorFor]);

  return (
    <canvas
      ref={canvasRef}
      style={{
        width: "100%",
        height: 320,
        border: "1px solid var(--border)",
        borderRadius: "var(--radius-card)",
        background: "var(--surface-sunken)",
        display: "block",
      }}
    />
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div
      style={{
        padding: "var(--space-3) var(--space-4)",
        border: "1px solid var(--border)",
        borderRadius: "var(--radius-card)",
        background: "var(--surface)",
        minWidth: 128,
      }}
    >
      <div style={{ fontSize: 22, fontWeight: 500, color: "var(--brand)" }}>{value}</div>
      <div style={{ fontSize: 13, color: "var(--text-muted)" }}>{label}</div>
    </div>
  );
}

export default function PublicLanding({ spaceName }: { spaceName: string }) {
  const [space, setSpace] = useState<SpaceSummary | null>(null);
  const [families, setFamilies] = useState<FamilyCount[]>([]);
  const [points, setPoints] = useState<ProjectionPoint[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  // Empty means "no filter": every family is shown in colour.
  const [selected, setSelected] = useState<Set<string>>(new Set());

  useEffect(() => {
    let live = true;
    Promise.all([spaceSummary(spaceName), listFamilies(spaceName), listPoints(spaceName)])
      .then(([summary, nextFamilies, nextPoints]) => {
        if (!live) return;
        setSpace(summary);
        setFamilies(nextFamilies);
        setPoints(nextPoints);
      })
      .catch((cause) =>
        live && setError(cause instanceof ApiError ? cause.message : "Could not reach the API."),
      )
      .finally(() => live && setLoading(false));
    return () => {
      live = false;
    };
  }, [spaceName]);

  const colourByFamily = useMemo(() => {
    const map = new Map<string, string>();
    families
      .filter((entry) => entry.electrolyte_family)
      .forEach((entry, index) => map.set(entry.electrolyte_family as string, familyColor(index)));
    return map;
  }, [families]);

  const colorFor = useCallback(
    (point: ProjectionPoint) => {
      const family = point.electrolyte_family;
      if (!family) return null;
      if (selected.size && !selected.has(family)) return null;
      return colourByFamily.get(family) ?? null;
    },
    [colourByFamily, selected],
  );

  function toggleFamily(family: string) {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(family)) next.delete(family);
      else next.add(family);
      return next;
    });
  }

  if (loading) return <p style={{ color: "var(--text-muted)" }}>Loading…</p>;
  if (error) return <p style={{ color: "var(--flex-danger)" }}>{error}</p>;
  if (!space) {
    return (
      <p style={{ color: "var(--text-muted)" }}>
        No molecular library is available yet.
      </p>
    );
  }

  const topFamilies = families.filter((entry) => entry.electrolyte_family).slice(0, 8);
  const largest = topFamilies[0]?.count ?? 1;

  return (
    <div style={{ display: "grid", gap: "var(--space-5)" }}>
      <section style={{ display: "flex", flexWrap: "wrap", gap: "var(--space-3)" }}>
        <Stat label="molecules" value={(space.n_molecules ?? 0).toLocaleString()} />
        <Stat label="literature seed" value={space.n_seed.toLocaleString()} />
        <Stat label="generated" value={space.n_generated.toLocaleString()} />
        <Stat label="clusters" value={String(space.n_clusters ?? 0)} />
        <Stat label="noise" value={`${(space.noise_fraction * 100).toFixed(2)}%`} />
      </section>

      <section>
        <h2 style={{ fontSize: 18, fontWeight: 500, marginBottom: "var(--space-2)" }}>
          Molecular space
        </h2>
        <p style={{ color: "var(--text-muted)", margin: "0 0 var(--space-3)", fontSize: 14 }}>
          {space.method === "smiles_transformer" ? "SMILES Transformer" : space.method} ·{" "}
          {points.length.toLocaleString()} projected molecules.
          {selected.size
            ? ` Showing ${[...selected].join(", ")}.`
            : " Click a family below to isolate it."}
        </p>
        <Scatter points={points} colorFor={colorFor} />
      </section>

      <section>
        <h2 style={{ fontSize: 18, fontWeight: 500, marginBottom: "var(--space-3)" }}>
          Electrolyte families
        </h2>
        <div style={{ display: "grid", gap: "var(--space-2)" }}>
          {topFamilies.map((entry) => {
            const family = entry.electrolyte_family as string;
            const isOn = selected.size === 0 || selected.has(family);
            return (
              <button
                key={family}
                type="button"
                onClick={() => toggleFamily(family)}
                aria-pressed={selected.has(family)}
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: "var(--space-3)",
                  padding: "var(--space-1) var(--space-2)",
                  border: "1px solid",
                  borderColor: selected.has(family) ? "var(--border-strong)" : "transparent",
                  borderRadius: "var(--radius)",
                  background: "transparent",
                  font: "inherit",
                  // A button does not inherit colour the way it inherits font, so
                  // without this it falls back to the UA's near-black buttontext
                  // and disappears against the dark surface.
                  color: "var(--text)",
                  textAlign: "left",
                  cursor: "pointer",
                  opacity: isOn ? 1 : 0.4,
                }}
              >
                <span
                  style={{
                    width: 12,
                    height: 12,
                    borderRadius: 3,
                    flex: "0 0 auto",
                    background: colourByFamily.get(family) ?? "var(--brand)",
                  }}
                />
                <span style={{ width: 84, fontSize: 14 }}>{family}</span>
                <span
                  style={{
                    height: 12,
                    width: `${Math.max(2, (entry.count / largest) * 100)}%`,
                    background: colourByFamily.get(family) ?? "var(--brand)",
                    borderRadius: "var(--radius)",
                  }}
                />
                <span style={{ fontSize: 13, color: "var(--text-muted)" }}>
                  {entry.count.toLocaleString()}
                </span>
              </button>
            );
          })}
          {selected.size ? (
            <button
              type="button"
              onClick={() => setSelected(new Set())}
              style={{
                justifySelf: "start",
                marginTop: "var(--space-1)",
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
              Clear selection
            </button>
          ) : null}
        </div>
      </section>
    </div>
  );
}
