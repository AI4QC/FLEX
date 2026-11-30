"""Export current main-figure source records from the authors' retained evidence.

Usage: python prepare_paper_source_data.py --repository REPO --figures FIGURE_ROOT
       --canonical RESEARCH_REPO

Generate the flat tables, workbook specification and source manifest before
running build_paper_source_data.mjs. Experimental tables and trace declarations
are read in place. The source generator does not refresh experiments or traces.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from source_data_figure2 import prepare_figure2
from source_data_figure3 import prepare_figure3
from source_data_figure4 import prepare_figure4
from source_data_figure6 import prepare_figure6


FIGURE_PANELS = {2: 'abc', 3: 'abcdef', 4: 'abcde', 6: 'abcde'}
TRACE_FILENAMES = {'floating.csv.gz', 'li_cu.csv.gz', 'li_li.csv.gz'}


def digest(path):
    with path.open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def write_json(path, document):
    path.write_text(json.dumps(document, indent=2, ensure_ascii=False) + '\n', encoding='utf-8', newline="\n")


def load_names(path):
    with path.open(encoding='utf-8-sig', newline='') as handle:
        rows = csv.DictReader(handle)
        if rows.fieldnames != ['entity_type', 'original_id', 'published_name']:
            raise ValueError('Unexpected naming_map.csv schema')
        names = {}
        for row in rows:
            key = row['entity_type'], row['original_id']
            published = row['published_name']
            if not all(key) or not published or key in names:
                raise ValueError(f'Invalid or duplicate naming-map key: {key}')
            names[key] = published

    def naming(entity_type, original_id):
        return names.get((entity_type, original_id), original_id)

    return naming


def experimental_exports(base, previous):
    allowed_updates = {'data/experimental/protocol.csv', 'data/experimental/polarization_steps.csv'}
    records = []
    for record in previous['exports']:
        path = record['path']
        if not path.startswith('data/experimental/'):
            continue
        current = base / path
        actual = digest(current)
        if actual != record['sha256'] and path not in allowed_updates:
            raise ValueError(f'Existing experimental export changed: {path}')
        with current.open(encoding='utf-8-sig', newline='') as handle:
            reader = csv.reader(handle)
            columns = len(next(reader))
            rows = sum(1 for _ in reader)
        records.append({**record, 'rows': rows, 'columns': columns, 'bytes': current.stat().st_size, 'sha256': actual})

    with (base / 'data/experimental/hf_manifest.csv').open(encoding='utf-8-sig', newline='') as handle:
        hf_rows = list(csv.DictReader(handle))
    declarations = {row['filename']: row for row in hf_rows}
    if len(hf_rows) != 3 or set(declarations) != TRACE_FILENAMES:
        raise ValueError('The existing HF manifest must declare the three frozen trace assets')
    external = previous['external_exports']
    if {Path(record['path']).name for record in external} != TRACE_FILENAMES or len(external) != 3:
        raise ValueError('Previous source manifest lacks the three trace declarations')
    for record in external:
        row = declarations[Path(record['path']).name]
        if (row['repository_path'], row['sha256'], int(row['bytes'])) != (
            'LLM_Virtual_Screening/' + record['path'], record['sha256'], record['bytes']
        ):
            raise ValueError(f"HF trace manifest disagrees with the published declaration: {record['path']}")
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repository', type=Path, required=True)
    parser.add_argument('--figures', type=Path, required=True)
    parser.add_argument('--canonical', type=Path, required=True)
    args = parser.parse_args()

    repo = args.repository.resolve()
    fig = args.figures.resolve()
    canon = args.canonical.resolve()
    # Manuscript subdirectory in the authors' workspace.
    manuscript = fig.parent / '\u8bba\u6587/ML4Electrolytes'
    base = repo / 'LLM_Virtual_Screening'
    out = base / 'data/source_data'
    previous = json.loads((out / 'manifest.json').read_text(encoding='utf-8'))
    preserved_exports = experimental_exports(base, previous)
    naming_path = repo / 'data/naming_map.csv'
    naming_sha = digest(naming_path)
    naming = load_names(naming_path)
    mapping = {'path': 'data/naming_map.csv', 'sha256': naming_sha, 'bytes': naming_path.stat().st_size}
    roots = (repo, fig.parent, canon)

    sources = {}
    source_by_path = {}
    workbooks = {}
    exports = {}

    def source(path):
        path = path.resolve()
        if not any(path.is_relative_to(root) for root in roots):
            raise ValueError(f'Unrecognised retained input: {path.name}')
        if path not in source_by_path:
            sha = digest(path)
            identifier = f'author_retained:{sha}'
            entry = {'source_id': identifier, 'sha256': sha, 'bytes': path.stat().st_size}
            if path.is_relative_to(repo):
                entry['repository_path'] = path.relative_to(repo).as_posix()
            sources.setdefault(identifier, entry)
            source_by_path[path] = identifier
        return source_by_path[path]

    def read(path):
        source(path)
        return pd.read_csv(path, float_precision='round_trip', keep_default_na=False, na_values=[''])

    def export(data, relative_path, inputs=(), note=''):
        if relative_path in exports or len(data.columns) == 0 or not data.columns.is_unique:
            raise ValueError(f'Duplicate or empty release table schema: {relative_path}')
        target = staging / relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        data.to_csv(target, index=False, encoding='utf-8', lineterminator='\n')
        record = {
            'path': (out / relative_path).relative_to(base).as_posix(),
            'rows': len(data),
            'columns': len(data.columns),
            'bytes': target.stat().st_size,
            'sha256': digest(target),
        }
        if inputs:
            record['sources'] = list(dict.fromkeys(source(path) for path in inputs))
        if note:
            record['note'] = note
        exports[relative_path] = record

    def column_type(series):
        if pd.api.types.is_bool_dtype(series.dtype):
            return 'boolean'
        if pd.api.types.is_numeric_dtype(series.dtype):
            return 'number'
        inferred = pd.api.types.infer_dtype(series, skipna=True)
        if inferred == 'boolean':
            return 'boolean'
        if inferred in {'integer', 'floating', 'mixed-integer-float', 'decimal'}:
            return 'number'
        return 'string'

    def section(name, data, inputs, note='', formulas=None):
        relative_path = f'panels/{name}.csv'
        export(data, relative_path)
        return {
            'name': name,
            'csv': relative_path,
            'rows': len(data),
            'columns': list(data.columns),
            'types': [column_type(data[column]) for column in data.columns],
            'sources': list(dict.fromkeys(source(path) for path in inputs)),
            'note': note,
            'formulas': formulas or [],
        }

    def panel(figure, letter, title, sections, note=''):
        book = workbooks.setdefault(f'Figure{figure}', [])
        book.append({'sheet': f'Fig{figure}{letter}', 'title': title, 'note': note, 'sections': sections})

    with TemporaryDirectory(prefix='.prepare-', dir=out) as folder:
        staging = Path(folder)
        prepare_figure2(fig, canon, manuscript, base, panel, section, read)
        prepare_figure3(fig, manuscript, panel, section, read, naming, export)
        prepare_figure4(fig, canon, manuscript, base, panel, section, read, naming)
        prepare_figure6(fig, canon, manuscript, base, panel, section, read, naming)

        expected = {f'Figure{figure}': [f'Fig{figure}{letter}' for letter in letters]
                    for figure, letters in FIGURE_PANELS.items()}
        if {name: [panel['sheet'] for panel in panels] for name, panels in workbooks.items()} != expected:
            raise ValueError('The generated worksheets do not match the submitted figure panels')
        if digest(naming_path) != naming_sha:
            raise ValueError('The canonical naming map changed during source generation')

        # Existing experimental files still refer to source IDs from the prior manifest.
        historical_sources = {item['source_id']: item for item in previous['source_files']}
        protocol_source = source(manuscript / 'sections/2_Method.tex')
        protocol_records = read(base / 'data/experimental/protocol.csv')
        if set(protocol_records.method_source_id) != {protocol_source}:
            raise ValueError('The published protocol does not refer to the current Methods')
        write_json(staging / 'workbook_spec.json', {
            'naming_map': mapping, 'workbooks': workbooks, 'sources': sources,
        })
        write_json(staging / 'manifest.json', {
            **previous,
            'naming_map': mapping,
            'workbooks': [record for record in previous['workbooks']
                          if Path(record['path']).stem.removeprefix('SourceData_') in workbooks],
            'source_files': list((historical_sources | sources).values()),
            'exports': [*exports.values(), *preserved_exports],
        })

        # Publish the authoring inputs only after all source choices and tables validate.
        for relative_path in (*exports, 'workbook_spec.json', 'manifest.json'):
            target = out / relative_path
            target.parent.mkdir(parents=True, exist_ok=True)
            prepared = staging / relative_path
            if target.is_file() and target.stat().st_size == prepared.stat().st_size:
                if digest(target) == digest(prepared):
                    continue
            prepared.replace(target)

    print(json.dumps({'workbooks': len(workbooks), 'panels': sum(map(len, workbooks.values())),
                      'flat_exports': len(exports) + len(preserved_exports), 'source_files': len(sources)}))


if __name__ == '__main__':
    main()
