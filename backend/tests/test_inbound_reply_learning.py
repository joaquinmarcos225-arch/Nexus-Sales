from datetime import UTC, datetime, timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.base import Base
from app.models.campaign import Campaign
from app.models.company import Company
from app.models.enums import UserRole
from app.models.outreach import OutreachMessage
from app.models.prospect import Prospect
from app.models.user import User
from app.services import inbound_reply_learning as irl
from app.services.ai_instruction_context import campaign_education_blob

SLOT_REPLY = (
    "Hola {n}, depende del volumen de {c}: arrancamos en 3 planes según cantidad de contactos. "
    "¿Te sirve el martes a las 11 hs o el jueves a las 16 hs para verlo en 15 minutos?"
)
QUESTION_REPLY = (
    "Hola {n}, buena pregunta. Tenemos distintas opciones según lo que necesiten y cómo trabajan hoy "
    "con su equipo comercial, así que lo ideal es entender primero su caso. ¿Qué herramienta usan hoy?"
)


def _setup():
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
    return db, company, campaign


def _thread(db, company, campaign, i, reply_tpl, answer):
    p = Prospect(company_id=company.id, campaign_id=campaign.id, name=f"Ana{i} Paz", company_name=f"Acme{i}",
                 role="CEO", status="replied", compatibility_score=80, interest_probability=60)
    db.add(p)
    db.flush()
    t0 = datetime.now(UTC) - timedelta(days=5, minutes=i)

    def msg(direction, sender, text, minutes):
        db.add(OutreachMessage(prospect_id=p.id, campaign_id=campaign.id, sender_type=sender, message=text,
                               channel="whatsapp", direction=direction, is_testing=False,
                               created_at=t0 + timedelta(minutes=minutes)))

    msg("outbound", "ai", "Hola, te escribo por Nexus", 0)
    msg("inbound", "prospect", "Hola, ¿cuánto cuesta?", 60)
    msg("outbound", "ai", reply_tpl.format(n=f"Ana{i}", c=f"Acme{i}"), 70)
    if answer:
        msg("inbound", "prospect", answer, 200)


def _seed(db, company, campaign):
    for i in range(10):
        _thread(db, company, campaign, i, SLOT_REPLY, "Dale, agendemos el martes" if i < 7 else None)
    for i in range(10, 20):
        _thread(db, company, campaign, i, QUESTION_REPLY, "Usamos planillas" if i < 13 else None)
    db.commit()


def test_situations():
    assert irl.situation_of("Hola, ¿cuánto cuesta?") == "precio"
    assert irl.situation_of("no me interesa, gracias") is None
    assert irl.situation_of("Dale, agendemos una llamada") == "quiere_reunion"


def test_reply_traits():
    t = irl.reply_traits(SLOT_REPLY.format(n="Ana", c="Acme"), company_name="Acme")
    assert t["cierre"] == "horarios" and t["dato"] == "si" and t["empresa"] == "si" and t["preguntas"] == "1"
    q = irl.reply_traits(QUESTION_REPLY.format(n="Ana", c="Acme"), company_name="Acme")
    assert q["cierre"] == "pregunta" and q["empresa"] == "no"
    assert irl.reply_traits("Te paso el link: https://cal.com/x")["cierre"] == "link_agenda"


def test_learns_structure_and_prompt_never_includes_other_conversations_text():
    irl.clear_cache()
    db, company, campaign = _setup()
    _seed(db, company, campaign)

    data = irl.learn(irl.collect_samples(db, company.id))
    cl = data[("whatsapp", "precio")]
    assert cl.samples == 20 and cl.advanced == 7
    top = {(i.trait, i.value) for i in cl.insights}
    assert ("cierre", "horarios") in top

    blob = campaign_education_blob(
        db, campaign, inbound_reply_channel="whatsapp", inbound_text="Buenas, ¿qué precio tiene?"
    )
    assert "Qué funcionó al responder · WhatsApp · cuando el prospecto pregunta por el precio" in blob
    assert "proponer días u horarios concretos" in blob
    assert "no reutilices frases" in blob
    assert "martes a las 11" not in blob and "Acme" not in blob and "Ana" not in blob
    assert "Qué funcionó" not in campaign_education_blob(db, campaign)


def test_meetings_count_as_advanced_and_post_booking_replies_are_ignored():
    from app.models.meeting import Meeting

    irl.clear_cache()
    db, company, campaign = _setup()
    _thread(db, company, campaign, 1, SLOT_REPLY, None)
    db.flush()
    p = db.query(Prospect).one()
    db.add(Meeting(company_id=company.id, campaign_id=campaign.id, prospect_id=p.id, title="Demo",
                   scheduled_for=datetime.now(UTC) + timedelta(days=2),
                   created_at=datetime.now(UTC) - timedelta(days=4)))
    db.commit()
    samples = irl.collect_samples(db, company.id)
    assert len(samples) == 1 and samples[0].advanced is True


def test_no_block_without_enough_data():
    irl.clear_cache()
    db, company, campaign = _setup()
    _thread(db, company, campaign, 1, SLOT_REPLY, "Dale, agendemos")
    db.commit()
    assert irl.prompt_block(db, company.id, "whatsapp", "¿cuánto cuesta?").count("avanzó a reunión") == 0


def test_other_company_not_used():
    irl.clear_cache()
    db, company, campaign = _setup()
    _seed(db, company, campaign)
    other = Company(name="Otra", employee_count=5, plan="starter")
    db.add(other)
    db.commit()
    assert irl.prompt_block(db, other.id, "whatsapp", "¿cuánto cuesta?") == ""
