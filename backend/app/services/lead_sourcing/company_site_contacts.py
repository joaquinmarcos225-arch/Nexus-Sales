"""Paso gratis de la cascada: datos de contacto publicados en el sitio de la empresa.

Solo toma lo que se puede atribuir a la persona:
- email cuyo usuario coincide con su nombre (nunca info@ / ventas@);
- celular (wa.me, api.whatsapp.com o tel:) que aparece cerca de su nombre en la página.
Todo lo que sale de acá es «sin verificar».
"""

from __future__ import annotations

import logging
import re
import time
import unicodedata
from typing import Any, Callable
from urllib.parse import urlparse

_logger = logging.getLogger(__name__)

CONTACT_PATHS = ("", "/contacto", "/contact", "/equipo")
NAME_WINDOW_CHARS = 400

_EMAIL_RE = re.compile(r"[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,}", re.I)
_WA_RE = re.compile(r"(?:wa\.me/|api\.whatsapp\.com/send/?\?phone=|whatsapp\.com/send/?\?phone=)\+?(\d{8,15})", re.I)
_TEL_RE = re.compile(r"tel:\s*(\+?[\d\s().\-]{8,20})", re.I)


def _fold(text: str) -> str:
    raw = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in raw if not unicodedata.combining(ch)).lower()


def base_url(website: str | None) -> str | None:
    w = (website or "").strip()
    if not w:
        return None
    if "://" not in w:
        w = f"https://{w}"
    parsed = urlparse(w)
    if not parsed.netloc:
        return None
    return f"{parsed.scheme or 'https'}://{parsed.netloc}"


def _name_positions(folded_html: str, person_name: str) -> list[int]:
    full = _fold(person_name).strip()
    if not full:
        return []
    tokens = [t for t in re.split(r"\s+", full) if len(t) >= 3]
    needles = [full]
    if len(tokens) >= 2:
        needles.append(f"{tokens[0]} {tokens[-1]}")
    out: list[int] = []
    for needle in needles:
        start = 0
        while True:
            i = folded_html.find(needle, start)
            if i < 0:
                break
            out.append(i)
            start = i + len(needle)
    return out


def extract_person_contacts(
    html: str,
    *,
    person_name: str,
    email_matches: Callable[[str, str], bool],
    mobile_sanitizer: Callable[[str], str | None],
) -> dict[str, str]:
    """Email y celular atribuibles a la persona dentro de un HTML."""
    found: dict[str, str] = {}
    if not html:
        return found
    for raw in _EMAIL_RE.findall(html):
        email = raw.strip().lower().rstrip(".")
        if email_matches(email, person_name):
            found["email"] = email
            break

    folded = _fold(html)
    positions = _name_positions(folded, person_name)
    if positions:
        candidates: list[tuple[int, str]] = []
        for m in _WA_RE.finditer(html):
            candidates.append((m.start(), m.group(1)))
        for m in _TEL_RE.finditer(html):
            candidates.append((m.start(), m.group(1)))
        for pos, raw_number in candidates:
            if not any(abs(pos - p) <= NAME_WINDOW_CHARS for p in positions):
                continue
            digits = re.sub(r"[^\d+]", "", raw_number)
            mobile = mobile_sanitizer(digits)
            if mobile:
                found["phone"] = mobile
                break
    return found


def find_contacts_on_company_site(
    website: str | None,
    *,
    person_name: str,
    want: set[str],
    max_seconds: float = 6.0,
    fetcher: Callable[[str], str] | None = None,
) -> dict[str, str]:
    """Recorre unas pocas páginas del sitio (home, contacto, equipo) hasta conseguir lo que falta."""
    root = base_url(website)
    if not root or not want or not (person_name or "").strip():
        return {}
    from app.services.manual_prospect_channel_enrichment import _email_matches_person
    from app.services.lead_sourcing.prospeo_contact_validation import is_forbidden_email
    from app.services.whatsapp_phone_validation import sanitize_whatsapp_mobile

    if fetcher is None:
        from app.services.lead_sourcing.company_extraction.fetch import fetch_html

        def fetcher(url: str) -> str:
            return fetch_html(url, timeout=5.0)

    def email_matches(email: str, name: str) -> bool:
        return not is_forbidden_email(email) and _email_matches_person(email, name)

    started = time.monotonic()
    result: dict[str, str] = {}
    for path in CONTACT_PATHS:
        if not (want - set(result)) or time.monotonic() - started > max_seconds:
            break
        url = f"{root}{path}"
        try:
            html = fetcher(url)
        except Exception as exc:  # noqa: BLE001
            _logger.debug("company site fetch failed %s: %s", url, exc)
            continue
        got = extract_person_contacts(
            html,
            person_name=person_name,
            email_matches=email_matches,
            mobile_sanitizer=sanitize_whatsapp_mobile,
        )
        for key in ("email", "phone"):
            if key in want and key not in result and got.get(key):
                result[key] = got[key]
    return result
