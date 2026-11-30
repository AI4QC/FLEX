<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo/flex-lockup-dark.svg">
    <img src="assets/logo/flex-lockup.svg" alt="FLEX" width="296">
  </picture>
</h1>

<p align="center">
  <a href="https://flex.qcatlab.com/"><strong>flex.qcatlab.com</strong></a>
  &nbsp;·&nbsp; live, and readable without an account
</p>

<p align="center">
  <strong>English</strong> &nbsp;·&nbsp; <a href="README.zh-CN.md">中文</a>
</p>

FLEX links literature-grounded molecular screening by large language models, expert review and electrochemical experiments in a closed loop for fluorinated electrolyte additive discovery.

## The web service

<p align="center">
  <img src="assets/demo/flex-walkthrough.gif" alt="FLEX walkthrough" width="780">
</p>

Eighty-seven captioned seconds through the interface, or
[the same tour at full resolution](assets/demo/flex-walkthrough.mp4). One line:
**reading is public, writing needs an account.**

The space, the DFT labels and the literature knowledge layers are browsable down to
a single molecule with no account at all - structure, provenance and descriptors.
The knowledge graph goes further than co-occurrence: its edges carry a direction and
the papers behind it, so an edge asserts that fluorination *lowers* flammability
rather than that two words appeared together.

Signing in adds a fifth tab. A reviewer scores blinded candidates - structure and
DFT, no identity - across six dimensions, and the result appears on the public page
without anyone needing to log in to read it. While a round is blinded, each
molecule's means and decision counts are published once at least two distinct
reviewers have scored that molecule, even while scoring remains open. Individual
reviews and the blind-to-molecule mapping remain restricted.

The walkthrough uses synthetic review scores from a local demonstration. On the [FLEX platform](https://flex.qcatlab.com/), readers can browse the molecular space, literature knowledge and aggregate expert scores for the Pilot review and Feedback review without signing in. The Supplementary Data and Source Data accompany the paper. Raw electrochemical files are available from the corresponding authors on reasonable request.

### Getting an account

Reading needs no account. Writing does - scoring candidates, and for an admin,
ruling on who else gets in. Accounts are granted, never taken; there is no open
sign-up.

Two routes, both documented in `Webapp/README.md`:

- **From a terminal**, for the first admin and anyone you can reach directly:
  `ingest.py --create-admin <handle>` or `--create-reviewer <handle>`. The password
  is prompted for, never passed as an argument where it would land in shell history.
- **Through the interface**, for everyone else. Set `FLEX_INVITE_CODE` and a
  *Request an account* link appears beside the sign-in form. Registering records a
  **request**: it arrives pending and cannot sign in until an admin approves it
  under the Accounts tab. Without that variable the endpoint is closed and the link
  never appears.

An account is `pending`, `active`, `rejected` or `disabled`. Rejection sticks -
re-registering the same handle does not clear it - and `disabled` is kept distinct
for an account that was approved and has scores attached.

An admin can promote an active reviewer to admin from the same tab, so a second or
third maintainer does not need a shell on the server. Nobody may act on their own
account, which is also what keeps the service from losing its last admin.

### Deploying it

[flex.qcatlab.com](https://flex.qcatlab.com/) runs as **one process**: a Cloudflare
Named Tunnel terminates HTTPS and forwards to a lab host, where a single backend
serves both the compiled frontend and `/api/*` from the same origin. No public IP,
no open port, and no CORS problem, because there is only one origin.

Splitting the halves - static frontend on Pages, API on a host that can run a
process - is supported too, and then two settings have to agree: `VITE_API_BASE`
baked into the build, and `FLEX_CORS_ORIGINS` naming the Pages origin exactly.
`docs/deployment.md` covers both.

## Workflow

```text
Literature-derived molecules → chemical-space definition and expansion → DFT descriptors
  → Pilot prompt: five-model screening → Pilot review → pilot experiments
  → Feedback prompt: experimental outcomes and human insights → five-model screening
  → Feedback review → multi-endpoint tests
                         ├─ Lead electrolytes → interfacial characterisation and pouch-cell testing
                         └─ Blind model predictions → review of experimental and computational evidence
                                                    → design routes and mechanism-guided rescreening
```

The knowledge graph and the review interface are surfaces over the same evidence,
not extra screening stages: `Webapp/` serves the space, the graph, the molecule
records and the review rounds from one database.

Published names and original identifiers are linked in [naming_map.csv](data/naming_map.csv).

## Repository layout

Every module follows one convention: `src/` is importable library code,
`scripts/` is CLI entry points, `tests/` is offline unit tests, `examples/`
is runnable demonstrations, and a `run_*.py` at the module root is the module's
primary entry point. `docs/repository_conventions.md` is normative.

```text
FLEX/
|-- Literature_Mining/
|   |-- rag_records/             # structured DOI/molecule/property RAG handoff
|   |-- molecule_extraction/     # literature molecules and cleaned seed library
|   |   |-- src/                 # DOI discovery, TDM download, parsing, extraction
|   |   |-- scripts/             # CLI: doi_discovery, run_pipeline, ...
|   |   |-- examples/            # end-to-end demo (makes real, billed calls)
|   |   `-- results/
|   `-- insight_mining/          # electrolyte and ML-method insight extraction
|       |-- src/
|       |-- run_ml_paper_scan.py
|       |-- run_electrolyte_insight.py
|       `-- results/
|-- Molecular_Space_Definition/
|   |-- src/                     # analysis/ (space analysis) and common/ (chemistry utils)
|   |-- scripts/                 # CLI: model assets, quality assessment, publishing
|   |-- run_space_analysis.py
|   `-- outputs/                 # curated spaces, projections, clusters, reports
|-- Molecular_Space_Generation/
|   |-- src/                     # pipeline, generator, filters, selector, space mapper
|   |-- tests/
|   |-- configs/
|   |-- run_generation.py
|   `-- outputs/                 # staged generation runs and manifests
|-- LLM_Virtual_Screening/
|   |-- scripts/                 # CLI: card building, payloads, sweep, validation
|   |-- tests/
|   |-- prompts/                 # screening prompts and ablations
|   |-- schemas/                 # strict output contracts
|   |-- configs/                 # provider and model registries
|   |-- data/dft_labels/processed/ # Webapp-facing DFT label export
|   `-- results/
|-- Knowledge_Graph/
|   |-- src/                     # concept vocabulary, directed concept-property edges
|   |-- scripts/build_graph.py   # CLI: writes the graph artifact
|   |-- tests/
|   `-- outputs/                 # derived, built where used, not committed
|-- Webapp/                      # FastAPI/SQLite API and React frontend
|   |-- backend/                 # 15 tables, ingests for space, insights, graph, DFT
|   `-- frontend/                # space explorer, knowledge graph, expert review
|-- assets/logo/                 # mark, icon, lockups, and the generator
|-- docs/
`-- README.md
```

AutoDFT and AutoMD implementations are maintained separately. This repository
records their exported property tables only as external, hash-traceable inputs
when required by the screening workflow.

Existing Chinese supplementary reports are indexed in
[`docs/zh-CN/`](docs/zh-CN/README.md). The maintained documentation and generated
reports use English.

## Running anything

Install the repository once, in editable mode:

```bash
pip install -e .
```

That registers the module names (`Knowledge_Graph`, `Webapp`, ...) with the
interpreter, so cross-module imports resolve no matter where a command is run
from. Without it, every entry point fails with `ModuleNotFoundError`.

Commands below are written from the repository root because the data paths in
them are relative to it. Module-specific setup is documented in each module
README.

Install the shared chemistry stack, whose requirements chain covers literature
mining and both molecular-space modules:

```bash
pip install -r Molecular_Space_Generation/requirements.txt
```

`rdkit` is easiest to install with conda. `LLM_Virtual_Screening` has no
requirements file of its own; its scripts use `requests`, `pandas`, `numpy`,
`matplotlib`, `rdkit`, and `Pillow`. The command above provides all of them except
`Pillow`, which only the figure-building scripts need:

```bash
pip install Pillow
```

## Maintained outputs

- Literature mining: the cleaned 822-molecule fluorinated-electrolyte seed
  library and insight summaries.
- Molecular-space definition: curated representations, projections, clusters, and
  review reports.
- Molecular-space generation: the 23,505 generated molecules and staged
  provenance, combined with the 822-molecule seed library into the 24,327-row
  final space.
- Knowledge graph: a directed concept-property graph over the mined
  structure-property statements - 89 concepts and 86 properties, 65 of which carry
  one of the 854 edges. Each edge carries its paper count and a
  raises/lowers/unclear direction. Properties are matched as
  phrases, so `ionic conductivity` is a node rather than an unreachable target.
  Derived, so it is built where it is used rather than committed.
- Virtual screening: five models screened 21,131 generated molecules with complete SP/ESP labels. The Feedback prompt and its ablations use evidence from the pilot tests.

## Current status

The Pilot review covered 75 candidates and the Feedback review covered 74. The [paper reproduction guide](docs/paper_reproduction.md) links those reviews, the multi-endpoint experiments, the mechanism analysis and the subsequent rescreen to their numerical inputs.

Runtime payloads, raw responses, retry logs, API credentials, local model assets,
and large external computation tables are intentionally excluded from ordinary
Git.

## Validation

Every push and pull request runs all of it: `.github/workflows/tests.yml` covers the
four suites, the manifest checksums, and a check that the knowledge graph rebuilds
byte-identical. Before that workflow existed the tests were here and nothing ran
them, so the only thing between a regression and `main` was whoever remembered.

Every suite is offline and calls no provider, so they are always safe to run.

The pipeline modules use `unittest`:

```bash
python -m unittest Molecular_Space_Generation.tests.test_generation_pipeline
```

```bash
python -m unittest discover -s LLM_Virtual_Screening/tests -p "test_*.py"
```

The screening suite includes the manifest integrity check, which re-hashes every
file a declared manifest names and fails if a recorded checksum has stopped
describing it. Tracked files are checked against Git's canonical bytes when the
worktree differs only because of platform line-ending conversion. For the full
report across all 48 manifests in the repository:

```bash
python LLM_Virtual_Screening/scripts/verify_manifests.py --all
```

The frontend uses `vitest`, over the pure logic where a bug is silent - the
scatter's arithmetic, the cloud's force layout, and where the API is:

```bash
cd Webapp/frontend && npm test
```

Expected: `25 passed`. Not a coverage target. These are the functions that have
actually produced defects - a hit radius that swallowed neighbours, a hub dragged
into the middle of its own crowd, a node flung clear because two of them shared a
name - and where the next one would look like a rendering problem rather than a
wrong number.

The web service and the knowledge graph use `pytest`, and run together:

```bash
python -m pytest Webapp/backend/tests Knowledge_Graph/tests \
  Literature_Mining/molecule_extraction/tests -q
```

Expected: `118 passed` (71 backend, 29 knowledge graph, 18 corpus slice).
`pytest.ini` sets importlib import mode because both modules name their suite directory `tests`; under the
default mode only the first one imports and collection fails, while either suite
passes when run alone.

Expected on a fresh clone: the screening suite reports `Ran 97 tests ... OK`, and
the generation suite `Ran 57 tests ... OK (skipped=3)`. Those three embed candidates
by cycling through the real seed feature matrix - a large reproducibility asset kept
out of Git - so they skip themselves with the download in the reason. A missing asset
is not a broken suite and should not read as one. Fetch it to run them:

```bash
python Molecular_Space_Definition/scripts/download_model_assets.py --assets smiles_transformer
```

Nothing under `tests/` costs money or touches the network. `examples/` is the
opposite: `Literature_Mining/molecule_extraction/examples/run_pipeline_example.py`
performs real publisher downloads and billed LLM calls. Paid screening runs are
additionally gated by the checklist in `LLM_Virtual_Screening/README.md`.

## Licence

MIT, in [`LICENSE`](LICENSE). It covers the code in this repository.
[`CITATION.cff`](CITATION.cff) carries the citation metadata; GitHub reads it
for the *Cite this repository* button.

The data under `results/` and `outputs/` is released with it, but two things in
those directories are not ours to relicense: the extracted literature records
carry the terms of the publishers they were mined from, and the vendored
third-party model source under `Molecular_Space_Definition/` keeps its own
licence. Read the manifests next to an artifact before redistributing it.

## Paper data and reproduction

See the [paper reproduction guide](docs/paper_reproduction.md) for figure-to-data mapping and the [Source Data index](docs/source_data.md) for panel worksheets and tables.
