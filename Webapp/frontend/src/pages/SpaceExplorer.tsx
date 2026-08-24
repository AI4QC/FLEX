/*
 * Molecular-space explorer.
 *
 * Owns the data and the selection; the scatter, the legend, and the detail panel
 * live in ../space and each handle one job.
 */

import { useEffect, useMemo, useState } from "react";

import { ApiError, ClusterSummary, ProjectionPoint, listClusters, listPoints } from "../api";
import ClusterLegend from "../space/ClusterLegend";
import MoleculeDetailPanel from "../space/MoleculeDetailPanel";
import SpaceCanvas from "../space/SpaceCanvas";
import { buildPalette } from "../space/geometry";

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

  useEffect(() => {
    let live = true;
    setLoading(true);
    setError(null);
    setSelectedId(null);
    setHidden(new Set());
    Promise.all([listPoints(space), listClusters(space)])
      .then(([nextPoints, nextClusters]) => {
        if (!live) return;
        setPoints(nextPoints);
        setClusters(nextClusters);
      })
      .catch((cause) => {
        if (live)
          setError(cause instanceof ApiError ? cause.message : "Could not load the space.");
      })
      .finally(() => live && setLoading(false));
    return () => {
      live = false;
    };
  }, [space]);

  // Ordered by size so the palette assigns its most separated hues to the
  // clusters that occupy the most pixels.
  const clusterOrder = useMemo(
    () =>
      clusters
        .filter((cluster) => !cluster.is_noise)
        .sort((a, b) => b.size - a.size)
        .map((cluster) => cluster.cluster_label),
    [clusters],
  );
  const palette = useMemo(() => buildPalette(clusterOrder), [clusterOrder]);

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
      <SpaceCanvas
        points={points}
        hidden={hidden}
        palette={palette}
        selectedId={selectedId}
        onSelect={setSelectedId}
      />
      <ClusterLegend
        clusters={clusters}
        hidden={hidden}
        palette={palette}
        onToggle={toggleCluster}
      />
      <MoleculeDetailPanel
        selectedId={selectedId}
        points={points}
        onOpenMolecule={onOpenMolecule}
      />
    </div>
  );
}
