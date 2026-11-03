# FLEX web application

Browse the FLEX molecular space, literature knowledge and DFT descriptors, and
conduct blinded expert review. The backend uses FastAPI and SQLite; the
frontend uses React and TypeScript.

## Data and access

Public routes provide molecular-space data, literature records and eligible
review aggregates. Writing scores requires an authenticated reviewer account.
Admin routes manage accounts, rounds and blind maps.

Pipeline tables hold molecules, space versions, projections and DFT labels.
Account tables hold reviewers and sessions. Review tables hold rounds, items
and scores. The review-item table connects a molecule ID to its blind label.
Reviewers see their own scores; round progress counts and unblinded maps use
admin access. A map becomes available through the admin route after explicit
unblinding.

Published score files use `reviewer1` through `reviewer5` across both rounds.
These are file identifiers. Existing login accounts retain their database IDs.
The score API assigns ownership from the authenticated account and updates by
`(item_id, reviewer_id)`. The round loader imports items. Importing score files
into an existing installation requires a privately maintained mapping from
public file identifiers to existing accounts.

## Public review results

Each blinded item's means and decision counts become public after two distinct
reviewers score it, including during an open round. Repeated edits by one
reviewer count once. Unblinding releases the remaining aggregates. Individual
reviews and blind maps retain their role-based access restrictions.

## Run the backend

From the repository root:

```bash
pip install -r Webapp/backend/requirements.txt
pip install -e .
python Webapp/backend/scripts/ingest.py
python Webapp/backend/scripts/ingest_dft.py
python Webapp/backend/scripts/ingest_insights.py
python Knowledge_Graph/scripts/build_graph.py
python Webapp/backend/scripts/ingest_concepts.py
uvicorn Webapp.backend.flex_api.main:app --reload
```

Ingest loads the 24,327-row space and is idempotent. DFT ingest requires the
same unique `analysis_id` set and rejects incomplete identity coverage or
duplicates. `complete` DFT rows contain descriptors; `pending` rows have null
descriptor fields. The concept-graph build reads the mined statements, and
concept ingest replaces the derived vocabulary and edge tables.

The API defaults to `127.0.0.1:8000`; interactive API documentation is at
`http://127.0.0.1:8000/docs`. For another deployment interface or port, use
Uvicorn's `--host` and `--port` options. Set `FLEX_CORS_ORIGINS` to the allowed
frontend origins.

## Accounts

Create accounts for a fresh installation using the CLI; each command prompts
for a password and preserves an existing handle:

```bash
python Webapp/backend/scripts/ingest.py --skip-projection --create-admin admin
python Webapp/backend/scripts/ingest.py --skip-projection --create-reviewer reviewer1
```

`--display-name` sets the displayed name and defaults to the handle. For
request-based registration, set `FLEX_INVITE_CODE` in the server environment.
The sign-in page then displays a *Request an account* link. Requests start as
`pending`; an admin approves them under Accounts before sign-in is enabled.
An admin can promote an active reviewer. Account states are `pending`,
`active`, `rejected` and `disabled`. Administrators cannot change their own
account's status or role. Applicants check approval by signing in.

Passwords use scrypt. Sessions use opaque tokens stored as hashes on the
server; deleting a session revokes it. The frontend holds the active token
in memory.

## Load a review round

```bash
python Webapp/backend/scripts/ingest_review_round.py
```

This creates `second-round-p4` from the 74 structures in
`LLM_Virtual_Screening/results/second_round/expert_review/`, preserving blind
labels `R2_001` through `R2_074`. Cards provide chemical structures and DFT
context while blinding origin, model, prompt and LLM scores. The second-round
SMILES join to the internal pool's `analysis_id`.

An existing round is preserved on repeated import. A first-round import uses
an explicit `--map` CSV with `blind_id` and `analysis_id` columns. For an
intentional second-round replacement, first create a consistent SQLite backup,
then run:

```bash
python Webapp/backend/scripts/ingest_review_round.py --replace
```

This replaces `second-round-p4` items and scores in one transaction and sets
the round to open and blinded.

`Webapp/backend/scripts/seed_demo.py --dev` creates the synthetic review round
used in the [walkthrough](../docs/demo.md). Use a separate development database;
the script accepts only the demonstration reviewer handles in that database.

## Run the frontend

```bash
cd Webapp/frontend
npm install
npm run dev
```

Vite proxies `/api` to `127.0.0.1:8000`. Set `FLEX_API_TARGET` to change the
backend proxy target; use `npm run dev -- --port 5174` to change the frontend
port.

## Layout and visual settings

`backend/flex_api/` contains configuration, database models, schemas,
authentication, depiction and routes. `backend/scripts/` contains ingest and
seed commands; `backend/tests/` contains API tests. `frontend/src/` contains
the application, API client, molecular-space view and knowledge view.

The design tokens in `frontend/src/theme.css` use the FLEX logo's green and
white palette. Components use semantic roles such as `--brand`, `--surface`
and `--text`; tokens include dark-mode values.

## Tests

```bash
python -m pytest Webapp/backend/tests -q
```

Tests run offline with temporary databases.
