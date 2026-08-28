/*
 * One molecule, everything known about it: structure, descriptors, DFT labels,
 * cluster position, and the papers it was extracted from.
 *
 * Reachable from the space explorer and from an unblinded review round. Public,
 * like the rest of the reads.
 */

import { useEffect, useState } from "react";

import {
  ApiError,
  DftLabel,
  MoleculeDetail,
  getMolecule,
  getMoleculeDft,
  moleculeStructureUrl,
} from "../api";

function Rows({ rows }: { rows: [string, string][] }) {
  return (
    <dl
      style={{
        display: "grid",
        gridTemplateColumns: "auto minmax(0, 1fr)",
        gap: "var(--space-1) var(--space-4)",
        margin: 0,
        fontSize: 14,
      }}
    >
      {rows.map(([label, value]) => (
        <div key={label} style={{ display: "contents" }}>
          <dt style={{ color: "var(--text-muted)" }}>{label}</dt>
          <dd style={{ margin: 0 }}>{value}</dd>
        </div>
      ))}
    </dl>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section style={{ display: "grid", gap: "var(--space-2)" }}>
      <h3 style={{ fontSize: 16, fontWeight: 500, margin: 0 }}>{title}</h3>
      {children}
    </section>
  );
}

const num = (value: number | null | undefined, digits = 2) =>
  value === null || value === undefined ? "—" : value.toFixed(digits);

export default function MoleculePage({
  analysisId,
  onBack,
}: {
  analysisId: string;
  onBack: () => void;
}) {
  const [detail, setDetail] = useState<MoleculeDetail | null>(null);
  const [dft, setDft] = useState<DftLabel | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    setDetail(null);
    setDft(null);
    setError(null);
    getMolecule(analysisId)
      .then((next) => live && setDetail(next))
      .catch((cause) =>
        live && setError(cause instanceof ApiError ? cause.message : "Could not load molecule."),
      );
    // A 404 is expected for the molecules whose calculation is still pending, so
    // it just clears the panel. Anything else is a real failure and must be seen:
    // this used to swallow every error on the grounds that no DFT data existed
    // yet, which stopped being true once the labels were ingested.
    getMoleculeDft(analysisId)
      .then((next) => live && setDft(next))
      .catch((cause) => {
        if (!live) return;
        setDft(null);
        if (!(cause instanceof ApiError) || cause.status !== 404) {
          setError(cause instanceof ApiError ? cause.message : "Could not load DFT labels.");
        }
      });
    return () => {
      live = false;
    };
  }, [analysisId]);

  if (error) return <p style={{ color: "var(--flex-danger)" }}>{error}</p>;
  if (!detail) return <p style={{ color: "var(--text-muted)" }}>Loading molecule…</p>;

  const dois = (detail.dois ?? "")
    .split(";")
    .map((doi) => doi.trim())
    .filter(Boolean);

  return (
    <div style={{ display: "grid", gap: "var(--space-5)" }}>
      <div style={{ display: "flex", alignItems: "baseline", gap: "var(--space-3)" }}>
        <h2 className="mono" style={{ fontSize: 20, fontWeight: 500, margin: 0 }}>
          {detail.analysis_id}
        </h2>
        <span
          style={{
            padding: "1px var(--space-2)",
            borderRadius: "var(--radius)",
            background: detail.origin === "seed" ? "var(--flex-green-100)" : "var(--flex-ink-100)",
            color: detail.origin === "seed" ? "var(--flex-green-900)" : "var(--flex-ink-700)",
            fontSize: 13,
          }}
        >
          {detail.origin === "seed" ? "literature seed" : "generated"}
        </span>
        <button
          type="button"
          onClick={onBack}
          style={{
            marginLeft: "auto",
            border: "1px solid var(--border)",
            borderRadius: "var(--radius)",
            background: "var(--surface)",
            color: "var(--brand)",
            font: "inherit",
            fontSize: 13,
            padding: "2px var(--space-3)",
            cursor: "pointer",
          }}
        >
          Back
        </button>
      </div>

      <div
        style={{
          display: "grid",
          gridTemplateColumns: "minmax(320px, 400px) minmax(0, 1fr)",
          gap: "var(--space-5)",
          alignItems: "start",
        }}
      >
        <div style={{ display: "grid", gap: "var(--space-2)" }}>
          <img
            src={moleculeStructureUrl(detail.analysis_id, 400, 300)}
            alt={`Structure of ${detail.analysis_id}`}
            width={400}
            height={300}
            style={{
              display: "block",
              width: "100%",
              height: "auto",
              border: "1px solid var(--border)",
              borderRadius: "var(--radius-card)",
              background: "var(--surface)",
            }}
          />
          <p
            className="mono"
            style={{ margin: 0, fontSize: 12, wordBreak: "break-all", color: "var(--text-muted)" }}
          >
            {detail.smiles_canonical}
          </p>
        </div>

        <div style={{ display: "grid", gap: "var(--space-5)" }}>
          <Section title="Composition">
            <Rows
              rows={[
                ["Name", detail.name ?? "—"],
                ["Formula", detail.formula ?? "—"],
                ["Family", detail.electrolyte_family ?? "—"],
                ["MW", num(detail.mw)],
                ["Heavy atoms", String(detail.n_heavy_atoms ?? "—")],
                ["F / O / N / S", `${detail.n_fluorine ?? 0} / ${detail.n_oxygen ?? 0} / ${detail.n_nitrogen ?? 0} / ${detail.n_sulfur ?? 0}`],
                ["Formal charge", String(detail.formal_charge ?? "—")],
              ]}
            />
          </Section>

          <Section title="DFT descriptors">
            {!dft ? (
              <p style={{ margin: 0, fontSize: 14, color: "var(--text-muted)" }}>
                No DFT label. AutoDFT is maintained outside this repository, so its export has
                to be imported before descriptors appear here.
              </p>
            ) : (
              <Rows
                rows={[
                  ["Status", dft.dft_status ?? "—"],
                  ["HOMO (eV)", num(dft.homo_ev)],
                  ["LUMO (eV)", num(dft.lumo_ev)],
                  ["Gap (eV)", num(dft.gap_ev)],
                  ["Dipole (D)", num(dft.dipole_debye)],
                  ["ESP min / max", `${num(dft.esp_min_kcal_mol)} / ${num(dft.esp_max_kcal_mol)}`],
                  ["Volume (A^3)", num(dft.volume_ang3)],
                  ["Source", dft.source_export ?? "—"],
                ]}
              />
            )}
          </Section>

          <Section title="Literature source">
            {detail.origin !== "seed" ? (
              <p style={{ margin: 0, fontSize: 14, color: "var(--text-muted)" }}>
                Generated molecule — no literature source by construction.
              </p>
            ) : !dois.length ? (
              <p style={{ margin: 0, fontSize: 14, color: "var(--text-muted)" }}>
                No DOI recorded.
              </p>
            ) : (
              <>
                <Rows
                  rows={[
                    ["Roles", detail.roles ?? "—"],
                    ["Papers", String(detail.doi_count ?? dois.length)],
                    ["Verified by", detail.verified_by ?? "—"],
                  ]}
                />
                <ul style={{ margin: 0, paddingLeft: "var(--space-4)", fontSize: 13 }}>
                  {dois.slice(0, 20).map((doi) => (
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
                  {dois.length > 20 ? (
                    <li style={{ listStyle: "none", color: "var(--text-muted)" }}>
                      + {dois.length - 20} more
                    </li>
                  ) : null}
                </ul>
              </>
            )}
          </Section>
        </div>
      </div>
    </div>
  );
}
