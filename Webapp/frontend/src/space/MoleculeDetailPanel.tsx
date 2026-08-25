/*
 * Detail for the selected point: identity, descriptors, DFT labels, and the papers
 * it came from. Fetches on selection; the parent only says which id is selected.
 */

import { useEffect, useState } from "react";
import type { CSSProperties } from "react";

import {
  ApiError,
  DftLabel,
  MoleculeDetail,
  ProjectionPoint,
  getMolecule,
  getMoleculeDft,
  moleculeStructureUrl,
} from "../api";
import { fmt } from "./geometry";

const gridStyle: CSSProperties = {
  display: "grid",
  gridTemplateColumns: "repeat(auto-fit, minmax(120px, 1fr))",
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

export default function MoleculeDetailPanel({
  selectedId,
  points,
  onOpenMolecule,
}: {
  selectedId: string | null;
  points: ProjectionPoint[];
  onOpenMolecule: (analysisId: string) => void;
}) {
  const [detail, setDetail] = useState<MoleculeDetail | null>(null);
  const [dft, setDft] = useState<DftLabel | null>(null);
  const [detailError, setDetailError] = useState<string | null>(null);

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
        if (live)
          setDetailError(
            cause instanceof ApiError ? cause.message : "Could not load molecule.",
          );
      });
    // A 404 here is the normal case: no DFT data exists in this repository yet.
    getMoleculeDft(selectedId)
      .then((result) => live && setDft(result))
      .catch((cause) => {
        if (live && !(cause instanceof ApiError && cause.status === 404)) {
          setDetailError(
            cause instanceof ApiError ? cause.message : "Could not load DFT label.",
          );
        }
      });
    return () => {
      live = false;
    };
  }, [selectedId]);

  return (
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
      {!selectedId ? (
        <p style={{ color: "var(--text-muted)", margin: 0 }}>Click a point to inspect it.</p>
      ) : detailError ? (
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
  );
}
