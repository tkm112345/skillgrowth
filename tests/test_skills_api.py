from datetime import date, datetime, timezone

from sqlmodel import select

from app.models import EvidenceEntry, Project, Skill, SkillLink


def test_add_skill_creates_and_lists(client):
    resp = client.post("/api/skills", json={"name": "Python", "category": "技術"})
    assert resp.status_code == 200
    assert resp.json()["name"] == "Python"

    resp = client.get("/api/skills")
    assert resp.status_code == 200
    names = [s["name"] for s in resp.json()]
    assert names == ["Python"]


def test_add_skill_is_case_insensitive_dedup(client):
    client.post("/api/skills", json={"name": "Python", "category": "技術"})
    client.post("/api/skills", json={"name": "python", "category": "技術"})

    resp = client.get("/api/skills")
    assert len(resp.json()) == 1


def test_update_skill_changes_name_and_category(client):
    created = client.post("/api/skills", json={"name": "Python", "category": "技術"}).json()

    resp = client.put(f"/api/skills/{created['id']}", json={"name": "Python3", "category": "言語"})
    assert resp.status_code == 200
    assert resp.json()["name"] == "Python3"
    assert resp.json()["category"] == "言語"

    resp = client.get("/api/skills")
    assert resp.json()[0]["name"] == "Python3"
    assert resp.json()[0]["category"] == "言語"


def test_update_skill_rejects_name_colliding_with_another_skill(client):
    client.post("/api/skills", json={"name": "Python", "category": "技術"})
    other = client.post("/api/skills", json={"name": "Go", "category": "技術"}).json()

    resp = client.put(f"/api/skills/{other['id']}", json={"name": "python", "category": "技術"})
    assert resp.status_code == 400


def test_update_skill_missing_id_returns_404(client):
    resp = client.put("/api/skills/does-not-exist", json={"name": "X", "category": "Y"})
    assert resp.status_code == 404


def test_skill_detail_missing_id_returns_404(client):
    resp = client.get("/api/skills/does-not-exist")
    assert resp.status_code == 404


def test_new_skill_has_no_proficiency_by_default(client):
    resp = client.post("/api/skills", json={"name": "Python", "category": "技術"})
    assert resp.json()["proficiency"] is None

    resp = client.get("/api/skills")
    assert resp.json()[0]["proficiency"] is None


def test_set_proficiency_on_create_and_update(client):
    created = client.post("/api/skills", json={"name": "Python", "category": "技術", "proficiency": 3}).json()
    assert created["proficiency"] == 3

    resp = client.put(f"/api/skills/{created['id']}", json={"name": "Python", "category": "技術", "proficiency": 5})
    assert resp.json()["proficiency"] == 5

    resp = client.get("/api/skills")
    assert resp.json()[0]["proficiency"] == 5


def test_proficiency_out_of_range_is_rejected(client):
    resp = client.post("/api/skills", json={"name": "Python", "category": "技術", "proficiency": 6})
    assert resp.status_code == 422

    resp = client.post("/api/skills", json={"name": "Go", "category": "技術", "proficiency": 0})
    assert resp.status_code == 422


def test_re_upserting_existing_skill_does_not_touch_proficiency(client):
    created = client.post("/api/skills", json={"name": "Python", "category": "技術", "proficiency": 4}).json()

    # Re-adding the same (case-insensitive) name matches the existing skill
    # and only bumps last_observed_at, the same as it already leaves
    # category untouched — proficiency must survive an unrelated auto-upsert.
    client.post("/api/skills", json={"name": "python", "category": "技術", "proficiency": 1})

    resp = client.get("/api/skills")
    assert len(resp.json()) == 1
    assert resp.json()[0]["proficiency"] == 4
    assert resp.json()[0]["id"] == created["id"]


def test_delete_skill(client):
    created = client.post("/api/skills", json={"name": "Python", "category": "技術"}).json()

    resp = client.delete(f"/api/skills/{created['id']}")
    assert resp.status_code == 200

    resp = client.get("/api/skills")
    assert resp.json() == []


def test_import_csv_creates_skills_and_dedupes_existing(client):
    client.post("/api/skills", json={"name": "Python", "category": "技術"})

    csv_content = "name,category\nPython,技術\nAWS,資格\n,無視される\n"
    files = {"file": ("skills.csv", csv_content, "text/csv")}
    resp = client.post("/api/skills/import-csv", files=files)

    assert resp.status_code == 200
    body = resp.json()
    assert len(body["imported"]) == 2  # Python(dedup) + AWS
    assert body["skipped_rows"] == 1  # empty name row

    resp = client.get("/api/skills")
    names = sorted(s["name"] for s in resp.json())
    assert names == ["AWS", "Python"]


def test_export_csv_empty_list_has_header(client):
    response = client.get("/api/skills/export-csv")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert response.headers["content-disposition"] == 'attachment; filename="skills.csv"'
    assert response.content.decode("utf-8-sig").splitlines() == ["name,category"]


def test_export_csv_round_trips_names_and_categories(client):
    skills = [
        {"name": 'Writing, "editing"', "category": "言語"},
        {"name": "データ分析", "category": 'Data, "analysis"'},
    ]
    created = [client.post("/api/skills", json=skill).json() for skill in skills]
    exported = client.get("/api/skills/export-csv")
    assert exported.status_code == 200

    # Import into an empty list so deduplication cannot mask a broken export.
    for skill in created:
        client.delete(f"/api/skills/{skill['id']}")
    files = {"file": ("skills.csv", exported.content, "text/csv")}
    imported = client.post("/api/skills/import-csv", files=files)

    assert imported.status_code == 200
    assert imported.json()["skipped_rows"] == 0
    assert sorted((s["name"], s["category"]) for s in client.get("/api/skills").json()) == sorted(
        (s["name"], s["category"]) for s in skills
    )


def test_new_skill_defaults_to_included_in_resume(client):
    resp = client.post("/api/skills", json={"name": "Python", "category": "技術"})
    assert resp.json()["include_in_resume"] is True

    listed = client.get("/api/skills").json()
    assert listed[0]["include_in_resume"] is True


def test_toggle_skill_resume_inclusion(client):
    skill = client.post("/api/skills", json={"name": "Python", "category": "技術"}).json()

    resp = client.put(f"/api/skills/{skill['id']}/resume-inclusion", json={"include_in_resume": False})
    assert resp.status_code == 200
    assert resp.json()["include_in_resume"] is False

    listed = client.get("/api/skills").json()
    assert listed[0]["include_in_resume"] is False


def test_excluded_skill_is_omitted_from_resume(client):
    included = client.post("/api/skills", json={"name": "Python", "category": "技術"}).json()
    excluded = client.post("/api/skills", json={"name": "COBOL", "category": "技術"}).json()
    client.put(f"/api/skills/{excluded['id']}/resume-inclusion", json={"include_in_resume": False})

    content = client.post("/api/export").json()["content"]
    assert included["name"] in content
    assert excluded["name"] not in content


def test_skill_action_counts_groups_by_year_month(client, session):
    skill = Skill(name="Python", category="技術")
    session.add(skill)
    session.commit()
    session.refresh(skill)

    entry = EvidenceEntry(source_type="checkin", raw_input="a")
    session.add(entry)
    session.commit()
    session.refresh(entry)

    session.add(
        SkillLink(
            evidence_id=entry.id,
            skill_id=skill.id,
            mention_text="Python",
            created_at=datetime(2024, 1, 5, tzinfo=timezone.utc),
        )
    )
    session.add(
        SkillLink(
            evidence_id=entry.id,
            skill_id=skill.id,
            mention_text="Python",
            created_at=datetime(2024, 1, 20, tzinfo=timezone.utc),
        )
    )
    session.add(
        SkillLink(
            evidence_id=entry.id,
            skill_id=skill.id,
            mention_text="Python",
            created_at=datetime(2024, 3, 1, tzinfo=timezone.utc),
        )
    )
    session.commit()

    resp = client.get("/api/skills/action-counts")
    assert resp.status_code == 200
    assert resp.json() == [
        {"year": 2024, "month": 1, "count": 2},
        {"year": 2024, "month": 3, "count": 1},
    ]


def test_list_skills_includes_experience_years(client, session):
    linked, unlinked = Skill(name="Python"), Skill(name="Go")
    entry = EvidenceEntry(source_type="project", raw_input="x")
    session.add_all([linked, unlinked, entry])
    session.commit()
    session.add(Project(title="API", start_date=date(2020, 1, 1), end_date=date(2022, 1, 1), evidence_id=entry.id))
    session.add(SkillLink(evidence_id=entry.id, skill_id=linked.id, mention_text="Python"))
    session.commit()

    by_name = {s["name"]: s for s in client.get("/api/skills").json()}

    assert round(by_name["Python"]["experience_years"], 1) == 2.0
    assert by_name["Go"]["experience_years"] is None


def _project(client, title, start, end):
    return client.post("/api/profile/projects", json={"title": title, "start_date": start, "end_date": end}).json()[
        "project"
    ]


def test_set_skill_projects_adds_and_removes_only_project_links(client, session):
    skill = client.post("/api/skills", json={"name": "Docker", "category": "ミドルウェア"}).json()
    a = _project(client, "A", "2020-04-01", "2021-04-01")
    b = _project(client, "B", "2022-04-01", "2023-04-01")
    checkin = client.post("/api/evidence/text", json={"source_type": "checkin", "text": "docker"}).json()["evidence"]
    session.add(SkillLink(evidence_id=checkin["id"], skill_id=skill["id"], mention_text="docker"))
    session.commit()
    client.put(f"/api/skills/{skill['id']}/projects", json={"project_ids": [a["id"]]})

    resp = client.put(f"/api/skills/{skill['id']}/projects", json={"project_ids": [b["id"]]})

    assert resp.status_code == 200
    assert resp.json() == {"project_ids": [b["id"]]}
    assert client.get(f"/api/skills/{skill['id']}/projects").json() == {"project_ids": [b["id"]]}
    session.expire_all()
    evidence_ids = {link.evidence_id for link in session.exec(select(SkillLink)).all()}
    assert checkin["id"] in evidence_ids  # the quick-update link is untouched
    listed = next(s for s in client.get("/api/skills").json() if s["id"] == skill["id"])
    assert round(listed["experience_years"]) == 1


def test_set_skill_projects_rejects_unknown_project(client):
    skill = client.post("/api/skills", json={"name": "Docker", "category": "x"}).json()

    resp = client.put(f"/api/skills/{skill['id']}/projects", json={"project_ids": ["nope"]})

    assert resp.status_code == 400


def test_skill_projects_for_missing_skill_is_404(client):
    assert client.get("/api/skills/nope/projects").status_code == 404
    assert client.put("/api/skills/nope/projects", json={"project_ids": []}).status_code == 404
