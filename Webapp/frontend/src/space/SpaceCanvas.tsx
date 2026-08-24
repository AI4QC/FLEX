/*
 * The scatter itself: drawing, zoom, pan, hover, and selection.
 *
 * Canvas rather than SVG or DOM-per-point because the space holds ~24k points;
 * one node each would make hit-testing and any pan or zoom sluggish. Owns the
 * view (zoom/pan) and the hover readout; the parent owns which points exist,
 * which clusters are hidden, and what is selected.
 */

import { useCallback, useEffect, useRef, useState } from "react";
import type { MouseEvent, WheelEvent } from "react";

import type { ProjectionPoint } from "../api";
import { onThemeChange } from "../theme";
import {
  HIT_RADIUS_PX,
  IDENTITY_VIEW,
  MAX_ZOOM,
  MIN_ZOOM,
  NOISE_LABEL,
  Transform,
  View,
  buildTransform,
  clearColorCache,
  findHit,
  radiusAt,
  resolveVar,
  toPixel,
} from "./geometry";

const CANVAS_HEIGHT = 520;

export default function SpaceCanvas({
  points,
  hidden,
  palette,
  selectedId,
  onSelect,
}: {
  points: ProjectionPoint[];
  hidden: Set<number>;
  palette: Map<number, string>;
  selectedId: string | null;
  onSelect: (analysisId: string) => void;
}) {
  const [view, setView] = useState<View>(IDENTITY_VIEW);
  const [hover, setHover] = useState<
    { point: ProjectionPoint; contenders: number; cursorX: number; cursorY: number } | null
  >(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const transformRef = useRef<Transform | null>(null);
  const dragRef = useRef<{ x: number; y: number; panX: number; panY: number } | null>(null);

  const draw = useCallback(() => {
    const canvas = canvasRef.current;
    const container = containerRef.current;
    if (!canvas || !container) return;
    const dpr = window.devicePixelRatio || 1;
    const width = container.clientWidth;
    const height = CANVAS_HEIGHT;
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
      ctx.arc(px, py, radiusAt(view.zoom, isNoise), 0, Math.PI * 2);
      ctx.fillStyle = isNoise ? noiseColor : palette.get(point.cluster_label) ?? noiseColor;
      ctx.globalAlpha = isNoise ? 0.35 : 0.85;
      ctx.fill();
    }
    ctx.globalAlpha = 1;

    if (hover) {
      const [px, py] = toPixel(transform, view, hover.point.x, hover.point.y);
      ctx.beginPath();
      ctx.arc(px, py, radiusAt(view.zoom, false) + 5, 0, Math.PI * 2);
      ctx.strokeStyle = resolveVar("--text");
      ctx.lineWidth = 1;
      ctx.stroke();
    }

    if (selectedId) {
      const selected = points.find((p) => p.analysis_id === selectedId);
      if (selected) {
        const [px, py] = toPixel(transform, view, selected.x, selected.y);
        ctx.beginPath();
        ctx.arc(px, py, radiusAt(view.zoom, false) + 4, 0, Math.PI * 2);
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

  useEffect(() => {
    // requestAnimationFrame does not fire while the page is hidden, so a mount
    // that happens in a background tab leaves the canvas at its default 300x150
    // and nothing reschedules when the tab comes forward.
    const onVisible = () => {
      if (document.visibilityState === "visible") draw();
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => document.removeEventListener("visibilitychange", onVisible);
  }, [draw]);

  useEffect(
    () =>
      onThemeChange(() => {
        clearColorCache();
        draw();
      }),
    [draw],
  );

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
    setHover(hit ? { point: hit.point, contenders: hit.contenders, cursorX, cursorY } : null);
  }

  function handleMouseLeave() {
    dragRef.current = null;
    setHover(null);
  }

  function handleClick(event: MouseEvent<HTMLCanvasElement>) {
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
    if (hit) onSelect(hit.point.analysis_id);
  }

  const atRest = view.zoom === 1 && view.panX === 0 && view.panY === 0;

  return (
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
              disabled={atRest}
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
              onClick={handleClick}
              onWheel={handleWheel}
              onMouseDown={handleMouseDown}
              onMouseMove={handleMouseMove}
              onMouseUp={() => (dragRef.current = null)}
              onMouseLeave={handleMouseLeave}
              style={{
                cursor: dragRef.current ? "grabbing" : "grab",
                display: "block",
                width: "100%",
                height: CANVAS_HEIGHT,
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
                    {hover.contenders} other point{hover.contenders > 1 ? "s" : ""} within{" "}
                    {HIT_RADIUS_PX}px — zoom in to be sure
                  </div>
                ) : null}
              </div>
            ) : null}
          </div>
        </>
      )}
    </div>
  );
}
