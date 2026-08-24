/*
 * Pure geometry, hit-testing, and colour resolution for the space scatter.
 *
 * No React and no DOM beyond reading computed styles, so this is the part that
 * can be reasoned about — and if it ever gets tests, tested — without mounting a
 * component.
 */

import type { ProjectionPoint } from "../api";

export const NOISE_LABEL = -1;
export const POINT_RADIUS = 1.5;
export const NOISE_RADIUS = 1.0;

/* 8px, not 14. At 24k points a 14px radius swallows dozens of neighbours in the
 * dense regions, so the selection was effectively arbitrary. Even 8 is ambiguous
 * when zoomed out, which is why the hover readout reports how many other points
 * are in range instead of hiding the ambiguity. */
export const HIT_RADIUS_PX = 8;

export interface Hit {
  point: ProjectionPoint;
  distance: number;
  contenders: number;
}

let colorCache = new Map<string, string>();

/* Dropped whenever the theme changes: these are literal colours resolved from CSS
 * variables, so a cached value survives a theme switch and the canvas keeps
 * drawing in the old palette. */
export function clearColorCache(): void {
  colorCache = new Map();
}

/* Canvas fillStyle needs a resolved colour, not a raw `var(...)` string — the CSS
 * custom-property syntax is only resolved when applied through an actual
 * stylesheet, not when assigned to a canvas 2D context. */
export function resolveVar(name: string): string {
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

/* Built once per cluster set. Calling Array.indexOf inside the per-point draw loop
 * is 24,327 x 29 lookups on every frame — enough to lock the tab during a zoom. */
export function buildPalette(order: number[]): Map<number, string> {
  return new Map(order.map((label, index) => [label, colorAt(index)]));
}

export interface Transform {
  minX: number;
  minY: number;
  scale: number;
  padding: number;
  width: number;
  height: number;
}

/* Zoom/pan applied after the fit transform, so resetting is just view = IDENTITY
 * and the fit never has to be recomputed. */
export interface View {
  zoom: number;
  panX: number;
  panY: number;
}

export const IDENTITY_VIEW: View = { zoom: 1, panX: 0, panY: 0 };
export const MIN_ZOOM = 1;
export const MAX_ZOOM = 60;

export function buildTransform(
  points: ProjectionPoint[],
  width: number,
  height: number,
): Transform {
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

export function toPixel(t: Transform, v: View, x: number, y: number): [number, number] {
  const baseX = t.padding + (x - t.minX) * t.scale;
  const baseY = t.height - (t.padding + (y - t.minY) * t.scale);
  return [baseX * v.zoom + v.panX, baseY * v.zoom + v.panY];
}

/** Dot radius grows with zoom but sub-linearly, so a deep zoom does not turn a
 *  cluster into one solid blob. */
export function radiusAt(zoom: number, isNoise: boolean): number {
  return (isNoise ? NOISE_RADIUS : POINT_RADIUS) * Math.min(2.2, zoom ** 0.35);
}

export function findHit(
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

export function fmt(value: number | null | undefined, digits = 2): string {
  return value === null || value === undefined ? "—" : value.toFixed(digits);
}
