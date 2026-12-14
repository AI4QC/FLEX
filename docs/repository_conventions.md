# Repository Conventions

**FLEX** uses large language models and experimental feedback to discover
fluorinated additives for liquid electrolytes.

`FLEX` is the project name. There is deliberately no `flex.*` Python package
namespace: modules are imported by their directory names
(`Knowledge_Graph.src.consensus`), and the repository root is the package root.
`pyproject.toml` exists to register those names with the interpreter, not to
introduce a namespace - it declares no dependencies, since those stay in the
per-module requirements files.

## Language

Documentation, generated reports, and published expert-review files use
English. The authors retain the original bilingual review forms and source
comments. The published Pilot review includes English translations in
`comment_translations.csv`. The [language check](../scripts/check_english_only.py)
scans tracked UTF-8 text and Excel workbook XML for Chinese characters.
Use `--include-untracked` to include new non-ignored files before staging.

## Directory layout

Every module follows one layout:

| Directory | Contents |
|---|---|
| `src/` | importable library code; no `__main__` block |
| `scripts/` | CLI entry points; argparse plus `__main__` |
| `tests/` | offline unit tests; never makes a network or provider call |
| `examples/` | runnable demonstrations that may use network services |
| `run_*.py` at module root | the module's primary entry point, a thin shim |
| `outputs/`, `results/`, `data/` | produced artifacts; see the provenance rule |

One exception: `Webapp/` is a deployable application, not a pipeline stage, so it
splits `backend/` and `frontend/` instead of `src/` and `scripts/`. Its backend
still follows the import rule below, and `Webapp/README.md` explains its own
layout.

Tests run offline. Examples that download full text or call a model endpoint
describe those dependencies in their module docstrings.

### What makes something a `scripts/` file

Having `argparse` and a `__main__` block is not the test. A file belongs in
`scripts/` if it is something a person runs, and in `src/` if it is something
other code builds on.

Scripts may import each other - `LLM_Virtual_Screening/scripts/` has several that
do - by full package path, never by bare name. That became possible when the
repository became installable; before that a script could only reach a sibling
through `sys.path[0]`, which worked when it was the entry point and not when a
test imported it.

A module that exposes `main()` but is imported elsewhere, or that reaches its
collaborators through relative imports, stays in `src/` and is invoked with
`-m`. Ten modules in `Molecular_Space_Generation/src/` are exactly this shape:
`orchestrate_staged_expansion`, `run_staged_expansion_auto`,
`watch_and_advance_stage`, `build_expanded_space_input`,
`build_iteration_seed_space`, `plan_staged_expansion`, `publish_generation_space`,
and the three `plot_*` modules. They import each other and pull in `.config`,
`.io_utils`, and `.space_data`, and the test suite imports three of them for their
functions. `Molecular_Space_Definition/src/analysis/space_analysis.py` is the same
case: runnable, but imported by `Molecular_Space_Generation`.

Moving those into a non-package `scripts/` directory would mean rewriting every
relative import and making `scripts/` a package, which contradicts the rule above.
Runnable library modules are normal; leave them in `src/`.

## Imports

All cross-module imports are absolute from the repository root:

```python
from Molecular_Space_Definition.src.common.chemistry_utils import canonicalize_smiles
```

Within a package, relative imports (`from .config import GenerationConfig`) are
fine and preferred.

Do not use bare `from src.x import y` together with a `sys.path` insertion of the
module directory. That form loads the same *library* file under two module names
depending on the entry point, giving one module two independent copies of its
state. `molecule_extraction/src/config.py` holds API-key loading state and was
exposed to exactly this hazard: it loaded as both `src.config` and
`Literature_Mining.molecule_extraction.src.config`.

This applies to sibling scripts too. A CLI script importing a peer in the same
`scripts/` directory names it in full:

```python
# LLM_Virtual_Screening/scripts/run_provider_smoke_tests.py
from LLM_Virtual_Screening.scripts import build_model_payloads, run_prompt_sweep
```

The bare form (`import build_model_payloads`) used to work because Python puts a
script's own directory on `sys.path[0]`. It resolved only when the file was the
entry point, so importing the same script from a test needed a matching
`sys.path` insertion, and the module then loaded under two different names.

A directory is a package when it carries `__init__.py`, and only then. Package
discovery in `pyproject.toml` lists those directories explicitly: with namespace
discovery, `reports/` and the other data directories would be picked up as
packages and shipped in a build.

`sys.path` is modified in exactly one place: runtime loading of vendored
third-party source, in
`Molecular_Space_Definition/src/analysis/space_analysis.py`, for GROVER /
`huggingmolecules` and the SMILES Transformer helpers. That code is not part of
this repository and cannot be reached through the package tree. Nowhere else -
an entry point that cannot find its own module is a sign the repository is not
installed, not a reason to add a bootstrap.

## Running things

Install the repository once per environment, in editable mode so edits take
effect without reinstalling:

```bash
pip install -e .
```

After that, imports resolve wherever the process starts and however the entry
point is invoked - as a file, or with `-m`:

```bash
python Molecular_Space_Generation/run_generation.py --help
python -m unittest Molecular_Space_Generation.tests.test_generation_pipeline
```

Commands in this documentation are still written from the repository root,
because *data* paths in the examples are relative to it. Import resolution no
longer is.

Documentation uses `bash` fenced blocks. Use a `powershell` block only where the
command is genuinely PowerShell-only, such as the `.ps1` runners under
`LLM_Virtual_Screening/scripts/`.

## Provenance rule

Keep the scientific settings and numerical outputs of frozen runs intact.
Published generation run records preserve model identities, scientific
settings, and selected outputs. They omit historical endpoint routing.
The authors retain the exact original transport records.

- `Molecular_Space_Generation/outputs/**/*.manifest.json`
- `Molecular_Space_Generation/outputs/**/stage_*/context/generation_context.json`
- `Molecular_Space_Generation/outputs/**/stage_orchestration_manifest.json`,
  `staged_auto_run_manifest.json`
- `Molecular_Space_Definition/outputs/**/generation_space_manifest.json`
- `Molecular_Space_Generation/outputs/**/commands/*.ps1`

See the [data provenance guide](data_provenance.md) for the status of external
computation inputs.

### Checking published files

The [manifest verifier](../LLM_Virtual_Screening/scripts/verify_manifests.py)
checks the manifests declared in its `VERIFIED` list by default. Use `--all`
to check the published tree's local manifests. The
[Source Data verifier](../LLM_Virtual_Screening/scripts/verify_paper_source_data.py)
checks the Source Data workbooks, CSVs and remote-archive inventory. See the
[Source Data commands](source_data.md#rebuild-the-workbooks).

Record SHA-256 digests from the bytes that readers will receive. For tracked
CSVs, use `csv.writer(..., lineterminator="\n")` so the recorded bytes agree with
Git's canonical line endings. Use repository-relative paths with forward
slashes for in-tree files and source identifiers, versions and digests for
external inputs. Recorded paths that once named the authors' workstations
now use three forms: repository-relative for files in this tree,
`corpus:raw/<publisher>/<format>/<file>` for publisher full text that is not
redistributed, and `external:<project path>` for inputs from a sibling project
outside this repository. The generation pipeline provides `record_path` and
`recorded_path` in `Molecular_Space_Generation.src.io_utils` for portable internal
paths and for reading legacy absolute paths.
