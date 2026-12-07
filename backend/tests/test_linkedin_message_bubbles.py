"""Burbujas LinkedIn + memoria agenda en réplicas."""

from app.services.linkedin_message_bubbles import (
    format_linkedin_draft_storage,
    parse_linkedin_draft_storage,
    split_linkedin_outbound_bubbles,
)


def test_first_touch_splits_into_multiple_bubbles():
    body = (
        "Hola Ana, ¿cómo estás?\n\n"
        "Soy Martín de CostGuard.\n\n"
        "Te escribía porque ayudamos a equipos comerciales a ordenar el outreach multicanal."
    )
    bubbles = split_linkedin_outbound_bubbles(body, first_touch=True)
    assert len(bubbles) >= 2
    stored = format_linkedin_draft_storage(bubbles)
    assert "\n⏵\n" in stored
    assert parse_linkedin_draft_storage(stored) == bubbles


def test_storage_roundtrip_single():
    t = "Hola, ¿coordinamos 10 min?"
    assert format_linkedin_draft_storage([t]) == t
    assert parse_linkedin_draft_storage(t) == [t]
