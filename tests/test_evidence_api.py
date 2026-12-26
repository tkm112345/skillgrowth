from datetime import datetime, timezone

import pymupdf

from app import llm
from app.models import EvidenceEntry


def _enable_skill_extraction(client):
    client.put(
        "/api/settings",
        json={
            "openai_base_url": "https://api.openai.com/v1",
            "openai_api_key": "test-key",
            "llm_model": "gpt-4o-mini",
            "llm_vision_model": "gpt-4o-mini",
            "skill_extraction_enabled": True,
        },
    )


def test_add_text_evidence_links_extracted_skills(client, monkeypatch):
    _enable_skill_extraction(client)

    def fake_extract(text, existing_skills, settings):
        return [{"mention_text": text, "skill_id": None, "name": "Python", "category": "技術"}]

    monkeypatch.setattr(llm, "extract_and_match_text", fake_extract)

    resp = client.post("/api/evidence/text", json={"source_type": "checkin", "text": "did some Python work"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["evidence"]["source_type"] == "checkin"
    assert len(body["linked_skills"]) == 1
    assert body["linked_skills"][0]["name"] == "Python"

    skills = client.get("/api/skills").json()
    assert [s["name"] for s in skills] == ["Python"]

    evidence = client.get("/api/evidence").json()
    assert len(evidence) == 1


def test_second_checkin_reuses_matched_skill(client, monkeypatch):
    _enable_skill_extraction(client)
    calls = {"n": 0}

    def fake_extract(text, existing_skills, settings):
        calls["n"] += 1
        if existing_skills:
            return [{"mention_text": text, "skill_id": existing_skills[0]["id"], "name": None, "category": None}]
        return [{"mention_text": text, "skill_id": None, "name": "Python", "category": "技術"}]

    monkeypatch.setattr(llm, "extract_and_match_text", fake_extract)

    client.post("/api/evidence/text", json={"source_type": "checkin", "text": "Python again"})
    client.post("/api/evidence/text", json={"source_type": "checkin", "text": "more Python"})

    skills = client.get("/api/skills").json()
    assert len(skills) == 1
    assert skills[0]["evidence_count"] == 2


def test_differently_cased_match_without_skill_id_reuses_existing_skill(client, monkeypatch):
    """The LLM isn't guaranteed to return skill_id for an existing skill —
    it's only given existing names (see services.existing_skills_payload).
    A differently-cased name match (skill_id: None, name: "python" when
    "Python" already exists) must still reuse the existing skill rather than
    creating a case-insensitive duplicate (the invariant services.upsert_skill
    and the DB's ux_skill_name_nocase index both exist to protect)."""
    _enable_skill_extraction(client)

    def fake_extract(text, existing_skills, settings):
        return [{"mention_text": text, "skill_id": None, "name": "Python", "category": "技術"}]

    monkeypatch.setattr(llm, "extract_and_match_text", fake_extract)
    client.post("/api/evidence/text", json={"source_type": "checkin", "text": "did some Python work"})

    def fake_extract_lowercase(text, existing_skills, settings):
        return [{"mention_text": text, "skill_id": None, "name": "python", "category": "技術"}]

    monkeypatch.setattr(llm, "extract_and_match_text", fake_extract_lowercase)
    client.post("/api/evidence/text", json={"source_type": "checkin", "text": "more python"})

    skills = client.get("/api/skills").json()
    assert len(skills) == 1
    assert skills[0]["evidence_count"] == 2


def test_list_evidence_months_groups_by_year_month(client, session):
    session.add(
        EvidenceEntry(source_type="checkin", raw_input="a", created_at=datetime(2024, 1, 5, tzinfo=timezone.utc))
    )
    session.add(
        EvidenceEntry(source_type="checkin", raw_input="b", created_at=datetime(2024, 1, 20, tzinfo=timezone.utc))
    )
    session.add(
        EvidenceEntry(source_type="checkin", raw_input="c", created_at=datetime(2024, 3, 1, tzinfo=timezone.utc))
    )
    session.commit()

    resp = client.get("/api/evidence/months")
    assert resp.status_code == 200
    assert resp.json() == [
        {"year": 2024, "month": 3, "count": 1},
        {"year": 2024, "month": 1, "count": 2},
    ]


def test_list_evidence_filters_by_year_and_month(client, session):
    session.add(
        EvidenceEntry(source_type="checkin", raw_input="jan", created_at=datetime(2024, 1, 5, tzinfo=timezone.utc))
    )
    session.add(
        EvidenceEntry(source_type="checkin", raw_input="mar", created_at=datetime(2024, 3, 1, tzinfo=timezone.utc))
    )
    session.commit()

    body = client.get("/api/evidence?year=2024&month=1").json()
    assert [e["raw_input"] for e in body] == ["jan"]


def test_add_image_evidence_over_limit_is_rejected(client):
    oversized = b"x" * (10 * 1024 * 1024 + 1)
    resp = client.post(
        "/api/evidence/image",
        files={"file": ("big.png", oversized, "image/png")},
        data={"source_type": "certification"},
    )
    assert resp.status_code == 400

    assert client.get("/api/evidence").json() == []


def test_add_image_evidence_rejects_unsupported_extension(client):
    resp = client.post(
        "/api/evidence/image",
        files={"file": ("cert.svg", b"<svg onload=alert(1)></svg>", "image/svg+xml")},
        data={"source_type": "certification"},
    )
    assert resp.status_code == 400
    assert client.get("/api/evidence").json() == []


def test_add_image_evidence_accepts_pdf_and_rasterizes_first_page(client, monkeypatch):
    """A certification PDF is converted to a PNG of its first page before
    being handed to the same vision extraction path an uploaded image
    would use — the stored file_path should come out as .png, not .pdf."""
    doc = pymupdf.open()
    doc.new_page()
    pdf_bytes = doc.tobytes()
    doc.close()

    monkeypatch.setattr(llm, "extract_and_match_image", lambda path, existing_skills, settings: [])

    resp = client.post(
        "/api/evidence/image",
        files={"file": ("cert.pdf", pdf_bytes, "application/pdf")},
        data={"source_type": "certification"},
    )
    assert resp.status_code == 200
    file_path = resp.json()["evidence"]["file_path"]
    assert file_path.endswith(".png")


def test_add_image_evidence_rejects_unreadable_pdf(client):
    resp = client.post(
        "/api/evidence/image",
        files={"file": ("cert.pdf", b"not a real pdf", "application/pdf")},
        data={"source_type": "certification"},
    )
    assert resp.status_code == 400
    assert client.get("/api/evidence").json() == []


def test_llm_failure_surfaces_as_502_with_clear_detail(client, monkeypatch):
    _enable_skill_extraction(client)

    def fake_extract(text, existing_skills, settings):
        raise llm.LLMRequestError("Incorrect API key provided")

    monkeypatch.setattr(llm, "extract_and_match_text", fake_extract)

    resp = client.post("/api/evidence/text", json={"source_type": "checkin", "text": "anything"})
    assert resp.status_code == 502
    assert "Incorrect API key provided" in resp.json()["detail"]


def test_resending_same_client_id_does_not_duplicate_or_reextract(client, monkeypatch):
    _enable_skill_extraction(client)
    calls = []

    def fake_extract(text, existing_skills, settings):
        calls.append(text)
        return [{"mention_text": text, "skill_id": None, "name": "Python", "category": "技術"}]

    monkeypatch.setattr(llm, "extract_and_match_text", fake_extract)
    payload = {"source_type": "checkin", "text": "did some Python work", "id": "6f1c2a3e-1d2b-4c5d-8e9f-0a1b2c3d4e5f"}

    first = client.post("/api/evidence/text", json=payload).json()
    second = client.post("/api/evidence/text", json=payload).json()

    assert first["evidence"]["id"] == second["evidence"]["id"] == payload["id"]
    assert len(first["linked_skills"]) == 1
    assert second["linked_skills"] == []
    assert len(calls) == 1
    assert len(client.get("/api/evidence").json()) == 1


def test_captured_at_is_kept_and_future_times_are_clamped(client):
    past = client.post(
        "/api/evidence/text",
        json={"source_type": "checkin", "text": "written offline", "captured_at": "2026-12-20T09:30:00Z"},
    ).json()
    assert past["evidence"]["created_at"].startswith("2026-12-20T09:30:00")

    future = client.post(
        "/api/evidence/text",
        json={"source_type": "checkin", "text": "wrong phone clock", "captured_at": "2999-01-01T00:00:00Z"},
    ).json()
    assert not future["evidence"]["created_at"].startswith("2999")


def test_text_evidence_rejects_non_uuid_client_id(client):
    resp = client.post("/api/evidence/text", json={"source_type": "checkin", "text": "x", "id": "not-a-uuid"})
    assert resp.status_code == 422


def _checkin(client, text="Wrote a Kafka consumer"):
    return client.post("/api/evidence/text", json={"source_type": "checkin", "text": text}).json()["evidence"]


def test_delete_standalone_entry_removes_it_and_its_skill_links(client, session):
    from sqlmodel import select

    from app.models import Skill, SkillLink

    entry = _checkin(client)
    skill = Skill(name="Kafka")
    session.add(skill)
    session.commit()
    session.add(SkillLink(evidence_id=entry["id"], skill_id=skill.id, mention_text="Kafka"))
    session.commit()

    resp = client.delete(f"/api/evidence/{entry['id']}")

    assert resp.status_code == 200
    assert client.get("/api/evidence").json() == []
    session.expire_all()
    assert session.exec(select(SkillLink)).all() == []


def test_delete_entry_owned_by_a_profile_row_is_refused(client):
    client.post("/api/profile/projects", json={"title": "Inventory system"})
    entry = client.get("/api/evidence").json()[0]

    resp = client.delete(f"/api/evidence/{entry['id']}")

    assert resp.status_code == 409
    assert len(client.get("/api/evidence").json()) == 1
    assert len(client.get("/api/profile/projects").json()) == 1


def test_delete_removes_upload_only_inside_upload_dir(client, session, tmp_path, monkeypatch):
    import app.routers.evidence as evidence_router

    uploads = tmp_path / "uploads"
    uploads.mkdir()
    monkeypatch.setattr(evidence_router, "UPLOAD_DIR", uploads)
    inside = uploads / "cert.png"
    outside = tmp_path / "keep.png"
    inside.write_bytes(b"x")
    outside.write_bytes(b"x")
    for path in (inside, outside):
        session.add(EvidenceEntry(source_type="certification", raw_input=path.name, file_path=str(path)))
    session.commit()

    for entry in client.get("/api/evidence").json():
        assert client.delete(f"/api/evidence/{entry['id']}").status_code == 200

    assert not inside.exists()
    assert outside.exists()


def test_delete_missing_entry_is_404(client):
    assert client.delete("/api/evidence/does-not-exist").status_code == 404


def test_update_entry_date_moves_it_to_that_month(client):
    entry = _checkin(client)

    resp = client.patch(f"/api/evidence/{entry['id']}", json={"created_at": "2022-04-01T09:00:00Z"})

    assert resp.status_code == 200
    assert resp.json()["created_at"].startswith("2022-04-01T09:00:00")
    assert [(m["year"], m["month"]) for m in client.get("/api/evidence/months").json()] == [(2022, 4)]


def test_update_entry_date_clamps_future_to_now(client):
    entry = _checkin(client)

    resp = client.patch(f"/api/evidence/{entry['id']}", json={"created_at": "2999-01-01T00:00:00Z"})

    assert resp.status_code == 200
    assert resp.json()["created_at"] <= datetime.now(timezone.utc).isoformat()


def test_update_missing_entry_date_is_404(client):
    assert client.patch("/api/evidence/nope", json={"created_at": "2022-04-01T00:00:00Z"}).status_code == 404


def test_entry_left_by_a_deleted_project_becomes_deletable(client):
    project = client.post("/api/profile/projects", json={"title": "Inventory system"}).json()["project"]
    assert client.get("/api/evidence").json()[0]["deletable"] is False

    client.delete(f"/api/profile/projects/{project['id']}")
    entry = client.get("/api/evidence").json()[0]

    assert entry["deletable"] is True
    assert client.delete(f"/api/evidence/{entry['id']}").status_code == 200


def test_delete_keeps_upload_still_used_by_another_entry(client, session, tmp_path, monkeypatch):
    import app.routers.evidence as evidence_router

    monkeypatch.setattr(evidence_router, "UPLOAD_DIR", tmp_path)
    shared = tmp_path / "cert.png"
    shared.write_bytes(b"x")
    first = EvidenceEntry(source_type="certification", raw_input="a", file_path=str(shared))
    second = EvidenceEntry(source_type="certification", raw_input="b", file_path=str(shared))
    session.add(first)
    session.add(second)
    session.commit()

    client.delete(f"/api/evidence/{first.id}")
    assert shared.exists()
    client.delete(f"/api/evidence/{second.id}")
    assert not shared.exists()


def _add_at(session, text, moment):
    session.add(EvidenceEntry(source_type="checkin", raw_input=text, created_at=moment))
    session.commit()


def test_months_and_month_filter_follow_the_browser_time_zone(client, session):
    # 2022-03-31 15:30 UTC is 2022-04-01 00:30 in Tokyo: the feed heading
    # (browser-local) says April, so the month list and filter must too.
    _add_at(session, "april in tokyo", datetime(2022, 3, 31, 15, 30, tzinfo=timezone.utc))

    months = client.get("/api/evidence/months?tz=Asia/Tokyo").json()
    assert months == [{"year": 2022, "month": 4, "count": 1}]
    assert [e["raw_input"] for e in client.get("/api/evidence?year=2022&month=4&tz=Asia/Tokyo").json()] == [
        "april in tokyo"
    ]
    assert client.get("/api/evidence?year=2022&month=3&tz=Asia/Tokyo").json() == []


def test_months_without_or_with_unknown_tz_fall_back_to_utc(client, session):
    _add_at(session, "x", datetime(2022, 3, 31, 15, 30, tzinfo=timezone.utc))

    for query in ("", "?tz=Not/AZone"):
        assert client.get(f"/api/evidence/months{query}").json() == [{"year": 2022, "month": 3, "count": 1}]


def test_month_filter_handles_dst_zone(client, session):
    # New York is UTC-4 in July: 2024-08-01 03:00 UTC is still July 31 there.
    _add_at(session, "late july ny", datetime(2024, 8, 1, 3, 0, tzinfo=timezone.utc))

    assert client.get("/api/evidence/months?tz=America/New_York").json() == [{"year": 2024, "month": 7, "count": 1}]
    assert len(client.get("/api/evidence?year=2024&month=7&tz=America/New_York").json()) == 1
