import pytest

from app.services.whatsapp_phone_validation import coerce_manual_ar_mobile


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("+54 3476 362762", "+5493476362762"),
        ("3476 362762", "+5493476362762"),
        ("03476 15362762", "+5493476362762"),
        ("+54 11 6155-8852", "+5491161558852"),
        ("011 15 6155 8852", "+5491161558852"),
    ],
)
def test_ar_cell_written_without_the_9_is_fixed(raw, expected):
    assert coerce_manual_ar_mobile(raw) == expected


@pytest.mark.parametrize("raw", ["5493476362762", "+1 415 555 2671", "+56 9 8765 4321"])
def test_valid_numbers_stay_as_written(raw):
    assert coerce_manual_ar_mobile(raw) == raw


@pytest.mark.parametrize(
    "raw",
    [
        "+591 71234567",
        "+506 8312 3456",
        "+507 6123 4567",
        "+52 55 1234 5678",
        "+44 7911 123456",
        "+49 1512 3456789",
        "+33 6 12 34 56 78",
        "+972 50 123 4567",
    ],
)
def test_cells_from_any_country_are_whatsapp(raw):
    from app.services.whatsapp_phone_validation import is_usable_whatsapp_mobile

    assert is_usable_whatsapp_mobile(raw)


def test_garbage_is_rejected():
    assert coerce_manual_ar_mobile("4567") is None
