"""Read-only verification of the saved Source Data and selected trace exports.

Usage: python verify_paper_source_data.py --repository REPO
Git exports and the external-asset declaration are checked by default. Optional
--trace-directory DIRECTORY verifies the three local/downloaded gzip assets.
--figures FIGURES additionally compares those assets with their original NPZ
records and requires --trace-directory. Missing external files never count as
verified. Historical evidence is reported separately from this invocation.
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
from pathlib import Path, PurePosixPath
import numpy as np
import pandas as pd
import openpyxl


TRACE_FILENAMES=('floating.csv.gz','li_cu.csv.gz','li_li.csv.gz')


def load_external_assets(exp,manifest):
    """Validate the committed HF declaration without requiring external files."""
    p=exp/'hf_manifest.csv'
    with p.open(encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f)
        required={'filename','repository_path','hf_path','bytes','sha256','publication_state','hf_dataset_url'}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError('hf_manifest.csv is missing required declaration columns')
        rows=list(reader)
    if len(rows)!=3 or {r['filename'] for r in rows}!=set(TRACE_FILENAMES):
        raise ValueError('hf_manifest.csv must declare exactly the three selected gzip trace assets')
    declared={r['filename']:r for r in rows}
    external=manifest.get('external_exports',[])
    if {PurePosixPath(r['path']).name for r in external}!=set(TRACE_FILENAMES) or len(external)!=3:
        raise ValueError('Source Data manifest must separate all three gzip assets into external_exports')
    for record in external:
        name=PurePosixPath(record['path']).name;r=declared[name]
        if r['repository_path']!='LLM_Virtual_Screening/'+record['path']:
            raise ValueError(f'External repository path mismatch: {name}')
        hp=PurePosixPath(r['hf_path'])
        if hp.is_absolute() or '..' in hp.parts or hp.name!=name:
            raise ValueError(f'Invalid relative HF asset path: {name}')
        if len(r['sha256'])!=64 or any(c not in '0123456789abcdef' for c in r['sha256']):
            raise ValueError(f'Invalid SHA-256 declaration: {name}')
        if int(r['bytes'])<=0 or r['sha256']!=record['sha256']:
            raise ValueError(f'External integrity declaration mismatch: {name}')
        if 'bytes' in record and int(r['bytes'])!=record['bytes']:
            raise ValueError(f'External byte-count declaration mismatch: {name}')
        if not r['publication_state'].strip():
            raise ValueError(f'Missing publication state: {name}')
    return rows


def check_external_assets(rows,exp,trace_directory=None):
    """An explicit directory requests checks; missing files remain unavailable."""
    requested=trace_directory is not None
    location=trace_directory if requested else exp/'traces'
    results=[]
    for row in rows:
        p=location/row['filename']
        item={k:row[k] for k in ['filename','repository_path','hf_path','publication_state','hf_dataset_url']}
        item.update({'bytes':int(row['bytes']),'sha256':row['sha256'],
                     'availability':'available_locally' if p.is_file() else 'unavailable_locally',
                     'integrity_check':'not_checked'})
        if requested and p.is_file():
            actual_hash=hashlib.sha256(p.read_bytes()).hexdigest()
            item['integrity_check']='verified' if p.stat().st_size==int(row['bytes']) and actual_hash==row['sha256'] else 'failed'
        results.append(item)
    if any(r['integrity_check']=='failed' for r in results):status='failed'
    elif requested and all(r['integrity_check']=='verified' for r in results):status='verified'
    elif any(r['availability']=='unavailable_locally' for r in results):status='unavailable'
    else:status='not_checked'
    return {'status':status,'requested':requested,'assets':results}


def historical_evidence(previous):
    """Retain completed source comparisons without relabelling them as current."""
    if previous.get('selected_trace_cells'):
        return {'status':'previously_verified','selected_trace_cells':previous['selected_trace_cells'],
                'endpoint_checks':previous.get('endpoint_checks',{}),
                'trace_verified_export_hashes':previous.get('trace_verified_export_hashes',{}),
                'note':'Original-source comparison from an earlier invocation; not performed by the current invocation unless explicitly reported below.'}
    return previous.get('previously_verified_trace_evidence',{})


def workbook_layout(spec, manifest):
    """Locate the tables described by the public workbook specification."""
    books=[]
    for record in manifest['workbooks']:
        name=PurePosixPath(record['path']).name
        panels=[]
        for panel in spec['workbooks'][name.removeprefix('SourceData_').removesuffix('.xlsx')]:
            row=4+(2 if panel.get('note') else 0)
            sections=[]
            for section in panel['sections']:
                row+=1+2*len(section['sources'])+(1 if section.get('note') else 0)+1
                sections.append({'section':section['name'],'headerRow':row,'dataRow':row+1,
                                 'endRow':row+section['rows'],'rows':section['rows'],'cols':len(section['columns'])})
                row+=section['rows']+3
            panels.append({'sheet':panel['sheet'],'sections':sections})
        books.append({'workbook':name,'sha256':record['sha256'],'panels':panels})
    return {'workbooks':books}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--repository',type=Path,required=True)
    ap.add_argument('--figures',type=Path)
    ap.add_argument('--trace-directory',type=Path,help='Directory containing the three gzip traces named in hf_manifest.csv')
    a=ap.parse_args()
    if a.figures and not a.trace_directory:
        ap.error('--figures requires --trace-directory containing all three declared gzip assets')
    repo=a.repository.resolve();base=repo/'LLM_Virtual_Screening';out=base/'data/source_data';exp=base/'data/experimental'
    spec=json.loads((out/'workbook_spec.json').read_text(encoding='utf-8'))
    manifest=json.loads((out/'manifest.json').read_text(encoding='utf-8'))
    qa=workbook_layout(spec,manifest)
    report_dir=repo/'.local/repo_closeout/source_data'
    report_dir.mkdir(parents=True,exist_ok=True)
    report_path=report_dir/'verification.json'
    previous=json.loads(report_path.read_text(encoding='utf-8')) if report_path.exists() else {}
    prior_evidence=historical_evidence(previous)
    external_rows=load_external_assets(exp,manifest)
    external_check=check_external_assets(external_rows,exp,a.trace_directory)
    checks=[];count=0;numeric=0;maxdiff=0.0
    digest=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    for record in manifest['exports']:
        if PurePosixPath(record['path']).name in TRACE_FILENAMES:
            raise ValueError('External gzip assets must not remain in the Git exports list')
        p=base/record['path']
        assert digest(p)==record['sha256'],record['path']
    for book in qa['workbooks']:
        p=out/book['workbook'];assert digest(p)==book['sha256']
        wb=openpyxl.load_workbook(p,read_only=True,data_only=False)
        wv=openpyxl.load_workbook(p,read_only=True,data_only=True)
        expected_sheets=[p['sheet'] for p in spec['workbooks'][book['workbook'].removeprefix('SourceData_').removesuffix('.xlsx')]]
        assert wb.sheetnames==expected_sheets
        for panel in book['panels']:
            ps=next(x for x in spec['workbooks'][book['workbook'].removeprefix('SourceData_').removesuffix('.xlsx')] if x['sheet']==panel['sheet'])
            for rg in panel['sections']:
                sec=next(x for x in ps['sections'] if x['name']==rg['section'])
                df=pd.read_csv(out/sec['csv'],float_precision='round_trip',dtype={c:'string' for c,t in zip(sec['columns'],sec['types']) if t=='string'})
                assert len(df)==rg['rows']
                ws=wb[panel['sheet']]
                assert [c.value for c in next(ws.iter_rows(min_row=rg['headerRow'],max_row=rg['headerRow'],max_col=rg['cols']))]==sec['columns']
                formulas={(f['row'],f['col']) for f in sec['formulas']}
                for i,(actual,expected) in enumerate(zip(ws.iter_rows(min_row=rg['dataRow'],max_row=rg['endRow'],max_col=rg['cols'],values_only=True),df.itertuples(index=False,name=None))):
                    for j,(v,e) in enumerate(zip(actual,expected)):
                        if (i,j) in formulas:
                            assert isinstance(v,str) and v.startswith('='),(sec['name'],i,j)
                            continue
                        if pd.isna(e):assert v is None,(sec['name'],i,j,v)
                        elif isinstance(e,(int,float,np.number)) and not isinstance(e,(bool,np.bool_)):
                            d=abs(float(v)-float(e));numeric+=1;maxdiff=max(maxdiff,d)
                            assert d<=5e-14*max(1,abs(float(e))),(sec['name'],i,j,v,e)
                        else:assert v==e,(sec['name'],i,j,v,e)
                        count+=1
                checks.append({'panel':panel['sheet'],'section':sec['name'],'rows':len(df),'columns':len(df.columns),'saved_values_verified':True})
        if 'Fig2e' in wv:
            rg=next(p for p in book['panels'] if p['sheet']=='Fig2e')['sections'][0]
            df=pd.read_csv(out/'panels/F2_e_direct_metrics.csv',float_precision='round_trip')
            norm=df.groupby('metric').value.transform(lambda s:(s-s.min())/(s.max()-s.min()))
            norm[df.metric=='largest_cluster_fraction']=1-norm[df.metric=='largest_cluster_fraction']
            expected=pd.DataFrame({'method':df.method,'norm':norm}).groupby('method').norm.mean()
            for i,row in df.iterrows():
                cv=wv['Fig2e'].cell(rg['dataRow']+i,5).value
                assert abs(cv-norm.iloc[i])<1e-13
                if i<3:
                    cv=wv['Fig2e'].cell(rg['dataRow']+i,6).value
                    assert abs(cv-expected[row.method])<1e-13
        wb.close();wv.close()
    trace_hashes={x['path']:x['sha256'] for x in manifest['exports']+manifest['external_exports'] if x['path'].startswith('data/experimental/traces/') or x['path'] in ['data/experimental/endpoints.csv','data/experimental/representative_cells.csv']}
    trace_report=[];endpoint_report={}
    original_check={'status':'not_checked','reason':'--figures was not supplied'}
    if a.figures and external_check['status']=='verified':
        original_check={'status':'verified','selected_trace_cells':84}
        fd=a.figures/'work/F4/data'
        cells=pd.read_csv(exp/'representative_cells.csv')
        ep=pd.read_csv(exp/'endpoints.csv',float_precision='round_trip')
        arrays={}
        for kind,filename,ycol,metric in [('aurbach','li_cu.csv.gz','voltage_V',None),('polar','li_li.csv.gz','voltage_mV','polar05_mV'),('float','floating.csv.gz','current_uA','float49_uA')]:
            df=pd.read_csv(a.trace_directory/filename,float_precision='round_trip')
            selected=cells[cells.assay==kind]
            assert len(selected)==28
            for _,cell in selected.iterrows():
                src=next(p for p in fd.glob('*.npz') if digest(p)==cell.source_sha256)
                assert digest(src)==cell.source_sha256
                if src.name not in arrays:arrays[src.name]=np.load(src)
                original=arrays[src.name][cell.source_array]
                source_rows=arrays[src.name][cell.source_rows_array]
                data=df[df.cell_id==cell.cell_id]
                assert len(data)==len(original)==int(cell.points)
                assert np.array_equal(data[['time_h',ycol]].to_numpy(),original),cell.cell_id
                assert np.array_equal(data.source_row.to_numpy(),source_rows),cell.cell_id
                if metric:
                    times=original[:,0];ys=original[:,1]
                    mask=(times>=cell.window_start_h)&(times<cell.window_end_h) if kind=='polar' else (times>=cell.window_start_h)&(times<=cell.window_end_h)
                    observed=float(np.median(abs(ys[mask]) if kind=='polar' else ys[mask]))
                    target=ep[(ep.additive_id==cell.additive_id)&(ep.concentration_wt_pct==cell.concentration_wt_pct)&(ep.endpoint==metric)].endpoint_value.iloc[0]
                    assert abs(observed-target)<1e-9,(cell.cell_id,observed,target)
                trace_report.append({'cell_id':cell.cell_id,'points':len(data),'exact_original_array_match':True})
            del df
        for z in arrays.values():z.close()
        cy=pd.read_csv(exp/'traces/cycling.csv',float_precision='round_trip')
        cy=cy[cy.observable=='discharge_capacity']
        for (cand,conc),g in cy.groupby(['additive_id','concentration_wt_pct']):
            target=ep[(ep.additive_id==cand)&(ep.concentration_wt_pct==conc)&(ep.endpoint=='retention80_pct')].endpoint_value.iloc[0]
            q3=g[g.cycle==3].value.iloc[0]
            v=100*np.median(g[g.cycle.between(78,82)].value)/q3 if g.cycle.max()>=80 else np.nan
            assert (pd.isna(v) and pd.isna(target)) or abs(v-target)<1e-10,(cand,conc,v,target)
        endpoint_report={'polarization_endpoints_verified':28,'floating_endpoints_verified':28,'R80_conditions_verified':28}
    elif a.figures:
        original_check={'status':'unavailable','reason':'The requested gzip assets are missing or failed integrity checks; original NPZ comparison was not performed'}
    report={'saved_source_cells_verified':count,'numeric_cells_verified':numeric,'maximum_saved_numeric_absolute_difference':maxdiff,
            'git_export_validation':{'status':'verified','flat_exports':len(manifest['exports']),'workbooks':len(qa['workbooks'])},
            'external_asset_manifest':{'status':'verified','path':'data/experimental/hf_manifest.csv','assets':len(external_rows)},
            'external_traces':external_check,'original_trace_comparison':original_check,
            'panel_tables':checks,'selected_trace_cells':trace_report,'endpoint_checks':endpoint_report,
            'previously_verified_trace_evidence':prior_evidence,
            'trace_verified_export_hashes':trace_hashes if original_check['status']=='verified' else {},
            'limits':['Experimental source tables report selected representative cells; assembled replicates are not all released.']}
    report_path.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k not in ('panel_tables','selected_trace_cells','previously_verified_trace_evidence','trace_verified_export_hashes')},indent=2))
    if external_check['requested'] and external_check['status']!='verified':
        raise SystemExit(2)


if __name__=='__main__':main()
