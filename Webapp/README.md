# FLEX web application

Skeleton and data layer for browsing the FLEX molecular space and running blinded
expert review. FastAPI + SQLite on the back, React + TypeScript on the front.

## Read this before deploying

Aggregate review results are public subject to the release rules below.
Private blind-review maps remain outside ordinary Git as required by
`LLM_Virtual_Screening/README.md`.

`uvicorn` binds to `127.0.0.1` unless told otherwise, and the CORS allowlist holds
a single localhost origin. Exposing this beyond localhost means passing
`--host 0.0.0.0` and setting `FLEX_CORS_ORIGINS` deliberately, and that is a
decision for whoever owns the data, not something to reach by default.

## Layout

```text
Webapp/
|-- backend/
|   |-- flex_api/
|   |   |-- config.py        # settings, all env-overridable
|   |   |-- db.py            # engine, session, SQLite pragmas
|   |   |-- models.py        # 15 tables in four groups
|   |   |-- schemas.py       # request/response shapes
|   |   |-- security.py      # scrypt passwords, server-side sessions
|   |   |-- depiction.py     # RDKit 2D structure SVGs
|   |   |-- dft_ingest.py    # external DFT export reader
|   |   |-- main.py          # app factory
|   |   `-- routers/         # auth, molecules, review
|   |-- scripts/ingest.py    # load pipeline CSVs into the database
|   |-- scripts/ingest_insights.py  # literature terms, links, statements
|   |-- scripts/ingest_concepts.py  # the directed concept-property graph
|   |-- scripts/ingest_dft.py       # DFT labels from the external export
|   |-- scripts/ingest_review_round.py  # a real blinded round from a published pool
|   |-- scripts/seed_demo.py        # synthetic review round, for the walkthrough
|   |-- tests/               # 63 tests, weighted to the blinding invariants
|   `-- requirements.txt
`-- frontend/
    |-- src/theme.css        # design tokens
    |-- src/api.ts           # typed client
    |-- src/knowledge/       # the concept cloud and its force layout
    |-- src/space/           # the UMAP scatter and its geometry
    |-- src/App.tsx          # shell
    `-- package.json
```

The rest of the repository uses `src/` for library code and `scripts/` for CLI
tools. This is a deployable application rather than a pipeline stage, so it splits
`backend/` and `frontend/` instead; `docs/repository_conventions.md` records the
exception.

## Data model

Three groups, deliberately separated:

| Group | Tables |
|---|---|
| Pipeline data | `molecule`, `space_version`, `projection`, `dft_label` |
| Accounts | `reviewer`, `session_token` |
| Review | `review_round`, `review_item`, `review_score` |

Pipeline tables are reproducible: drop them and re-run `ingest.py`. Account and
review tables are not - they hold work that only exists here.

`review_item` is the sensitive one. `molecule_id` paired with `blind_label` **is**
the blind-review map, which is why it lives in its own table: it can be
restricted, exported, or dropped without touching anything else.

## Two invariants the tests enforce

1. **A blinded round leaks no identity.** Reviewer routes return
   `schemas.BlindReviewItem`, which has no field for a molecule id, SMILES, name,
   or formula. A route cannot leak identity by forgetting a filter, because there
   is nowhere to put it. Reviewer items stay blinded even after an admin unblinds
   the round.
2. **Reviewers are mutually blind.** Every score query filters on the caller's own
   id. `progress` is admin-only and reports counts per reviewer, never verdicts.
   The unblinded map is admin-only *and* refused with 409 until the round is
   explicitly unblinded.

## Public review results

Public results release each blinded item's means and decision counts after at
least two distinct reviewers have scored that item, including during an open
round. Repeated edits by one reviewer count once; scores on other items do not
contribute to its threshold. Individual reviews and the blind map keep their
existing access restrictions. Unblinding releases the remaining aggregates.

## Running it

Backend, from the repository root:

```bash
pip install -r Webapp/backend/requirements.txt
pip install -e .   # registers the module names; imports fail without it
python Webapp/backend/scripts/ingest.py
python Webapp/backend/scripts/ingest.py --skip-projection --create-admin admin
python Webapp/backend/scripts/ingest.py --skip-projection --create-reviewer reviewer1
python Webapp/backend/scripts/ingest_insights.py
python Knowledge_Graph/scripts/build_graph.py
python Webapp/backend/scripts/ingest_concepts.py
uvicorn Webapp.backend.flex_api.main:app --reload
```

Accounts are granted, never taken. There are two ways to grant one.

**From the command line**, for the first admin and for anyone you already know:

```bash
python Webapp/backend/scripts/ingest.py --skip-projection --create-admin admin
python Webapp/backend/scripts/ingest.py --skip-projection --create-reviewer reviewer1
```

Both prompt for the password rather than taking it as an argument, where it would
sit in the shell history and the process list, and both leave an existing handle
alone - re-running the ingest is normal, and quietly resetting someone's password
because of it would be the worst reading of the flag. `--display-name` sets the name
shown in the interface and defaults to the handle.

**Through the interface**, for people you cannot reach a terminal for. Set an invite
code and a *Request an account* link appears beside the sign-in form:

```bash
FLEX_INVITE_CODE=some-shared-secret uvicorn Webapp.backend.flex_api.main:app
```

Registering records a **request**, not an account: it arrives `pending` and cannot
sign in until an admin approves it under the Accounts tab. Without
`FLEX_INVITE_CODE` the endpoint returns 403 and the link never appears, so a
default deployment has no public sign-up form.

The invite code is one shared string handed out off-line. It cannot be revoked for
one person without rotating it for everyone - the trade for not carrying a table of
codes nobody has asked for yet. There is no email on this service, so an approved
applicant is not notified; they find out by signing in.

### Loading a real review round

`seed_demo.py` invents candidates. To put a published pool in front of reviewers:

```bash
python Webapp/backend/scripts/ingest_review_round.py
```

This imports Feedback review (internal key `second-round-p4`) with the 74
candidates in `LLM_Virtual_Screening/results/second_round/expert_review/`.
The import retains source blind labels `R2_001`–`R2_074` from the XLSX and HTML
forms. The [naming map](../data/naming_map.csv) links the original labels to
published candidate names. When the review is unblinded, Review Results uses
published names and retains Pilot identifiers for candidates reviewed in both
pools.

A blind label finds its molecule two ways. The Feedback review file carries
SMILES, so it joins against the internal pool that carries `analysis_id`; the
protocol blinds origin, model, Prompt and LLM scores, not the structure, which a
chemist needs in order to score anything. The Pilot review score files carry only
labels and scores, so when its blind map is published, pass it with `--map` - any
CSV with `blind_id` and `analysis_id`. Nothing reconstructs a map that was not
supplied.

Re-running is safe and does nothing: rebuilding the items would orphan every score
already entered, so a round that exists is left alone.

To replace an obsolete Feedback review pool after creating a consistent SQLite
backup, use:

```bash
python Webapp/backend/scripts/ingest_review_round.py --replace
```

Replacement is restricted to Feedback review (`second-round-p4`). It removes
that review's old items and scores in one transaction, imports the 74-item
pool, and returns it to open and blinded. Pilot review uses the historical
internal key `first-round-p0`. The Pilot review pool came from the Pilot prompt.

### Having more than one admin

A project wants two or three, and creating the second should not need a shell on the
server. An admin can promote any **active** reviewer under the Accounts tab, or from
the command line with `--create-admin` for someone who has no account yet.

Nobody may act on their own account - not to disable it, not to change its role.
That single rule is also what keeps the service from losing its last admin: dropping
active admins to zero means acting on the last one, who by then is the only admin
who can authenticate, so the act would have to be on themselves. A separate
"last admin" check was written and then removed, because it could never fire.

Promoting is refused for an account that is not active. Approving a request and
granting it a role are two decisions, in that order.

An account is in one of four states. `pending` is a request nobody has ruled on.
`active` may sign in. `rejected` was ruled on and refused, and stays refused -
re-registering the same handle does not clear it. `disabled` was active and had
access taken away, which is deliberately distinct from `rejected`: one was never
admitted, the other has scores attached. An admin cannot rule on their own account,
because the last one could otherwise lock everybody out.

Ingest takes about 9 seconds for the 24,327-row space and is idempotent, so it is
safe to re-run.

The concept graph needs `build_graph.py` first: its output is derived from the
mined statements and is deliberately not committed, so it has to be built where it
is used. `ingest_concepts.py` rebuilds those two tables rather than merging into
them - the vocabulary and the edge weights are derived, so a partial update would
leave stale edges behind. Interactive API docs are at `http://127.0.0.1:8000/docs`.

Frontend:

```bash
cd Webapp/frontend && npm install && npm run dev
```

Vite proxies `/api` to `127.0.0.1:8000`, so the browser sees one origin in
development and the CORS allowlist stays short.

Ports are the servers' own flags rather than settings this app invents:
`uvicorn --port 8001` and `npm run dev -- --port 5174`. The one exception is
`FLEX_API_TARGET`, which repoints the Vite proxy when the API is not on 8000 -
Vite has no CLI flag for a proxy target, so there is nothing to defer to.

## Tests

```bash
python -m pytest Webapp/backend/tests -q
```

Offline, no network, no provider calls. Each run uses a throwaway database, so it
never touches `Webapp/backend/flex.db`.

## Auth

scrypt for passwords and opaque server-side session tokens, both standard library
- no `passlib`, no JWT dependency. A session is revoked by deleting one row, which
is the property that matters when a reviewer has to be cut off mid-round; a JWT
stays valid until it expires. Tokens are stored hashed, so a copy of the database
does not hand over live sessions.

The frontend keeps the token in memory only. `localStorage` would leave a
reviewer's session readable by any script that runs on the page, and these
sessions can reach access-controlled review data.

## DFT data import

After the molecular-space ingest, load the processed 24,327-row DFT export:

```bash
python Webapp/backend/scripts/ingest_dft.py
```

The importer covers the same unique `analysis_id` set, is idempotent, and
rejects partial or duplicate identity coverage instead of silently dropping
labels. Rows are marked `complete` or `pending`; descriptor fields for pending
calculations remain null.

## Design tokens

Dark green and white are primary, taken straight from the logo so the app and the
mark are one system: `--flex-green-700` (`#0D6E63`) is the logo tile,
`--flex-green-600` its scatter dots, `--flex-green-300` the atomic number. Other
hues are allowed but confined to the accent and status roles in
`frontend/src/theme.css`. Components reference semantic roles (`--brand`,
`--surface`, `--text`) rather than raw ramps, and every token has a dark-mode
value.

## Screening and DFT data

The [screening result files](../LLM_Virtual_Screening/results/README.md) contain
prompt comparisons and consensus rankings. DFT labels are available through
the processed external-computation export and `ingest_dft.py`. They are
computational descriptors. The experimental tables report measured
performance.

## Anonymous reviewer IDs and existing databases

Published review files use `reviewer1` through `reviewer5` in both Pilot review
and Feedback review. These file identifiers do not migrate or rename existing
login accounts.
The score API selects the reviewer from the authenticated account and updates
by `(item_id, reviewer_id)`; it does not import the CSV reviewer column. The
round loader imports review items, not historical scores. Any future import
into an existing site must use an explicit private lookup to existing accounts
and preserve their database IDs. Never create parallel accounts from public
file IDs. Keep that lookup outside Git in ignored local storage.

The account-creation examples above are for fresh installations. `seed_demo.py`
is for a separate development database and refuses a database containing other
reviewer handles. No production account migration is part of this release.
