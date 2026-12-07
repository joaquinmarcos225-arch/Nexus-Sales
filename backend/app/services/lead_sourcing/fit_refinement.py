"""Ajuste fino del Fit ICP con señales secundarias (seniority, similitud de texto, canales)."""

from __future__ import annotations

import re
from difflib import SequenceMatcher

FIT_GATE = 70

_SENIORITY_LEVELS: tuple[tuple[re.Pattern[str], int, str], ...] = (
    (re.compile(r"\b(ceo|cfo|coo|cto|cro|cmo|chief|founder|co-?founder|fundador|owner|dueñ[oa]|propietari[oa]|president[ea]?|socio)\b", re.I), 7, "C-level / fundador"),
    (re.compile(r"\b(vp|vice\s*president|vicepresidente|managing\s+director|director\s+general|gerente\s+general|country\s+manager)\b", re.I), 6, "VP / dirección general"),
    (re.compile(r"\b(head|director[a]?|directora)\b", re.I), 5, "Head / Director"),
    (re.compile(r"\b(gerente|manager|jef[ea]|lead|líder|lider)\b", re.I), 2, "Manager / Lead"),
    (re.compile(r"\b(senior|sr\.?|especialista|specialist|coordinador[a]?|coordinator)\b", re.I), -2, "Mando medio"),
    (re.compile(r"\b(analista|analyst|ejecutiv[oa]|executive|representative|representante|asesor[a]?)\b", re.I), -5, "Individual contributor"),
    (re.compile(r"\b(asistente|assistant|pasante|intern|trainee|junior|jr\.?|becari[oa])\b", re.I), -8, "Junior / asistente"),
)

_GENERIC_MAILBOX = re.compile(r"^(info|contacto|contact|hola|hello|ventas|sales|admin|office|rrhh|hr)@", re.I)


def _norm(value: str | None) -> str:
    return re.sub(r"\s+", " ", (value or "").strip().lower())


def _similarity(a: str | None, b: str | None) -> float | None:
    na, nb = _norm(a), _norm(b)
    if not na or not nb:
        return None
    ratio = SequenceMatcher(None, na, nb).ratio()
    ta = {t for t in re.split(r"[\s,/\-|()]+", na) if len(t) > 2}
    tb = {t for t in re.split(r"[\s,/\-|()]+", nb) if len(t) > 2}
    jaccard = len(ta & tb) / len(ta | tb) if ta and tb else 0.0
    return 0.6 * ratio + 0.4 * jaccard


def seniority_points(role: str | None) -> tuple[int, str]:
    text = role or ""
    for pattern, pts, label in _SENIORITY_LEVELS:
        if pattern.search(text):
            return pts, label
    return 0, "Seniority no identificada"


def refine_fit_score(
    base: int,
    *,
    prospect_role: str | None = None,
    campaign_role: str | None = None,
    prospect_industry: str | None = None,
    campaign_industry: str | None = None,
    email: str | None = None,
    linkedin_url: str | None = None,
    phone: str | None = None,
) -> tuple[int, list[str]]:
    """Devuelve (score 1–100, notas). No cruza el umbral FIT_GATE en ninguna dirección."""
    delta = 0.0
    notes: list[str] = []

    sen_pts, sen_label = seniority_points(prospect_role)
    if prospect_role:
        delta += sen_pts
        notes.append(f"Seniority {sen_label} ({sen_pts:+d})")

    role_sim = _similarity(prospect_role, campaign_role)
    if role_sim is not None:
        pts = (role_sim - 0.5) * 10
        delta += pts
        notes.append(f"Similitud de cargo {round(role_sim * 100)}% ({pts:+.1f})")

    # Industria: el clasificador central ya evaluó. No sumar por palabras compartidas con el ICP.
    del prospect_industry, campaign_industry

    reach = 0
    em = (email or "").strip()
    if em:
        reach += 1 if _GENERIC_MAILBOX.match(em) else 3
    if (linkedin_url or "").strip():
        reach += 2
    if (phone or "").strip():
        reach += 2
    if not reach:
        reach = -5
    delta += reach
    notes.append(f"Canales de contacto ({reach:+d})")

    # Base 100 = encaje perfecto en las dimensiones ICP; el 100 final exige además señales fuertes.
    refined = int(round(90 + delta)) if base >= 100 else int(round(base + delta))
    if base >= FIT_GATE:
        refined = max(FIT_GATE, refined)
        if base < 100:
            refined = min(99, refined)
    else:
        refined = min(FIT_GATE - 1, refined)
    refined = max(1, min(100, refined))
    return refined, notes
