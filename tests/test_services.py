from datetime import date, datetime, timezone

from app import services
from app.models import Employment, EvidenceEntry, Project, Skill, SkillLink


def test_apply_matches_creates_new_skill(session):
    entry = EvidenceEntry(source_type="checkin", raw_input="learned Python")
    session.add(entry)
    session.commit()
    session.refresh(entry)

    linked = services.apply_matches(
        session,
        entry.id,
        [{"mention_text": "Python", "skill_id": None, "name": "Python", "category": "技術"}],
    )

    assert len(linked) == 1
    assert linked[0].name == "Python"
    assert linked[0].category == "技術"


def test_apply_matches_reuses_existing_skill(session):
    existing = Skill(name="Python", category="技術")
    session.add(existing)
    session.commit()
    session.refresh(existing)
    first_seen = existing.first_observed_at

    entry = EvidenceEntry(source_type="checkin", raw_input="more Python work")
    session.add(entry)
    session.commit()
    session.refresh(entry)

    linked = services.apply_matches(
        session,
        entry.id,
        [{"mention_text": "Python again", "skill_id": existing.id, "name": None, "category": None}],
    )

    all_skills = services.existing_skills_payload(session)
    assert len(all_skills) == 1  # no duplicate created
    assert linked[0].id == existing.id
    assert linked[0].first_observed_at == first_seen


def test_apply_matches_refreshes_last_observed_at_for_a_skill_id_match(session):
    """A skill the LLM matched by skill_id (as opposed to by name, which
    goes through upsert_skill) must still have its last_observed_at
    refreshed — it's being observed again right now, same as a name match
    is. Without this, "Last seen" on the Skills page would silently never
    update for the (common, since the LLM is given existing ids to match
    against) case where the LLM gets the id right."""
    old_date = datetime(2020, 1, 1, tzinfo=timezone.utc)
    existing = Skill(name="Python", category="技術", last_observed_at=old_date)
    session.add(existing)
    session.commit()
    session.refresh(existing)

    entry = EvidenceEntry(source_type="checkin", raw_input="more Python work")
    session.add(entry)
    session.commit()
    session.refresh(entry)

    services.apply_matches(
        session,
        entry.id,
        [{"mention_text": "Python again", "skill_id": existing.id, "name": None, "category": None}],
    )

    session.refresh(existing)
    assert existing.last_observed_at > old_date


def test_apply_matches_skips_empty_mention(session):
    entry = EvidenceEntry(source_type="checkin", raw_input="")
    session.add(entry)
    session.commit()
    session.refresh(entry)

    linked = services.apply_matches(session, entry.id, [{"mention_text": "  ", "skill_id": None}])

    assert linked == []
    assert services.existing_skills_payload(session) == []


def test_text_block_drops_empty_fields():
    result = services.text_block(会社="Acme", 部署="", 役割="Engineer")
    assert result == "会社: Acme\n役割: Engineer"


def _link_period(session, skill, model, start, end, **fields):
    entry = EvidenceEntry(source_type=model.__name__.lower(), raw_input="x")
    session.add(entry)
    session.commit()
    session.add(model(start_date=start, end_date=end, evidence_id=entry.id, **fields))
    session.add(SkillLink(evidence_id=entry.id, skill_id=skill.id, mention_text=skill.name))
    session.commit()


def test_skill_experience_years_merges_overlapping_periods(session):
    skill = Skill(name="Python")
    session.add(skill)
    session.commit()
    # A project inside its employment must not be double-counted; a
    # separate later project adds its own span.
    _link_period(session, skill, Employment, date(2018, 1, 1), date(2022, 1, 1), company="A")
    _link_period(session, skill, Project, date(2019, 1, 1), date(2020, 1, 1), title="inner")
    _link_period(session, skill, Project, date(2023, 1, 1), date(2024, 1, 1), title="later")

    years = services.skill_experience_years(session)

    assert round(years[skill.id], 1) == 5.0


def test_skill_experience_years_open_end_counts_until_today(session):
    skill = Skill(name="Go")
    session.add(skill)
    session.commit()
    start = date.today().replace(year=date.today().year - 3)
    _link_period(session, skill, Project, start, None, title="current")

    assert int(services.skill_experience_years(session)[skill.id]) in (2, 3)


def test_skill_experience_years_ignores_first_observed_and_undated_links(session):
    """first_observed_at is when the skill was recorded in the app, not when
    the user started using it — a skill with only undated or non-period
    evidence has no derived experience at all."""
    skill = Skill(name="Rust", first_observed_at=datetime(2010, 1, 1, tzinfo=timezone.utc))
    session.add(skill)
    session.commit()
    _link_period(session, skill, Project, None, None, title="undated")
    entry = EvidenceEntry(source_type="checkin", raw_input="used Rust")
    session.add(entry)
    session.commit()
    session.add(SkillLink(evidence_id=entry.id, skill_id=skill.id, mention_text="Rust"))
    session.commit()

    assert skill.id not in services.skill_experience_years(session)
