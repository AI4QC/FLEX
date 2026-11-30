"""FastAPI application entry point.

Run from the repository root:

    uvicorn Webapp.backend.flex_api.main:app --reload
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .db import Base, engine
from .migrate import add_account_status
from .routers import accounts, auth, graph, molecules, review

@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


# Applied before the app serves anything: an old database would otherwise raise
# on the first query against a column that is not there yet.
add_account_status(engine)

app = FastAPI(
    lifespan=lifespan,
    title="FLEX API",
    version="0.1.0",
    description=(
        "Read access to the FLEX molecular space and screening data, plus the "
        "blinded expert-review workflow. Serves unpublished research data: see "
        "docs/workflow_claim_boundaries.md before exposing this beyond localhost."
    ),
)

# Explicit origins only. A wildcard here plus credentialed requests would let any
# page a reviewer visits read this API as that reviewer.
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(accounts.router)
app.include_router(auth.router)
app.include_router(graph.router)
app.include_router(molecules.router)
app.include_router(review.router)


@app.get("/api/health", tags=["meta"])
def health() -> dict[str, str]:
    return {"status": "ok", "service": "flex-api"}
