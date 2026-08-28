/* The scatter's arithmetic, which is where its bugs have been.
 *
 * Nothing here renders. These are the pure functions behind 24,327 points, and
 * every one of them has produced a defect that looked like a UI problem: a hit
 * radius that swallowed dozens of neighbours, a palette rebuilt per frame, a
 * cached colour that survived a theme switch.
 */

import { describe, expect, it } from "vitest";

import type { ProjectionPoint } from "../api";
import {
  IDENTITY_VIEW,
  MAX_ZOOM,
  MIN_ZOOM,
  buildPalette,
  buildTransform,
  findHit,
  radiusAt,
  toPixel,
} from "../space/geometry";

function point(analysis_id: string, x: number, y: number, cluster_label: number): ProjectionPoint {
  return { analysis_id, x, y, cluster_label, electrolyte_family: null };
}

const POINTS: ProjectionPoint[] = [point("mol_a", 0, 0, 0), point("mol_b", 10, 10, 1)];

describe("buildPalette", () => {
  it("gives every cluster its own colour", () => {
    // 29 clusters sharing a handful of brand tokens is the one thing a
    // categorical scatter must not do.
    const labels = Array.from({ length: 29 }, (_, i) => i);
    const palette = buildPalette(labels);
    expect(new Set(palette.values()).size).toBe(29);
  });

  it("is a map, not a scan", () => {
    // Array.indexOf inside the draw loop was 24,327 x 29 lookups per frame and
    // locked the tab during a zoom.
    const palette = buildPalette([5, 9]);
    expect(palette.get(5)).toBeDefined();
    expect(palette.get(9)).toBeDefined();
    expect(palette.get(7)).toBeUndefined();
  });
});

describe("toPixel", () => {
  it("puts a point inside the canvas it was fitted to", () => {
    const transform = buildTransform(POINTS, 800, 600);
    const [x, y] = toPixel(transform, IDENTITY_VIEW, 0, 0);
    expect(x).toBeGreaterThanOrEqual(0);
    expect(x).toBeLessThanOrEqual(800);
    expect(y).toBeGreaterThanOrEqual(0);
    expect(y).toBeLessThanOrEqual(600);
  });

  it("moves a point further for the same data step when zoomed in", () => {
    const transform = buildTransform(POINTS, 800, 600);
    const near = toPixel(transform, IDENTITY_VIEW, 0, 0);
    const far = toPixel(transform, IDENTITY_VIEW, 10, 0);
    const zoomed = { ...IDENTITY_VIEW, zoom: 4 };
    const nearZ = toPixel(transform, zoomed, 0, 0);
    const farZ = toPixel(transform, zoomed, 10, 0);
    expect(Math.abs(farZ[0] - nearZ[0])).toBeGreaterThan(Math.abs(far[0] - near[0]));
  });
});

describe("radiusAt", () => {
  it("keeps noise smaller than a clustered point", () => {
    expect(radiusAt(1, true)).toBeLessThan(radiusAt(1, false));
  });

  it("grows with zoom but not without bound", () => {
    // Uncapped, a deep zoom turns every point into a blob that covers its
    // neighbours - which is the state the hit test then cannot resolve.
    expect(radiusAt(4, false)).toBeGreaterThan(radiusAt(1, false));
    expect(radiusAt(MAX_ZOOM, false)).toBeLessThan(radiusAt(1, false) * 3);
  });
});

describe("findHit", () => {
  const transform = buildTransform(POINTS, 800, 600);
  const nothingHidden = new Set<number>();

  it("finds the point under the cursor", () => {
    const [x, y] = toPixel(transform, IDENTITY_VIEW, 0, 0);
    const hit = findHit(POINTS, nothingHidden, transform, IDENTITY_VIEW, x, y);
    expect(hit?.point.analysis_id).toBe("mol_a");
    expect(hit?.contenders).toBe(0);
  });

  it("returns nothing when the cursor is on empty canvas", () => {
    expect(findHit(POINTS, nothingHidden, transform, IDENTITY_VIEW, 5, 5)).toBeNull();
  });

  it("will not select a point whose family the reader has hidden", () => {
    // Clicking through an invisible point and opening a molecule that is not on
    // screen is the kind of bug nobody reports, because it reads as a misclick.
    const [x, y] = toPixel(transform, IDENTITY_VIEW, 0, 0);
    const hit = findHit(POINTS, new Set([0]), transform, IDENTITY_VIEW, x, y);
    expect(hit?.point.analysis_id).not.toBe("mol_a");
  });

  it("counts the neighbours that shared the pixel, excluding the winner", () => {
    // Without this a reviewer cannot tell whether they clicked the molecule they
    // meant or one of forty others sharing the pixel. The winner is not its own
    // contender, so two overlapping points report one.
    const crowd = [
      point("mol_a", 0, 0, 0),
      point("mol_c", 0.001, 0.001, 0),
      point("mol_b", 10, 10, 1),
    ];
    const t = buildTransform(crowd, 800, 600);
    const [x, y] = toPixel(t, IDENTITY_VIEW, 0, 0);
    const hit = findHit(crowd, nothingHidden, t, IDENTITY_VIEW, x, y);
    expect(hit?.contenders).toBe(1);
  });
});

describe("zoom bounds", () => {
  it("never goes below fit", () => {
    // Below 1 the space would shrink inside its own frame, which reads as broken
    // rather than zoomed out.
    expect(MIN_ZOOM).toBe(1);
    expect(MAX_ZOOM).toBeGreaterThan(MIN_ZOOM);
  });
});
