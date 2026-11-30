# Repository Conventions

**FLEX** - an LLM-assisted pipeline for traceable fluorinated liquid-electrolyte
discovery.

`FLEX` is the project name. There is deliberately no `flex.*` Python package
namespace: modules are imported by their directory names
(`Knowledge_Graph.src.consensus`), and the repository root is the package root.
`pyproject.toml` exists to register those names with the interpreter, not to
introduce a namespace - it declares no dependencies, since those stay in the
per-module requirements files.

## Language

English is the primary language for documentation and generated reports.
`README.zh-CN.md` is the Chinese translation of `README.md`, linked from it;
keep the two synchronized, with English authoritative.

Existing Chinese reports and methodology notes are supplementary reading under
`docs/zh-CN/`, indexed by its README and named like their English counterparts.
They retain the data scope of the source documents. The English documents
describe the maintained workflow; report generators continue to emit English
only. Keep bilingual expert-review forms and original reviewer comments in their
established locations with their existing provenance.

Three places keep Chinese on purpose, and each says so in a comment where it sits:
the provider billing strings in `run_prompt_sweep.classify_provider_error` and the
two tests that guard them, which match what Chinese LLM providers put in an error
body; and the reviewer-facing review artifacts under
`LLM_Virtual_Screening/results/second_round/expert_review/`, which are bilingual
because the panel reads Chinese. One reviewer's own comments in Pilot review
stay as written, with English beside them in `comment_translations.csv`.

`scripts/check_english_only.py` enforces this, and its allowlist is the full
list. It sits in a repository-level `scripts/` rather than a module's, because
the rule is not any one module's - the same would be true of
`verify_manifests.py` and `check_deterministic.py`, which predate the
directory and still live under the module they were written for.

## Directory layout

Every module follows one layout:

| Directory | Contents |
|---|---|
| `src/` | importable library code; no `__main__` block |
| `scripts/` | CLI entry points; argparse plus `__main__` |
| `tests/` | offline unit tests; never makes a network or provider call |
| `examples/` | runnable demonstrations; **may** cost money or hit the network |
| `run_*.py` at module root | the module's primary entry point, a thin shim |
| `outputs/`, `results/`, `data/` | produced artifacts; see the provenance rule |

One exception: `Webapp/` is a deployable application, not a pipeline stage, so it
splits `backend/` and `frontend/` instead of `src/` and `scripts/`. Its backend
still follows the import rule below, and `Webapp/README.md` explains its own
layout.

`examples/` is separated from `tests/` on purpose. Anything under `tests/` must be
safe to run blind; anything that spends money or downloads full text belongs in
`examples/` and must say so in its module docstring.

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

Frozen run records are evidence, not code. Do not rewrite them during a refactor,
a rename, or a cleanup:

- `Molecular_Space_Generation/outputs/**/*.manifest.json`
- `Molecular_Space_Generation/outputs/**/stage_*/context/generation_context.json`
- `Molecular_Space_Generation/outputs/**/stage_orchestration_manifest.json`,
  `staged_auto_run_manifest.json`
- `Molecular_Space_Definition/outputs/**/generation_space_manifest.json`
- `Molecular_Space_Generation/outputs/**/commands/*.ps1` - the literal commands
  that were executed per stage, workstation paths included

These record the paths that were actually used at run time, including paths to
`AutoDFT/` and `AutoMD/` tables that now live outside this repository.
`docs/data_provenance.md` states the same rule from the data side.

### Checksums are checked, or they are not kept

This section used to say those records "participate in the SHA256 chain checked by
`candidate_pool_manifest.json`". Nothing checked it. A sweep of all 44 manifests
found 10 entries passing and 79 failing - not from corruption, but because nothing
had ever re-read them, so drift accumulated for as long as the repository had
existed. A checksum nobody verifies is not provenance; it costs maintenance and
pays back false assurance.

`LLM_Virtual_Screening/scripts/verify_manifests.py` now reads them, and
`LLM_Virtual_Screening/tests/test_manifest_integrity.py` runs it, so drift fails
loudly instead of silently. Its `VERIFIED` list is written out by hand: adding a
manifest there is a promise to keep it true, and that promise should be made
deliberately rather than by a glob.

A digest is only recorded for a file the repository actually ships. Six entries
used to name external DFT and MD exports and large intermediate tables; those were
skipped rather than failed, which left six permanent lines in a report whose whole
value is that a line in it means something. The digests are gone and the entries
keep their path with a note saying why, so nothing checkable was lost and the
report is empty when all is well. An entry naming a file that is not here is now a
failure: it means someone recorded a digest nobody can verify.

One thing it deliberately does not fail on:

- `docs/reconstruction_manifest.json`, whose own `snapshot_status` reads
  `initial_reconstruction_snapshot_superseded_for_user_supplied_inputs`.
  Thirteen of its entries match no version of their file in Git history because
  they were hashed before those files were first committed. Re-hashing it would
  turn a superseded record into one that looks current.

When editing a manifest, follow the chain: `reconstruction_manifest.json` records
the hashes of other manifests, so correcting one invalidates its entry there. Run
the verifier with `--all` after any such edit.

### A new manifest is not covered until someone adds it

`VERIFIED` is deliberately hand-written, and the cost of that shows up the first
time a manifest lands outside it. The feedback-guided results manifests arrived with
ten entries whose digests match their files' **CRLF** form while the committed
files are LF - the same defect the verifier was written to catch - and the suite
stayed green, because nothing had declared them.

The mechanism is worth knowing before writing another one. `csv.writer` terminates
rows with `\r\n` unless told otherwise, so a CSV written through
`open(path, "w", newline="")` is CRLF on disk, is hashed as CRLF, and is then
normalised to LF on the way into Git. Pass `lineterminator="\n"` so the bytes that
are hashed are the bytes that are committed.

Run `verify_manifests.py --all` when publishing a new results directory, and add
its manifest to `VERIFIED` if it is meant to keep being true.

Human-written reports under `outputs/` carry no hashes and may be edited for
correctness - for example to remove workstation-specific absolute paths, which
`LLM_Virtual_Screening/data/dft_labels/README.md` already forbids as portable
provenance.

### What a new run should record

The rule above protects records that already exist; it is not a licence to keep
writing them the same way. The staged-generation records carry entries like
`H:\Work\RA_Work\...` because the writers serialized resolved paths, and such an
entry is correct on exactly one workstation and useless to every later reader.

Paths written *into* an artifact are recorded relative to the repository root with
forward slashes, so a record written on Windows reads the same on any machine. Use
`Molecular_Space_Generation.src.io_utils.record_path` to write one and
`recorded_path` to resolve one back; the latter passes absolute values through
unchanged, so records already on disk keep working. A target outside the repository
keeps its absolute path - there is nothing relative to say about it, and dropping
the location would lose more than an unportable one costs.

This is the recording direction only. Resolving a path to open a file stays
absolute, which is what `resolve_io_path` is for.
