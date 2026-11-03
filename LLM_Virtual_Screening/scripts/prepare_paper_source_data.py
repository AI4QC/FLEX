"""Export existing paper-selected source records, without research recalculation.

Usage: python prepare_paper_source_data.py --repository REPO --figures FIGURE_ROOT
The figure workspace is a read-only input. XLSX authoring is performed separately
by build_paper_source_data.mjs from the exported panel CSVs and workbook_spec.json.
The three gzip traces remain external HF assets. Maintained experimental README,
raw/HF manifests and provenance metadata are not overwritten by this generator.
"""
from __future__ import annotations
import argparse
import csv
import gzip
import hashlib
import io
import json
import re
from pathlib import Path
import numpy as np
import pandas as pd


TRACE_FILENAMES={'floating.csv.gz','li_cu.csv.gz','li_li.csv.gz'}


def partition_exports(exports,hf_rows):
    """Keep Git records separate from the approved, independently maintained HF declaration."""
    declarations={r['filename']:r for r in hf_rows}
    if len(hf_rows)!=3 or set(declarations)!=TRACE_FILENAMES:
        raise ValueError('hf_manifest.csv must declare exactly the three selected gzip traces')
    local=[];external=[]
    for record in exports:
        name=Path(record['path']).name
        if name not in TRACE_FILENAMES:
            local.append(record)
            continue
        declaration=declarations[name]
        if declaration['repository_path']!='LLM_Virtual_Screening/'+record['path'] or declaration['sha256']!=record['sha256']:
            raise ValueError(f'Generated trace disagrees with the approved HF declaration: {name}')
        if 'bytes' in record and record['bytes']!=int(declaration['bytes']):
            raise ValueError(f'Generated trace size disagrees with the approved HF declaration: {name}')
        external.append({**record,'bytes':int(declaration['bytes']),'distribution':'huggingface',
                         'asset_manifest':'data/experimental/hf_manifest.csv'})
    if len(external)!=3:
        raise ValueError('All three generated gzip traces must remain declared external assets')
    return local,external


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--repository', type=Path, required=True)
    ap.add_argument('--figures', type=Path)
    ap.add_argument('--canonical', type=Path)
    a = ap.parse_args()
    if a.figures is None or a.canonical is None:
        ap.error('--figures and --canonical are required')
    repo, fig, canon = a.repository.resolve(), a.figures.resolve(), a.canonical.resolve()
    manuscript=fig.parent/'\u8bba\u6587/ML4Electrolytes'
    base = repo/'LLM_Virtual_Screening'
    out = base/'data/source_data'
    exp = base/'data/experimental'
    with (exp/'hf_manifest.csv').open(encoding='utf-8-sig',newline='') as f:
        hf_rows=list(csv.DictReader(f))
    if len(hf_rows)!=3 or {r.get('filename') for r in hf_rows}!=TRACE_FILENAMES:
        raise ValueError('The approved three-asset hf_manifest.csv is required before refreshing source exports')
    previous_manifest=json.loads((out/'manifest.json').read_text(encoding='utf-8')) if (out/'manifest.json').exists() else {}
    panels = out/'panels'
    panels.mkdir(parents=True, exist_ok=True)
    (exp/'traces').mkdir(parents=True, exist_ok=True)
    fd = fig/'work/F4/data'
    c3 = canon/'.local/validation_hpc/v43/explainability/roundtable/official_v2/C3'
    sources = {}
    spec = {}
    exports = []
    records = {}

    def digest(p):
        return hashlib.sha256(p.read_bytes()).hexdigest()

    def source(p):
        p = Path(p)
        if p.is_relative_to(fig):
            ident = 'paper_figures/'+p.relative_to(fig).as_posix()
        elif p.is_relative_to(manuscript):
            ident = 'manuscript/'+p.relative_to(manuscript).as_posix()
        elif p.is_relative_to(c3):
            ident = 'committee_evidence/C3/'+p.relative_to(c3).as_posix()
        elif p.is_relative_to(canon):
            ident = p.relative_to(canon).as_posix()
        else:
            raise ValueError(f'Unrecognized source root: {p.name}')
        sources[ident] = {'source_id':ident, 'sha256':digest(p), 'bytes':p.stat().st_size}
        return ident

    def read(p):
        source(p)
        return pd.read_csv(p, float_precision='round_trip')

    def write(df, p):
        p.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(p, index=False, encoding='utf-8', lineterminator='\n')
        exports.append({'path':p.relative_to(base).as_posix(), 'rows':len(df), 'columns':len(df.columns), 'sha256':digest(p)})

    def section(name, df, inputs, note='', formulas=None):
        path = panels/(name+'.csv')
        write(df, path)
        # Preserve Python's round-trip floats rather than pandas JSON rounding.
        records[name] = [[None if pd.isna(v) else (v.item() if isinstance(v,np.generic) else v)
                          for v in row] for row in df.itertuples(index=False,name=None)]
        types=[]
        for col in range(len(df.columns)):
            v=next((r[col] for r in records[name] if r[col] is not None),None)
            types.append('boolean' if isinstance(v,bool) else ('number' if isinstance(v,(int,float)) else 'string'))
        return {'name':name, 'csv':path.relative_to(out).as_posix(), 'rows':len(df), 'columns':list(df.columns),
                'types':types,'sources':[source(p) for p in inputs], 'note':note, 'formulas':formulas or []}

    def panel(n, letter, title, sections, note=''):
        spec.setdefault('Figure'+str(n), []).append({'sheet':'Fig'+str(n)+letter, 'title':title,
                'note':note, 'sections':sections})

    def scheme(n, title, text, df=None, inputs=None):
        ppt = fig/f'work/F{n}/Figure{n}.pptx'
        index = fig/f'work/F{n}/panels/index.csv'
        source(ppt); source(index)
        sect = [section(f'F{n}_a_schematic', pd.DataFrame([{'content_type':'Schematic', 'description':text,
                'numerical_measurements':'Not applicable'}]), [ppt,index])]
        if df is not None:
            sect.append(section(f'F{n}_a_identities',df,inputs or []))
        panel(n,'a',title,sect)

    identities_path = fd/'identities.json'
    source(identities_path)
    identities = pd.DataFrame(json.loads(identities_path.read_text(encoding='utf-8')))
    identities.loc[identities.candidate=='R2-027','name'] = 'Tetrafluorosuccinic anhydride'
    idcols = ['candidate','project_id','smiles','name','name_basis','cas_recorded','cas_user_stated','pubchem_cid','cas_status','notes']
    ids = identities[idcols].rename(columns={'candidate':'additive_id','project_id':'candidate_id','smiles':'SMILES','name':'chemical_name'})
    ids = pd.concat([pd.DataFrame([{'additive_id':'BE','chemical_name':'Base electrolyte','name_basis':'Reference without additive'}]),ids],ignore_index=True)
    write(ids,exp/'identities.csv')
    scheme(2,'Representation and expansion workflow','Literature mining, structure curation, representation comparison and staged expansion; illustrations are schematic.')
    for letter, method, dirname in [('b','ecfp','ecfp'),('c','gnn','gnn'),('d','smiles_transformer','st')]:
        p=canon/f'Molecular_Space_Definition/outputs/space_analysis/current_822/data/{dirname}/{method}_projection.csv'
        data=read(p)[['analysis_id','smiles_canonical','x','y','cluster_label','cluster_confidence']]
        data=data.rename(columns={'smiles_canonical':'SMILES','x':'UMAP_1','y':'UMAP_2'})
        assert len(data)==822
        panel(2,letter,{'b':'ECFP projection','c':'GROVER projection','d':'SMILES Transformer projection'}[letter],
              [section(f'F2_{letter}_projection',data,[p],'Coordinates are preserved. Each representation has its own cluster assignments and colour mapping.')])
    rp=fig/'source/data/tables/representation.csv'
    rep=read(rp)
    rep['source']=rep['source'].map(lambda s:'Accepted printed value (three decimals)' if 'printed' in s else 'method_quality_summary.csv')
    rep['normalized_metric']=np.nan
    rep['reconstructed_overall_score']=np.nan
    formulas=[]
    for i,r in rep.iterrows():
        ix=rep.index[rep.metric==r.metric].tolist()
        rg=f'C{{r{ix[0]}}}:C{{r{ix[-1]}}}'
        expr=f'(C{{r{i}}}-MIN({rg}))/(MAX({rg})-MIN({rg}))'
        if r.metric=='largest_cluster_fraction':expr='1-('+expr+')'
        formulas.append({'row':int(i),'col':4,'formula':'='+expr})
    for method in ['ecfp','gnn','smiles_transformer']:
        ix=rep.index[rep.method==method].tolist()
        formulas.append({'row':int(ix[0]),'col':5,'formula':'=AVERAGE('+','.join(f'E{{r{i}}}' for i in ix)+')'})
    panel(2,'e','Representation quality comparison',[section('F2_e_direct_metrics',rep,[rp],
          'Five direct metrics, three representations. Trustworthiness retains accepted printed precision. Largest-cluster fraction has the negative benefit direction.',formulas)],
          'The original full-precision overall-score table is unavailable. Transparent min-max and equal-weight formulas reconstruct the caption-defined comparison; they are not certified exact original plotted scores.')
    ep=canon/'Molecular_Space_Generation/outputs/staged_generation_20k_current822/figures/stage_10_fixed_reference_evolution/fixed_reference_stage_points.csv'
    growth=read(ep)[['analysis_id','smiles_canonical','x','y','cluster_label','molecule_stage']].rename(columns={'smiles_canonical':'SMILES','x':'UMAP_1','y':'UMAP_2'})
    panel(2,'f','Fixed-reference expanded molecular space',[section('F2_f_expanded_space',growth,[ep],
          'Preserved final fixed-reference coordinates and entry stages; no embedding or clustering is rerun.')])

    condp=fd/'conditions.csv'; endp=fd/'endpoints.csv'; scorep=fd/'scores.csv'; cycpath=fd/'cycling.csv'
    cond=read(condp); endpoints=read(endp); scores=read(scorep); cycling=read(cycpath)
    public_end=endpoints.drop(columns=['source']).rename(columns={'candidate':'additive_id','concentration':'concentration_wt_pct','metric':'endpoint','value':'endpoint_value'})
    public_end['unit']=public_end.endpoint.map({'ce_pct':'percent','delta_ce_pp':'percentage points','retention80_pct':'percent','retention100_pct':'percent','C80_cycle':'cycle','float49_uA':'uA','polar05_mV':'mV'})
    write(public_end,exp/'endpoints.csv')
    write(cond.rename(columns={'candidate':'additive_id','concentration':'concentration_wt_pct'}),exp/'conditions.csv')
    write(scores.rename(columns={'candidate':'additive_id'}),exp/'scores.csv')
    normp=fd/'normalized.csv'; norm=read(normp)
    write(norm,exp/'normalized.csv')
    sensitivityp=fd/'sensitivity.csv'; sensitivity=read(sensitivityp)
    write(sensitivity,exp/'sensitivity.csv')
    scheme(3,'Feedback-guided screening workflow','Pilot screening, review and selected experiments followed by P1-P4 screening and review of the P4 pool.')
    b=cond[cond.candidate.isin(['B031','B034','B016'])][['candidate','concentration','ce_pct','delta_ce_pp']].rename(columns={'concentration':'concentration_wt_pct'})
    b['BE_CE_pct']=85.16
    panel(3,'b','Pilot Coulombic efficiency',[section('F3_b_CE',b,[condp],'CE differences are percentage points from common BE CE = 85.16%; equivalence interval includes -0.5 and +0.5 pp.')])
    retp=fig/'work/F3/panels/source/retention.csv'; ret=read(retp).drop(columns=['source_sheet'])
    panel(3,'c','Pilot full-cell capacity retention',[section('F3_c_retention',ret,[retp],'Retention relative to cycle 3; 4.7 V, 1C, 28 degrees C. BE and 3 wt% additive.')])
    ratingp=fig/'source/data/ratings/summary.csv'; ratings=read(ratingp)
    ratings=ratings[(ratings.reviewer_type=='Combined') & (ratings.subset=='matched')].drop(columns=['reviewer_type','subset'])
    ratings['evaluator_1']='Expert1'
    ratings['evaluator_2']='Expert2'
    panel(3,'d','Explanation ratings',[section('F3_d_ratings',ratings,[ratingp],'Equal-weight Expert1 and Expert2 evaluations, then mean over five matched blocks. Public evaluator labels follow the authors\' confirmed naming; source values and hashes are preserved. P4 explicitly requested hypotheses.')])
    reviewp=fig/'source/data/tables/scores.csv'; review=read(reviewp)
    spacep=fig/'source/data/tables/space.csv'; space=read(spacep)
    assert review.groupby('round').size().tolist()==[75,74]
    for letter,rnd in [('e','Round 1'),('f','Round 2')]:
        r=review[review['round']==rnd][['candidate_id','blind_id','smiles','x','y','rank','practical_score']].copy()
        r['top20_by_practical_score']=r['rank']<=20
        r=r.rename(columns={'smiles':'SMILES','x':'UMAP_1','y':'UMAP_2'})
        panel(3,letter,'Pilot review pool' if letter=='e' else 'Feedback-guided P4 review pool',[
              section(f'F3_{letter}_review_pool',r,[reviewp]),
              section(f'F3_{letter}_density_reference',space.rename(columns={'x':'UMAP_1','y':'UMAP_2'}),[spacep],
                      'Fixed source coordinates underlying the reference density. Contour interpolation is a figure-layout operation.')])
    g=review[['round','candidate_id','blind_id','mean_overall_priority']].copy()
    panel(3,'g','Expert testing-priority scores',[section('F3_g_priority',g,[reviewp],
          'Each point is the average of five experts for one molecule. The 75 pilot and 74 feedback-guided records include 24 shared molecular identities.')])
    scheme(4,'Additives and electrochemical assays','Nine additives and four assays. Molecular and cell illustrations are schematic.',ids,[identities_path])
    ce=cond[['candidate','concentration','ce_pct','delta_ce_pp']].rename(columns={'concentration':'concentration_wt_pct'})
    assert (ce.candidate=='BE').sum()==1
    panel(4,'b','Concentration-resolved Coulombic efficiency',[section('F4_b_CE',ce,[condp,endp],'Common BE CE = 85.16%; difference in percentage points; inclusive +/-0.5 pp equivalence interval.')])
    cy=cycling.copy()
    cy['observable']=np.where(cy['unit'].str.contains('\u5bb9\u91cf'),'discharge_capacity','Coulombic_efficiency')
    cy['unit']=np.where(cy.observable=='discharge_capacity','mAh g^-1','percent')
    cy['source_worksheet_id']=cy.source_sheet.map(lambda x:'worksheet_'+str(x).split('_')[0])
    cy=cy.drop(columns=['source_sheet']).rename(columns={'candidate':'additive_id','concentration':'concentration_wt_pct'})
    write(cy,exp/'traces/cycling.csv')
    cp=cy[(cy.observable=='discharge_capacity') & ((cy.concentration_wt_pct==3)|(cy.additive_id=='BE')|((cy.additive_id=='B016')&(cy.concentration_wt_pct==1)&(cy.cycle<=50)))]
    panel(4,'c','Selected full-cell cycling',[section('F4_c_cycling',cp,[cycpath],
          'Main panels show 0-150 cycles. All selected 3 wt% source points are retained, with B016 1 wt% restricted to the displayed first 50 cycles. Gap handling is not interpolation.')])
    r80=cond[['candidate','concentration','retention80_pct']].rename(columns={'concentration':'concentration_wt_pct'})
    be_r80=float(endpoints[(endpoints.candidate=='BE')&(endpoints.metric=='retention80_pct')].value.iloc[0])
    assert (r80.candidate=='BE').sum()==1
    panel(4,'d','Capacity retention at cycle 80',[section('F4_d_R80',r80,[condp,endp],'100 times median available capacity at cycles 78-82 divided by cycle-3 capacity. Missing values remain empty.')])
    panel(4,'e','Median electrochemical endpoints',[section('F4_e_endpoints',scores[['candidate','delta_ce_pp','retention80_pct','float49_uA','polar05_mV']],[scorep],
          'Concentration medians, not independent replicates. Units: delta CE in percentage points; R80 in percent; floating current in uA; polarization in mV.')])
    panel(4,'f','Composite endpoint scores',[
          section('F4_f_composite',scores[['candidate','score','dimensions','rank']],[scorep],'Equal weight over four normalized endpoints; missingness is preserved.'),
          section('F4_f_normalized',norm,[normp],'Existing min-max normalization and benefit directions; no score is recomputed here.')])
    scheme(6,'Evidence-review committee workflow','Locked blind predictions, evidence review and screening after feedback; illustrations are schematic.')
    pairp=c3/'F6_evidence_pairs.csv'; pairs=read(pairp)
    cls=fig/'work/F6/data/c3/display_endpoint_classes.csv'; classes=read(cls)
    classes=classes[classes.endpoint.isin(['anode_CE','full_cell_retention'])].copy()
    assert len(classes)==54
    bcols=['molecule','candidate_id','SMILES','anode_CE_1wt','anode_CE_3wt','anode_CE_5wt','full_cell_retention_1wt','full_cell_retention_3wt','full_cell_retention_5wt','first_electron_cleavage','CE_class']
    panel(6,'b','Measured outcomes and optimized reduced structures',[
          section('F6_b_outcomes',pairs[bcols],[pairp],'Delta CE in percentage points; R80 in percent. Cleavage is an optimized reduced-structure endpoint, not kinetic or SEI evidence.'),
          section('F6_b_display_classes',classes,[cls],'BE delta CE = 0 pp; BE R80 = 11.255433134539572%. CE equivalence is inclusive +/-0.5 pp.')])
    heatp=c3/'F6_heatmap.csv'; heat=read(heatp)
    heat=heat.drop(columns=['rule_source','rule_pointer'],errors='ignore')
    panel(6,'c','Committee and descriptor correlations',[section('F6_c_correlations',heat,[heatp],
          'The 28 supplied Spearman correlations use nine additives. CE uses concentration means; other endpoints use medians. Benefit orientations and committee judgements are explicit columns.')])
    mcp=c3/'molecule_checks.csv'; mc=read(mcp)
    mc=mc[(mc.pool=='primary')].copy()
    mc=mc.merge(space[['candidate_id','x','y']],on='candidate_id',how='left',validate='many_to_one').rename(columns={'x':'UMAP_1','y':'UMAP_2'})
    densityp=fig/'work/F6/data/c3/density_ids.csv'; density_ids=read(densityp)
    density=density_ids.merge(space,on='candidate_id',how='left',validate='one_to_one').rename(columns={'x':'UMAP_1','y':'UMAP_2'})
    assert mc.groupby('version').size().to_dict()=={'P4':67,'P5':60}
    assert len(density)==21131 and density.UMAP_1.notna().all()
    panel(6,'d','Untested nominations in fixed molecular coordinates',[
          section('F6_d_nominations',mc,[mcp,spacep],'Primary top-20 unions after excluding tested identities without replacement. Motif fill and cyclic-anhydride outline may overlap.'),
          section('F6_d_density_reference',density,[densityp,spacep],'The shared reference is the specified 21,131-candidate library.')])
    ecols=['molecule','candidate_id','delta_E_red_V','delta_E_ox_V','full_cell_retention_aggregate','first_electron_cleavage','CE_class','window_red_ge_1_5','window_ox_ge_minus_0_2','in_display_window']
    panel(6,'e','Redox design map relative to EC',[section('F6_e_redox_map',pairs[ecols],[pairp],
          'Reduction is Li+-coordinated and oxidation is free-molecule, both relative to EC (V). Bubble area denotes concentration-median R80 (%). Window thresholds 1.5 V and -0.2 V are descriptive annotations.')])

    # Selected trace export: retain acquisition order and original source-row gaps.
    # Shared BE voltage reference appears once, not nine pseudo-replicates.
    cells=[]
    def export_traces(index, filekind, target):
        groups={}; handles={}
        try:
            with target.open('wb') as raw, gzip.GzipFile(filename='',fileobj=raw,mode='wb',mtime=0) as compressed, io.TextIOWrapper(compressed,encoding='utf-8',newline='') as f:
                w=csv.writer(f,lineterminator='\n')
                w.writerow(['cell_id','additive_id','concentration_wt_pct','point_index','source_row','time_h', 'voltage_V' if filekind=='aurbach' else ('voltage_mV' if filekind=='polar' else 'current_uA')])
                for _, r in index.iterrows():
                    p=fd/r['file']
                    source(p)
                    if r['file'] not in handles: handles[r['file']]=np.load(p)
                    arr=handles[r['file']][r['key']]
                    rows=handles[r['file']][r['source_rows_key']]
                    cand='BE' if float(r.concentration)==0 else r.candidate
                    cid=f'{filekind}_{cand}_{int(r.concentration)}wt'
                    assert cid not in groups,cid
                    groups[cid]=len(arr)
                    for i,(xy,sr) in enumerate(zip(arr,rows)):
                        w.writerow([cid,cand,int(r.concentration),i+1,int(sr),float(xy[0]),float(xy[1])])
                    cells.append({'cell_id':cid,'assay':filekind,'additive_id':cand,'concentration_wt_pct':int(r.concentration),
                        'sample_label':r['sample'],'source_array':r['key'],'source_rows_array':r['source_rows_key'],
                        'source_id':source(p),'source_sha256':digest(p),'points':len(arr),
                        'x_column':r.get('x_col',''),'y_column':r.get('y_col',''),
                        'window_start_h':r.get('window_start_h',np.nan),'window_end_h':r.get('window_end_h',np.nan)})
        finally:
            for z in handles.values():z.close()
        exports.append({'path':target.relative_to(base).as_posix(),'rows':sum(groups.values()),'cells':len(groups),'bytes':target.stat().st_size,'sha256':digest(target)})

    aip=fd/'aurbach_trace_index.csv'; ai=read(aip); ai=ai[ai.selected==True]
    ai=ai[(ai.concentration!=0)|(ai.candidate=='B034')]
    export_traces(ai,'aurbach',exp/'traces/li_cu.csv.gz')
    tip=fd/'si_trace_index.csv'; ti=read(tip); ti=ti[ti.selected==True]
    export_traces(ti[ti.test=='polar'],'polar',exp/'traces/li_li.csv.gz')
    export_traces(ti[ti.test=='float'],'float',exp/'traces/floating.csv.gz')
    cell_df=pd.DataFrame(cells)
    # Full-cell cell identities are preserved without copying unrelated workbook cells.
    for (cand,conc),g in cy.groupby(['additive_id','concentration_wt_pct'],sort=False):
        cap=g[g.observable=='discharge_capacity']
        cells.append({'cell_id':f'cycling_{cand}_{int(conc)}wt','assay':'cycling','additive_id':cand,
                      'concentration_wt_pct':int(conc),'source_id':source(cycpath),'source_sha256':digest(cycpath),
                      'points':len(cap),'source_worksheet_id':cap.source_worksheet_id.iloc[0]})
    write(pd.DataFrame(cells),exp/'representative_cells.csv')
    # Current endpoint metadata override historical values in cell_selection.csv.
    for name in ['si_cycle_display.csv','C80.csv','polarization_steps.csv']:
        p=fd/name; df=read(p)
        if 'source_sheet' in df:
            df['source_worksheet_id']=df.source_sheet.map(lambda x:'worksheet_'+str(x).split('_')[0]);df=df.drop(columns='source_sheet')
        write(df,exp/name)
    volp=fd/'floating_voltage_reference.csv'; vol=read(volp)
    vol=vol.drop(columns=[c for c in vol if c=='source' or 'source_sheet'==c],errors='ignore')
    write(vol,exp/'traces/floating_voltage_reference.csv')
    methodp=manuscript/'sections/2_Method.tex';source(methodp)
    proto=[
      ['common','Base electrolyte','1.0 M LiPF6 in EC/EMC/DMC (1:1:1 by volume)','','Current manuscript Methods.'],
      ['common','Additive concentrations','1, 3, 5','wt%','One selected cell per condition. Concentrations are not independent replicate cells.'],
      ['common','Concentration definition','additive mass divided by base-electrolyte mass','','Current manuscript Methods.'],
      ['common','Coin cell type','CR2032','','Current manuscript Methods.'],
      ['common','Separator','Celgard 2500 polypropylene','','Current manuscript Methods.'],
      ['common','Electrolyte volume',40,'uL','Current manuscript Methods; calibrated micropipette.'],
      ['common','Glovebox atmosphere','Argon; H2O and O2 below 0.1 ppm','','Current manuscript Methods.'],
      ['common','Test temperature',28,'degrees C','Unless otherwise stated; current manuscript Methods.'],
      ['common','Assembled cells per condition',3,'cells','Manuscript-reported assembly count; released source tables retain only selected representative cells, not all repeats.'],
      ['common','Representative-cell selection','one selected cell per condition','','Floating rule is explicit. Selection rationale for other assays remains a manuscript TODO; observed selected identities are preserved.'],
      ['Full cell','NCM811 cathode diameter',13,'mm','Current manuscript Methods.'],
      ['Full cell','Cathode active-material loading',9.2,'mg cm^-2','Current manuscript Methods.'],
      ['common','Lithium disc diameter',15.6,'mm','Current manuscript Methods.'],
      ['Li-Cu','Copper disc diameter',19,'mm','Current manuscript Methods.'],
      ['Li-Cu','Current density',0.5,'mA cm^-2','Adapted Aurbach protocol with substrate conditioning; current manuscript Methods.'],
      ['Li-Cu','Conditioning','10 h deposition followed by stripping to 1.0 V','','Conditioning cycle excluded from CE.'],
      ['Li-Cu','Reservoir capacity QT',5,'mAh cm^-2','Deposited for 10 h after 2 min rest.'],
      ['Li-Cu','Cycling half-cycle capacity QC',1,'mAh cm^-2','Ten stripping/plating cycles; 2 h per half-cycle.'],
      ['Li-Cu','CE definition','100 * (n*QC + QS) / (n*QC + QT)','','n = 10; QS is recovered final-stripping capacity; 2 min rest before final stripping to 1.0 V.'],
      ['Li-Cu','Reported BE CE',85.16,'percent','Reported CE annotations are not recomputed from voltage-time profiles.'],
      ['Li-Cu','CE equivalence half-width',0.5,'percentage points','Inclusive comparison interval.'],
      ['Li-Li','Rate sequence','0.1, 0.2, 0.3, 0.5, 0.3, 0.2','mA cm^-2','Preserved user-confirmed sequence.'],
      ['Li-Li','Stage boundaries','0, 20.5, 25.75, 28.5, 30, 32.75, 38','h','Per-cell step verification is retained in polarization_steps.csv.'],
      ['Li-Li','Polarization endpoint','median absolute voltage in [28.5, 30.0)','mV','No trimming, smoothing or cell reselection. BE = 46.5 mV.'],
      ['Floating','Voltage range','4.0-4.9','V','Shared measured voltage reference is not an independently measured voltage channel for every cell.'],
      ['Floating','Endpoint','median current in final 10% of terminal 4.9 V hold','uA','Lower terminal median selected among supplied parallel cells; ties retain first source columns. Per-trace windows for supplemental cells are retained.'],
      ['Full cell','Cell configuration','Li || NCM811','','Source-annotated metadata.'],
      ['Floating','Initial constant current',0.369,'mA','Charge to 3.9 V, then holds 4.0 to 4.9 V in 0.1 V increments, 10 h each; current manuscript Methods.'],
      ['Full cell','Upper cut-off',4.7,'V','Current manuscript Methods.'],
      ['Full cell','Lower cut-off',3.0,'V','Current manuscript Methods.'],
      ['Full cell','Formation','one cycle at 0.2 C','','5 min rest before and after formation; thereafter constant-current 1 C, no constant-voltage stage.'],
      ['Full cell','Temperature',28,'degrees C','Source-annotated metadata.'],
      ['Full cell','Cycling rate',1,'C','1 C = 1.63 mA cm^-2.'],
      ['Full cell','Current density',1.63,'mA cm^-2','Source-annotated metadata.'],
      ['Full cell','R80','100 * median available Q78:82 / Q3','percent','Record must reach cycle 80. No imputation. Cycle 1 is formation; cycle 3 is second 1 C cycle.'],
      ['Full cell','R100','100 * median available Q98:102 / Q3','percent','No imputation; unavailable values remain empty.'],
      ['Full cell','C80','first cycle with trailing 5-observation median capacity / Q3 below 0.8','cycle','Censor at last observed cycle; retained in existing C80 source table.'],
      ['Full cell','SI display tail','stop after last capacity above 10 mAh/g plus first following observation','','Display omission is separate from endpoint calculation; all selected source observations are retained.'],
      ['all','Unavailable metadata','Foil thicknesses; N/P ratio; material purity/product identifiers; cathode composition; drying/purification/storage details; representative selection rationale outside floating','','Current manuscript TODOs; no values are inferred.'],
    ]
    protocol=pd.DataFrame(proto,columns=['assay','parameter','value','unit','definition_or_limit'])
    protocol['method_source_id']=source(methodp)
    protocol['method_source_sha256']=digest(methodp)
    write(protocol,exp/'protocol.csv')
    # No hidden source path, personal name, reviewer code or raw filename is exported.
    for book in spec.values():
        for p in book:
            for s in p['sections']:
                assert len(s['columns'])>0
    (out/'workbook_spec.json').write_text(json.dumps({'workbooks':spec,'sources':sources},indent=2,ensure_ascii=False),encoding='utf-8')
    git_exports,external_exports=partition_exports(exports,hf_rows)
    manifest={**previous_manifest,'source_files':list(sources.values()),'exports':git_exports,
              'external_exports':external_exports,
              'external_asset_manifest':{'path':'data/experimental/hf_manifest.csv','assets':3},
              'limits':['F2e original overall-score table unavailable; direct metrics and caption-defined transparent reconstruction formulas supplied.',
                        'Preserved numerical inputs do not reproduce later manual figure-layout edits.',
                        'No F5 data, SI workbooks, raw workbook dump, new research calculation or uploaded dataset.']}
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    # README, raw/HF manifests and provenance are maintained separately. In
    # particular, do not replace approved raw-file hashes/selection provenance
    # or regress an external trace declaration into a Git-local requirement.
    print(json.dumps({'workbooks':len(spec),'sheets':sum(map(len,spec.values())), 'git_exports':len(git_exports),'external_exports':len(external_exports),
                      'selected_trace_cells':len(cell_df),'source_files':len(sources)}))


if __name__=='__main__':
    main()
