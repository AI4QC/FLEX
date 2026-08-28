/*
 * Ruling on account requests.
 *
 * Pending requests come first and oldest first, because the failure this page
 * exists to prevent is not a wrong decision - it is a request nobody ever looks
 * at, while someone waits for access they were promised.
 */

import { useCallback, useEffect, useState } from "react";

import { Account, ApiError, listAccounts, ruleOnAccount } from "../api";

const TONE: Record<string, string> = {
  pending: "var(--flex-warn)",
  active: "var(--flex-ok)",
  rejected: "var(--text-muted)",
  disabled: "var(--flex-danger)",
};

function waitingDays(iso: string): number {
  return Math.floor((Date.now() - new Date(iso).getTime()) / 86_400_000);
}

export default function AccountsPage({ me }: { me: string }) {
  const [accounts, setAccounts] = useState<Account[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(() => {
    listAccounts()
      .then(setAccounts)
      .catch((cause) =>
        setError(cause instanceof ApiError ? cause.message : "Could not load accounts."),
      );
  }, []);

  useEffect(load, [load]);

  async function rule(
    handle: string,
    decision: "approve" | "reject" | "disable" | "promote" | "demote",
  ) {
    setBusy(handle);
    setError(null);
    try {
      await ruleOnAccount(handle, decision);
      load();
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "Could not apply the decision.");
    } finally {
      setBusy(null);
    }
  }

  if (error && accounts === null) return <p style={{ color: "var(--flex-danger)" }}>{error}</p>;
  if (accounts === null) return <p style={{ color: "var(--text-muted)" }}>Loading accounts…</p>;

  const pending = accounts.filter((a) => a.status === "pending").length;

  return (
    <section style={{ display: "grid", gap: "var(--space-3)" }}>
      <div>
        <h3 style={{ fontSize: 15, fontWeight: 500, margin: "0 0 var(--space-1)" }}>
          Accounts{pending ? ` — ${pending} waiting` : ""}
        </h3>
        <p style={{ margin: 0, fontSize: 13, color: "var(--text-muted)" }}>
          Registering records a request; it cannot sign in until it is approved here.
          Rejecting is a decision and sticks — the same handle cannot clear it by
          applying again. Disabling is for an account that was approved and has
          scores attached, so the record says suspended rather than never admitted.
          Promoting an active reviewer makes them an admin, so a second or third one
          does not need a shell on the server. Nobody may act on their own account,
          which is also what keeps the last admin from being removed.
        </p>
      </div>

      {error ? <p style={{ margin: 0, fontSize: 13, color: "var(--flex-danger)" }}>{error}</p> : null}

      <table style={{ borderCollapse: "collapse", fontSize: 13, width: "100%" }}>
        <thead>
          <tr style={{ textAlign: "left", color: "var(--text-muted)" }}>
            <th style={cell}>Handle</th>
            <th style={cell}>Name</th>
            <th style={cell}>Role</th>
            <th style={cell}>Status</th>
            <th style={cell}>Requested</th>
            <th style={cell}>Decided</th>
            <th style={cell} />
          </tr>
        </thead>
        <tbody>
          {accounts.map((a) => {
            const self = a.handle === me;
            return (
              <tr key={a.handle} style={{ borderTop: "1px solid var(--border)" }}>
                <td style={{ ...cell, color: "var(--text)" }}>
                  {a.handle}
                  {self ? <span style={{ color: "var(--text-muted)" }}> · you</span> : null}
                </td>
                <td style={{ ...cell, color: "var(--text-muted)" }}>{a.display_name ?? "—"}</td>
                <td style={{ ...cell, color: "var(--text-muted)" }}>{a.role}</td>
                <td style={{ ...cell, color: TONE[a.status] ?? "var(--text)" }}>{a.status}</td>
                <td style={{ ...cell, color: "var(--text-muted)" }}>
                  {a.status === "pending" ? `${waitingDays(a.created_at)}d ago` : "—"}
                </td>
                <td style={{ ...cell, color: "var(--text-muted)" }}>
                  {a.decided_by ? `${a.decided_by}` : "—"}
                </td>
                <td style={{ ...cell, textAlign: "right" }}>
                  {/* Ruling on yourself can lock the last admin out, so the server
                      refuses it and the buttons do not offer it. */}
                  {self ? null : (
                    <span style={{ display: "inline-flex", gap: 6 }}>
                      {(a.status === "pending" || a.status === "disabled") && (
                        <button type="button" disabled={busy === a.handle} onClick={() => rule(a.handle, "approve")} style={action}>
                          {a.status === "disabled" ? "Restore" : "Approve"}
                        </button>
                      )}
                      {a.status === "pending" && (
                        <button type="button" disabled={busy === a.handle} onClick={() => rule(a.handle, "reject")} style={action}>
                          Reject
                        </button>
                      )}
                      {a.status === "active" && a.role === "reviewer" && (
                        <button type="button" disabled={busy === a.handle} onClick={() => rule(a.handle, "promote")} style={action}>
                          Make admin
                        </button>
                      )}
                      {a.status === "active" && a.role === "admin" && (
                        <button type="button" disabled={busy === a.handle} onClick={() => rule(a.handle, "demote")} style={action}>
                          Make reviewer
                        </button>
                      )}
                      {a.status === "active" && (
                        <button type="button" disabled={busy === a.handle} onClick={() => rule(a.handle, "disable")} style={action}>
                          Disable
                        </button>
                      )}
                    </span>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </section>
  );
}

const cell: React.CSSProperties = { padding: "6px 10px 6px 0", verticalAlign: "top" };
const action: React.CSSProperties = {
  padding: "2px 9px",
  fontSize: 12,
  cursor: "pointer",
  color: "var(--text)",
  background: "var(--surface)",
  border: "1px solid var(--border)",
  borderRadius: 999,
};
