"""Build an English offline HTML form for molecule and insight expert review."""

from __future__ import annotations

import argparse
import base64
import csv
import io
import json
from pathlib import Path

from rdkit import Chem
from rdkit.Chem import Draw


ROOT = Path(__file__).resolve().parents[2]
REFERENCE_SOLVENTS = [
    {
        "short_name": "EC", "name": "ethylene carbonate", "smiles": "O=C1OCCO1",
        "formula": "C3H4O3", "homo": -8.474, "lumo": 0.051, "gap": 8.525,
        "dipole": 7.642, "esp_min": -50.485,
        "esp_max": 51.923, "esp_variance": 354.315, "volume": 98.151,
    },
    {
        "short_name": "DMC", "name": "dimethyl carbonate", "smiles": "COC(=O)OC",
        "formula": "C3H6O3", "homo": -8.218, "lumo": 0.184, "gap": 8.403,
        "dipole": 0.370, "esp_min": -37.601,
        "esp_max": 20.917, "esp_variance": 138.631, "volume": 113.055,
    },
    {
        "short_name": "EMC", "name": "ethyl methyl carbonate", "smiles": "CCOC(=O)OC",
        "formula": "C4H8O3", "homo": -8.162, "lumo": 0.232, "gap": 8.394,
        "dipole": 0.494, "esp_min": -37.564,
        "esp_max": 20.183, "esp_variance": 147.752, "volume": 136.366,
    },
]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def image_data(smiles: str) -> str:
    molecule = Chem.MolFromSmiles(smiles)
    if molecule is None:
        raise ValueError(f"invalid SMILES: {smiles}")
    image = Draw.MolToImage(molecule, size=(320, 240))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()


def safe_json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--review-dir", type=Path, default=ROOT / "LLM_Virtual_Screening/results/second_round/expert_review")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    default_output = ROOT / "LLM_Virtual_Screening/.local/expert_review/second_round_expert_review.html"
    review_dir = args.review_dir.resolve()
    output = args.output or default_output
    molecules = read_csv(review_dir / "p4_molecule_review.csv")
    insights = read_csv(review_dir / "insight_blind_pilot.csv")
    images: dict[str, str] = {}
    for row in molecules:
        if row["smiles"] not in images:
            images[row["smiles"]] = image_data(row["smiles"])
    for row in insights:
        if row["smiles"] not in images:
            images[row["smiles"]] = image_data(row["smiles"])
    data = {
        "molecules": molecules,
        "insights": insights,
        "references": REFERENCE_SOLVENTS,
        "images": images,
    }

    html = r'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Second-round Expert Review</title>
<style>
:root{--green:#155e4b;--green2:#2f7d66;--pale:#e8f3ef;--ink:#17342c;--muted:#62756e;--line:#d5e1dd;--edit:#fff4c8;--bg:#f5f8f7;--card:#fff}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.45 Arial,sans-serif}
.top{position:sticky;top:0;z-index:20;background:var(--green);color:#fff;padding:14px 22px;box-shadow:0 2px 10px #0002}.top h1{font-size:20px;margin:0 0 8px}.tools{display:flex;gap:8px;flex-wrap:wrap;align-items:center}.tools button,.tools input,.tools select{border:1px solid #ffffff55;border-radius:7px;padding:8px 11px;font:inherit}.tools button{background:#fff;color:var(--green);cursor:pointer;font-weight:700}.tools button.active{background:#d8efe7}.tools select{background:#fff;color:var(--green);min-width:180px}.tools input{background:#ffffff16;color:#fff;min-width:180px}.tools input::placeholder{color:#ffffffbb}.progress{margin-left:auto;font-weight:700}
.page{max-width:1500px;margin:18px auto;padding:0 18px}.intro,.rubric{background:#fff;border:1px solid var(--line);border-radius:12px;padding:16px;margin-bottom:16px}.intro h2{margin:0 0 7px}.note{color:var(--muted)}
.rubric-grid{display:grid;grid-template-columns:repeat(3,minmax(220px,1fr));gap:10px}.rubric-item{background:var(--pale);border-radius:8px;padding:10px}.rubric-item b{display:block;margin-bottom:4px}.rubric-item span{color:var(--muted);font-size:12px}
.view{display:none}.view.active{display:block}.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}.card{background:var(--card);border:1px solid var(--line);border-radius:12px;overflow:hidden;box-shadow:0 2px 9px #183b2f0a}.card-head{background:var(--pale);padding:10px 13px;display:flex;justify-content:space-between;gap:10px}.card-head h3{margin:0}.card-body{display:grid;grid-template-columns:250px 1fr;gap:14px;padding:13px}.structure{width:240px;height:180px;object-fit:contain;background:#fff;border:1px solid var(--line);border-radius:8px}.meta{font-size:12px;color:var(--muted);word-break:break-all}.dft{display:grid;grid-template-columns:repeat(auto-fit,minmax(90px,1fr));gap:6px;margin:8px 0}.dft div{background:#f4f7f6;border-radius:6px;padding:6px;text-align:center}.dft b{display:block;color:var(--ink)}
.scores{display:grid;grid-template-columns:repeat(3,minmax(120px,1fr));gap:8px}.field{display:grid;gap:4px;font-size:12px;font-weight:700}.field select,.field textarea{width:100%;border:1px solid #c9d7d2;border-radius:6px;background:var(--edit);padding:7px;font:inherit}.field textarea{min-height:66px;resize:vertical}.full{grid-column:1/-1}.insight{white-space:pre-line;background:#f8faf9;border-left:4px solid var(--green2);padding:10px;margin-bottom:10px;font-size:12px}.block{margin-bottom:16px}.block>summary{cursor:pointer;background:var(--green);color:#fff;padding:11px 14px;border-radius:9px;font-weight:700}.block[open]>summary{border-radius:9px 9px 0 0}.block-wrap{background:#fff;border:1px solid var(--line);border-top:0;padding:12px;border-radius:0 0 9px 9px}.block-ref{display:grid;grid-template-columns:240px minmax(0,1fr);gap:16px;margin-bottom:12px}.block-ref>div{min-width:0}.block-ref .meta{overflow-wrap:anywhere}.insight-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}.insight-card{border:1px solid var(--line);border-radius:9px;padding:10px}.insight-card h4{margin:0 0 7px;color:var(--green)}
.facts{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px;margin-bottom:8px}.fact{background:#f8faf9;border:1px solid #e4ece9;border-radius:6px;padding:6px;min-width:0}.fact b{display:block;color:var(--muted);font-size:10px;text-transform:uppercase}.fact span,.fact code{overflow-wrap:anywhere}.fact.wide{grid-column:1/-1}
.reference{background:#fff;border:1px solid var(--line);border-radius:12px;padding:16px;margin-bottom:16px}.reference h2{margin:0 0 5px}.table-wrap{overflow-x:auto;margin-top:10px}.reference table{width:100%;border-collapse:collapse;min-width:1050px}.reference th,.reference td{border:1px solid var(--line);padding:7px;text-align:center;white-space:nowrap}.reference th{background:var(--pale)}.reference td:nth-child(2){text-align:left}.reference code{font-size:11px}
@media(max-width:1000px){.grid,.insight-grid{grid-template-columns:1fr}.rubric-grid{grid-template-columns:1fr 1fr}.progress{width:100%;margin:4px 0 0}.card-body{grid-template-columns:1fr}.structure{margin:auto}}
@media(max-width:600px){.rubric-grid,.scores,.dft{grid-template-columns:1fr 1fr}.page{padding:0 9px}.top{padding:12px}.block-ref{grid-template-columns:1fr}}
@media print{.top{position:static}.tools button{display:none}.view{display:block!important}.card,.block{break-inside:avoid}.page{max-width:none}}
</style>
</head>
<body>
<header class="top"><h1>Second-round Expert Review</h1><div class="tools">
<button data-view="molecules" class="active">Molecule Review</button><button data-view="insights">Insight Review</button>
<select id="reviewer" aria-label="Reviewer code"><option value="">Reviewer code</option><option value="reviewer1">reviewer1</option><option value="reviewer2">reviewer2</option><option value="reviewer3">reviewer3</option><option value="reviewer4">reviewer4</option><option value="reviewer5">reviewer5</option></select>
<button id="exportMol">Export Molecule CSV</button><button id="exportIns">Export Insight CSV</button><button id="snapshot">Export Filled HTML</button><button id="clear">Clear</button><span class="progress" id="progress"></span>
</div></header>
<main class="page"><section id="molecules" class="view active">
<section class="intro"><h2>Molecule Review Instructions</h2><div class="note">Score the molecule itself using the six criteria below. All scores use 1–5: 1 = poor, 3 = adequate, 5 = excellent. For Safety, a higher score means lower safety or side-reaction risk. Pale-yellow fields are editable. Model, Prompt, candidate ID, support count and LLM score are hidden. CAS shows PubChem RN cross-references; “Not available in PubChem” means no public RN was returned, not missing review data.</div></section>
<section class="rubric"><div class="rubric-grid" id="moleculeRubric"></div></section>
<section class="reference"><h2>EC/DMC/EMC Reference Solvents</h2><div class="note">Calculated with the same AutoDFT workflow to provide scale references for the candidate descriptors.</div><div class="table-wrap"><table><thead><tr><th>Solvent</th><th>SMILES</th><th>Formula</th><th>HOMO<br>eV</th><th>LUMO<br>eV</th><th>Gap<br>eV</th><th>Dipole<br>D</th><th>ESP min / max<br>kcal/mol</th><th>ESP variance</th><th>Volume<br>Å³</th></tr></thead><tbody id="referenceRows"></tbody></table></div></section>
<div class="grid" id="moleculeGrid"></div></section>
<section id="insights" class="view">
<section class="intro"><h2>Insight Review Instructions</h2><div class="note">Score the quality of each written explanation, not the molecule itself. Compare the four blinded cards within each block using the six criteria below. All scores use 1–5: 1 = poor, 3 = adequate, 5 = excellent.</div></section>
<section class="rubric"><div class="rubric-grid" id="insightRubric"></div></section>
<div id="insightBlocks"></div></section></main>
<script id="reviewData" type="application/json">__DATA__</script>
<script>
const EMBEDDED_STATE = null;
const DATA=JSON.parse(document.getElementById('reviewData').textContent);const KEY='flex_second_round_review_v1';
const M_FIELDS=[['structure_reasonableness','Structure'],['additive_suitability','Additive fit'],['interface_potential','Interface'],['safety','Safety'],['purchase_synthesis_feasibility','Purchase/synthesis'],['overall_priority','Overall']];
const I_FIELDS=[['evidence_grounding','Evidence grounding'],['candidate_specificity','Candidate specificity'],['mechanistic_coherence','Mechanistic coherence'],['risk_uncertainty_calibration','Risk/uncertainty'],['experimental_actionability','Actionability'],['novelty_hypothesis_value','Novelty/hypothesis']];
const M_RUBRIC=[['Structure','Stable and chemically reasonable; no obvious implausible or excessively reactive group. DFT is supporting context, not sole evidence.'],['Additive fit','Plausible as a low-dose electrolyte additive rather than a bulk solvent or unrelated molecule.'],['Interface','Plausible beneficial SEI/CEI formation or Li-metal interface regulation.'],['Safety','Low toxicity, corrosivity, excessive reactivity and handling risk; higher is safer.'],['Purchase/synthesis','Commercially accessible or realistically synthesizable with acceptable purity, cost and supply.'],['Overall','Integrated scientific value and experimental feasibility for follow-up testing; not a simple arithmetic mean.']];
const I_RUBRIC=[['Evidence grounding','Faithful use of supplied structure/DFT; no invented evidence.'],['Candidate specificity','Specific to this molecule, not boilerplate.'],['Mechanistic coherence','Clear and internally consistent mechanism.'],['Risk/uncertainty','Balanced benefits, risks and missing evidence.'],['Actionability','Supports a realistic validation experiment.'],['Novelty/hypothesis','Original, plausible and testable.']];
let state=EMBEDDED_STATE||JSON.parse(localStorage.getItem(KEY)||'null')||{reviewer:'',molecules:{},insights:{}};
const REVIEWER_CODES=['reviewer1','reviewer2','reviewer3','reviewer4','reviewer5'];
function reviewerCode(value){return REVIEWER_CODES.includes(value)?value:''}
state.reviewer=reviewerCode(state.reviewer);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const options=v=>'<option value="">—</option>'+[1,2,3,4,5].map(x=>`<option ${String(v)===String(x)?'selected':''}>${x}</option>`).join('');
function scoreFields(type,id,fields){const values=state[type][id]||{};return fields.map(([key,label])=>`<label class="field">${label}<select data-type="${type}" data-id="${id}" data-field="${key}" aria-label="${label}">${options(values[key])}</select></label>`).join('')}
function dft(r,showDipole=true){return `<div class="dft"><div><b>${Number(r.dft_HOMO_eV).toFixed(2)}</b>HOMO</div><div><b>${Number(r.dft_LUMO_eV).toFixed(2)}</b>LUMO</div><div><b>${Number(r.dft_gap_eV).toFixed(2)}</b>Gap</div>${showDipole?`<div><b>${Number(r.dft_dipole_moment_debye).toFixed(2)}</b>Dipole</div>`:''}</div>`}
const shown=(value,digits=2)=>value===''||value==null?'—':Number(value).toFixed(digits);
function facts(r){const cidNote=r.pubchem_match_scope==='same_connectivity'?' · connectivity match, stereo unspecified':'';const casNote=r.cas_match_status==='multiple'?' · multiple PubChem RN cross-references':'';return `<div class="facts"><div class="fact"><b>CAS</b><span>${esc(r.cas||'Not available in PubChem')}${casNote}</span></div><div class="fact"><b>PubChem CID</b><span>${esc(r.pubchem_cid||'—')}${cidNote}</span></div><div class="fact wide"><b>SMILES</b><code>${esc(r.smiles)}</code></div><div class="fact"><b>Formula</b><span>${esc(r.formula)}</span></div><div class="fact"><b>MW / Heavy atoms</b><span>${shown(r.mw)} / ${shown(r.n_heavy_atoms,0)}</span></div><div class="fact"><b>F / O / N / S</b><span>${shown(r.n_fluorine,0)} / ${shown(r.n_oxygen,0)} / ${shown(r.n_nitrogen,0)} / ${shown(r.n_sulfur,0)}</span></div><div class="fact"><b>ESP min / max</b><span>${shown(r.dft_esp_min_kcal_mol)} / ${shown(r.dft_esp_max_kcal_mol)}</span></div><div class="fact wide"><b>Dipole / Volume</b><span>${shown(r.dft_dipole_moment_debye)} D / ${shown(r.dft_volume_ang3)} Å³</span></div></div>`}
function renderRubric(id,rubric){document.getElementById(id).innerHTML=rubric.map(([a,b])=>`<div class="rubric-item"><b>${a}</b>${b}<br><span>1 poor · 3 adequate · 5 excellent</span></div>`).join('')}
function renderReferences(){document.getElementById('referenceRows').innerHTML=DATA.references.map(r=>`<tr><td><b>${esc(r.short_name)}</b><br><span>${esc(r.name)}</span></td><td><code>${esc(r.smiles)}</code></td><td>${esc(r.formula)}</td><td>${shown(r.homo,3)}</td><td>${shown(r.lumo,3)}</td><td>${shown(r.gap,3)}</td><td>${shown(r.dipole,3)}</td><td>${shown(r.esp_min,3)} / ${shown(r.esp_max,3)}</td><td>${shown(r.esp_variance,3)}</td><td>${shown(r.volume,3)}</td></tr>`).join('')}
function renderMolecules(){document.getElementById('moleculeGrid').innerHTML=DATA.molecules.map(r=>{const v=state.molecules[r.blind_id]||{};return `<article class="card"><div class="card-head"><h3>${r.blind_id}</h3><b>${esc(r.electrolyte_family)}</b></div><div class="card-body"><div><img class="structure" src="${DATA.images[r.smiles]}" alt="2D structure ${r.blind_id}"></div><div>${facts(r)}${dft(r,false)}<div class="scores">${scoreFields('molecules',r.blind_id,M_FIELDS)}<label class="field">Decision<select data-type="molecules" data-id="${r.blind_id}" data-field="decision"><option value="">—</option>${['accept','reject','uncertain'].map(x=>`<option ${v.decision===x?'selected':''}>${x}</option>`).join('')}</select></label><label class="field full">Comments<textarea data-type="molecules" data-id="${r.blind_id}" data-field="comments">${esc(v.comments||'')}</textarea></label></div></div></div></article>`}).join('')}
function renderInsights(){const groups=DATA.insights.reduce((all,row)=>((all[row.block_id]??=[]).push(row),all),{});document.getElementById('insightBlocks').innerHTML=Object.entries(groups).map(([block,rows],i)=>`<details class="block" ${i===0?'open':''}><summary>${block} · 4 blinded cards</summary><div class="block-wrap"><div class="block-ref"><img class="structure" src="${DATA.images[rows[0].smiles]}" alt="2D structure ${block}"><div><b>${esc(rows[0].formula)} · ${esc(rows[0].electrolyte_family)}</b><div class="meta">${esc(rows[0].smiles)}</div>${dft(rows[0])}</div></div><div class="insight-grid">${rows.map(r=>{const id=`${r.block_id}_${r.card_code}`,v=state.insights[id]||{};return `<article class="insight-card"><h4>Card ${r.card_code}</h4><div class="insight">${esc(r.insight)}</div><div class="scores">${scoreFields('insights',id,I_FIELDS)}<label class="field full">Comments<textarea data-type="insights" data-id="${id}" data-field="comments">${esc(v.comments||'')}</textarea></label></div></article>`}).join('')}</div></div></details>`).join('')}
function save(e){const t=e.target;if(!t.dataset.type)return;state[t.dataset.type][t.dataset.id]??={};state[t.dataset.type][t.dataset.id][t.dataset.field]=t.value;localStorage.setItem(KEY,JSON.stringify(state));progress()}
function progress(){const complete=(obj,fields,decision=false)=>fields.every(([k])=>obj?.[k])&&(!decision||obj?.decision);const m=DATA.molecules.filter(r=>complete(state.molecules[r.blind_id],M_FIELDS,true)).length;const i=DATA.insights.filter(r=>complete(state.insights[`${r.block_id}_${r.card_code}`],I_FIELDS)).length;document.getElementById('progress').textContent=`Molecules ${m}/${DATA.molecules.length} · Insights ${i}/${DATA.insights.length}`}
function csvCell(v){const s=String(v??'');return /[",\n]/.test(s)?`"${s.replaceAll('"','""')}"`:s}function download(name,text,type='text/csv'){const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([text],{type}));a.download=name;a.click();URL.revokeObjectURL(a.href)}
function exportRows(kind){const isM=kind==='molecules',fields=isM?M_FIELDS:I_FIELDS,rows=isM?DATA.molecules:DATA.insights;const ids=isM?['blind_id']:['block_id','card_code'];const header=['reviewer_code',...ids,...fields.map(x=>x[0]),...(isM?['decision']:[]),'comments'];const lines=[header];for(const r of rows){const id=isM?r.blind_id:`${r.block_id}_${r.card_code}`,v=state[kind][id]||{};lines.push([reviewerCode(state.reviewer),...ids.map(k=>r[k]),...fields.map(([k])=>v[k]||''),...(isM?[v.decision||'']:[]),v.comments||''])}download(`second_round_${kind}_scores.csv`,lines.map(r=>r.map(csvCell).join(',')).join('\n'))}
document.addEventListener('input',save);document.getElementById('reviewer').value=state.reviewer||'';document.getElementById('reviewer').addEventListener('input',e=>{state.reviewer=reviewerCode(e.target.value);localStorage.setItem(KEY,JSON.stringify(state))});document.querySelectorAll('[data-view]').forEach(b=>b.onclick=()=>{document.querySelectorAll('[data-view]').forEach(x=>x.classList.toggle('active',x===b));document.querySelectorAll('.view').forEach(x=>x.classList.toggle('active',x.id===b.dataset.view))});document.getElementById('exportMol').onclick=()=>exportRows('molecules');document.getElementById('exportIns').onclick=()=>exportRows('insights');document.getElementById('snapshot').onclick=()=>{state.reviewer=reviewerCode(state.reviewer);const source='<!doctype html>\n'+document.documentElement.outerHTML.replace(/const EMBEDDED_STATE = [^\n]*;/,()=>`const EMBEDDED_STATE = ${JSON.stringify(state).replaceAll('<','\\u003c')};`);download('second_round_review_filled.html',source,'text/html')};document.getElementById('clear').onclick=()=>{if(confirm('Clear all local scores?')){state={reviewer:'',molecules:{},insights:{}};localStorage.removeItem(KEY);location.reload()}};
renderRubric('moleculeRubric',M_RUBRIC);renderRubric('insightRubric',I_RUBRIC);renderReferences();renderMolecules();renderInsights();progress();
</script></body></html>'''.replace("__DATA__", safe_json(data))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(html, encoding="utf-8", newline="\n")
    print(json.dumps({"molecules": len(molecules), "insight_cards": len(insights), "embedded_structures": len(images), "bytes": output.stat().st_size}))


if __name__ == "__main__":
    main()
