import { useCallback, useEffect, useState } from "react";
import type { CSSProperties, FormEvent } from "react";

import { ApiError, Session, SpaceVersion, listSpaces, login, logout, registrationStatus } from "./api";
import {
  ThemeChoice,
  applyThemeChoice,
  isDarkActive,
  onThemeChange,
  readThemeChoice,
} from "./theme";
import AccountsPage from "./accounts/AccountsPage";
import RegisterForm from "./accounts/RegisterForm";
import KnowledgePage from "./pages/KnowledgePage";
import MoleculePage from "./pages/MoleculePage";
import PublicLanding from "./pages/PublicLanding";
import ReviewResultsPage from "./pages/ReviewResults";
import ReviewScoring from "./pages/ReviewScoring";
import SpaceExplorer from "./pages/SpaceExplorer";

function Lockup({ width, dark }: { width: number; dark: boolean }) {
  // Two files rather than currentColor: the wordmark has to stay legible on both
  // a white and a near-black background, and an <img> cannot inherit page colour.
  // Driven by state rather than a <picture> media query, because a manual theme
  // choice has to override what the OS asks for.
  return (
    <img
      src={dark ? "/flex-lockup-dark.svg" : "/flex-lockup.svg"}
      alt="FLEX"
      width={width}
    />
  );
}

const THEME_OPTIONS: { id: ThemeChoice; label: string; title: string }[] = [
  { id: "light", label: "Light", title: "Always light" },
  { id: "dark", label: "Dark", title: "Always dark" },
  { id: "system", label: "Auto", title: "Follow the operating system" },
];

function ThemeToggle({
  choice,
  onChoose,
}: {
  choice: ThemeChoice;
  onChoose: (next: ThemeChoice) => void;
}) {
  return (
    <div
      role="group"
      aria-label="Colour theme"
      style={{
        display: "inline-flex",
        border: "1px solid var(--border)",
        borderRadius: "var(--radius)",
        overflow: "hidden",
      }}
    >
      {THEME_OPTIONS.map((option) => {
        const active = option.id === choice;
        return (
          <button
            key={option.id}
            type="button"
            title={option.title}
            aria-pressed={active}
            onClick={() => onChoose(option.id)}
            style={{
              border: "none",
              padding: "2px var(--space-2)",
              background: active ? "var(--brand)" : "transparent",
              color: active ? "var(--text-on-inverse)" : "var(--text-muted)",
              font: "inherit",
              fontSize: 12,
              cursor: "pointer",
            }}
          >
            {option.label}
          </button>
        );
      })}
    </div>
  );
}

type Tab = "overview" | "space" | "knowledge" | "results" | "review" | "accounts";

// `signedInOnly` marks a tab that needs a session: reads are public everywhere
// else, but public review reads would let a reviewer sign out and read everyone
// else's verdicts. `adminOnly` is narrower still - ruling on who gets in.
const TABS: { id: Tab; label: string; signedInOnly?: boolean; adminOnly?: boolean }[] = [
  { id: "overview", label: "Overview" },
  { id: "space", label: "Space explorer" },
  { id: "knowledge", label: "Knowledge" },
  { id: "results", label: "Review results" },
  { id: "review", label: "Score", signedInOnly: true },
  { id: "accounts", label: "Accounts", signedInOnly: true, adminOnly: true },
];

function LoginForm({
  onSignedIn,
  dark,
}: {
  onSignedIn: (session: Session) => void;
  dark: boolean;
}) {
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
        <Lockup width={220} dark={dark} />
        <p style={{ margin: "var(--space-2) 0 0", color: "var(--text-muted)", fontSize: 14 }}>
          Fluorinated electrolyte additives for lithium-metal batteries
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
  const [spaces, setSpaces] = useState<SpaceVersion[] | null>(null);
  const [spaceError, setSpaceError] = useState(false);
  const [tab, setTab] = useState<Tab>("overview");
  const [showLogin, setShowLogin] = useState(false);
  const [showRegister, setShowRegister] = useState(false);
  const [registrationEnabled, setRegistrationEnabled] = useState(false);
  // Which molecule has its own page open. A single piece of state rather than a
  // router: three tabs and a detail view do not need one.
  const [focused, setFocused] = useState<string | null>(null);
  const [theme, setTheme] = useState<ThemeChoice>(() => readThemeChoice());
  const [dark, setDark] = useState<boolean>(() => isDarkActive());

  useEffect(() => onThemeChange(() => setDark(isDarkActive())), []);

  function chooseTheme(next: ThemeChoice) {
    setTheme(next);
    applyThemeChoice(next);
  }

  useEffect(() => {
    listSpaces().then(setSpaces).catch(() => setSpaceError(true));
    registrationStatus().then(({ enabled }) => setRegistrationEnabled(enabled)).catch(() => setRegistrationEnabled(false));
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
            <Lockup width={168} dark={dark} />
          </h1>
          <p style={{ margin: "var(--space-1) 0 0", color: "var(--text-muted)", fontSize: 14 }}>
            Fluorinated electrolyte additives for lithium-metal batteries
          </p>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: "var(--space-3)" }}>
        <ThemeToggle choice={theme} onChoose={chooseTheme} />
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
        </div>
      </header>

      {showLogin && !session ? (
        <div style={{ marginBottom: "var(--space-6)" }}>
          {showRegister ? (
            <RegisterForm onDone={() => setShowRegister(false)} />
          ) : (
            <>
              <LoginForm
                dark={dark}
                onSignedIn={(next) => {
                  setSession(next);
                  setShowLogin(false);
                }}
              />
              {registrationEnabled ? <button
                type="button"
                onClick={() => setShowRegister(true)}
                style={{
                  justifySelf: "start",
                  marginTop: "var(--space-2)",
                  padding: "4px 0",
                  fontSize: 13,
                  cursor: "pointer",
                  color: "var(--text-muted)",
                  background: "none",
                  border: "none",
                }}
              >
                No account? Request one
              </button> : null}
            </>
          )}
        </div>
      ) : null}

      {(
        <>
          <nav
            style={{
              display: "flex",
              flexWrap: "wrap",
              gap: "var(--space-1)",
              borderBottom: "1px solid var(--border)",
              marginBottom: "var(--space-5)",
            }}
          >
            {TABS.filter(
              (entry) =>
                (!entry.signedInOnly || session) &&
                (!entry.adminOnly || session?.role === "admin"),
            ).map((entry) => (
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
          ) : tab === "overview" || tab === "space" ? (
            <>
              {tab === "overview" && (
                <section aria-label="Study" style={{ marginBottom: "var(--space-4)" }}>
                  <p style={{ margin: "0 0 var(--space-2)", lineHeight: 1.5 }}>
                    FLEX combines language model screening, expert review and experimental feedback
                    to discover electrolyte additives. Five models screened 21,131 generated
                    molecules with complete DFT descriptors.
                  </p>
                  <div style={{ display: "flex", flexWrap: "wrap", gap: "var(--space-4)", fontSize: 14 }}>
                    <a style={{ color: "var(--brand)" }} href="https://arxiv.org/abs/2611.40689">Preprint</a>
                    <a style={{ color: "var(--brand)" }} href="https://github.com/AI4QC/FLEX">Code</a>
                    <a style={{ color: "var(--brand)" }} href="https://github.com/AI4QC/FLEX/tree/main/data/paper">Paper data</a>
                  </div>
                </section>
              )}
              {spaceError ? (
                <p role="alert">Could not load the molecular library. Please reload the page.</p>
              ) : !spaces ? (
                <p role="status">Loading molecular library…</p>
              ) : !spaces.length ? (
                <p role="status">No molecular library is available yet.</p>
              ) : tab === "overview" ? (
                <PublicLanding spaceName={spaces[0].name} />
              ) : (
                <SpaceExplorer space={spaces[0].name} onOpenMolecule={setFocused} />
              )}
            </>
          ) : tab === "knowledge" ? (
            <KnowledgePage />
          ) : tab === "results" ? (
            <ReviewResultsPage onOpenMolecule={setFocused} />
          ) : tab === "accounts" ? (
            session?.role === "admin" ? (
              <AccountsPage me={session.handle} />
            ) : (
              <p style={{ color: "var(--text-muted)" }}>Admin role required.</p>
            )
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
