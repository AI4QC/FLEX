/* Cluster legend. Toggling hides a cluster from both drawing and hit-testing. */

import type { ClusterSummary } from "../api";
import { NOISE_LABEL } from "./geometry";

export default function ClusterLegend({
  clusters,
  hidden,
  palette,
  onToggle,
}: {
  clusters: ClusterSummary[];
  hidden: Set<number>;
  palette: Map<number, string>;
  onToggle: (label: number) => void;
}) {
  return (
    <div style={{ display: "flex", flexWrap: "wrap", gap: "var(--space-2)" }}>
      {clusters.map((cluster) => {
        const isNoise = cluster.cluster_label === NOISE_LABEL;
        const isHidden = hidden.has(cluster.cluster_label);
        const swatch = isNoise
          ? "var(--flex-ink-400)"
          : palette.get(cluster.cluster_label) ?? "var(--flex-ink-400)";
        return (
          <button
            key={cluster.cluster_label}
            type="button"
            onClick={() => onToggle(cluster.cluster_label)}
            aria-pressed={!isHidden}
            style={{
              display: "flex",
              alignItems: "center",
              gap: 6,
              padding: "2px var(--space-2)",
              border: "1px solid var(--border)",
              borderRadius: "var(--radius)",
              background: "var(--surface)",
              color: "var(--text)",
              font: "inherit",
              fontSize: 12,
              opacity: isHidden ? 0.4 : 1,
              cursor: "pointer",
            }}
          >
            <span
              style={{ width: 9, height: 9, borderRadius: "50%", background: swatch }}
            />
            {isNoise ? "noise" : `c${cluster.cluster_label}`} · {cluster.size}
          </button>
        );
      })}
    </div>
  );
}
