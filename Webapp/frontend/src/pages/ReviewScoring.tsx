/*
 * Blinded expert-review scoring. Reviewers only ever see a blind_label and
 * descriptor fields and public registry identifiers, but never the internal
 * analysis id or screening provenance.
 */
import { Fragment, useEffect, useState } from "react";
import type { CSSProperties, FormEvent } from "react";

import {
  ApiError,
  BlindReviewItem,
  ReviewRound,
  ScoreOut,
  ScoreSubmission,
  apiUrl,
  fetchStructure,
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

/* The column names and the questions do not match, and the questions win.
 *
 * These six database columns were named after one reading of the historical
 * criteria; `prepare_first_round_score_imports.py` records the mapping that was
 * settled then. But `oxidative_stability` holds answers to *additive
 * suitability*, which is a different question - a reviewer shown "1 likely to
 * oxidize · 5 stable at high voltage" is being asked something nobody asked them
 * on the form they filled in.
 *
 * Renaming the columns would touch the schema, the first-round rows already
 * loaded, and the by-reviewer endpoint, to fix a label. Renaming the labels costs
 * nothing and makes the stored data mean what it says. Labels follow the review
 * form; columns stay put. Do not "correct" these back. */
const FIELD_LABELS: Record<NumericField, string> = {
  plausibility: "Structure reasonableness",
  oxidative_stability: "Additive suitability",
  interphase_forming: "Interface potential",
  synthetic_accessibility: "Purchase / synthesis feasibility",
  safety_concern: "Safety",
  overall_priority: "Overall priority",
};

/* What the ends of each scale mean. Without this a reviewer cannot tell whether
 * 5 on "Safety" means safe or alarming - and on this form it means safe, which is
 * the opposite of what the word alone suggests.
 *
 * The form states one scale for all six: 1 = poor, 3 = adequate, 5 = excellent. */
const FIELD_HINTS: Record<NumericField, string> = {
  plausibility: "1 poor · 5 excellent — is the structure chemically sound",
  oxidative_stability: "1 poor · 5 excellent — fitness as an electrolyte additive",
  interphase_forming: "1 poor · 5 excellent — likelihood of contributing to the interphase",
  synthetic_accessibility: "1 poor · 5 excellent — can it be bought or made",
  safety_concern: "1 poor · 5 excellent — higher means safer, less side reaction",
  overall_priority: "1 do not test · 5 test first",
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

const navButtonStyle: CSSProperties = {
  border: "1px solid var(--border)",
  borderRadius: "var(--radius)",
  background: "var(--surface)",
  color: "var(--brand)",
  font: "inherit",
  fontSize: 13,
  padding: "4px var(--space-3)",
  cursor: "pointer",
};

const errorTextStyle: CSSProperties = { color: "var(--flex-danger)", fontSize: 13, margin: 0 };

const cardStyle: CSSProperties = {
  gap: "var(--space-4)",
  padding: "var(--space-4)",
  border: "1px solid var(--border)",
  borderRadius: "var(--radius-card)",
  background: "var(--surface)",
};

function ScaleInput({
  field,
  value,
  disabled,
  onPick,
}: {
  field: NumericField;
  value: string;
  disabled: boolean;
  onPick: (next: string) => void;
}) {
  return (
    <div style={{ display: "flex", gap: 4 }}>
      {[1, 2, 3, 4, 5].map((score) => {
        const active = value === String(score);
        return (
          <button
            key={score}
            type="button"
            disabled={disabled}
            aria-pressed={active}
            aria-label={`${FIELD_LABELS[field]} ${score}`}
            // Clicking the active value clears it: the fields are optional, and
            // there was otherwise no way to undo a mis-click.
            onClick={() => onPick(active ? "" : String(score))}
            style={{
              width: 34,
              height: 30,
              border: "1px solid",
              borderColor: active ? "var(--brand)" : "var(--border)",
              borderRadius: "var(--radius)",
              background: active ? "var(--brand)" : "var(--surface)",
              color: active ? "var(--text-on-inverse)" : "var(--text)",
              font: "inherit",
              fontSize: 13,
              cursor: disabled ? "default" : "pointer",
              opacity: disabled ? 0.5 : 1,
            }}
          >
            {score}
          </button>
        );
      })}
    </div>
  );
}

/* Addressed by blind label, never by analysis_id: a URL carrying the id would
 * hand over the identity the payload withholds. */
function blindStructureUrl(round: string, label: string): string {
  return apiUrl(
    `/api/review/rounds/${encodeURIComponent(round)}/items/${encodeURIComponent(label)}/structure.svg`,
  );
}

function Structure({ round, item }: { round: string; item: BlindReviewItem }) {
  const [src, setSrc] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);

  // Fetched rather than pointed at with <img src> because the endpoint needs the
  // Authorization header. The object URL is revoked on cleanup.
  useEffect(() => {
    let live = true;
    let created: string | null = null;
    setSrc(null);
    setFailed(false);
    fetchStructure(blindStructureUrl(round, item.blind_label))
      .then((url) => {
        created = url;
        if (live) setSrc(url);
        else URL.revokeObjectURL(url);
      })
      .catch(() => live && setFailed(true));
    return () => {
      live = false;
      if (created) URL.revokeObjectURL(created);
    };
  }, [round, item.blind_label]);

  if (failed) {
    return (
      <p style={{ margin: 0, fontSize: 13, color: "var(--text-muted)" }}>
        Structure unavailable.
      </p>
    );
  }
  return (
    <img
      src={src ?? undefined}
      alt={`Structure of candidate ${item.blind_label}`}
      width={320}
      height={240}
      style={{
        display: "block",
        border: "1px solid var(--border)",
        borderRadius: "var(--radius)",
        background: "var(--surface)",
      }}
    />
  );
}

function Descriptor({ item }: { item: BlindReviewItem }) {
  const rows: [string, string][] = [
    ["CAS RN", item.cas ?? "Not available in PubChem"],
    ["PubChem CID", item.pubchem_cid != null ? String(item.pubchem_cid) : "—"],
    [
      "PubChem match",
      item.pubchem_match_scope?.replaceAll("_", " ") ?? "—",
    ],
    ["Family", item.electrolyte_family ?? "—"],
    ["Formula", item.formula ?? "—"],
    ["MW", item.mw != null ? item.mw.toFixed(2) : "—"],
    ["Heavy atoms", item.n_heavy_atoms != null ? String(item.n_heavy_atoms) : "—"],
    ["Fluorine count", item.n_fluorine != null ? String(item.n_fluorine) : "—"],
    ["O / N / S", [item.n_oxygen, item.n_nitrogen, item.n_sulfur].map((v) => v ?? "—").join(" / ")],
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
    </div>
  );
}

const REFERENCE_SOLVENTS = [
  ["EC", "−8.474", "0.051", "8.525", "7.642", "−50.485 / 51.923", "98.151"],
  ["DMC", "−8.218", "0.184", "8.403", "0.370", "−37.601 / 20.917", "113.055"],
  ["EMC", "−8.162", "0.232", "8.394", "0.494", "−37.564 / 20.183", "136.366"],
] as const;

function ReferenceSolvents() {
  return (
    <details
      style={{
        gridColumn: "1 / -1",
        minWidth: 0,
        fontSize: 12,
        color: "var(--text-muted)",
      }}
    >
      <summary
        style={{
          cursor: "pointer",
          color: "var(--brand)",
          paddingBlock: "var(--space-1)",
        }}
      >
        EC / DMC / EMC descriptor reference
      </summary>
      <div style={{ maxWidth: "100%", overflowX: "auto", marginTop: "var(--space-2)" }}>
        <table style={{ width: "100%", borderCollapse: "collapse", minWidth: 560 }}>
          <thead><tr>{["Solvent", "HOMO (eV)", "LUMO (eV)", "Gap (eV)", "Dipole (D)", "ESP min/max (kcal/mol)", "Volume (Å³)"].map((v) => <th key={v} scope="col" style={referenceCell}>{v}</th>)}</tr></thead>
          <tbody>{REFERENCE_SOLVENTS.map((row) => <tr key={row[0]}>{row.map((value) => <td key={value} style={referenceCell}>{value}</td>)}</tr>)}</tbody>
        </table>
      </div>
    </details>
  );
}

const referenceCell: CSSProperties = {
  border: "1px solid var(--border)",
  padding: "4px 6px",
  textAlign: "center",
  whiteSpace: "nowrap",
};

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
    <div className="review-card" style={cardStyle}>
      <div style={{ display: "grid", gap: "var(--space-3)" }}>
        <Structure round={round} item={item} />
        <p
          className="mono"
          style={{ margin: 0, fontSize: 12, wordBreak: "break-all", color: "var(--text-muted)" }}
        >
          {item.smiles_canonical}
        </p>
        <Descriptor item={item} />
      </div>
      <form onSubmit={handleSubmit} style={{ display: "grid", gap: "var(--space-3)" }}>
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(2, minmax(0, 1fr))",
            gap: "var(--space-3)",
          }}
        >
          {NUMERIC_FIELDS.map((field) => (
            <div key={field} style={labelStyle}>
              <span>{FIELD_LABELS[field]}</span>
              <ScaleInput
                field={field}
                value={form[field]}
                disabled={readOnly || saving}
                onPick={(next) => updateNumeric(field, next)}
              />
              <span style={{ fontSize: 12, color: "var(--text-muted)" }}>
                {FIELD_HINTS[field]}
              </span>
              {errors[field] ? <p style={errorTextStyle}>{errors[field]}</p> : null}
            </div>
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
      <ReferenceSolvents />
    </div>
  );
}

export default function ReviewScoring() {
  const [rounds, setRounds] = useState<ReviewRound[] | null>(null);
  const [roundsError, setRoundsError] = useState<string | null>(null);
  const [selectedRound, setSelectedRound] = useState<string>("");
  const [items, setItems] = useState<BlindReviewItem[]>([]);
  const [scores, setScores] = useState<Record<string, ScoreOut>>({});
  const [currentLabel, setCurrentLabel] = useState<string | null>(null);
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
    setCurrentLabel(null);
  }, [selectedRound]);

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
  const currentItem = items.find((item) => item.blind_label === currentLabel) ?? items[0] ?? null;
  const currentIndex = currentItem
    ? items.findIndex((item) => item.blind_label === currentItem.blind_label)
    : -1;

  function step(delta: number) {
    const next = items[currentIndex + delta];
    if (next) setCurrentLabel(next.blind_label);
  }

  function jumpToNextUnscored() {
    const ordered = [...items.slice(currentIndex + 1), ...items.slice(0, currentIndex + 1)];
    const next = ordered.find((item) => !scores[item.blind_label]);
    if (next) setCurrentLabel(next.blind_label);
  }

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

      {items.length > 0 ? (
        <div className="review-workspace">
          {/* One card at a time. Stacking twenty eight-field forms made the page
              a very long scroll with no sense of what was left. */}
          <nav
            className="review-item-nav"
            aria-label="Items in this round"
            style={{ display: "flex", flexWrap: "wrap", gap: 4, alignContent: "start" }}
          >
            {items.map((item) => {
              const isScored = Boolean(scores[item.blind_label]);
              const isCurrent = item.blind_label === currentLabel;
              return (
                <button
                  key={item.blind_label}
                  type="button"
                  onClick={() => setCurrentLabel(item.blind_label)}
                  aria-current={isCurrent}
                  style={{
                    width: 54,
                    padding: "2px 0",
                    border: "1px solid",
                    borderColor: isCurrent ? "var(--brand)" : "var(--border)",
                    borderRadius: "var(--radius)",
                    background: isScored ? "var(--flex-green-100)" : "var(--surface)",
                    color: isScored ? "var(--flex-green-900)" : "var(--text-muted)",
                    font: "inherit",
                    fontSize: 12,
                    cursor: "pointer",
                  }}
                >
                  {item.blind_label}
                </button>
              );
            })}
          </nav>

          <div style={{ display: "grid", gap: "var(--space-3)" }}>
            {currentItem ? (
              <ItemCard
                key={`${selectedRound}-${currentItem.blind_label}`}
                round={selectedRound}
                item={currentItem}
                savedScore={scores[currentItem.blind_label]}
                readOnly={readOnly}
                onSaved={handleSaved}
              />
            ) : null}
            <div style={{ display: "flex", gap: "var(--space-2)" }}>
              <button
                type="button"
                onClick={() => step(-1)}
                disabled={currentIndex <= 0}
                style={navButtonStyle}
              >
                Previous
              </button>
              <button
                type="button"
                onClick={() => step(1)}
                disabled={currentIndex >= items.length - 1}
                style={navButtonStyle}
              >
                Next
              </button>
              <button
                type="button"
                onClick={jumpToNextUnscored}
                disabled={scoredCount === items.length}
                style={{ ...navButtonStyle, marginLeft: "auto" }}
              >
                Next unscored
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
