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

FLEX links literature-grounded molecular screening by large language models, expert review and electrochemical experiments in a closed loop for fluorinated electrolyte additive discovery.

**Paper** · Closed-loop discovery of fluorinated electrolyte additives for high-voltage lithium-metal batteries with expert-guided large language models

[Preprint (arXiv v1)](https://arxiv.org/abs/2611.40689v1) · [Paper data](data/paper/) · [Figure and table guide](docs/paper_reproduction.md)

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

The walkthrough uses synthetic review scores from a local demonstration. On the [FLEX platform](https://flex.qcatlab.com/), readers can browse the molecular space, literature knowledge and aggregate expert scores for the Pilot review and Feedback review without signing in. The [molecular library](LLM_Virtual_Screening/data/source_data/panels/F2_c_expanded_space.csv) lists the 24,327 structures and their projection coordinates. The [paper archives](data/paper/) provide screening prompts, experimental endpoints and computational summaries. The corresponding authors can provide underlying electrochemical and characterisation data, optimised structures, simulation outputs and detailed model responses on reasonable request.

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
|   |-- rag_records/             # structured DOI, molecule and property records
|   |-- molecule_extraction/     # literature molecules and cleaned seed library
|   |   |-- src/                 # DOI discovery, TDM download, parsing, extraction
|   |   |-- scripts/             # CLI: doi_discovery, run_pipeline, ...
|   |   |-- examples/            # end-to-end demo with network calls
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

Of the 24,327 molecules in the expanded library, 21,131 generated structures had the DFT descriptors required for screening. Five experts reviewed 75 Pilot and 74 Feedback candidates, with 24 molecules common to both pools. The [paper reproduction guide](docs/paper_reproduction.md) links those reviews, the multi-endpoint experiments, the mechanism analysis and the subsequent rescreen to their numerical inputs.

Runtime payloads, raw responses, retry logs, API credentials, local model assets,
and large external computation tables are intentionally excluded from ordinary
Git.

## Validation

The [test workflow](.github/workflows/tests.yml) runs on pushes to `main` and
pull requests. It runs the offline suites, verifies manifest checksums, checks
documentation language, and verifies that the knowledge graph rebuilds
byte-identically.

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
worktree differs only because of platform line-ending conversion. To check
additional local manifests:

```bash
python LLM_Virtual_Screening/scripts/verify_manifests.py --all
```

The frontend uses `vitest`, over the pure logic where a bug is silent - the
scatter's arithmetic, the cloud's force layout, and where the API is:

```bash
cd Webapp/frontend && npm test
```

The web service and the knowledge graph use `pytest`, and run together:

```bash
python -m pytest Webapp/backend/tests Knowledge_Graph/tests \
  Literature_Mining/molecule_extraction/tests -q
```

`pytest.ini` uses importlib mode so suites with the same `tests` directory
name can be collected together.

Three generation tests require the local SMILES Transformer seed feature
matrix at `Molecular_Space_Definition/outputs/space_analysis/current_822/data/st/smiles_transformer_features.npy`.
They skip when it is absent. The
[model asset downloader](Molecular_Space_Definition/models/README.md) supplies
the checkpoint and vocabulary used to compute the features.

The example pipeline downloads publisher records and calls the configured model
endpoint. See the [molecule extraction guide](Literature_Mining/molecule_extraction/README.md)
for endpoint setup and the [virtual screening guide](LLM_Virtual_Screening/README.md)
for offline payload generation and live screening.

## Citation

To cite the public preprint, use the author list for [arXiv v1](https://arxiv.org/abs/2611.40689v1). The data guide follows the current manuscript.

```bibtex
@misc{yin2026flex,
  title         = {Closed-loop discovery of fluorinated electrolyte additives for high-voltage lithium-metal batteries with expert-guided large language models},
  author        = {Yin, Haoxiang and Zhang, Liwen and Wu, Gang and Cheng, Lixue},
  year          = {2026},
  eprint        = {2611.40689v1},
  archivePrefix = {arXiv},
  url           = {https://arxiv.org/abs/2611.40689v1}
}
```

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

[Download the five paper data archives](data/paper/) for electrochemical measurements, DFT, molecular dynamics, model decisions and Fig. 5 source data.

See the [paper reproduction guide](docs/paper_reproduction.md) for figure-to-data mapping and the [Source Data index](docs/source_data.md) for panel worksheets and tables.
