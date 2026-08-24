/*
 * Skeleton shell: log in, then confirm the API is serving the real space.
 *
 * Deliberately thin. The three real surfaces - space explorer, screening
 * dashboard, blinded review - build on this once the data model settles.
 */

import { useCallback, useEffect, useState } from "react";
import type { CSSProperties, FormEvent } from "react";

import { ApiError, Session, SpaceVersion, listSpaces, login, logout } from "./api";
import KnowledgePage from "./pages/KnowledgePage";
import MoleculePage from "./pages/MoleculePage";
import PublicLanding from "./pages/PublicLanding";
import ReviewResultsPage from "./pages/ReviewResults";
import ReviewScoring from "./pages/ReviewScoring";
import SpaceExplorer from "./pages/SpaceExplorer";

function Lockup({ width }: { width: number }) {
  // Two files rather than currentColor: the wordmark has to stay legible on both
  // a white and a near-black background, and an <img> cannot inherit page colour.
  return (
    <picture>
      <source media="(prefers-color-scheme: dark)" srcSet="/flex-lockup-dark.svg" />
      <img src="/flex-lockup.svg" alt="FLEX" width={width} />
    </picture>
  );
}

type Tab = "overview" | "space" | "knowledge" | "results" | "review";

// `signedInOnly` marks a tab that needs a session. Review is the only one:
// reads are public everywhere else, but public review reads would let a reviewer
// sign out and read everyone else's verdicts.
const TABS: { id: Tab; label: string; signedInOnly?: boolean }[] = [
  { id: "overview", label: "Overview" },
  { id: "space", label: "Space explorer" },
  { id: "knowledge", label: "Knowledge" },
  { id: "results", label: "Review results" },
  { id: "review", label: "Score", signedInOnly: true },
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
    <form
      onSubmit={submit}
      style={{ maxWidth: 320, display: "grid", gap: "var(--space-3)", margin: "0 auto" }}
    >
      <div style={{ textAlign: "center", marginBottom: "var(--space-2)" }}>
        <Lockup width={220} />
        <p style={{ margin: "var(--space-2) 0 0", color: "var(--text-muted)", fontSize: 14 }}>
          Traceable fluorinated liquid-electrolyte discovery
        </p>
      </div>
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


export default function App() {
  const [session, setSession] = useState<Session | null>(null);
  const [spaces, setSpaces] = useState<SpaceVersion[]>([]);
  const [tab, setTab] = useState<Tab>("overview");
  const [showLogin, setShowLogin] = useState(false);
  // Which molecule has its own page open. A single piece of state rather than a
  // router: three tabs and a detail view do not need one.
  const [focused, setFocused] = useState<string | null>(null);

  useEffect(() => {
    listSpaces().then(setSpaces).catch(() => setSpaces([]));
  }, []);

  const signOut = useCallback(() => {
    logout().finally(() => {
      setSession(null);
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
          <h1 style={{ margin: 0, lineHeight: 1 }}>
            <Lockup width={168} />
          </h1>
          <p style={{ margin: "var(--space-1) 0 0", color: "var(--text-muted)", fontSize: 14 }}>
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
        ) : (
          <button
            type="button"
            onClick={() => setShowLogin((open) => !open)}
            style={{ ...buttonStyle, background: "transparent", color: "var(--brand)", padding: 0 }}
          >
            {showLogin ? "Cancel" : "Sign in"}
          </button>
        )}
      </header>

      {showLogin && !session ? (
        <div style={{ marginBottom: "var(--space-6)" }}>
          <LoginForm
            onSignedIn={(next) => {
              setSession(next);
              setShowLogin(false);
            }}
          />
        </div>
      ) : null}

      {(
        <>
          <nav
            style={{
              display: "flex",
              gap: "var(--space-1)",
              borderBottom: "1px solid var(--border)",
              marginBottom: "var(--space-5)",
            }}
          >
            {TABS.filter((entry) => !entry.signedInOnly || session).map((entry) => (
              <button
                key={entry.id}
                type="button"
                onClick={() => {
                  setTab(entry.id);
                  setFocused(null);
                }}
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

          {focused ? (
            <MoleculePage analysisId={focused} onBack={() => setFocused(null)} />
          ) : !spaces.length ? (
            <p style={{ color: "var(--text-muted)" }}>
              No space ingested yet. Run <code>python Webapp/backend/scripts/ingest.py</code>.
            </p>
          ) : tab === "overview" ? (
            <PublicLanding />
          ) : tab === "space" ? (
            <SpaceExplorer space={spaces[0].name} onOpenMolecule={setFocused} />
          ) : tab === "knowledge" ? (
            <KnowledgePage />
          ) : tab === "results" ? (
            <ReviewResultsPage onOpenMolecule={setFocused} />
          ) : session ? (
            <ReviewScoring />
          ) : (
            <p style={{ color: "var(--text-muted)" }}>Sign in to score candidates.</p>
          )}
        </>
      )}
    </main>
  );
}
