import json
from types import SimpleNamespace
from unittest.mock import patch

from app.services import prospect_referral as ref
from app.services.inbound_turn_orchestrator import resolve_inbound_scheduling_reply

FAKE_DB = SimpleNamespace(
    scalar=lambda *a, **k: None,
    scalars=lambda *a, **k: SimpleNamespace(all=lambda: ["joaquin@costguard.com"]),
    execute=lambda *a, **k: SimpleNamespace(rowcount=0),
)


def _campaign():
    return SimpleNamespace(id=1, company_id=1, seller_id=1, calendar_link=None,
                           timezone="America/Argentina/Buenos_Aires", available_hours="9-18")


def _referrer(**kw):
    base = dict(id=10, name="Ana Paz", email="ana@acme.com", email_source=None, role="CEO",
                company_name="Acme", industry="Software", country="Argentina", company_website="acme.com",
                referral_info=None, meeting_scheduling_state=None)
    base.update(kw)
    return SimpleNamespace(**base)


def test_extract_referral_name_role_and_contacts():
    info = ref.extract_referral(
        "No soy la persona, hablá con Martín Gómez, nuestro gerente de compras: martin.gomez@acme.com",
        exclude_emails={"ana@acme.com"},
    )
    assert info["name"] == "Martín Gómez"
    assert info["role"].lower().startswith("gerente de compras")
    assert info["email"] == "martin.gomez@acme.com"
    info = ref.extract_referral("escribile a Laura al +54 9 11 6155-8852")
    assert info == {"name": "Laura", "phone": "+5491161558852"}
    assert ref.extract_referral("Eso lo ve otra persona") == {}
    assert "email" not in ref.extract_referral("mi mail es ana@acme.com", exclude_emails={"ana@acme.com"})


def test_first_message_mentions_who_referred():
    p = SimpleNamespace(referral_info=json.dumps({"by": {"name": "Ana Paz", "role": "CEO", "company": "Acme"}}))
    out = ref.ensure_referral_mention("Hola Martín,\n\nTe escribo porque...", p)
    assert out.startswith("Hola Martín,\n\nAna (CEO, Acme) me pasó tu contacto.\n\nTe escribo porque")
    already = "Hola Martín, Ana me pasó tu contacto. Te escribo porque..."
    assert ref.ensure_referral_mention(already, p) == already
    assert "Ana" in ref.referral_education(p)
    plain = SimpleNamespace(referral_info=None)
    assert ref.ensure_referral_mention("Hola", plain) == "Hola"


def test_referral_without_contact_asks_for_it_and_remembers():
    p = _referrer()
    d = resolve_inbound_scheduling_reply(
        FAKE_DB, campaign=_campaign(), prospect=p, inbound_text="No es mi área, hablá con Martín Gómez",
        reply_objective=None, sig=None,
    )
    assert d.action == "referral"
    assert "mail o WhatsApp de Martín Gómez" in d.reply_body
    assert ref.pending_referral(p) == {"name": "Martín Gómez"}


def test_referral_without_name_asks_who():
    p = _referrer()
    d = resolve_inbound_scheduling_reply(
        FAKE_DB, campaign=_campaign(), prospect=p, inbound_text="Eso no lo manejo yo, lo ve otra persona",
        reply_objective=None, sig=None,
    )
    assert d.action == "referral" and "¿Quién sería la persona indicada?" in d.reply_body


def test_contact_after_ask_creates_referred_prospect():
    p = _referrer()
    ref.remember_pending(p, {"name": "Martín Gómez"})
    created = SimpleNamespace(id=99, name="Martín Gómez")
    with patch("app.services.prospect_referral.create_referred_prospect", return_value=(created, "")) as create:
        d = resolve_inbound_scheduling_reply(
            FAKE_DB, campaign=_campaign(), prospect=p, inbound_text="martin.gomez@acme.com",
            reply_objective=None, sig=None,
        )
    assert d.action == "referral"
    assert "Le escribo a Martín" in d.reply_body
    info = create.call_args.kwargs["info"]
    assert info["name"] == "Martín Gómez" and info["email"] == "martin.gomez@acme.com"
    assert p.email == "ana@acme.com"


def test_referral_stops_referrer_sequence_and_logs_for_sdr():
    p = _referrer(sequence_paused=False)
    campaign = _campaign()
    created = SimpleNamespace(id=99, name="Martín Gómez")
    with patch("app.services.prospect_referral.create_referred_prospect", return_value=(created, "")):
        resolve_inbound_scheduling_reply(
            FAKE_DB, campaign=campaign, prospect=p,
            inbound_text="No soy yo, hablá con Martín Gómez: martin.gomez@acme.com",
            reply_objective=None, sig=None,
        )
    assert p.sequence_paused is True
    log = campaign.outreach_activity_log
    assert log[-1]["kind"] == "referral"
    assert "Ana Paz derivó a Martín Gómez" in log[-1]["message"]


def test_asking_for_contact_also_pauses_referrer():
    p = _referrer(sequence_paused=False)
    resolve_inbound_scheduling_reply(
        FAKE_DB, campaign=_campaign(), prospect=p, inbound_text="No es mi área, hablá con Martín Gómez",
        reply_objective=None, sig=None,
    )
    assert p.sequence_paused is True


def test_seller_email_is_not_taken_as_referral():
    p = _referrer()
    with patch("app.services.prospect_referral.create_referred_prospect") as create:
        d = resolve_inbound_scheduling_reply(
            FAKE_DB, campaign=_campaign(), prospect=p,
            inbound_text="No soy la persona, hablá con Martín.\n\nEl lunes, joaquin@costguard.com escribió:",
            reply_objective=None, sig=None,
        )
    assert not create.called
    assert d.action == "referral" and "Martín" in d.reply_body


def test_create_referred_prospect_in_real_db():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.database.base import Base
    from app.models.campaign import Campaign
    from app.models.company import Company
    from app.models.enums import UserRole
    from app.models.prospect import Prospect
    from app.models.user import User

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    company = Company(name="Co", employee_count=5, plan="starter")
    db.add(company)
    db.flush()
    user = User(company_id=company.id, email="sdr@test.com", first_name="S", last_name="T", name="S T",
                role=UserRole.sdr.value, password_hash="x")
    db.add(user)
    db.flush()
    campaign = Campaign(company_id=company.id, seller_id=user.id, product_id=1, name="Test", prospect_count=10,
                        calendar_link="", timezone="UTC", available_hours="9-18", tone="profesional",
                        estimated_meetings_min=0, estimated_meetings_max=0, estimated_cost_min=0,
                        estimated_cost_max=0, prospects_found_total=0)
    db.add(campaign)
    db.flush()
    referrer = Prospect(company_id=company.id, campaign_id=campaign.id, name="Ana Paz", company_name="Acme",
                        role="CEO", email="ana@acme.com", status="contacted",
                        compatibility_score=80, interest_probability=60)
    db.add(referrer)
    db.flush()

    row, reason = ref.create_referred_prospect(
        db, campaign=campaign, referrer=referrer,
        info={"name": "Martín Gómez", "role": "gerente de compras", "email": "martin.gomez@acme.com"},
    )
    assert reason == "" and row is not None
    assert row.campaign_id == campaign.id and row.company_name == "Acme"
    assert row.email == "martin.gomez@acme.com" and row.status == "imported"
    assert row.source_provider == "referral" and row.email_verification == "unverified"
    assert ref.referred_by(row)["name"] == "Ana Paz"
    assert ref.referral_intro_line(row) == "Ana (CEO, Acme) me pasó tu contacto."

    again, reason = ref.create_referred_prospect(
        db, campaign=campaign, referrer=referrer, info={"email": "martin.gomez@acme.com"}
    )
    assert again is None and reason == "duplicate"

    wa_only, _ = ref.create_referred_prospect(
        db, campaign=campaign, referrer=referrer, info={"name": "Laura Díaz", "phone": "+5491161558852"}
    )
    with patch(
        "app.services.campaign_sequence_channels.effective_channel_for_day", return_value="email"
    ), patch(
        "app.services.email_deliverability.is_real_deliverable_email", return_value=True
    ):
        waiting = ref.referrals_awaiting_kickoff(db, campaign)
    # Con mail lo toma el primer contacto por Gmail; solo WhatsApp hay que arrancarlo aparte.
    assert [p.id for p in waiting] == [wa_only.id]
    with patch(
        "app.services.campaign_sequence_channels.effective_channel_for_day", return_value="linkedin"
    ), patch(
        "app.services.email_deliverability.is_real_deliverable_email", return_value=True
    ):
        waiting = ref.referrals_awaiting_kickoff(db, campaign)
    assert {p.id for p in waiting} == {row.id, wa_only.id}
