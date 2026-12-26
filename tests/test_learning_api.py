def test_certification_activity_gets_certification_evidence_tag(client):
    client.post("/api/learning", json={"activity_type": "certification", "title": "AWS SAA"})

    evidence = client.get("/api/evidence").json()
    assert len(evidence) == 1
    assert evidence[0]["source_type"] == "certification"


def test_non_certification_activity_keeps_generic_learning_tag(client):
    client.post("/api/learning", json={"activity_type": "Reading", "title": "Some book"})

    evidence = client.get("/api/evidence").json()
    assert len(evidence) == 1
    assert evidence[0]["source_type"] == "learning_activity"


def test_new_activity_defaults_to_included_in_resume(client):
    created = client.post("/api/learning", json={"activity_type": "certification", "title": "AWS SAA"}).json()
    assert created["activity"]["include_in_resume"] is True


def test_toggle_learning_resume_inclusion(client):
    created = client.post("/api/learning", json={"activity_type": "certification", "title": "AWS SAA"}).json()
    activity_id = created["activity"]["id"]

    resp = client.put(f"/api/learning/{activity_id}/resume-inclusion", json={"include_in_resume": False})
    assert resp.status_code == 200
    assert resp.json()["include_in_resume"] is False

    activities = client.get("/api/learning").json()
    assert activities[0]["include_in_resume"] is False


def test_toggle_learning_resume_inclusion_missing_id_returns_404(client):
    resp = client.put("/api/learning/does-not-exist/resume-inclusion", json={"include_in_resume": False})
    assert resp.status_code == 404


def test_update_learning_activity(client):
    created = client.post("/api/learning", json={"activity_type": "certification", "title": "AWS SAA"}).json()
    activity_id = created["activity"]["id"]

    resp = client.put(
        f"/api/learning/{activity_id}",
        json={
            "activity_type": "certification",
            "title": "AWS SAP",
            "activity_date": "2026-01-15",
            "expiry_date": "2029-01-15",
            "notes": "renewed",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["title"] == "AWS SAP"
    assert body["activity_date"] == "2026-01-15"
    assert body["expiry_date"] == "2029-01-15"
    assert body["notes"] == "renewed"


def test_update_learning_activity_missing_id_returns_404(client):
    resp = client.put(
        "/api/learning/does-not-exist",
        json={"activity_type": "certification", "title": "AWS SAA"},
    )
    assert resp.status_code == 404


def test_resending_same_client_id_creates_one_activity_and_one_feed_entry(client):
    payload = {
        "activity_type": "読書",
        "title": "Offline book",
        "id": "0b6c3f4e-5a6b-4c7d-9e8f-1a2b3c4d5e6f",
        "captured_at": "2026-12-20T09:30:00Z",
    }

    first = client.post("/api/learning", json=payload)
    second = client.post("/api/learning", json=payload)

    assert first.status_code == second.status_code == 200
    assert first.json()["activity"]["id"] == second.json()["activity"]["id"] == payload["id"]
    assert first.json()["activity"]["evidence_id"] == payload["id"]
    assert [a["title"] for a in client.get("/api/learning").json()] == ["Offline book"]
    evidence = client.get("/api/evidence").json()
    assert len(evidence) == 1
    assert evidence[0]["created_at"].startswith("2026-12-20T09:30:00")


def test_certification_imported_with_past_captured_at_is_filed_under_that_month(client):
    # The payload ResumeImport.vue sends: captured_at mirrors activity_date
    # so the Activity log doesn't file an old certification under the
    # month it was imported. A null captured_at (date unknown) falls back
    # to now.
    client.post(
        "/api/learning",
        json={
            "activity_type": "certification",
            "title": "Old cert",
            "activity_date": "2022-01-01",
            "notes": "",
            "captured_at": "2022-01-01T00:00:00Z",
        },
    )
    client.post(
        "/api/learning",
        json={"activity_type": "certification", "title": "Undated cert", "activity_date": None, "captured_at": None},
    )

    months = {(m["year"], m["month"]): m["count"] for m in client.get("/api/evidence/months").json()}
    assert months.pop((2022, 1)) == 1
    assert list(months.values()) == [1]


def test_deleted_learning_activity_leaves_a_feed_entry_that_can_then_be_deleted(client):
    # Deleting the activity keeps its feed entry (the log is append-only);
    # the entry is then a standalone one the user can delete explicitly.
    created = client.post("/api/learning", json={"activity_type": "certification", "title": "AWS SAA"}).json()
    client.delete(f"/api/learning/{created['activity']['id']}")
    entries = client.get("/api/evidence").json()
    assert len(entries) == 1

    assert client.delete(f"/api/evidence/{entries[0]['id']}").status_code == 200
    assert client.get("/api/evidence").json() == []
