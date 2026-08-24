/*
 * Blinded expert-review scoring. Reviewers only ever see a blind_label and
 * descriptor fields (family, MW, fluorine count, DFT) - never a molecule
 * identity - so there is nothing here to look up by id.
 */
import { Fragment, useEffect, useState } from "react";
import type { CSSProperties, FormEvent } from "react";

import {
  ApiError,
  BlindReviewItem,
  ReviewRound,
  ScoreOut,
  ScoreSubmission,
  listMyScores,
  listRoundItems,
  listRounds,
  submitScore,
} from "../api";

const NUMERIC_FIELDS = [
  "plausibility",
  "oxidative_stability",
  "interphase_forming",
  "synthetic_accessibility",
  "safety_concern",
  "overall_priority",
] as const;
type NumericField = (typeof NUMERIC_FIELDS)[number];

const FIELD_LABELS: Record<NumericField, string> = {
  plausibility: "Plausibility",
  oxidative_stability: "Oxidative stability",
  interphase_forming: "Interphase forming",
  synthetic_accessibility: "Synthetic accessibility",
  safety_concern: "Safety concern",
  overall_priority: "Overall priority",
};

const DECISIONS = ["accept", "reject", "uncertain"] as const;
type Decision = (typeof DECISIONS)[number];

interface FormState {
  plausibility: string;
  oxidative_stability: string;
  interphase_forming: string;
  synthetic_accessibility: string;
  safety_concern: string;
  overall_priority: string;
  decision: Decision | "";
  notes: string;
}

type FieldErrors = Partial<Record<NumericField | "decision", string>>;

const EMPTY_FORM: FormState = {
  plausibility: "",
  oxidative_stability: "",
  interphase_forming: "",
  synthetic_accessibility: "",
  safety_concern: "",
  overall_priority: "",
  decision: "",
  notes: "",
};

function scoreToForm(score: ScoreOut | undefined): FormState {
  if (!score) return { ...EMPTY_FORM };
  return {
    plausibility: score.plausibility != null ? String(score.plausibility) : "",
    oxidative_stability:
      score.oxidative_stability != null ? String(score.oxidative_stability) : "",
    interphase_forming:
      score.interphase_forming != null ? String(score.interphase_forming) : "",
    synthetic_accessibility:
      score.synthetic_accessibility != null ? String(score.synthetic_accessibility) : "",
    safety_concern: score.safety_concern != null ? String(score.safety_concern) : "",
    overall_priority: score.overall_priority != null ? String(score.overall_priority) : "",
    decision: DECISIONS.includes(score.decision as Decision) ? (score.decision as Decision) : "",
    notes: score.notes ?? "",
  };
}

function parseField(raw: string): number | null {
  const trimmed = raw.trim();
  return trimmed === "" ? null : Number(trimmed);
}

function validate(form: FormState): FieldErrors {
  const errors: FieldErrors = {};
  for (const field of NUMERIC_FIELDS) {
    const raw = form[field].trim();
    if (raw === "") continue;
    const value = Number(raw);
    if (!Number.isInteger(value) || value < 1 || value > 5) {
      errors[field] = "Enter an integer 1–5.";
    }
  }
  if (!form.decision) {
    errors.decision = "Choose accept, reject, or uncertain.";
  }
  return errors;
}

const labelStyle: CSSProperties = { display: "grid", gap: "var(--space-1)", fontSize: 14 };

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

const errorTextStyle: CSSProperties = { color: "var(--flex-danger)", fontSize: 13, margin: 0 };

const cardStyle: CSSProperties = {
  display: "grid",
  gridTemplateColumns: "minmax(200px, 1fr) minmax(260px, 1.4fr)",
  gap: "var(--space-4)",
  padding: "var(--space-4)",
  border: "1px solid var(--border)",
  borderRadius: "var(--radius-card)",
  background: "var(--surface)",
};

function Descriptor({ item }: { item: BlindReviewItem }) {
  const rows: [string, string][] = [
    ["Family", item.electrolyte_family ?? "—"],
    ["MW", item.mw != null ? item.mw.toFixed(2) : "—"],
    ["Fluorine count", item.n_fluorine != null ? String(item.n_fluorine) : "—"],
  ];
  if (item.dft) {
    const dft = item.dft;
    const dftRows: [string, number | null][] = [
      ["HOMO (eV)", dft.homo_ev],
      ["LUMO (eV)", dft.lumo_ev],
      ["Gap (eV)", dft.gap_ev],
      ["Dipole (D)", dft.dipole_debye],
      ["ESP min (kcal/mol)", dft.esp_min_kcal_mol],
      ["ESP max (kcal/mol)", dft.esp_max_kcal_mol],
      ["ESP variance", dft.esp_variance],
      ["Volume (Å³)", dft.volume_ang3],
    ];
    for (const [label, value] of dftRows) {
      if (value != null) rows.push([label, value.toFixed(3)]);
    }
    if (dft.dft_status) rows.push(["DFT status", dft.dft_status]);
  }
  return (
    <div>
      <p style={{ margin: "0 0 var(--space-2)", fontWeight: 500 }}>{item.blind_label}</p>
      <dl
        style={{
          margin: 0,
          display: "grid",
          gridTemplateColumns: "auto 1fr",
          columnGap: "var(--space-3)",
          rowGap: "var(--space-1)",
          fontSize: 14,
        }}
      >
        {rows.map(([label, value]) => (
          <Fragment key={label}>
            <dt style={{ color: "var(--text-muted)" }}>{label}</dt>
            <dd style={{ margin: 0 }}>{value}</dd>
          </Fragment>
        ))}
      </dl>
      {item.nominated_by ? (
        <p style={{ margin: "var(--space-2) 0 0", fontSize: 13, color: "var(--text-muted)" }}>
          Nominated by {item.nominated_by}
        </p>
      ) : null}
    </div>
  );
}

function ItemCard({
  round,
  item,
  savedScore,
  readOnly,
  onSaved,
}: {
  round: string;
  item: BlindReviewItem;
  savedScore: ScoreOut | undefined;
  readOnly: boolean;
  onSaved: (score: ScoreOut) => void;
}) {
  const [form, setForm] = useState<FormState>(() => scoreToForm(savedScore));
  const [errors, setErrors] = useState<FieldErrors>({});
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);

  function updateNumeric(field: NumericField, value: string) {
    setForm((prev) => ({ ...prev, [field]: value }));
    setErrors((prev) => {
      if (!(field in prev)) return prev;
      const next = { ...prev };
      delete next[field];
      return next;
    });
  }

  function updateDecision(value: string) {
    setForm((prev) => ({ ...prev, decision: value as Decision | "" }));
    setErrors((prev) => {
      if (!prev.decision) return prev;
      const next = { ...prev };
      delete next.decision;
      return next;
    });
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (readOnly) return;
    const nextErrors = validate(form);
    setErrors(nextErrors);
    if (Object.keys(nextErrors).length > 0) return;

    setSaving(true);
    setSaveError(null);
    const payload: ScoreSubmission = {
      blind_label: item.blind_label,
      decision: form.decision as Decision,
      notes: form.notes.trim() ? form.notes.trim() : null,
      plausibility: parseField(form.plausibility),
      oxidative_stability: parseField(form.oxidative_stability),
      interphase_forming: parseField(form.interphase_forming),
      synthetic_accessibility: parseField(form.synthetic_accessibility),
      safety_concern: parseField(form.safety_concern),
      overall_priority: parseField(form.overall_priority),
    };
    try {
      const saved = await submitScore(round, payload);
      onSaved(saved);
    } catch (cause) {
      setSaveError(
        cause instanceof ApiError
          ? cause.message
          : "Could not save. Your entries are kept - try again.",
      );
    } finally {
      setSaving(false);
    }
  }

  return (
    <div style={cardStyle}>
      <Descriptor item={item} />
      <form onSubmit={handleSubmit} style={{ display: "grid", gap: "var(--space-3)" }}>
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(2, minmax(0, 1fr))",
            gap: "var(--space-3)",
          }}
        >
          {NUMERIC_FIELDS.map((field) => (
            <label key={field} style={labelStyle}>
              {FIELD_LABELS[field]}
              <input
                type="text"
                inputMode="numeric"
                value={form[field]}
                disabled={readOnly || saving}
                onChange={(event) => updateNumeric(field, event.target.value)}
                style={inputStyle}
              />
              {errors[field] ? <p style={errorTextStyle}>{errors[field]}</p> : null}
            </label>
          ))}
        </div>

        <label style={labelStyle}>
          Decision
          <select
            value={form.decision}
            disabled={readOnly || saving}
            onChange={(event) => updateDecision(event.target.value)}
            style={inputStyle}
          >
            <option value="">Select…</option>
            {DECISIONS.map((decision) => (
              <option key={decision} value={decision}>
                {decision}
              </option>
            ))}
          </select>
          {errors.decision ? <p style={errorTextStyle}>{errors.decision}</p> : null}
        </label>

        <label style={labelStyle}>
          Notes
          <textarea
            value={form.notes}
            disabled={readOnly || saving}
            onChange={(event) => setForm((prev) => ({ ...prev, notes: event.target.value }))}
            rows={2}
            style={{ ...inputStyle, resize: "vertical" }}
          />
        </label>

        <div style={{ display: "flex", alignItems: "center", gap: "var(--space-3)" }}>
          <button type="submit" disabled={readOnly || saving} style={buttonStyle}>
            {saving ? "Saving…" : savedScore ? "Update score" : "Save score"}
          </button>
          <span style={{ fontSize: 13, color: "var(--text-muted)" }}>
            {savedScore ? `Scored · ${new Date(savedScore.submitted_at).toLocaleString()}` : "Not scored"}
          </span>
        </div>
        {saveError ? <p style={errorTextStyle}>{saveError}</p> : null}
      </form>
    </div>
  );
}

export default function ReviewScoring() {
  const [rounds, setRounds] = useState<ReviewRound[] | null>(null);
  const [roundsError, setRoundsError] = useState<string | null>(null);
  const [selectedRound, setSelectedRound] = useState<string>("");
  const [items, setItems] = useState<BlindReviewItem[]>([]);
  const [scores, setScores] = useState<Record<string, ScoreOut>>({});
  const [loadingItems, setLoadingItems] = useState(false);
  const [itemsError, setItemsError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    listRounds()
      .then((next) => {
        if (!live) return;
        setRounds(next);
        if (next.length > 0) setSelectedRound(next[0].name);
      })
      .catch((cause) => {
        if (live) setRoundsError(cause instanceof ApiError ? cause.message : "Could not load rounds.");
      });
    return () => {
      live = false;
    };
  }, []);

  useEffect(() => {
    if (!selectedRound) return;
    let live = true;
    setLoadingItems(true);
    setItemsError(null);
    Promise.all([listRoundItems(selectedRound), listMyScores(selectedRound)])
      .then(([nextItems, nextScores]) => {
        if (!live) return;
        setItems(nextItems);
        setScores(Object.fromEntries(nextScores.map((score) => [score.blind_label, score])));
      })
      .catch((cause) => {
        if (live) setItemsError(cause instanceof ApiError ? cause.message : "Could not load items.");
      })
      .finally(() => {
        if (live) setLoadingItems(false);
      });
    return () => {
      live = false;
    };
  }, [selectedRound]);

  if (roundsError) return <p style={errorTextStyle}>{roundsError}</p>;
  if (!rounds) return <p style={{ color: "var(--text-muted)" }}>Loading rounds…</p>;
  if (rounds.length === 0) return <p style={{ color: "var(--text-muted)" }}>No review rounds yet.</p>;

  const round = rounds.find((entry) => entry.name === selectedRound) ?? null;
  const readOnly = round ? !round.is_open : false;
  const scoredCount = items.filter((item) => scores[item.blind_label]).length;

  function handleSaved(score: ScoreOut) {
    setScores((prev) => ({ ...prev, [score.blind_label]: score }));
  }

  return (
    <div style={{ display: "grid", gap: "var(--space-5)" }}>
      <section
        style={{ display: "flex", alignItems: "center", gap: "var(--space-4)", flexWrap: "wrap" }}
      >
        <label style={labelStyle}>
          Round
          <select
            value={selectedRound}
            onChange={(event) => setSelectedRound(event.target.value)}
            style={inputStyle}
          >
            {rounds.map((entry) => (
              <option key={entry.name} value={entry.name}>
                {entry.name}
                {entry.is_open ? "" : " (closed)"}
              </option>
            ))}
          </select>
        </label>
        {!loadingItems ? (
          <p style={{ margin: 0, color: "var(--text-muted)" }}>
            {scoredCount} of {items.length} scored
          </p>
        ) : null}
      </section>

      {readOnly ? (
        <p
          style={{
            margin: 0,
            padding: "var(--space-3)",
            background: "var(--surface-sunken)",
            borderRadius: "var(--radius)",
            color: "var(--text-muted)",
          }}
        >
          This round is closed, so scores are read-only.
        </p>
      ) : null}

      {itemsError ? <p style={errorTextStyle}>{itemsError}</p> : null}
      {loadingItems ? <p style={{ color: "var(--text-muted)" }}>Loading items…</p> : null}

      {!loadingItems && items.length === 0 && !itemsError ? (
        <p style={{ color: "var(--text-muted)" }}>No items in this round.</p>
      ) : null}

      <div style={{ display: "grid", gap: "var(--space-4)" }}>
        {items.map((item) => (
          <ItemCard
            key={`${selectedRound}-${item.blind_label}`}
            round={selectedRound}
            item={item}
            savedScore={scores[item.blind_label]}
            readOnly={readOnly}
            onSaved={handleSaved}
          />
        ))}
      </div>
    </div>
  );
}
