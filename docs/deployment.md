# Deploying the web service

## Current production service

The maintained deployment is available at
[**https://flex.qcatlab.com/**](https://flex.qcatlab.com/). A Cloudflare Named
Tunnel terminates the public HTTPS route and forwards it to the Windows lab
host at `127.0.0.1:8000`; no public IP or router port is required. One backend
process serves the compiled frontend and `/api/*` from the same origin.

The tunnel and backend run as automatically started Windows services. Runtime
configuration, the SQLite database, logs, backups and frontend build output are
kept outside the Git working tree. The former Tailscale Funnel route is closed.
Back up SQLite consistently before every database mutation.

The split frontend/API deployment below remains a supported alternative.

The two halves go to different places, and that is not a workaround. The interface
is static files; the API is a FastAPI process with a database behind it. GitHub
Pages can serve the first and cannot run the second.

```
GitHub Pages                       a host that can run a process
┌──────────────────┐               ┌──────────────────────────┐
│ built frontend   │ ──HTTPS──────▶│ FastAPI + SQLite         │
│ VITE_API_BASE ───┼───────────────┤ FLEX_CORS_ORIGINS names  │
│ baked in at      │◀──CORS────────┤ the Pages origin exactly │
│ build time       │               └──────────────────────────┘
└──────────────────┘
```

## Why the API base is baked in

Every call in `api.ts` used to be a relative `/api/...`, which works in development
because Vite proxies it, and fails on Pages because there is no proxy - the path
resolves against the Pages origin and 404s.

`VITE_API_BASE` is read at **build** time, not runtime, because a static host has
nothing to read a runtime setting from. Moving the API means rebuilding the site.
Leave it unset for local development and the paths stay relative, so the proxy keeps
working and nothing changes.

## Frontend

`.github/workflows/pages.yml` builds and deploys on a push to `main` that touches
`Webapp/frontend/`. Two repository variables, under
**Settings → Secrets and variables → Actions → Variables**:

| variable | value |
|---|---|
| `FLEX_PAGES_API_BASE` | where the API answers, e.g. `https://flex-api.example.org`. **Required** - the job fails rather than publishing a site that loads and then does nothing. |
| `FLEX_PAGES_BASE_PATH` | only for a custom domain, where the site sits at the root: set `/`. Otherwise it defaults to `/<repo>/`, which is where a project site lives. |

The workflow also copies `index.html` to `404.html`. Pages has no rewrite rules and
this app routes in the browser, so without that a reload on any deep link returns
Pages' own 404.

## API

Run it anywhere that can hold a process and a file: Fly.io, Railway, a lab machine
behind a reverse proxy.

```bash
FLEX_CORS_ORIGINS=https://<org>.github.io \
FLEX_INVITE_CODE=<shared secret> \
uvicorn Webapp.backend.flex_api.main:app --host 0.0.0.0 --port 8000
```

`FLEX_CORS_ORIGINS` must name the Pages origin **exactly** - scheme, host, no
trailing slash, no wildcard. Several origins are comma-separated. A wildcard is not
supported and should not be added: this service holds unpublished research data, and
`*` would let any page on the internet make authenticated requests on a signed-in
reviewer's behalf.

The session token lives in memory and travels as an `Authorization` header, not a
cookie, so there is no third-party cookie problem and no `SameSite` to tune. The
allowlist already permits that header.

## Before it is public

- **Serve the API over HTTPS.** The token is a bearer credential; over plain HTTP
  anyone on the path can take it and become that reviewer.
- **Set `FLEX_INVITE_CODE`, or leave registration closed.** Unset means the endpoint
  returns 403 and no sign-up link appears, which is the safe default.
- **Decide what the database holds.** Everything readable without an account is
  public the moment this is: the molecular space, the DFT labels, the knowledge
  graph, and aggregate review results. Per-reviewer scores stay behind an admin
  session and an unblinded round. `docs/workflow_claim_boundaries.md` is the rule.
- **The demo round is synthetic.** `seed_demo.py` prefixes rounds with `demo-`;
  drop them before showing the service to anyone who might read a seeded score as
  evidence.
