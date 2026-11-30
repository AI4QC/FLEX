"""
API tests, weighted towards the two properties that matter most:
a blinded round must not leak molecule identity, and reviewers must not be able
to read each other's scores.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from .conftest import login

# What the protocol withholds from reviewers: origin, role labels, analysis ID, and
# sampling reason. Not the structure - a chemist cannot score a molecule unseen,
# and the model-facing candidate cards carry SMILES for the same reason.
PROVENANCE_FIELDS = ("analysis_id", "molecule_id", "origin", "roles", "nominated_by", "name")


def test_health_needs_no_auth(client: TestClient) -> None:
    assert client.get("/api/health").json()["status"] == "ok"


def test_reads_are_public(client: TestClient) -> None:
    """Molecular-space reads need no login; the site is meant to be browsable."""
    for path in ("/api/molecules", "/api/spaces"):
        assert client.get(path).status_code == 200, path


def test_only_attributable_review_reads_require_login(client: TestClient) -> None:
    """Aggregated results and the round list are public; anything that says who
    voted which way is not, because that is what would break mutual blindness."""
    assert client.get("/api/review/rounds").status_code == 200
    for path in (
        "/api/review/rounds/round-a/items",
        "/api/review/rounds/round-a/my-scores",
        "/api/review/rounds/round-a/progress",
        "/api/review/rounds/round-a/unblinded",
    ):
        assert client.get(path).status_code == 401, path


def test_writes_require_login(client: TestClient, fixture_data) -> None:
    response = client.put(
        "/api/review/rounds/round-a/scores",
        json={"blind_label": "B001", "decision": "accept"},
    )
    assert response.status_code == 401


def test_login_rejects_bad_password_and_unknown_handle(client: TestClient, fixture_data) -> None:
    bad_pw = client.post("/api/auth/login", json={"handle": "reviewer1", "password": "wrong"})
    unknown = client.post("/api/auth/login", json={"handle": "nobody", "password": "wrong"})
    assert bad_pw.status_code == unknown.status_code == 401
    # Identical message, so the response does not reveal which handles exist.
    assert bad_pw.json()["detail"] == unknown.json()["detail"]


def test_logout_revokes_the_session(client: TestClient, fixture_data) -> None:
    headers = login(client, "reviewer1", "pw-reviewer1")
    assert client.get("/api/auth/me", headers=headers).status_code == 200
    assert client.post("/api/auth/logout", headers=headers).status_code == 204
    assert client.get("/api/auth/me", headers=headers).status_code == 401


def test_blinded_items_show_structure_but_hide_provenance(
    client: TestClient, fixture_data
) -> None:
    headers = login(client, "reviewer1", "pw-reviewer1")
    items = client.get("/api/review/rounds/round-a/items", headers=headers).json()
    assert {item["blind_label"] for item in items} == {"B001", "B002"}
    for item in items:
        # The structure is required: scoring oxidative stability or
        # synthesizability without it is guesswork.
        assert item["smiles_canonical"], "reviewers need the structure"
        for field in PROVENANCE_FIELDS:
            assert field not in item, f"{field} leaked into a blinded item"
    b001 = next(item for item in items if item["blind_label"] == "B001")
    assert b001["pubchem_cid"] is None, "the P4 identity map is round-scoped"


def test_second_round_items_include_frozen_pubchem_identity(
    client: TestClient, fixture_data, session
) -> None:
    from Webapp.backend.flex_api.models import Molecule, ReviewRound

    round_ = session.query(ReviewRound).filter_by(name="round-a").one()
    round_.name = "second-round-p4"
    session.query(Molecule).filter_by(analysis_id="mol_0001").one().smiles_canonical = (
        "O=C1C=C(C(F)(F)F)C(=O)O1"
    )
    session.query(Molecule).filter_by(analysis_id="mol_9999").one().smiles_canonical = (
        "N#Cc1cccc(F)c1C(F)(F)F"
    )
    session.commit()

    headers = login(client, "reviewer1", "pw-reviewer1")
    items = client.get("/api/review/rounds/second-round-p4/items", headers=headers).json()
    b001 = next(item for item in items if item["blind_label"] == "B001")
    assert b001["pubchem_cid"] == "2777531"
    assert b001["cas"] == "700-27-6"
    assert b001["pubchem_match_scope"] == "exact_structure"
    b002 = next(item for item in items if item["blind_label"] == "B002")
    assert b002["pubchem_cid"] == "2774783"
    assert b002["cas"] == "261951-81-9"


def test_first_round_items_include_frozen_pubchem_identity(
    client: TestClient, fixture_data, session
) -> None:
    from Webapp.backend.flex_api.models import Molecule, ReviewRound

    round_ = session.query(ReviewRound).filter_by(name="round-a").one()
    round_.name = "first-round-p0"
    session.query(Molecule).filter_by(analysis_id="mol_0001").one().smiles_canonical = (
        "COC(=O)c1ccc(C#N)c(C(F)(F)F)c1"
    )
    session.query(Molecule).filter_by(analysis_id="mol_9999").one().smiles_canonical = (
        "O=C1CCC(F)O1"
    )
    session.commit()

    headers = login(client, "reviewer1", "pw-reviewer1")
    items = client.get("/api/review/rounds/first-round-p0/items", headers=headers).json()
    b001 = next(item for item in items if item["blind_label"] == "B001")
    assert b001["pubchem_cid"] == "67421548"
    assert b001["cas"] == "1233243-95-2"
    assert b001["pubchem_match_scope"] == "exact_structure"


@pytest.mark.parametrize(
    ("slug", "round_name", "labels", "smiles", "candidate_names"),
    [
        (
            "first-round-p0",
            "Pilot review",
            ("B001", "B002"),
            ("COC(=O)c1ccc(C#N)c(C(F)(F)F)c1", "O=C1CCC(F)O1"),
            ("P001", "P002"),
        ),
        (
            "second-round-p4",
            "Feedback review",
            ("R2_001", "R2_002"),
            ("N#Cc1cccc(OC(F)(F)F)c1F", "O=C1C=C(C(F)(F)F)C(=O)O1"),
            ("F001", "P031"),
        ),
    ],
)
def test_published_names_are_available_only_in_unblinded_public_results(
    client: TestClient, fixture_data, session, slug, round_name, labels, smiles, candidate_names
) -> None:
    from Webapp.backend.flex_api.models import ReviewItem, ReviewRound

    round_ = session.query(ReviewRound).filter_by(name="round-a").one()
    round_.name = slug
    items = session.query(ReviewItem).filter_by(round_id=round_.id).order_by(ReviewItem.id)
    for item, label, structure in zip(items, labels, smiles, strict=True):
        item.blind_label = label
        item.molecule.smiles_canonical = structure
    session.commit()

    list_url = "/api/review/rounds"
    results_url = f"{list_url}/{slug}/results"
    names_url = f"{list_url}?published_names=true"
    listed = client.get(names_url).json()[0]
    assert listed["name"] == slug
    assert "published_name" not in listed
    blinded = client.get(results_url).json()
    assert tuple(item["blind_label"] for item in blinded["items"]) == labels
    assert all("published_name" not in item and item["analysis_id"] is None for item in blinded["items"])

    reviewer = login(client, "reviewer1", "pw-reviewer1")
    items_url = f"{list_url}/{slug}/items"
    scoring_items = client.get(items_url, headers=reviewer).json()
    assert all("published_name" not in item for item in scoring_items)

    admin = login(client, "boss", "pw-boss")
    assert client.post(f"{list_url}/{slug}/unblind", headers=admin).status_code == 200
    assert client.get(items_url, headers=reviewer).json() == scoring_items

    assert "published_name" not in client.get(list_url).json()[0]
    assert client.get(names_url).json()[0]["published_name"] == round_name
    published = client.get(results_url).json()
    assert published["round"] == slug
    assert tuple(item["published_name"] for item in published["items"]) == candidate_names
    assert tuple(item["analysis_id"] for item in published["items"]) == ("mol_0001", "mol_9999")


def test_blinded_structure_is_addressed_by_label_not_analysis_id(
    client: TestClient, fixture_data
) -> None:
    headers = login(client, "reviewer1", "pw-reviewer1")
    response = client.get(
        "/api/review/rounds/round-a/items/B001/structure.svg", headers=headers
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("image/svg+xml")
    assert "<svg" in response.text
    # Anonymous callers get nothing, and an unknown label is a 404.
    assert client.get("/api/review/rounds/round-a/items/B001/structure.svg").status_code == 401
    assert (
        client.get(
            "/api/review/rounds/round-a/items/B999/structure.svg", headers=headers
        ).status_code
        == 404
    )


def test_public_structure_endpoint_renders_svg(client: TestClient, fixture_data) -> None:
    response = client.get("/api/molecules/mol_0001/structure.svg")
    assert response.status_code == 200, "structures are public, like the rest of the reads"
    assert "<svg" in response.text
    assert "immutable" in response.headers.get("cache-control", "")
    assert client.get("/api/molecules/mol_0000/structure.svg").status_code == 404


def test_reviewer_cannot_read_another_reviewers_scores(client: TestClient, fixture_data) -> None:
    reviewer1 = login(client, "reviewer1", "pw-reviewer1")
    reviewer2 = login(client, "reviewer2", "pw-reviewer2")
    client.put(
        "/api/review/rounds/round-a/scores",
        headers=reviewer1,
        json={"blind_label": "B001", "overall_priority": 5, "decision": "accept"},
    )
    assert len(client.get("/api/review/rounds/round-a/my-scores", headers=reviewer1).json()) == 1
    # reviewer2 scored nothing, so reviewer2 sees nothing - not reviewer1's verdict.
    assert client.get("/api/review/rounds/round-a/my-scores", headers=reviewer2).json() == []


def test_score_upsert_is_idempotent_per_reviewer(client: TestClient, fixture_data) -> None:
    reviewer1 = login(client, "reviewer1", "pw-reviewer1")
    for priority in (2, 4):
        response = client.put(
            "/api/review/rounds/round-a/scores",
            headers=reviewer1,
            json={"blind_label": "B001", "overall_priority": priority, "decision": "uncertain"},
        )
        assert response.status_code == 200
    scores = client.get("/api/review/rounds/round-a/my-scores", headers=reviewer1).json()
    assert len(scores) == 1 and scores[0]["overall_priority"] == 4


def test_score_rejects_bad_decision_and_unknown_label(client: TestClient, fixture_data) -> None:
    reviewer1 = login(client, "reviewer1", "pw-reviewer1")
    bad_decision = client.put(
        "/api/review/rounds/round-a/scores",
        headers=reviewer1,
        json={"blind_label": "B001", "decision": "maybe"},
    )
    unknown_label = client.put(
        "/api/review/rounds/round-a/scores",
        headers=reviewer1,
        json={"blind_label": "B999", "decision": "accept"},
    )
    assert bad_decision.status_code == 422
    assert unknown_label.status_code == 404


def test_reviewer_cannot_reach_admin_routes(client: TestClient, fixture_data) -> None:
    reviewer1 = login(client, "reviewer1", "pw-reviewer1")
    for path in (
        "/api/review/rounds/round-a/progress",
        "/api/review/rounds/round-a/unblinded",
    ):
        assert client.get(path, headers=reviewer1).status_code == 403, path
    assert client.post("/api/review/rounds/round-a/unblind", headers=reviewer1).status_code == 403


def test_admin_progress_reports_coverage_without_verdicts(client: TestClient, fixture_data) -> None:
    reviewer1 = login(client, "reviewer1", "pw-reviewer1")
    client.put(
        "/api/review/rounds/round-a/scores",
        headers=reviewer1,
        json={"blind_label": "B001", "decision": "accept"},
    )
    boss = login(client, "boss", "pw-boss")
    progress = client.get("/api/review/rounds/round-a/progress", headers=boss).json()
    assert progress["items"] == 2
    assert progress["scored_by_reviewer"] == {"reviewer1": 1}
    # Coverage only: no decision or score value anywhere in the payload.
    assert "accept" not in str(progress)


def test_unblinded_map_is_refused_until_the_round_is_unblinded(
    client: TestClient, fixture_data
) -> None:
    boss = login(client, "boss", "pw-boss")
    assert client.get("/api/review/rounds/round-a/unblinded", headers=boss).status_code == 409
    assert client.post("/api/review/rounds/round-a/unblind", headers=boss).status_code == 200
    revealed = client.get("/api/review/rounds/round-a/unblinded", headers=boss).json()
    assert {item["analysis_id"] for item in revealed} == {"mol_0001", "mol_9999"}


def test_reviewer_items_stay_blinded_after_unblinding(client: TestClient, fixture_data) -> None:
    boss = login(client, "boss", "pw-boss")
    client.post("/api/review/rounds/round-a/unblind", headers=boss)
    reviewer1 = login(client, "reviewer1", "pw-reviewer1")
    for item in client.get("/api/review/rounds/round-a/items", headers=reviewer1).json():
        for field in PROVENANCE_FIELDS:
            assert field not in item


def test_closed_round_refuses_new_scores(client: TestClient, fixture_data) -> None:
    boss = login(client, "boss", "pw-boss")
    client.post("/api/review/rounds/round-a/unblind", headers=boss)
    reviewer1 = login(client, "reviewer1", "pw-reviewer1")
    response = client.put(
        "/api/review/rounds/round-a/scores",
        headers=reviewer1,
        json={"blind_label": "B001", "decision": "accept"},
    )
    assert response.status_code == 409


def test_molecule_filters(client: TestClient, fixture_data) -> None:
    headers = login(client, "reviewer1", "pw-reviewer1")
    seed = client.get("/api/molecules?origin=seed", headers=headers).json()
    assert [m["analysis_id"] for m in seed] == ["mol_0001"]
    ether = client.get("/api/molecules?family=ether", headers=headers).json()
    assert len(ether) == 1 and ether[0]["electrolyte_family"] == "ether"
    assert client.get("/api/molecules?q=S1(=O)", headers=headers).json() != []


def test_unknown_molecule_and_missing_dft(client: TestClient, fixture_data) -> None:
    headers = login(client, "reviewer1", "pw-reviewer1")
    assert client.get("/api/molecules/mol_0000", headers=headers).status_code == 404
    assert client.get("/api/molecules/mol_0001/dft", headers=headers).status_code == 404


def test_space_summary_and_families_are_public(client: TestClient, fixture_data, session) -> None:
    from Webapp.backend.flex_api.models import Molecule, Projection, SpaceVersion

    version = SpaceVersion(name="sum-space", method="smiles_transformer", n_molecules=2, n_clusters=1)
    session.add(version)
    session.flush()
    for molecule in session.scalars(select_molecules()):
        session.add(
            Projection(
                space_version_id=version.id,
                molecule_id=molecule.id,
                x=1.0,
                y=2.0,
                cluster_label=-1 if molecule.origin == "generated" else 0,
            )
        )
    session.commit()

    summary = client.get("/api/spaces/sum-space/summary")
    assert summary.status_code == 200
    body = summary.json()
    assert body["n_seed"] == 1 and body["n_generated"] == 1
    assert body["n_noise"] == 1 and body["noise_fraction"] == 0.5

    families = client.get("/api/spaces/sum-space/families")
    assert families.status_code == 200
    assert {entry["electrolyte_family"] for entry in families.json()} == {"ether", "sulfone"}


def select_molecules():
    from sqlalchemy import select

    from Webapp.backend.flex_api.models import Molecule

    return select(Molecule).order_by(Molecule.id)


def test_open_round_releases_aggregates_after_two_reviewers(
    client: TestClient, fixture_data
) -> None:
    initial = client.get("/api/review/rounds/round-a/results").json()
    assert all(item["withheld"] and item["n_reviewers"] == 0 for item in initial["items"])
    reviewer1 = login(client, "reviewer1", "pw-reviewer1")
    reviewer2 = login(client, "reviewer2", "pw-reviewer2")
    fields = (
        "plausibility", "oxidative_stability", "interphase_forming",
        "synthetic_accessibility", "safety_concern", "overall_priority",
    )
    for headers, priority, decision in ((reviewer1, 5, "accept"), (reviewer2, 1, "reject")):
        response = client.put(
            "/api/review/rounds/round-a/scores",
            headers=headers,
            json={
                "blind_label": "B001", "decision": decision,
                **{field: priority for field in fields},
            },
        )
        assert response.status_code == 200

    results = client.get("/api/review/rounds/round-a/results")
    assert results.status_code == 200, "results must not require a login"
    body = results.json()
    b001 = next(item for item in body["items"] if item["blind_label"] == "B001")
    assert body["is_open"] is True and body["blinded"] is True
    assert body["min_reviewers_for_release"] == 2
    assert b001["n_reviewers"] == 2 and b001["withheld"] is False
    assert all(b001[f"mean_{field}"] == 3.0 for field in fields)
    assert (b001["accept"], b001["reject"], b001["uncertain"]) == (1, 1, 0)
    assert all(item["analysis_id"] is None for item in body["items"])
    b002 = next(item for item in body["items"] if item["blind_label"] == "B002")
    assert b002["withheld"] is True and b002["mean_overall_priority"] is None
    # No handle anywhere: attribution is what would break the blind.
    for handle in ("reviewer1", "reviewer2", "boss"):
        assert handle not in str(body)


def test_single_reviewer_aggregate_is_withheld_while_blinded(
    client: TestClient, fixture_data
) -> None:
    reviewer1 = login(client, "reviewer1", "pw-reviewer1")
    # Editing a score does not add a second reviewer.
    for priority in (2, 4):
        response = client.put(
            "/api/review/rounds/round-a/scores",
            headers=reviewer1,
            json={"blind_label": "B002", "overall_priority": priority, "decision": "accept"},
        )
        assert response.status_code == 200
    # A second reviewer on another item does not release this item's aggregate.
    reviewer2 = login(client, "reviewer2", "pw-reviewer2")
    response = client.put(
        "/api/review/rounds/round-a/scores", headers=reviewer2,
        json={"blind_label": "B001", "overall_priority": 5, "decision": "accept"},
    )
    assert response.status_code == 200
    body = client.get("/api/review/rounds/round-a/results").json()
    assert body["n_reviewers_submitted"] == 2
    assert all(item["withheld"] for item in body["items"])
    b002 = next(item for item in body["items"] if item["blind_label"] == "B002")
    # One submission means the "average" would be that reviewer's raw score.
    assert b002["n_reviewers"] == 1 and b002["withheld"] is True
    assert b002["mean_overall_priority"] is None
    assert (b002["accept"], b002["reject"], b002["uncertain"]) == (0, 0, 0)


def test_closing_the_round_releases_single_reviewer_items(
    client: TestClient, fixture_data
) -> None:
    reviewer1 = login(client, "reviewer1", "pw-reviewer1")
    client.put(
        "/api/review/rounds/round-a/scores",
        headers=reviewer1,
        json={"blind_label": "B002", "overall_priority": 4, "decision": "accept"},
    )
    boss = login(client, "boss", "pw-boss")
    client.post("/api/review/rounds/round-a/unblind", headers=boss)
    body = client.get("/api/review/rounds/round-a/results").json()
    b002 = next(item for item in body["items"] if item["blind_label"] == "B002")
    assert b002["withheld"] is False and b002["mean_overall_priority"] == 4.0


def _score(client: TestClient, headers: dict[str, str], label: str, priority: int, decision: str):
    return client.put(
        "/api/review/rounds/round-a/scores",
        headers=headers,
        json={"blind_label": label, "overall_priority": priority, "decision": decision},
    )


def test_by_reviewer_is_admin_only_and_needs_unblinding(client: TestClient, fixture_data) -> None:
    reviewer1 = login(client, "reviewer1", "pw-reviewer1")
    _score(client, reviewer1, "B001", 5, "accept")

    assert client.get("/api/review/rounds/round-a/by-reviewer").status_code == 401
    assert client.get("/api/review/rounds/round-a/by-reviewer", headers=reviewer1).status_code == 403

    boss = login(client, "boss", "pw-boss")
    # Blinded rounds refuse: reports are frozen before they are compared.
    assert client.get("/api/review/rounds/round-a/by-reviewer", headers=boss).status_code == 409


def test_by_reviewer_attributes_each_expert_after_unblinding(
    client: TestClient, fixture_data
) -> None:
    reviewer1 = login(client, "reviewer1", "pw-reviewer1")
    reviewer2 = login(client, "reviewer2", "pw-reviewer2")
    _score(client, reviewer1, "B001", 5, "accept")
    _score(client, reviewer2, "B001", 1, "reject")
    _score(client, reviewer1, "B002", 3, "uncertain")

    boss = login(client, "boss", "pw-boss")
    client.post("/api/review/rounds/round-a/unblind", headers=boss)
    body = client.get("/api/review/rounds/round-a/by-reviewer", headers=boss).json()

    b001 = next(item for item in body["items"] if item["blind_label"] == "B001")
    assert {cell["reviewer"] for cell in b001["scores"]} == {"reviewer1", "reviewer2"}
    gh_cell = next(cell for cell in b001["scores"] if cell["reviewer"] == "reviewer1")
    assert (gh_cell["overall_priority"], gh_cell["decision"]) == (5, "accept")

    summaries = {entry["reviewer"]: entry for entry in body["reviewers"]}
    assert summaries["reviewer1"]["n_scored"] == 2
    assert summaries["reviewer1"]["mean_overall_priority"] == 4.0
    assert summaries["reviewer2"]["n_scored"] == 1 and summaries["reviewer2"]["reject"] == 1


def test_results_reveal_identity_only_after_unblinding(client: TestClient, fixture_data) -> None:
    reviewer1 = login(client, "reviewer1", "pw-reviewer1")
    reviewer2 = login(client, "reviewer2", "pw-reviewer2")
    _score(client, reviewer1, "B001", 4, "accept")
    _score(client, reviewer2, "B001", 2, "reject")

    blinded = client.get("/api/review/rounds/round-a/results").json()
    assert all(item["analysis_id"] is None for item in blinded["items"]), (
        "publishing the blind map is the one thing the label exists to prevent"
    )

    boss = login(client, "boss", "pw-boss")
    client.post("/api/review/rounds/round-a/unblind", headers=boss)
    revealed = client.get("/api/review/rounds/round-a/results").json()
    b001 = next(item for item in revealed["items"] if item["blind_label"] == "B001")
    assert b001["analysis_id"] == "mol_0001"


def _graph_fixture(session):
    from Webapp.backend.flex_api.models import (
        GraphTerm,
        InsightDocument,
        StructureInsight,
        TermLink,
    )

    # Rebuild rather than append: both graph tests call this, and fixture_data
    # only clears the review tables, so appending would double every row.
    for table in (TermLink, StructureInsight, GraphTerm, InsightDocument):
        session.query(table).delete()
    session.commit()

    conductivity = GraphTerm(kind="target", name="ionic conductivity", n_documents=9)
    stability = GraphTerm(kind="target", name="oxidation stability", n_documents=5)
    homo = GraphTerm(kind="descriptor", name="homo", n_documents=7)
    session.add_all([conductivity, stability, homo])
    session.flush()
    session.add_all(
        [
            TermLink(target_id=conductivity.id, descriptor_id=homo.id, n_documents=6),
            TermLink(target_id=stability.id, descriptor_id=homo.id, n_documents=4),
        ]
    )
    document = InsightDocument(
        doc_id="10.1000_test.1", doi="10.1000/test.1", application="LIB", confidence="high"
    )
    session.add(document)
    session.flush()
    session.add(
        StructureInsight(
            document_id=document.id,
            structural_feature="fluorination degree",
            effect_on_property="raises oxidative stability",
        )
    )
    session.commit()


def test_graph_endpoints_are_public_and_traverse_both_ways(
    client: TestClient, fixture_data, session
) -> None:
    _graph_fixture(session)

    summary = client.get("/api/graph/summary")
    assert summary.status_code == 200, "graph reads are public like the rest"
    assert summary.json()["n_links"] >= 2

    targets = client.get("/api/graph/terms?kind=target").json()
    assert targets[0]["name"] == "ionic conductivity", "ordered by document count"

    # target -> descriptor
    forward = client.get("/api/graph/links?target=ionic+conductivity").json()
    assert [(row["descriptor"], row["n_documents"]) for row in forward] == [("homo", 6)]

    # descriptor -> target, the reverse direction the graph view walks
    back = client.get("/api/graph/links?descriptor=homo").json()
    assert [row["target"] for row in back] == ["ionic conductivity", "oxidation stability"]
    assert [row["n_documents"] for row in back] == [6, 4], "heaviest edge first"


def test_structure_insights_are_searchable_with_their_source(
    client: TestClient, fixture_data, session
) -> None:
    _graph_fixture(session)
    hits = client.get("/api/graph/insights?q=fluorination").json()
    assert len(hits) == 1
    assert hits[0]["effect_on_property"] == "raises oxidative stability"
    # Every statement carries the paper it came from, since it is evidence, not a fact.
    assert hits[0]["doi"] == "10.1000/test.1"
    assert client.get("/api/graph/insights?q=nothing-matches-this").json() == []
