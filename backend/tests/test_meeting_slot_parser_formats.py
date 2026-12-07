from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from app.services.meeting_slot_parser import parse_meeting_slot

TZ = "America/Argentina/Buenos_Aires"
NOW = datetime(2026, 10, 14, 15, 0, tzinfo=ZoneInfo(TZ))


@pytest.mark.parametrize(
    "text,hour,minute",
    [
        ("Dale, el viernes a las 9.30 me viene bien", 9, 30),
        ("el viernes 9 y media", 9, 30),
        ("el lunes 19 a las 9", 9, 0),
        ("viernes 16 a las 10:15", 10, 15),
        ("el viernes a las 11 y cuarto", 11, 15),
    ],
)
def test_parse_whatsapp_style_times(text, hour, minute):
    slot = parse_meeting_slot(text, now=NOW, timezone=TZ)
    assert slot is not None
    slot = slot.astimezone(ZoneInfo(TZ))
    assert (slot.hour, slot.minute) == (hour, minute)


def test_parse_time_in_named_country_zone():
    now = datetime(2026, 11, 2, 1, 30, tzinfo=ZoneInfo(TZ))
    slot = parse_meeting_slot("El martes a las 11 hs Chile", now=now, timezone=TZ)
    assert slot is not None
    chile = slot.astimezone(ZoneInfo("America/Santiago"))
    assert (chile.hour, chile.minute) == (11, 0)
