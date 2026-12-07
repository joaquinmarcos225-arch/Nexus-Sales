"""
Aprende qué plantilla y qué estructura funcionan, por empresa, canal y tipo de toque
(primer mensaje / seguimiento).

Brazo = plantilla del banco (`{market}-{channel}-{cold|fu}-NN`). Positivo = prospecto
interesado o con reunión (la reunión pesa doble). «No me interesa» no suma.

Mientras no haya evidencia suficiente se mantiene el reparto estable por hash.
Con un ganador claro: ~7 de cada 10 prospectos reciben la plantilla ganadora y el
resto explora las demás (evitando las que ya demostraron no funcionar).

Estructura = rasgos de la plantilla (tipo de cierre, largo, si nombra la empresa).
Sumando plantillas con el mismo rasgo se llega antes a una conclusión; si todavía no
hay plantilla ganadora pero sí un rasgo ganador, se priorizan las plantillas con ese rasgo.
"""

from __future__ import annotations

import hashlib
import os
import re
import time
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Callable, Iterable

MIN_SENT_PER_ARM = 15
MIN_POSITIVES = 2
EXPLOIT_PERCENT = 70
LOSER_MIN_SENT = 25
STRUCT_MIN_SENT = 30
STRUCT_MIN_LIFT = 1.3
CACHE_TTL_S = 600.0

_TEMPLATE_RE = re.compile(r"^(b2b|b2c)-(email|linkedin|whatsapp)-(cold|fu)-(\d{2})$")

LearningKey = tuple[str, str, str]


@dataclass
class ArmStats:
    key: str
    index: int
    sent: int = 0
    replied: int = 0
    interested: int = 0
    meetings: int = 0

    @property
    def positives(self) -> int:
        return self.interested + self.meetings

    @property
    def score(self) -> float:
        return (self.positives + 1) / (self.sent + 2)


@dataclass
class StructureInsight:
    trait: str
    value: str
    other_value: str
    sent: int
    other_sent: int
    reply_rate: float
    other_reply_rate: float
    interest_rate: float
    other_interest_rate: float
    lift: float


@dataclass
class ChannelLearning:
    market: str
    channel: str
    kind: str = "cold"
    arms: list[ArmStats] = field(default_factory=list)
    preferred: ArmStats | None = None
    losers: set[int] = field(default_factory=set)
    insights: list[StructureInsight] = field(default_factory=list)

    @property
    def structure(self) -> StructureInsight | None:
        return self.insights[0] if self.insights else None


def parse_template_key(key: str) -> tuple[str, str, str, int] | None:
    m = _TEMPLATE_RE.match((key or "").strip())
    if not m:
        return None
    return m.group(1), m.group(2), m.group(3), int(m.group(4)) - 1


# --- Rasgos de estructura -------------------------------------------------

_SLOT_RE = re.compile(r"\{\w+\}")
_CLOSING_RE = re.compile(r"(?i)^(quedo atento|saludos|abrazo|gracias|\{sdr\}|\{firma\})")
_CTA_OPEN_RE = re.compile(
    r"(?i)(sin presi[oó]n|no quiero saturar|si en alg[uú]n momento|m[aá]s adelante|avisame|"
    r"escribime|cuando quieras|lo dejamos)"
)
_CTA_SCHEDULE_RE = re.compile(r"(?i)(\bhoy\b|\bma[nñ]ana\b|esta semana|la pr[oó]xima|otro d[ií]a|\d+\s*min)")

TRAIT_LABELS = {"cta": "Cierre", "largo": "Largo", "empresa": "Nombrar la empresa"}
VALUE_LABELS = {
    ("cta", "horario"): "proponer día u horario",
    ("cta", "charla"): "pedir una charla corta",
    ("cta", "puerta_abierta"): "dejar la puerta abierta",
    ("largo", "corto"): "mensajes más cortos",
    ("largo", "largo"): "mensajes más largos",
    ("empresa", "si"): "nombrar la empresa del prospecto",
    ("empresa", "no"): "sin nombrar la empresa",
}


def _cta_line(text: str) -> str:
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    body = [ln for ln in lines if not _CLOSING_RE.match(ln)]
    return body[-1] if body else ""


def _static_len(text: str) -> int:
    return len(_SLOT_RE.sub("", text or ""))


def traits_of_templates(templates: Iterable[str]) -> list[dict[str, str]]:
    items = list(templates)
    lens = sorted(_static_len(t) for t in items)
    median = lens[(len(lens) - 1) // 2] if lens else 0
    out: list[dict[str, str]] = []
    for t in items:
        cta = _cta_line(t)
        if _CTA_OPEN_RE.search(cta) or "?" not in cta:
            cta_kind = "puerta_abierta"
        elif _CTA_SCHEDULE_RE.search(cta):
            cta_kind = "horario"
        else:
            cta_kind = "charla"
        out.append(
            {
                "cta": cta_kind,
                "largo": "corto" if _static_len(t) <= median else "largo",
                "empresa": "si" if "{empresa}" in t else "no",
            }
        )
    return out


@lru_cache(maxsize=32)
def bank_traits(market: str, channel: str, kind: str) -> tuple[dict[str, str], ...]:
    from app.services.cold_message_bank import _BANKS

    return tuple(traits_of_templates(_BANKS.get((market, channel, kind)) or ()))


def _rate(n: int, d: int) -> float:
    return round(n / d, 4) if d else 0.0


def structure_insights(arms: list[ArmStats], traits: tuple[dict[str, str], ...]) -> list[StructureInsight]:
    out: list[StructureInsight] = []
    for trait in TRAIT_LABELS:
        groups: dict[str, list[int]] = {}
        for a in arms:
            if not 0 <= a.index < len(traits):
                continue
            g = groups.setdefault(traits[a.index][trait], [0, 0, 0, 0])
            g[0] += a.sent
            g[1] += a.replied
            g[2] += a.interested
            g[3] += a.positives
        eligible = [(v, g) for v, g in groups.items() if g[0] >= STRUCT_MIN_SENT]
        if len(eligible) < 2:
            continue
        eligible.sort(key=lambda vg: -((vg[1][3] + 1) / (vg[1][0] + 2)))
        (best_v, best), (other_v, other) = eligible[0], eligible[1]
        if best[3] < MIN_POSITIVES:
            continue
        lift = ((best[3] + 1) / (best[0] + 2)) / ((other[3] + 1) / (other[0] + 2))
        if lift < STRUCT_MIN_LIFT:
            continue
        out.append(
            StructureInsight(
                trait=trait,
                value=best_v,
                other_value=other_v,
                sent=best[0],
                other_sent=other[0],
                reply_rate=_rate(best[1], best[0]),
                other_reply_rate=_rate(other[1], other[0]),
                interest_rate=_rate(best[2], best[0]),
                other_interest_rate=_rate(other[2], other[0]),
                lift=round(lift, 2),
            )
        )
    out.sort(key=lambda i: -i.lift)
    return out


# --- Aprendizaje ----------------------------------------------------------


def learning_from_variant_rows(
    rows: list[dict[str, Any]],
    *,
    traits_fn: Callable[[str, str, str], tuple[dict[str, str], ...]] = bank_traits,
) -> dict[LearningKey, ChannelLearning]:
    out: dict[LearningKey, ChannelLearning] = {}
    for row in rows:
        parsed = parse_template_key(str(row.get("variant_key") or ""))
        if not parsed:
            continue
        market, channel, kind, idx = parsed
        cl = out.setdefault(
            (market, channel, kind), ChannelLearning(market=market, channel=channel, kind=kind)
        )
        cl.arms.append(
            ArmStats(
                key=str(row["variant_key"]),
                index=idx,
                sent=int(row.get("touches_sent") or 0),
                replied=int(row.get("prospects_replied") or 0),
                interested=int(row.get("prospects_interested") or 0),
                meetings=int(row.get("meetings") or 0),
            )
        )
    for cl in out.values():
        eligible = [a for a in cl.arms if a.sent >= MIN_SENT_PER_ARM and a.positives >= MIN_POSITIVES]
        if eligible:
            cl.preferred = max(eligible, key=lambda a: (a.score, a.sent))
        cl.losers = {a.index for a in cl.arms if a.sent >= LOSER_MIN_SENT and a.replied == 0}
        cl.arms.sort(key=lambda a: (-a.score, -a.sent))
        try:
            cl.insights = structure_insights(cl.arms, traits_fn(cl.market, cl.channel, cl.kind))
        except Exception:
            cl.insights = []
    return out


def build_company_learning(db: Any, company_id: int) -> dict[LearningKey, ChannelLearning]:
    from app.services.analytics_funnels import build_variant_funnel

    return learning_from_variant_rows(build_variant_funnel(db, company_id))


_cache: dict[int, tuple[float, dict[LearningKey, ChannelLearning]]] = {}
_campaign_company: dict[int, int | None] = {}


def _learning_disabled() -> bool:
    return bool(os.environ.get("PYTEST_CURRENT_TEST")) and _provider is _default_provider


def _company_for_campaign(campaign_id: int) -> int | None:
    if campaign_id in _campaign_company:
        return _campaign_company[campaign_id]
    from app.database.session import SessionLocal
    from app.models.campaign import Campaign

    db = SessionLocal()
    try:
        row = db.get(Campaign, campaign_id)
        company_id = int(row.company_id) if row is not None and row.company_id else None
    finally:
        db.close()
    _campaign_company[campaign_id] = company_id
    return company_id


def _default_provider(campaign_id: int) -> dict[LearningKey, ChannelLearning]:
    company_id = _company_for_campaign(campaign_id)
    if company_id is None:
        return {}
    hit = _cache.get(company_id)
    now = time.monotonic()
    if hit and now - hit[0] < CACHE_TTL_S:
        return hit[1]
    from app.database.session import SessionLocal

    db = SessionLocal()
    try:
        data = build_company_learning(db, company_id)
    finally:
        db.close()
    _cache[company_id] = (now, data)
    return data


_provider: Callable[[int], dict[LearningKey, ChannelLearning]] = _default_provider


def set_learning_provider(fn: Callable[[int], dict[LearningKey, ChannelLearning]] | None) -> None:
    global _provider
    _provider = fn or _default_provider


def _hash_percent(seed: str) -> int:
    return int(hashlib.sha256(seed.encode("utf-8")).hexdigest()[:8], 16) % 100


def _learned_choice(
    *,
    market: str,
    channel: str,
    kind: str,
    campaign_id: int | str | None,
    stable_index: int,
    bank_size: int,
    seed: str,
) -> int:
    if _learning_disabled():
        return stable_index
    try:
        cid = int(campaign_id) if campaign_id is not None else 0
    except (TypeError, ValueError):
        return stable_index
    if cid <= 0:
        return stable_index
    try:
        cl = _provider(cid).get((market, channel, kind))
    except Exception:
        return stable_index
    if cl is None:
        return stable_index

    pref = cl.preferred
    if pref is not None and 0 <= pref.index < bank_size:
        if _hash_percent(seed + "|learn") < EXPLOIT_PERCENT:
            return pref.index
        others = [i for i in range(bank_size) if i != pref.index and i not in cl.losers]
        if not others:
            others = [i for i in range(bank_size) if i != pref.index]
        if stable_index in others:
            return stable_index
        return others[_hash_percent(seed + "|explore") % len(others)]

    insight = cl.structure
    if insight is not None:
        traits = bank_traits(market, channel, kind)
        if len(traits) == bank_size:
            good = [
                i
                for i in range(bank_size)
                if traits[i].get(insight.trait) == insight.value and i not in cl.losers
            ]
            if good and stable_index not in good and _hash_percent(seed + "|struct") < EXPLOIT_PERCENT:
                return good[_hash_percent(seed + "|structpick") % len(good)]

    if stable_index in cl.losers:
        alive = [i for i in range(bank_size) if i not in cl.losers]
        if alive:
            return alive[_hash_percent(seed + "|alive") % len(alive)]
    return stable_index


def learned_bank_index(
    *,
    market: str,
    channel: str,
    kind: str = "cold",
    campaign_id: int | str | None,
    stable_index: int,
    bank_size: int,
    seed: str,
    avoid: Iterable[int] = (),
) -> int:
    """Índice de plantilla a usar; `stable_index` si todavía no hay aprendizaje.

    `avoid` = plantillas que este prospecto ya recibió en el canal (no se repiten).
    """
    if bank_size <= 1:
        return stable_index
    blocked = {i for i in avoid if 0 <= i < bank_size}
    if len(blocked) >= bank_size:
        blocked = set()
    choice = _learned_choice(
        market=market,
        channel=channel,
        kind=kind,
        campaign_id=campaign_id,
        stable_index=stable_index,
        bank_size=bank_size,
        seed=seed,
    )
    if choice in blocked:
        alive = [i for i in range(bank_size) if i not in blocked]
        choice = alive[_hash_percent(seed + "|norepeat") % len(alive)]
    return choice


def template_preview(market: str, channel: str, index: int, max_len: int = 320, kind: str = "cold") -> str:
    from app.services.cold_message_bank import _BANKS

    bank = _BANKS.get((market, channel, kind)) or ()
    if not 0 <= index < len(bank):
        return ""
    text = re.sub(r"\{como_estas\}", "", bank[index])
    text = re.sub(r"\{(\w+)\}", lambda m: f"[{m.group(1)}]", text).strip()
    return text if len(text) <= max_len else text[: max_len - 1].rstrip() + "…"


_CHANNEL_LABELS = {"email": "Email", "linkedin": "LinkedIn", "whatsapp": "WhatsApp"}
_KIND_LABELS = {"cold": "Primer mensaje", "fu": "Seguimientos"}
_CHANNEL_ORDER = {"email": 0, "linkedin": 1, "whatsapp": 2}


def _insight_dict(i: StructureInsight) -> dict[str, Any]:
    return {
        "trait": i.trait,
        "trait_label": TRAIT_LABELS.get(i.trait, i.trait),
        "value": i.value,
        "value_label": VALUE_LABELS.get((i.trait, i.value), i.value),
        "other_value": i.other_value,
        "other_label": VALUE_LABELS.get((i.trait, i.other_value), i.other_value),
        "sent": i.sent,
        "other_sent": i.other_sent,
        "reply_rate": i.reply_rate,
        "other_reply_rate": i.other_reply_rate,
        "interest_rate": i.interest_rate,
        "other_interest_rate": i.other_interest_rate,
        "lift": i.lift,
    }


def learning_summary(variant_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Resumen para Analytics → «Qué está funcionando»."""
    out: list[dict[str, Any]] = []
    learned = learning_from_variant_rows(variant_rows)
    ordered = sorted(
        learned.items(),
        key=lambda kv: (kv[0][0], _CHANNEL_ORDER.get(kv[0][1], 9), 0 if kv[0][2] == "cold" else 1),
    )
    for (market, channel, kind), cl in ordered:
        total_sent = sum(a.sent for a in cl.arms)
        if total_sent <= 0:
            continue
        traits = bank_traits(market, channel, kind)
        arms = []
        for a in cl.arms[:5]:
            t = traits[a.index] if 0 <= a.index < len(traits) else {}
            arms.append(
                {
                    "key": a.key,
                    "sent": a.sent,
                    "replied": a.replied,
                    "interested": a.interested,
                    "meetings": a.meetings,
                    "reply_rate": _rate(a.replied, a.sent),
                    "interest_rate": _rate(a.interested, a.sent),
                    "meeting_rate": _rate(a.meetings, a.sent),
                    "preferred": cl.preferred is not None and a.key == cl.preferred.key,
                    "preview": template_preview(market, channel, a.index, kind=kind),
                    "traits": [VALUE_LABELS.get((k, v), v) for k, v in t.items()],
                }
            )
        if cl.preferred:
            status = "priorizando"
        elif cl.structure:
            status = "priorizando_estructura"
        else:
            status = "aprendiendo"
        out.append(
            {
                "market": market,
                "channel": channel,
                "channel_label": _CHANNEL_LABELS.get(channel, channel),
                "kind": kind,
                "kind_label": _KIND_LABELS.get(kind, kind),
                "status": status,
                "preferred_key": cl.preferred.key if cl.preferred else None,
                "total_sent": total_sent,
                "templates_tested": len(cl.arms),
                "discarded": len(cl.losers),
                "arms": arms,
                "structure_insights": [_insight_dict(i) for i in cl.insights],
            }
        )
    return out
