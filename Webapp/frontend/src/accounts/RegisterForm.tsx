/*
 * Requesting an account. This does not create one.
 *
 * The service holds unpublished research data, so an account stays something a
 * maintainer grants. What this form changes is only where the request arrives -
 * a page rather than an email - and the invite code keeps the page from being an
 * open door once the service is public.
 */

import { useState } from "react";
import type { FormEvent } from "react";

import { ApiError, register } from "../api";

export default function RegisterForm({ onDone }: { onDone: () => void }) {
  const [handle, setHandle] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [password, setPassword] = useState("");
  const [inviteCode, setInviteCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    const normalizedHandle = handle.trim().toLowerCase();
    if (normalizedHandle.length < 2) {
      setError("Handle must contain at least 2 characters.");
      return;
    }
    if (!/^[a-z0-9][a-z0-9_-]*$/.test(normalizedHandle)) {
      setError("Handle must start with a letter or number and use only letters, numbers, - and _.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await register({
        handle: normalizedHandle,
        display_name: displayName.trim() || undefined,
        password,
        invite_code: inviteCode.trim(),
      });
      setSent(true);
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "Could not send the request.");
    } finally {
      setBusy(false);
    }
  }

  if (sent) {
    return (
      <div style={{ display: "grid", gap: "var(--space-2)", maxWidth: 420 }}>
        <strong style={{ color: "var(--text)" }}>Request sent</strong>
        <p style={{ margin: 0, fontSize: 13, color: "var(--text-muted)" }}>
          An administrator has to approve it before you can sign in. There is no email
          on this service, so you will not be notified - try signing in later.
        </p>
        <button type="button" onClick={onDone} style={link}>
          Back to sign in
        </button>
      </div>
    );
  }

  return (
    <form onSubmit={submit} style={{ display: "grid", gap: "var(--space-2)", maxWidth: 420 }}>
      <label style={label}>
        Handle
        <input
          value={handle}
          onChange={(e) => {
            setHandle(e.target.value);
            setError(null);
          }}
          required
          minLength={2}
          maxLength={32}
          pattern="[A-Za-z0-9][A-Za-z0-9_-]*"
          title="letters, digits, dash and underscore; saved in lowercase"
          style={input}
        />
      </label>
      <span style={hint}>At least 2 characters. Uppercase is accepted; handles are saved in lowercase.</span>
      <label style={label}>
        <span>Display name <span style={{ color: "var(--text-muted)" }}>(optional)</span></span>
        <input value={displayName} onChange={(e) => setDisplayName(e.target.value)} maxLength={96} style={input} />
      </label>
      <label style={label}>
        Password
        <input
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          required
          minLength={12}
          style={input}
        />
        <span style={hint}>At least 12 characters. Length is what resists guessing.</span>
      </label>
      <label style={label}>
        Invite code
        <input value={inviteCode} onChange={(e) => setInviteCode(e.target.value)} required style={input} />
        <span style={hint}>Ask a maintainer. Registration is closed without one.</span>
      </label>

      {error ? <p style={{ margin: 0, fontSize: 13, color: "var(--flex-danger)" }}>{error}</p> : null}

      <div style={{ display: "flex", gap: "var(--space-2)", alignItems: "center" }}>
        <button type="submit" disabled={busy} style={primary}>
          {busy ? "Sending…" : "Request an account"}
        </button>
        <button type="button" onClick={onDone} style={link}>
          Cancel
        </button>
      </div>
    </form>
  );
}

const label: React.CSSProperties = {
  display: "grid",
  gap: 4,
  fontSize: 13,
  color: "var(--text)",
};
const input: React.CSSProperties = {
  padding: "6px 9px",
  fontSize: 14,
  color: "var(--text)",
  background: "var(--surface)",
  border: "1px solid var(--border)",
  borderRadius: "var(--radius-card)",
};
const hint: React.CSSProperties = { fontSize: 11, color: "var(--text-muted)" };
const primary: React.CSSProperties = {
  padding: "6px 14px",
  fontSize: 14,
  cursor: "pointer",
  color: "var(--flex-white)",
  background: "var(--brand)",
  border: "1px solid var(--brand)",
  borderRadius: "var(--radius-card)",
};
const link: React.CSSProperties = {
  padding: "6px 4px",
  fontSize: 13,
  cursor: "pointer",
  color: "var(--text-muted)",
  background: "none",
  border: "none",
};
