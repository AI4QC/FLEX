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
import math
import re
from pathlib import Path, PurePosixPath
import numpy as np
import pandas as pd
import openpyxl
from prepare_paper_source_data import load_names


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


def table_values(path, section):
    """Decode flat exports using the public schema without inferring identifier types."""
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        assert next(reader) == section["columns"], path
        for row in reader:
            assert len(row) == len(section["types"]), (path, reader.line_num)
            values = []
            for field, kind in zip(row, section["types"], strict=True):
                if not field:
                    value = None
                elif kind == "number":
                    value = float(field)
                    assert math.isfinite(value), (path, reader.line_num, field)
                elif kind == "boolean":
                    assert field in ("True", "False"), (path, reader.line_num, field)
                    value = field == "True"
                else:
                    assert kind == "string", (path, reader.line_num, kind)
                    value = field
                values.append(value)
            yield values


def check_naming(frame, naming, section):
    columns = [
        ("original_prompt", "prompt", "prompt"),
        ("original_review", "review", "review"),
    ]
    if "original_id" in frame:
        published = next(column for column in ("candidate", "additive", "additive_id", "molecule", "sample", "published_name")
                         if column in frame)
        columns.append(("original_id", published, "candidate"))
    for original, published, entity_type in columns:
        if original in frame:
            expected = frame[original].map(lambda value: naming(entity_type, value))
            assert expected.equals(frame[published]), (section, published)


def validate_release(out, spec, manifest, naming, archive):
    """Check the current figure layout and independently recompute key plotted quantities."""
    expected = {
        "Figure2": ["Fig2a", "Fig2b", "Fig2c"],
        "Figure3": ["Fig3a", "Fig3b", "Fig3c", "Fig3d", "Fig3e", "Fig3f"],
        "Figure4": ["Fig4a", "Fig4b", "Fig4c", "Fig4d", "Fig4e"],
        "Figure6": ["Fig6a", "Fig6b", "Fig6c", "Fig6d", "Fig6e"],
    }
    assert {book: [panel["sheet"] for panel in panels] for book, panels in spec["workbooks"].items()} == expected
    assert {f"SourceData_{name}.xlsx" for name in expected} == {
        PurePosixPath(row["path"]).name for row in manifest["workbooks"]
    }
    assert {path.name for path in out.glob("SourceData_Figure*.xlsx")} == {
        f"SourceData_{book}.xlsx" for book in expected
    }
    sections = {section["name"]: section for panels in spec["workbooks"].values()
                for panel in panels for section in panel["sections"]}
    panel_paths = {section["csv"] for section in sections.values()}
    assert panel_paths == {str(path.relative_to(out).as_posix()) for path in (out / "panels").glob("*.csv")}
    assert panel_paths == {record["path"].removeprefix("data/source_data/") for record in manifest["exports"]
                           if record["path"].startswith("data/source_data/panels/")}

    def table(name):
        section = sections[name]
        return pd.DataFrame(table_values(out / section["csv"], section), columns=section["columns"])

    for name, section in sections.items():
        if {"original_id", "original_prompt", "original_review"} & set(section["columns"]):
            check_naming(table(name), naming, name)
    ratings = pd.read_csv(out / "supplementary/S09_explanation_ratings.csv", keep_default_na=False)
    assert len(ratings) == 24 and ratings.n_blocks.eq(5).all()
    assert ratings.prompt.equals(ratings.original_id.map(lambda value: naming("prompt", value)))

    metrics = table("F2_b_direct_metrics")
    ranges = metrics.groupby("metric").raw_value.agg(["min", "max"])
    metrics = metrics.join(ranges, on="metric")
    norm = (metrics.raw_value - metrics["min"]) / (metrics["max"] - metrics["min"])
    norm = norm.where(metrics.benefit_direction == "higher", 1 - norm)
    assert len(metrics) == 15
    np.testing.assert_allclose(norm, metrics.normalized_value, rtol=0, atol=1e-14)
    bars = table("F2_b_representation_scores").set_index("representation")
    score = norm.mul(metrics.weight).groupby(metrics.representation).sum().reindex(bars.index)
    np.testing.assert_allclose(score, bars.overall_score, rtol=0, atol=1e-14)
    assert bars.displayed_score.tolist() == [0.113, 0.533, 0.875]
    st = table("F2_b_smiles_transformer_projection").set_index("analysis_id").sort_index()
    for tag, source in (("ecfp", "ecfp"), ("grover", "gnn")):
        projection = table(f"F2_b_{tag}_projection").set_index("analysis_id").sort_index()
        assert len(projection) == projection.index.nunique() == 822
        assert projection.columns.equals(st.columns) and projection.SMILES.equals(st.SMILES)
        assert np.isfinite(projection[["UMAP_1", "UMAP_2"]].to_numpy()).all()
        saved = pd.read_csv(archive / source / f"{source}_projection.csv", float_precision="round_trip")
        saved = saved.rename(columns={"x": "UMAP_1", "y": "UMAP_2", "smiles_canonical": "SMILES"})
        saved = saved.set_index("analysis_id").sort_index()
        fields = ["SMILES", "UMAP_1", "UMAP_2", "cluster_label", "cluster_confidence"]
        pd.testing.assert_frame_equal(projection[fields], saved[fields], check_exact=True, check_dtype=False)
    inset = table("F2_c_stage0_inset").set_index("analysis_id").sort_index()
    coords = ["UMAP_1", "UMAP_2", "cluster_label"]
    assert len(st) == len(inset) == 822 and st[coords].equals(inset[coords])
    assert len(table("F2_c_expanded_space")) == 24327

    priority = table("F3_d_priority")
    counts = priority.groupby("review", sort=False)
    assert counts.size().tolist() == [75, 74]
    np.testing.assert_allclose(
        counts.mean_overall_priority.mean(), [2.9813333333333336, 3.116216216216216], rtol=0, atol=1e-14,
    )
    pilot, feedback = table("F3_e_review_pool"), table("F3_f_review_pool")
    assert len(set(pilot.candidate_id) & set(feedback.candidate_id)) == 24
    assert pilot.top20_by_practical_score.sum() == feedback.top20_by_practical_score.sum() == 20

    cycling = table("F4_c_cycling")
    assert len(cycling) == 1522 and cycling.cycle.between(1, 150).all()
    assert cycling.loc[cycling.additive_id != "BE", "concentration_wt_pct"].eq(3).all()
    points = table("F4_e_observations")
    anchors = table("F4_e_anchors").set_index("endpoint")
    medians = points.groupby(["endpoint", "additive_id"], sort=False).endpoint_value.median()
    baseline = anchors.assign(additive_id="BE").set_index("additive_id", append=True).BE_value
    anchor_values = pd.concat([medians, baseline])
    mins = anchor_values.groupby(level=0).min().reindex(anchors.index)
    maxes = anchor_values.groupby(level=0).max().reindex(anchors.index)
    np.testing.assert_allclose(mins, anchors.minimum_concentration_median, rtol=0, atol=1e-12)
    np.testing.assert_allclose(maxes, anchors.maximum_concentration_median, rtol=0, atol=1e-12)
    p4e = points.join(anchors.drop(columns="unit"), on="endpoint")
    low, high = p4e.minimum_concentration_median, p4e.maximum_concentration_median
    norm = (p4e.endpoint_value - low) / (high - low)
    norm = norm.where(p4e.better_direction == "higher", 1 - norm)
    np.testing.assert_allclose(norm, p4e.normalised_value, rtol=0, atol=1e-12)
    assert (len(points), (norm < 0).sum(), (norm > 1).sum()) == (108, 10, 3)
    scores = table("F4_e_scores").set_index("additive_id")
    recomputed = p4e.assign(normalised_value=norm).groupby(
        ["additive_id", "endpoint"]
    ).normalised_value.median().groupby(level=0).mean().reindex(scores.index)
    np.testing.assert_allclose(recomputed, scores.equal_weight_score, rtol=0, atol=1e-12)
    groups = table("F4_e_group_medians").set_index("group")
    np.testing.assert_allclose(scores.groupby("group").equal_weight_score.median().reindex(groups.index),
                               groups.median_equal_weight_score, rtol=0, atol=1e-12)
    np.testing.assert_allclose(groups.median_equal_weight_score, [0.41721705593032554, 0.599213905346566],
                               rtol=0, atol=1e-12)

    assert len(table("F6_b_DFT_reduction")) == len(table("F6_b_MD_shell_counts")) == 9
    assert abs(table("F6_b_EC_reference").E_red_Li_complex_V.iloc[0] - 0.5914238662737836) < 1e-14
    assert len(table("F6_c_correlations")) == 28
    motifs = table("F6_d_motif_counts")
    assert motifs[["untested_nominations", "alpha_F_carbonyl_count", "cyclic_anhydride_count"]].to_numpy().tolist() == [
        [67, 14, 5], [60, 29, 5],
    ]
    design = table("F6_e_redox_map")
    delta = design[["delta_ce_1wt_pp", "delta_ce_3wt_pp", "delta_ce_5wt_pp"]]
    expected_hits = delta.gt(design.delta_ce_threshold_pp, axis=0).sum(axis=1)
    assert (expected_hits == design.concentrations_above_threshold).all()
    assert design.set_index("molecule").loc["F034", "concentrations_above_threshold"] == 1
    assert set(table("F6_e_spin_density").molecule) == {"F012", "P031"}
    return {"status": "verified", "panels": sum(map(len, expected.values())), "panel_tables": len(sections)}


def same_value(actual, expected):
    if isinstance(expected, float):
        return type(actual) in (float, int) and abs(actual - expected) <= 5e-14 * max(1, abs(expected))
    return type(actual) is type(expected) and actual == expected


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
    mapping = spec['naming_map']
    assert mapping == manifest['naming_map'] and mapping['path'] == 'data/naming_map.csv'
    naming_path = repo / mapping['path']
    assert naming_path.stat().st_size == mapping['bytes']
    assert hashlib.sha256(naming_path.read_bytes()).hexdigest() == mapping['sha256']
    sources = {source['source_id']: source for source in manifest['source_files']}
    assert len(sources) == len(manifest['source_files'])
    for identifier, source in spec['sources'].items():
        assert source == sources[identifier] and identifier == f"author_retained:{source['sha256']}"
        if source.get('repository_path'):
            retained = repo / source['repository_path']
            assert retained.stat().st_size == source['bytes'], retained
            assert hashlib.sha256(retained.read_bytes()).hexdigest() == source['sha256'], retained
    archive = repo / "Molecular_Space_Definition/outputs/space_analysis/current_822/data"
    release_checks = validate_release(out, spec, manifest, load_names(naming_path), archive)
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
        assert p.stat().st_size==record['bytes'],record['path']
    for book in qa['workbooks']:
        p=out/book['workbook'];assert digest(p)==book['sha256']
        wb=openpyxl.load_workbook(p,read_only=True,data_only=False)
        book_spec = spec['workbooks'][book['workbook'].removeprefix('SourceData_').removesuffix('.xlsx')]
        assert wb.sheetnames == [panel['sheet'] for panel in book_spec]
        for panel, declared in zip(book['panels'], book_spec, strict=True):
            ws = wb[panel['sheet']]
            for rg, sec in zip(panel['sections'], declared['sections'], strict=True):
                path = out / sec['csv']
                header, = ws.iter_rows(min_row=rg['headerRow'], max_row=rg['headerRow'],
                                       max_col=rg['cols'], values_only=True)
                assert list(header) == sec['columns'], path
                saved_rows = ws.iter_rows(min_row=rg['dataRow'], max_row=rg['endRow'],
                                          max_col=rg['cols'], values_only=True)
                formulas = {(f['row'], f['col']): f['formula'] for f in sec['formulas']}
                if formulas:
                    value_book = openpyxl.load_workbook(p, read_only=True, data_only=True)
                    caches = value_book[panel['sheet']].iter_rows(min_row=rg['dataRow'], max_row=rg['endRow'],
                                                                  max_col=rg['cols'], values_only=True)
                else:
                    caches = (None for _ in range(rg['rows']))
                for i, (saved, expected, cached) in enumerate(zip(saved_rows, table_values(path, sec), caches, strict=True)):
                    for j, (value, target) in enumerate(zip(saved, expected, strict=True)):
                        if (i, j) in formulas:
                            formula = re.sub(r'\{r(\d+)\}', lambda m: str(rg['dataRow'] + int(m[1])), formulas[i, j])
                            assert value == formula, (sec['name'], i, j, value, formula)
                            value = cached[j]
                        assert same_value(value, target), (sec['name'], i, j, value, target)
                        if isinstance(target, float):
                            numeric += 1
                            maxdiff = max(maxdiff, abs(value - target))
                        count += 1
                if formulas:
                    value_book.close()
                checks.append({'panel': panel['sheet'], 'section': sec['name'], 'rows': rg['rows'],
                               'columns': rg['cols'], 'saved_values_verified': True})
        wb.close()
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
            'submitted_panel_validation': release_checks,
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
