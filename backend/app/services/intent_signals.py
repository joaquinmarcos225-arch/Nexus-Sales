"""Señales de intención por prospecto (datos de empresa que trae la búsqueda de Prospeo)."""

from __future__ import annotations

import json
import logging
import math
import re
import unicodedata
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

LEVEL_HIGH = "alta"
LEVEL_MEDIUM = "media"
LEVEL_NONE = "ninguna"

MENTION_PENDING = "pending"
MENTION_VERIFIED = "verified"
MENTION_UNVERIFIED = "unverified"

FUNDING_RECENT_DAYS = 365
FUNDING_SHOW_DAYS = 730

# area -> (palabras en producto/ICP que la activan, palabras en títulos de búsquedas, frase "equipo ...")
_AREAS: dict[str, tuple[tuple[str, ...], tuple[str, ...], str, str]] = {
    "ventas": (
        ("venta", "ventas", "comercial", "sdr", "prospec", "crm", "leads", "pipeline", "outbound",
         "vendedor", "sales", "revenue", "desarrollo de negocio", "business development"),
        ("vendedor", "vendedora", "ventas", "comercial", "sales", "sdr", "bdr", "account executive",
         "ejecutivo de cuentas", "ejecutiva de cuentas", "business development", "desarrollo de negocio",
         "key account", "preventa", "inside sales", "kam", "account manager"),
        "comercial",
        "ventas",
    ),
    "marketing": (
        ("marketing", "publicidad", "ads", "seo", "redes sociales", "contenido", "branding", "growth", "cmo"),
        ("marketing", "growth", "community manager", "seo", "contenido", "content", "brand",
         "performance", "paid media", "social media", "trafficker"),
        "de marketing",
        "marketing",
    ),
    "rrhh": (
        ("rrhh", "recursos humanos", "reclutamiento", "seleccion", "nomina", "payroll", "talento",
         "onboarding", "people", "hr"),
        ("recruiter", "reclutador", "reclutadora", "rrhh", "recursos humanos", "talent", "people",
         "hr ", "seleccion"),
        "de recursos humanos",
        "recursos humanos",
    ),
    "finanzas": (
        ("contab", "finanz", "factura", "cobranza", "tesoreria", "impuesto", "erp", "gastos", "cfo",
         "contador", "administracion"),
        ("contador", "contadora", "contable", "accountant", "finanzas", "finance", "tesoreria",
         "cuentas por cobrar", "cuentas por pagar", "analista financiero", "facturacion", "administrativo contable"),
        "de finanzas",
        "finanzas",
    ),
    "tecnologia": (
        ("desarrollo de software", "devops", "cloud", "ciberseguridad", "infraestructura", "cto",
         "sistemas", "ingenieria de software"),
        ("developer", "desarrollador", "desarrolladora", "software engineer", "ingeniero de software",
         "devops", "programador", "programadora", "qa ", "sre", "data engineer", "backend", "frontend"),
        "de tecnología",
        "tecnología",
    ),
    "atencion": (
        ("atencion al cliente", "soporte", "helpdesk", "call center", "customer service", "chatbot",
         "customer success", "cx"),
        ("atencion al cliente", "soporte", "customer success", "customer service", "call center",
         "representante de servicio", "contact center"),
        "de atención al cliente",
        "atención al cliente",
    ),
    "operaciones": (
        ("logistica", "envios", "flota", "inventario", "almacen", "supply", "distribucion", "operaciones", "coo"),
        ("logistica", "operaciones", "operario", "almacen", "deposito", "supply chain", "chofer",
         "repartidor", "inventario"),
        "de operaciones",
        "operaciones",
    ),
}

_JOB_HOSTS = (
    "linkedin.com/jobs", "computrabajo", "bumeran", "zonajobs", "indeed", "glassdoor", "getonbrd",
    "laborum", "trabajando.com", "occ.com.mx", "elempleo", "multitrabajos", "infojobs", "jooble",
    "workable", "lever.co", "greenhouse.io", "breezy.hr", "recruitee", "teamtailor", "hiringroom",
    "talent.com", "simplyhired", "empleos", "jobs.", "/jobs", "/careers", "/empleos", "/trabaja",
)
_LISTING_MARKERS = (
    "/q-", "empleos-de-", "/jobs/search", "srch_", "/jobs?", "search?", "/trabajo-de-", "-empleos.htm",
    "/empleos.htm", "/empleos-en-", "/trabajos-de-", "/salaries", "/sueldos",
)
_CLOSED_MARKERS = ("no longer accepting", "ya no acepta", "ya no se aceptan", "oferta cerrada", "expired", "vencida")


def _fold(text: Any) -> str:
    t = unicodedata.normalize("NFKD", str(text or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", t).strip()


def _has_word(text: str, word: str) -> bool:
    w = word.strip()
    if not w:
        return False
    tail = r"(?![a-z0-9])" if len(w) <= 4 else ""
    return re.search(rf"(?<![a-z0-9]){re.escape(w)}{tail}", text) is not None


def raw_from_company(org: dict[str, Any] | None) -> dict[str, Any] | None:
    """Subconjunto útil del objeto `company` de Prospeo (búsquedas, inversión, tamaño)."""
    if not isinstance(org, dict):
        return None
    jobs = org.get("job_postings") if isinstance(org.get("job_postings"), dict) else {}
    funding = org.get("funding") if isinstance(org.get("funding"), dict) else {}
    titles = [str(t).strip() for t in (jobs.get("active_titles") or []) if str(t).strip()][:15]
    try:
        job_count = int(jobs.get("active_count") or len(titles) or 0)
    except (TypeError, ValueError):
        job_count = len(titles)
    try:
        emp = int(org.get("employee_count")) if org.get("employee_count") is not None else None
    except (TypeError, ValueError):
        emp = None
    fdate = str(funding.get("latest_funding_date") or "")[:10] or None
    fstage = str(funding.get("latest_funding_stage") or "").strip() or None
    if not titles and not job_count and not fdate:
        return None
    return {
        "job_count": job_count,
        "job_titles": titles,
        "employee_count": emp,
        "funding_date": fdate,
        "funding_stage": fstage,
    }


def campaign_areas(*, target_role: str | None, product_text: str | None) -> list[str]:
    """Áreas que atiende lo que vende la campaña (rol objetivo primero, después el producto)."""
    for blob in (_fold(target_role), _fold(product_text)):
        found = [
            area for area, (triggers, _, _, _) in _AREAS.items()
            if blob and any(_has_word(blob, t) for t in triggers)
        ]
        if found:
            return found
    return []


def _months_since(iso_date: str | None, now: datetime) -> int | None:
    if not iso_date:
        return None
    try:
        d = datetime.fromisoformat(iso_date).replace(tzinfo=UTC)
    except ValueError:
        return None
    days = (now - d).days
    if days < 0:
        return None
    return days // 30


def evaluate(raw: dict[str, Any] | None, *, areas: list[str], now: datetime | None = None) -> dict[str, Any]:
    n = now or datetime.now(UTC)
    if not raw:
        return {"level": LEVEL_NONE, "items": []}
    titles = raw.get("job_titles") or []
    job_count = int(raw.get("job_count") or 0)
    hiring_area = None
    hiring_titles: list[str] = []
    for area in areas:
        words = _AREAS[area][1]
        matched = [t for t in titles if any(_has_word(_fold(t), w) for w in words)]
        if matched:
            hiring_area, hiring_titles = area, matched
            break

    items: list[str] = []
    level = LEVEL_NONE
    if hiring_area:
        n_h = len(hiring_titles)
        label = _AREAS[hiring_area][3]
        items.append(
            f"Contratando en {label} ({n_h} búsqueda{'s' if n_h != 1 else ''}: {', '.join(hiring_titles[:3])})"
        )
        level = LEVEL_HIGH

    months = _months_since(raw.get("funding_date"), n)
    if months is not None and months * 30 <= FUNDING_SHOW_DAYS:
        stage = raw.get("funding_stage") or ""
        stage_txt = f" ({stage})" if stage and "unknown" not in stage.lower() else ""
        when = "hace menos de un mes" if months == 0 else f"hace {months} mes{'es' if months != 1 else ''}"
        items.append(f"Levantó inversión{stage_txt} {when}")
        if months * 30 <= FUNDING_RECENT_DAYS:
            level = LEVEL_HIGH

    emp = raw.get("employee_count")
    growth_floor = max(3, math.ceil(0.05 * emp)) if emp else 5
    if job_count >= growth_floor:
        items.append(f"Creciendo: {job_count} búsquedas abiertas")
        if level == LEVEL_NONE:
            level = LEVEL_MEDIUM

    return {
        "level": level,
        "items": items,
        "hiring_area": hiring_area,
        "hiring_titles": hiring_titles[:5],
    }


def build_signals(raw: dict[str, Any] | None, *, campaign: Any, now: datetime | None = None) -> dict[str, Any] | None:
    """`raw` = salida de `raw_from_company` (guardada en el candidato de la búsqueda)."""
    if not raw:
        return None
    product = getattr(campaign, "product", None)
    product_text = " ".join(
        str(getattr(product, k, "") or "") for k in ("name", "description", "value_proposition")
    ) if product else ""
    areas = campaign_areas(target_role=getattr(campaign, "target_role", None), product_text=product_text)
    ev = evaluate(raw, areas=areas, now=now)
    data = {"source": "prospeo", **raw, **ev}
    if ev.get("hiring_area"):
        data["mention"] = {"status": MENTION_PENDING}
    return data


def load(prospect: Any) -> dict[str, Any] | None:
    raw = getattr(prospect, "intent_signals", None)
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except (TypeError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def save(prospect: Any, data: dict[str, Any] | None) -> None:
    prospect.intent_signals = json.dumps(data, ensure_ascii=False) if data else None


def level_rank(prospect: Any) -> int:
    level = (load(prospect) or {}).get("level")
    return {LEVEL_HIGH: 0, LEVEL_MEDIUM: 1}.get(level, 2)


def mention_line(area: str) -> str:
    team = _AREAS[area][2]
    return f"Por lo que vi, están sumando gente al equipo {team}, así que pensé que esto les puede venir bien."


def _company_tokens(company_name: str) -> list[str]:
    stop = {"sa", "srl", "sas", "inc", "llc", "ltd", "group", "grupo", "the", "de", "la", "el", "y", "and", "s.a."}
    return [t for t in re.split(r"[^a-z0-9]+", _fold(company_name)) if len(t) >= 3 and t not in stop]


def hit_confirms_hiring(
    hit: tuple[str, str, str],
    *,
    company_name: str,
    company_domain: str | None,
    area: str,
) -> bool:
    url, title, snippet = hit
    u = (url or "").lower()
    text = _fold(f"{title} {snippet}")
    years = {int(y) for y in re.findall(r"\b(20\d{2})\b", text)}
    if years and max(years) < datetime.now(UTC).year:
        return False
    host = urlparse(u).netloc.removeprefix("www.")
    dom = (company_domain or "").lower().removeprefix("www.")
    on_job_site = any(h in u for h in _JOB_HOSTS) or (dom and host.endswith(dom))
    if not on_job_site or any(m in u for m in _LISTING_MARKERS):
        return False
    if any(m in text for m in _CLOSED_MARKERS):
        return False
    tokens = _company_tokens(company_name)
    if not tokens or not all(_has_word(text + " " + u, t) for t in tokens[:2]):
        return False
    posting = _fold(title) + " " + re.sub(r"[-_/]+", " ", urlparse(u).path)
    return any(_has_word(posting, w) for w in _AREAS[area][1])


def verify_hiring(
    *,
    company_name: str,
    company_domain: str | None,
    area: str,
    titles: list[str],
) -> tuple[bool, str | None]:
    """Confirma en la web que la búsqueda sigue publicada. (ok, url de evidencia)."""
    from app.services.lead_sourcing.providers.web_search_backends import search_web

    title = " ".join((titles[0] if titles else _AREAS[area][1][0]).split()[:5])
    queries = [f'"{company_name}" {title} empleo', f'"{company_name}" {_AREAS[area][3]} búsqueda laboral']
    for q in queries:
        try:
            hits = search_web(q, limit=10, provider="intent_signals")
        except Exception:
            logger.warning("intent verify search failed company=%s", company_name, exc_info=True)
            return False, None
        for hit in hits:
            if hit_confirms_hiring(hit, company_name=company_name, company_domain=company_domain, area=area):
                return True, hit[0]
    return False, None


def apply_hiring_mention(prospect: Any, body: str, *, company_name: str | None) -> str:
    """Agrega la frase de búsqueda laboral al primer mensaje solo si está verificada en la web."""
    data = load(prospect)
    text = (body or "").strip()
    if not data or not text or not company_name:
        return body
    area = data.get("hiring_area")
    mention = data.get("mention") if isinstance(data.get("mention"), dict) else None
    if not area or area not in _AREAS or mention is None:
        return body

    if mention.get("status") == MENTION_PENDING:
        domain = (getattr(prospect, "company_website", None) or "").lower()
        domain = urlparse(domain if "//" in domain else f"//{domain}").netloc.removeprefix("www.") or None
        ok, url = verify_hiring(
            company_name=company_name,
            company_domain=domain,
            area=area,
            titles=data.get("hiring_titles") or [],
        )
        mention = {
            "status": MENTION_VERIFIED if ok else MENTION_UNVERIFIED,
            "checked_at": datetime.now(UTC).isoformat(),
            "evidence_url": url,
        }
        data["mention"] = mention
        save(prospect, data)

    if mention.get("status") != MENTION_VERIFIED:
        return body
    line = mention_line(area)
    if "sumando gente al equipo" in text:
        return body
    mention["used"] = True
    save(prospect, data)
    parts = text.split("\n", 1)
    if re.match(r"^(hola|buen[oa]s|qué tal|que tal|hi|hello)\b", parts[0].strip(), re.IGNORECASE):
        rest = parts[1].lstrip("\n") if len(parts) > 1 else ""
        return f"{parts[0]}\n\n{line}" + (f"\n\n{rest}" if rest else "")
    return f"{line}\n\n{text}"
