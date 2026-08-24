/*
 * Skeleton shell: log in, then confirm the API is serving the real space.
 *
 * Deliberately thin. The three real surfaces - space explorer, screening
 * dashboard, blinded review - build on this once the data model settles.
 */

import { useCallback, useEffect, useState } from "react";
import type { CSSProperties, FormEvent } from "react";

import {
  ApiError,
  ClusterSummary,
  MoleculeSummary,
  Session,
  SpaceVersion,
  listClusters,
  listMolecules,
  listSpaces,
  login,
  logout,
} from "./api";
import ReviewScoring from "./pages/ReviewScoring";
import SpaceExplorer from "./pages/SpaceExplorer";

type Tab = "overview" | "space" | "review";

const TABS: { id: Tab; label: string }[] = [
  { id: "overview", label: "Overview" },
  { id: "space", label: "Space explorer" },
  { id: "review", label: "Review" },
];

function LoginForm({ onSignedIn }: { onSignedIn: (session: Session) => void }) {
  const [handle, setHandle] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!handle.trim() || !password) {
      setError("Enter a handle and a password.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      onSignedIn(await login(handle.trim(), password));
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "Could not reach the API.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} style={{ maxWidth: 320, display: "grid", gap: "var(--space-3)" }}>
      <label style={{ display: "grid", gap: "var(--space-1)" }}>
        Handle
        <input
          value={handle}
          onChange={(event) => setHandle(event.target.value)}
          autoComplete="username"
          style={inputStyle}
        />
      </label>
      <label style={{ display: "grid", gap: "var(--space-1)" }}>
        Password
        <input
          type="password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          autoComplete="current-password"
          style={inputStyle}
        />
      </label>
      {error ? <p style={{ color: "var(--flex-danger)", margin: 0 }}>{error}</p> : null}
      <button type="submit" disabled={busy} style={buttonStyle}>
        {busy ? "Signing in…" : "Sign in"}
      </button>
    </form>
  );
}

const inputStyle: CSSProperties = {
  padding: "var(--space-2) var(--space-3)",
  border: "1px solid var(--border)",
  borderRadius: "var(--radius)",
  background: "var(--surface)",
  color: "var(--text)",
  font: "inherit",
};

const buttonStyle: CSSProperties = {
  padding: "var(--space-2) var(--space-4)",
  border: "none",
  borderRadius: "var(--radius)",
  background: "var(--brand)",
  color: "var(--text-on-inverse)",
  font: "inherit",
  cursor: "pointer",
};

function SpacePanel({ space }: { space: SpaceVersion }) {
  const [clusters, setClusters] = useState<ClusterSummary[]>([]);
  const [molecules, setMolecules] = useState<MoleculeSummary[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    Promise.all([listClusters(space.name), listMolecules({ limit: 10 })])
      .then(([nextClusters, nextMolecules]) => {
        if (!live) return;
        setClusters(nextClusters);
        setMolecules(nextMolecules);
      })
      .catch((cause) => live && setError(cause instanceof ApiError ? cause.message : "Load failed."));
    return () => {
      live = false;
    };
  }, [space.name]);

  if (error) return <p style={{ color: "var(--flex-danger)" }}>{error}</p>;

  const noise = clusters.find((cluster) => cluster.is_noise);
  return (
    <div style={{ display: "grid", gap: "var(--space-5)" }}>
      <section>
        <h2 style={{ fontSize: 18, fontWeight: 500 }}>Space</h2>
        <p style={{ color: "var(--text-muted)", margin: 0 }}>
          {space.name} · {space.method} · {space.n_molecules?.toLocaleString()} molecules ·{" "}
          {space.n_clusters} clusters
          {noise ? ` · ${noise.size} noise points` : ""}
        </p>
        {space.source_sha256 ? (
          <p className="mono" style={{ color: "var(--text-muted)", margin: 0, fontSize: 13 }}>
            source sha256 {space.source_sha256.slice(0, 16)}…
          </p>
        ) : null}
      </section>

      <section>
        <h2 style={{ fontSize: 18, fontWeight: 500 }}>Clusters</h2>
        <div style={{ display: "flex", flexWrap: "wrap", gap: "var(--space-2)" }}>
          {clusters.map((cluster) => (
            <span
              key={cluster.cluster_label}
              style={{
                padding: "2px var(--space-2)",
                borderRadius: "var(--radius)",
                background: cluster.is_noise ? "var(--flex-ink-100)" : "var(--flex-green-100)",
                color: cluster.is_noise ? "var(--flex-ink-700)" : "var(--flex-green-900)",
                fontSize: 13,
              }}
            >
              {cluster.is_noise ? "noise" : `c${cluster.cluster_label}`} · {cluster.size}
            </span>
          ))}
        </div>
      </section>

      <section>
        <h2 style={{ fontSize: 18, fontWeight: 500 }}>Molecules</h2>
        <table style={{ borderCollapse: "collapse", width: "100%", fontSize: 14 }}>
          <thead>
            <tr style={{ textAlign: "left", borderBottom: "1px solid var(--border)" }}>
              <th style={cellStyle}>id</th>
              <th style={cellStyle}>smiles</th>
              <th style={cellStyle}>family</th>
              <th style={cellStyle}>F</th>
            </tr>
          </thead>
          <tbody>
            {molecules.map((molecule) => (
              <tr key={molecule.analysis_id} style={{ borderBottom: "1px solid var(--border)" }}>
                <td style={cellStyle} className="mono">
                  {molecule.analysis_id}
                </td>
                <td style={cellStyle} className="mono">
                  {molecule.smiles_canonical}
                </td>
                <td style={cellStyle}>{molecule.electrolyte_family ?? "—"}</td>
                <td style={cellStyle}>{molecule.n_fluorine ?? "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}

const cellStyle: CSSProperties = { padding: "var(--space-2)", verticalAlign: "top" };

export default function App() {
  const [session, setSession] = useState<Session | null>(null);
  const [spaces, setSpaces] = useState<SpaceVersion[]>([]);
  const [tab, setTab] = useState<Tab>("overview");

  useEffect(() => {
    if (!session) return;
    listSpaces().then(setSpaces).catch(() => setSpaces([]));
  }, [session]);

  const signOut = useCallback(() => {
    logout().finally(() => {
      setSession(null);
      setSpaces([]);
      setTab("overview");
    });
  }, []);

  return (
    <main style={{ maxWidth: 960, margin: "0 auto", padding: "var(--space-6) var(--space-4)" }}>
      <header
        style={{
          display: "flex",
          alignItems: "baseline",
          justifyContent: "space-between",
          gap: "var(--space-4)",
          marginBottom: "var(--space-6)",
        }}
      >
        <div>
          <h1 style={{ fontSize: 22, fontWeight: 500, margin: 0, color: "var(--brand)" }}>FLEX</h1>
          <p style={{ margin: 0, color: "var(--text-muted)" }}>
            Traceable fluorinated liquid-electrolyte discovery
          </p>
        </div>
        {session ? (
          <div style={{ textAlign: "right" }}>
            <p style={{ margin: 0, fontSize: 14 }}>
              {session.handle} · {session.role}
            </p>
            <button
              type="button"
              onClick={signOut}
              style={{ ...buttonStyle, background: "transparent", color: "var(--brand)", padding: 0 }}
            >
              Sign out
            </button>
          </div>
        ) : null}
      </header>

      {session ? (
        <>
          <nav
            style={{
              display: "flex",
              gap: "var(--space-1)",
              borderBottom: "1px solid var(--border)",
              marginBottom: "var(--space-5)",
            }}
          >
            {TABS.map((entry) => (
              <button
                key={entry.id}
                type="button"
                onClick={() => setTab(entry.id)}
                style={{
                  padding: "var(--space-2) var(--space-3)",
                  border: "none",
                  borderBottom:
                    tab === entry.id ? "2px solid var(--brand)" : "2px solid transparent",
                  background: "transparent",
                  color: tab === entry.id ? "var(--brand)" : "var(--text-muted)",
                  font: "inherit",
                  cursor: "pointer",
                }}
              >
                {entry.label}
              </button>
            ))}
          </nav>

          {!spaces.length ? (
            <p style={{ color: "var(--text-muted)" }}>
              No space ingested yet. Run <code>python Webapp/backend/scripts/ingest.py</code>.
            </p>
          ) : tab === "overview" ? (
            <SpacePanel space={spaces[0]} />
          ) : tab === "space" ? (
            <SpaceExplorer space={spaces[0].name} />
          ) : (
            <ReviewScoring />
          )}
        </>
      ) : (
        <LoginForm onSignedIn={setSession} />
      )}
    </main>
  );
}
