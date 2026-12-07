"""Upsert a la base propia Nexus (cache global) — nunca debe romper import/enrich."""

from __future__ import annotations

import logging
import re
import unicodedata
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlparse

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.nexus_contact_cache import (
    NexusCompanyCache,
    NexusContactCache,
    NexusContactDelivery,
)
from app.models.prospect import Prospect
from app.services.lead_sourcing.linkedin_identity import (
    linkedin_profile_slug,
    normalize_linkedin_url,
)
from app.services.whatsapp_cloud_service import sanitize_stored_email, sanitize_stored_phone

_logger = logging.getLogger(__name__)

DELIVERY_DELIVERED = "delivered"
DELIVERY_NOT_DELIVERED = "not_delivered"
DELIVERY_CHECK_FAILED = "check_failed"


class DeliveryCheckError(Exception):
    """No se pudo verificar si el contacto ya fue entregado a este cliente."""

    def __init__(self, code: str = DELIVERY_CHECK_FAILED) -> None:
        self.code = code
        super().__init__(code)


def _now() -> datetime:
    return datetime.now(UTC)


def normalize_domain(raw: str | None) -> str | None:
    s = (raw or "").strip().lower()
    if not s:
        return None
    if "://" in s:
        try:
            s = urlparse(s).netloc or s
        except Exception:  # noqa: BLE001
            pass
    s = s.removeprefix("www.").split("/")[0].strip()
    if not s or "." not in s:
        return None
    return s[:255]


def _phone_digits(raw: str | None) -> str | None:
    p = sanitize_stored_phone(raw)
    if not p:
        return None
    digits = re.sub(r"\D+", "", p)
    return digits if len(digits) >= 8 else None


_COMPANY_NAME_FIELDS = frozenset({"name", "company_name"})


def _is_placeholder_company(value: Any) -> bool:
    from app.services.outreach_display_names import is_placeholder_company_name

    if value in (None, "", [], {}):
        return True
    if isinstance(value, str):
        return is_placeholder_company_name(value)
    return False


def _fill_if_empty(row: Any, field: str, value: Any) -> None:
    if value in (None, "", [], {}):
        return
    if field in _COMPANY_NAME_FIELDS and _is_placeholder_company(value):
        return
    cur = getattr(row, field, None)
    if field in _COMPANY_NAME_FIELDS and _is_placeholder_company(cur):
        setattr(row, field, value)
        return
    if cur in (None, "", []):
        setattr(row, field, value)


def _infer_firmographic_origin(explicit: str | None, source_provider: str | None) -> str | None:
    from app.services.lead_sourcing.firmographics import normalize_origin

    return normalize_origin(explicit) or normalize_origin(source_provider)


def _upsert_company(
    db: Session,
    *,
    name: str | None,
    domain: str | None,
    website_url: str | None,
    industry: str | None,
    country: str | None,
    source_provider: str | None,
    employee_count: int | None = None,
    company_size: str | None = None,
    industry_origin: str | None = None,
    size_origin: str | None = None,
) -> NexusCompanyCache | None:
    dom = normalize_domain(domain) or normalize_domain(website_url)
    raw_name = (name or "").strip()
    cname = "" if _is_placeholder_company(raw_name) else raw_name
    if not dom and not cname:
        return None

    emp: int | None = None
    if employee_count is not None:
        try:
            n = int(employee_count)
            if n > 0:
                emp = n
        except (TypeError, ValueError):
            emp = None
    size = (company_size or "").strip()[:64] or None
    from app.services.lead_sourcing.firmographics import should_write_industry, should_write_size

    ind = (industry or "").strip() or None
    ind_origin = _infer_firmographic_origin(industry_origin, source_provider)
    sz_origin = _infer_firmographic_origin(size_origin, source_provider)
    if ind_origin == "icp":
        ind = None
        ind_origin = None
    if sz_origin == "icp":
        size = None
        emp = None
        sz_origin = None

    row: NexusCompanyCache | None = None
    if dom:
        row = db.scalars(
            select(NexusCompanyCache).where(NexusCompanyCache.domain == dom).limit(1)
        ).first()
    if row is None and cname:
        row = db.scalars(
            select(NexusCompanyCache)
            .where(NexusCompanyCache.name == cname)
            .limit(1)
        ).first()

    stored_name = cname or (dom or "—")
    if row is None:
        row = NexusCompanyCache(
            name=stored_name,
            domain=dom,
            website_url=(website_url or "").strip() or None,
            industry=ind,
            industry_origin=ind_origin if ind else None,
            country=(country or "").strip() or None,
            employee_count=emp,
            company_size=size,
            size_origin=sz_origin if (size or emp) else None,
            source_provider=(source_provider or "").strip() or None,
            last_enriched_at=_now(),
        )
        db.add(row)
        db.flush()
        return row

    _fill_if_empty(row, "name", cname)
    _fill_if_empty(row, "domain", dom)
    _fill_if_empty(row, "website_url", (website_url or "").strip() or None)
    had_industry = bool((row.industry or "").strip())
    if should_write_industry(
        incoming=ind,
        incoming_origin=ind_origin,
        stored=row.industry,
        stored_origin=getattr(row, "industry_origin", None),
    ):
        row.industry = ind
        if not (getattr(row, "industry_origin", None) or "").strip() and not had_industry:
            row.industry_origin = ind_origin
    _fill_if_empty(row, "country", (country or "").strip() or None)
    had_size = bool((row.company_size or "").strip()) or (
        row.employee_count is not None and int(row.employee_count or 0) > 0
    )
    if should_write_size(
        incoming_size=size,
        incoming_count=emp,
        incoming_origin=sz_origin,
        stored_size=row.company_size,
        stored_count=row.employee_count,
        stored_origin=getattr(row, "size_origin", None),
    ):
        if size:
            row.company_size = size
        if emp is not None and (row.employee_count is None or int(row.employee_count or 0) <= 0):
            row.employee_count = emp
        if not (getattr(row, "size_origin", None) or "").strip() and not had_size:
            row.size_origin = sz_origin
    row.last_enriched_at = _now()
    db.flush()
    return row


def find_company_domain_by_name(
    db: Session, company_name: str
) -> tuple[str, str | None] | None:
    """Dominio ya conocido en base propia (por nombre de empleadora)."""
    cname = (company_name or "").strip()
    if not cname or _is_placeholder_company(cname):
        return None
    row = db.scalars(
        select(NexusCompanyCache).where(NexusCompanyCache.name == cname).limit(1)
    ).first()
    if row is None:
        row = db.scalars(
            select(NexusCompanyCache)
            .where(func.lower(NexusCompanyCache.name) == cname.lower())
            .limit(1)
        ).first()
    if row is None or not (row.domain or "").strip():
        return None
    return ((row.domain or "").strip().lower(), row.website_url)


def remember_company_domain(
    db: Session,
    *,
    name: str,
    domain: str,
    website_url: str | None = None,
    industry: str | None = None,
    employee_count: int | None = None,
    company_size: str | None = None,
    industry_origin: str | None = None,
    size_origin: str | None = None,
    source_provider: str | None = "domain_resolver",
) -> None:
    """Persiste dominio resuelto para no repetir Brave/Prospeo."""
    _upsert_company(
        db,
        name=name,
        domain=domain,
        website_url=website_url,
        industry=industry,
        country=None,
        source_provider=source_provider,
        employee_count=employee_count,
        company_size=company_size,
        industry_origin=industry_origin,
        size_origin=size_origin,
    )


def find_company_industry_by_name(db: Session, company_name: str) -> str | None:
    hit = find_company_domain_by_name(db, company_name)
    if not hit:
        return None
    cname = (company_name or "").strip()
    if not cname:
        return None
    row = db.scalars(
        select(NexusCompanyCache).where(NexusCompanyCache.name == cname).limit(1)
    ).first()
    if row is None:
        row = db.scalars(
            select(NexusCompanyCache)
            .where(func.lower(NexusCompanyCache.name) == cname.lower())
            .limit(1)
        ).first()
    if row is None:
        return None
    ind = (row.industry or "").strip()
    return ind or None


def find_company_employee_count(
    db: Session, *, company_name: str | None = None, domain: str | None = None
) -> int | None:
    """Tamaño de empresa cacheado (empleados) para reuso ICP."""
    dom = normalize_domain(domain)
    cname = (company_name or "").strip()
    row: NexusCompanyCache | None = None
    if dom:
        row = db.scalars(
            select(NexusCompanyCache).where(NexusCompanyCache.domain == dom).limit(1)
        ).first()
    if row is None and cname:
        row = db.scalars(
            select(NexusCompanyCache).where(NexusCompanyCache.name == cname).limit(1)
        ).first()
        if row is None:
            row = db.scalars(
                select(NexusCompanyCache)
                .where(func.lower(NexusCompanyCache.name) == cname.lower())
                .limit(1)
            ).first()
    if row is None:
        return None
    try:
        n = int(row.employee_count) if row.employee_count is not None else 0
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


def hydrate_person_dict_from_cache(
    db: Session, person: dict[str, Any]
) -> dict[str, Any]:
    """
    COGS: completa un hit de search con email/LI/tel/empresa desde cache propia
    antes de pagar enrich_person_by_id.
    """
    if not isinstance(person, dict) or not person:
        return person

    email, phone = None, None
    try:
        from app.services.lead_sourcing.prospeo_phone import extract_email_phone

        email, phone = extract_email_phone(person)
    except Exception:  # noqa: BLE001
        email = person.get("email") if isinstance(person.get("email"), str) else None
        phone = person.get("phone") if isinstance(person.get("phone"), str) else None

    li = (
        person.get("linkedin_url")
        or person.get("linkedin")
        or person.get("profile_url")
        or ""
    )
    pid = str(person.get("person_id") or person.get("id") or "").strip() or None
    org = person.get("company") if isinstance(person.get("company"), dict) else {}
    if not org:
        org = (
            person.get("organization")
            if isinstance(person.get("organization"), dict)
            else {}
        )
    company_name = str(
        (org or {}).get("name") or person.get("company_name") or ""
    ).strip() or None
    full_name = str(
        person.get("full_name")
        or " ".join(
            str(x).strip()
            for x in (person.get("first_name"), person.get("last_name"))
            if x
        )
        or ""
    ).strip() or None

    hit = lookup_revealed_contact(
        db,
        email=email if isinstance(email, str) else None,
        linkedin_url=str(li).strip() or None,
        phone=phone if isinstance(phone, str) else None,
        source_provider="prospeo",
        source_external_id=pid,
        source_person_id=pid,
    )
    if hit is None:
        hit, skip_reason = lookup_contact_by_name_company(
            db,
            full_name=full_name,
            company_name=company_name,
            company_domain=(org.get("domain") if isinstance(org, dict) else None),
        )
        if hit is None and skip_reason:
            _logger.info("name-company hydrate skipped reason=%s", skip_reason)
    if hit is None:
        # Sin contacto cacheado: igual reusar firmographics de empresa (tamaño).
        try:
            emp = find_company_employee_count(
                db,
                company_name=company_name,
                domain=(org.get("domain") if isinstance(org, dict) else None),
            )
            if emp and not (isinstance(org, dict) and org.get("employee_count")):
                out = dict(person)
                co = org if isinstance(org, dict) else {}
                out["company"] = {**co, "employee_count": emp, "name": co.get("name") or company_name}
                out["employee_count"] = emp
                out["_nexus_company_size_cache"] = True
                return out
        except Exception:  # noqa: BLE001
            pass
        return person

    out = dict(person)
    if hit.email and "@" in hit.email:
        existing = email if isinstance(email, str) else ""
        if not existing or "@" not in existing:
            out["email"] = {"email": hit.email, "revealed": True, "status": "VERIFIED"}
    if hit.linkedin_url and not str(li).strip():
        out["linkedin_url"] = hit.linkedin_url
        out["linkedin"] = hit.linkedin_url
    if hit.whatsapp or hit.phone:
        mobile = hit.whatsapp or hit.phone
        out["mobile"] = {"mobile": mobile, "revealed": True, "status": "VERIFIED"}
        out["phone"] = mobile
        if hit.whatsapp:
            out["whatsapp"] = hit.whatsapp
    if hit.company_name and not company_name and not _is_placeholder_company(hit.company_name):
        out["company_name"] = hit.company_name
        out["company"] = {
            **(org if isinstance(org, dict) else {}),
            "name": hit.company_name,
        }
    if hit.company_domain:
        co = out.get("company") if isinstance(out.get("company"), dict) else {}
        if not co.get("domain"):
            out["company"] = {
                **co,
                "domain": hit.company_domain,
                "name": co.get("name") or hit.company_name,
            }
    if hit.role and not (person.get("current_job_title") or person.get("title")):
        out["current_job_title"] = hit.role
    # Firmographics: tamaño desde cache de empresa (dominio o nombre).
    try:
        emp = find_company_employee_count(
            db,
            company_name=hit.company_name or company_name,
            domain=hit.company_domain
            or (org.get("domain") if isinstance(org, dict) else None),
        )
        if emp:
            co = out.get("company") if isinstance(out.get("company"), dict) else {}
            if not co.get("employee_count"):
                out["company"] = {**co, "employee_count": emp, "name": co.get("name") or hit.company_name}
            if not out.get("employee_count"):
                out["employee_count"] = emp
    except Exception:  # noqa: BLE001
        pass
    out["_nexus_from_cache"] = True
    return out


def _find_contact(
    db: Session,
    *,
    email: str | None,
    linkedin_slug: str | None,
    phone_digits: str | None,
    source_provider: str | None,
    source_external_id: str | None,
    source_person_id: str | None = None,
) -> NexusContactCache | None:
    """Identidad: person_id estable → LinkedIn → email → teléfono. No fusiona por nombre."""
    pid = (source_person_id or "").strip() or None
    if pid:
        hit = db.scalars(
            select(NexusContactCache)
            .where(NexusContactCache.source_person_id == pid)
            .limit(1)
        ).first()
        if hit:
            return hit
        # Explorar histórico guardaba el person_id en source_external_id.
        hit = db.scalars(
            select(NexusContactCache)
            .where(NexusContactCache.source_external_id == pid)
            .limit(1)
        ).first()
        if hit:
            return hit
    if linkedin_slug:
        hit = db.scalars(
            select(NexusContactCache)
            .where(NexusContactCache.linkedin_slug == linkedin_slug)
            .limit(1)
        ).first()
        if hit:
            return hit
    if email:
        hit = db.scalars(
            select(NexusContactCache).where(NexusContactCache.email == email).limit(1)
        ).first()
        if hit:
            return hit
    if phone_digits:
        hit = db.scalars(
            select(NexusContactCache).where(NexusContactCache.phone == phone_digits).limit(1)
        ).first()
        if hit:
            return hit
    sid = (source_external_id or "").strip()
    sp = (source_provider or "").strip()
    if sid and sid != pid and sp:
        hit = db.scalars(
            select(NexusContactCache)
            .where(
                NexusContactCache.source_provider == sp,
                NexusContactCache.source_external_id == sid,
            )
            .limit(1)
        ).first()
        if hit:
            return hit
    return None


def lookup_revealed_contact(
    db: Session,
    *,
    email: str | None = None,
    linkedin_url: str | None = None,
    phone: str | None = None,
    source_provider: str | None = None,
    source_external_id: str | None = None,
    source_person_id: str | None = None,
) -> NexusContactCache | None:
    """L4: busca contacto ya revelado en cache (sin llamar a Prospeo)."""
    em = sanitize_stored_email(email)
    slug = linkedin_profile_slug(linkedin_url) if linkedin_url else None
    digits = _phone_digits(phone)
    return _find_contact(
        db,
        email=em,
        linkedin_slug=slug,
        phone_digits=digits,
        source_provider=source_provider,
        source_external_id=source_external_id,
        source_person_id=source_person_id,
    )


def lookup_contact_by_name_company(
    db: Session,
    *,
    full_name: str | None,
    company_name: str | None,
    company_domain: str | None = None,
) -> tuple[NexusContactCache | None, str | None]:
    """
    Fallback de cache por nombre+empresa cuando no hay ancla digital.

    Empresa: mismo dominio o misma razón social normalizada (sufijos legales
    recortados). No usa coincidencia parcial (`in`). Si hay más de un match,
    no hidrata.

    Returns:
        (row, None) si hay un único match usable.
        (None, reason) si no se hidrata: no_match | ambiguous | lookup_error | too_short.
    """
    name_key = _person_name_identity_key(full_name)
    co_key = _company_legal_name_key(company_name)
    domain = normalize_domain(company_domain)
    if len(name_key) < 4 or (len(co_key) < 3 and not domain):
        return None, "too_short"
    try:
        rows = list(
            db.scalars(
                select(NexusContactCache)
                .where(NexusContactCache.full_name.is_not(None))
                .order_by(NexusContactCache.id.desc())
                .limit(120)
            ).all()
        )
    except Exception as exc:  # noqa: BLE001
        _logger.info("name-company lookup failed: %s", type(exc).__name__)
        return None, "lookup_error"
    matches: list[NexusContactCache] = []
    for row in rows:
        if _person_name_identity_key(row.full_name) != name_key:
            continue
        if not _same_company_for_person_identity(
            row_domain=row.company_domain,
            row_name=row.company_name,
            target_domain=domain,
            target_name=company_name,
        ):
            continue
        if row.email or row.linkedin_url or row.phone or row.whatsapp:
            matches.append(row)
    if not matches:
        return None, "no_match"
    if len(matches) > 1:
        _logger.info("name-company hydrate skipped reason=ambiguous matches=%s", len(matches))
        return None, "ambiguous"
    return matches[0], None


def hydrate_prospect_from_cache(
    db: Session,
    prospect: Prospect,
    *,
    missing: set[str] | None = None,
) -> dict[str, Any]:
    """
    L4/E: completa campos faltantes desde NexusContactCache.

    Devuelve dict de campos rellenados (keys: email|linkedin|phone).
    """
    want = set(missing) if missing is not None else {"email", "linkedin", "phone"}
    filled: dict[str, Any] = {}
    if not want:
        return filled

    hit = lookup_revealed_contact(
        db,
        email=getattr(prospect, "email", None),
        linkedin_url=getattr(prospect, "linkedin_url", None),
        phone=getattr(prospect, "phone", None) or getattr(prospect, "whatsapp", None),
        source_provider=getattr(prospect, "source_provider", None),
        source_external_id=getattr(prospect, "source_external_id", None)
        or getattr(prospect, "external_id", None),
        source_person_id=getattr(prospect, "source_person_id", None),
    )
    # Sin ancla digital, intentar nombre+empresa (estricto; no parcial).
    if hit is None:
        hit, skip_reason = lookup_contact_by_name_company(
            db,
            full_name=getattr(prospect, "name", None),
            company_name=getattr(prospect, "company_name", None),
            company_domain=getattr(prospect, "company_domain", None),
        )
        if hit is None and skip_reason:
            _logger.info("name-company hydrate skipped reason=%s", skip_reason)
    if hit is None:
        return filled

    if "email" in want and not (getattr(prospect, "email", None) or "").strip():
        em = sanitize_stored_email(hit.email)
        if em:
            prospect.email = em
            filled["email"] = em

    if "linkedin" in want and not (getattr(prospect, "linkedin_url", None) or "").strip():
        li = normalize_linkedin_url(hit.linkedin_url) if hit.linkedin_url else None
        if not li and hit.linkedin_slug:
            li = f"https://www.linkedin.com/in/{hit.linkedin_slug}"
        if li:
            prospect.linkedin_url = li
            filled["linkedin"] = li

    if "phone" in want:
        from app.services.whatsapp_phone_validation import sanitize_whatsapp_mobile

        raw_phone = hit.whatsapp or hit.phone
        wa = sanitize_whatsapp_mobile(raw_phone) if raw_phone else None
        if wa:
            if not sanitize_whatsapp_mobile(getattr(prospect, "whatsapp", None)):
                prospect.whatsapp = wa
            if not sanitize_whatsapp_mobile(getattr(prospect, "phone", None)):
                prospect.phone = wa
            filled["phone"] = wa

    return filled


def _record_delivery(
    db: Session,
    *,
    contact: NexusContactCache,
    tenant_company_id: int,
    campaign_id: int | None,
    prospect_id: int | None,
) -> None:
    existing = db.scalars(
        select(NexusContactDelivery).where(
            NexusContactDelivery.contact_cache_id == contact.id,
            NexusContactDelivery.tenant_company_id == int(tenant_company_id),
        ).limit(1)
    ).first()
    if existing:
        if prospect_id and not existing.prospect_id:
            existing.prospect_id = int(prospect_id)
        if campaign_id and not existing.campaign_id:
            existing.campaign_id = int(campaign_id)
        return
    db.add(
        NexusContactDelivery(
            contact_cache_id=contact.id,
            tenant_company_id=int(tenant_company_id),
            campaign_id=int(campaign_id) if campaign_id else None,
            prospect_id=int(prospect_id) if prospect_id else None,
            delivered_at=_now(),
        )
    )


def upsert_contact_from_import(
    db: Session,
    *,
    tenant_company_id: int,
    campaign_id: int | None,
    prospect: Prospect | None = None,
    name: str | None = None,
    role: str | None = None,
    industry: str | None = None,
    country: str | None = None,
    email: str | None = None,
    linkedin_url: str | None = None,
    phone: str | None = None,
    whatsapp: str | None = None,
    company_name: str | None = None,
    company_domain: str | None = None,
    company_website: str | None = None,
    employee_count: int | None = None,
    company_size: str | None = None,
    city: str | None = None,
    role_normalized: str | None = None,
    country_origin: str | None = None,
    company_country: str | None = None,
    industry_origin: str | None = None,
    size_origin: str | None = None,
    source_provider: str | None = None,
    source_external_id: str | None = None,
    source_person_id: str | None = None,
    record_delivery: bool = True,
) -> NexusContactCache | None:
    """Guarda/actualiza contacto+empresa. None si no hay ancla (email/LI/tel).

    `record_delivery=False`: solo se vio (búsqueda), no se entregó al cliente; no entra en su anti-dupe.
    """
    if prospect is not None:
        name = name or prospect.name
        role = role or prospect.role
        industry = industry or prospect.industry
        country = country or prospect.country
        email = email or prospect.email
        linkedin_url = linkedin_url or prospect.linkedin_url
        phone = phone or prospect.phone
        whatsapp = whatsapp or prospect.whatsapp
        company_name = company_name or prospect.company_name
        company_website = company_website or prospect.company_website
        company_domain = company_domain or getattr(prospect, "company_domain", None)
        source_provider = source_provider or prospect.source_provider
        source_external_id = source_external_id or prospect.source_external_id
        source_person_id = source_person_id or getattr(prospect, "source_person_id", None)
        city = city or getattr(prospect, "city", None)
        role_normalized = role_normalized or getattr(prospect, "role_normalized", None)
        company_size = company_size or getattr(prospect, "company_size", None)
        industry_origin = industry_origin or getattr(prospect, "industry_origin", None)
        size_origin = size_origin or getattr(prospect, "size_origin", None)
        campaign_id = campaign_id or prospect.campaign_id
        if employee_count is None:
            raw_emp = getattr(prospect, "employee_count", None)
            if raw_emp is None:
                raw_emp = getattr(prospect, "company_employee_count", None)
            if raw_emp is not None:
                try:
                    employee_count = int(raw_emp)
                except (TypeError, ValueError):
                    employee_count = None

    em = sanitize_stored_email(email)
    li = normalize_linkedin_url(linkedin_url)
    slug = linkedin_profile_slug(li) if li else None
    phone_d = _phone_digits(phone) or _phone_digits(whatsapp)
    wa = sanitize_stored_phone(whatsapp) or sanitize_stored_phone(phone)

    if not em and not slug and not phone_d:
        return None

    stored_company_name = None if _is_placeholder_company(company_name) else (company_name or "").strip() or None
    origin = (country_origin or "").strip().lower() or None
    if origin not in {"person", "company", "uncertain"}:
        origin = "person" if (country or "").strip() else None
    employer_country = (company_country or "").strip() or None
    from app.services.lead_sourcing.firmographics import should_write_industry, should_write_size

    ind = (industry or "").strip() or None
    ind_origin = _infer_firmographic_origin(industry_origin, source_provider)
    sz_origin = _infer_firmographic_origin(size_origin, source_provider)
    emp_i = employee_count
    size_txt = (company_size or "").strip()[:64] or None
    if ind_origin == "icp":
        ind = None
        ind_origin = None
    if sz_origin == "icp":
        size_txt = None
        emp_i = None
        sz_origin = None

    employer = _upsert_company(
        db,
        name=stored_company_name,
        domain=company_domain,
        website_url=company_website,
        industry=ind,
        industry_origin=ind_origin,
        country=employer_country,
        source_provider=source_provider,
        employee_count=emp_i,
        company_size=size_txt,
        size_origin=sz_origin,
    )

    row = _find_contact(
        db,
        email=em,
        linkedin_slug=slug,
        phone_digits=phone_d,
        source_provider=source_provider,
        source_external_id=source_external_id,
        source_person_id=source_person_id,
    )
    if row is None:
        row = NexusContactCache(
            company_cache_id=employer.id if employer else None,
            full_name=(name or "").strip() or "—",
            role=(role or "").strip() or None,
            industry=ind,
            industry_origin=ind_origin if ind else None,
            country=(country or "").strip() or None,
            country_origin=origin,
            email=em,
            linkedin_url=li,
            linkedin_slug=slug,
            phone=phone_d,
            whatsapp=wa,
            company_name=stored_company_name,
            company_domain=normalize_domain(company_domain)
            or normalize_domain(company_website),
            company_size=size_txt,
            employee_count=emp_i,
            size_origin=sz_origin if (size_txt or emp_i) else None,
            city=(city or "").strip()[:255] or None,
            role_normalized=(role_normalized or "").strip()[:255] or None,
            source_provider=(source_provider or "").strip() or None,
            source_external_id=(source_external_id or "").strip() or None,
            source_person_id=(source_person_id or "").strip()[:128] or None,
            last_enriched_at=_now(),
        )
        db.add(row)
        db.flush()
    else:
        _fill_if_empty(row, "full_name", (name or "").strip() or None)
        _fill_if_empty(row, "role", (role or "").strip() or None)
        had_industry = bool((row.industry or "").strip())
        if should_write_industry(
            incoming=ind,
            incoming_origin=ind_origin,
            stored=row.industry,
            stored_origin=getattr(row, "industry_origin", None),
        ):
            row.industry = ind
            if not (getattr(row, "industry_origin", None) or "").strip() and not had_industry:
                row.industry_origin = ind_origin
        had_country = bool((row.country or "").strip())
        _fill_if_empty(row, "country", (country or "").strip() or None)
        if origin == "person" and not (getattr(row, "country_origin", None) or "").strip() and not had_country:
            row.country_origin = "person"
        _fill_if_empty(row, "email", em)
        _fill_if_empty(row, "linkedin_url", li)
        _fill_if_empty(row, "linkedin_slug", slug)
        _fill_if_empty(row, "phone", phone_d)
        _fill_if_empty(row, "whatsapp", wa)
        _fill_if_empty(row, "company_name", stored_company_name)
        _fill_if_empty(
            row,
            "company_domain",
            normalize_domain(company_domain) or normalize_domain(company_website),
        )
        had_size = bool((row.company_size or "").strip()) or (
            row.employee_count is not None and int(row.employee_count or 0) > 0
        )
        if should_write_size(
            incoming_size=size_txt,
            incoming_count=emp_i,
            incoming_origin=sz_origin,
            stored_size=row.company_size,
            stored_count=row.employee_count,
            stored_origin=getattr(row, "size_origin", None),
        ):
            if size_txt:
                row.company_size = size_txt
            if emp_i is not None and (row.employee_count is None or int(row.employee_count or 0) <= 0):
                row.employee_count = emp_i
            if not (getattr(row, "size_origin", None) or "").strip() and not had_size:
                row.size_origin = sz_origin
        _fill_if_empty(row, "city", (city or "").strip()[:255] or None)
        _fill_if_empty(row, "role_normalized", (role_normalized or "").strip()[:255] or None)
        _fill_if_empty(row, "source_person_id", (source_person_id or "").strip()[:128] or None)
        if employer and not row.company_cache_id:
            row.company_cache_id = employer.id
        # Preferir datos más ricos: si llega teléfono nuevo y no había, ya fill_if_empty.
        # Si llega teléfono y había vacío — ok. Si enrich trae móvil y teníamos vacío:
        if phone_d and not row.phone:
            row.phone = phone_d
        if wa and not row.whatsapp:
            row.whatsapp = wa
        if em and not row.email:
            row.email = em
        row.last_enriched_at = _now()
        db.flush()

    if record_delivery:
        _record_delivery(
            db,
            contact=row,
            tenant_company_id=tenant_company_id,
            campaign_id=campaign_id,
            prospect_id=prospect.id if prospect is not None else None,
        )
    db.flush()
    return row


def safe_upsert_from_prospect(
    db: Session,
    prospect: Prospect,
    *,
    tenant_company_id: int | None = None,
) -> None:
    """Best-effort: nunca propaga excepción."""
    try:
        tid = int(tenant_company_id or prospect.company_id)
        upsert_contact_from_import(
            db,
            tenant_company_id=tid,
            campaign_id=prospect.campaign_id,
            prospect=prospect,
        )
    except Exception as exc:  # noqa: BLE001
        _logger.info(
            "nexus cache upsert skipped prospect=%s: %s",
            getattr(prospect, "id", None),
            exc,
        )


def tenant_delivered_exclusion_sets(
    db: Session,
    tenant_company_id: int,
) -> tuple[set[str], set[str], set[str]]:
    """Emails / LI slugs / phones ya entregados a este cliente Nexus (anti-dupe)."""
    from app.services.prospect_ingestion import phone_identity_keys

    emails: set[str] = set()
    linkedin: set[str] = set()
    phones: set[str] = set()
    try:
        rows = db.execute(
            select(
                NexusContactCache.email,
                NexusContactCache.linkedin_slug,
                NexusContactCache.linkedin_url,
                NexusContactCache.phone,
                NexusContactCache.whatsapp,
            )
            .join(
                NexusContactDelivery,
                NexusContactDelivery.contact_cache_id == NexusContactCache.id,
            )
            .where(NexusContactDelivery.tenant_company_id == int(tenant_company_id))
        ).all()
    except Exception as exc:  # noqa: BLE001
        _logger.warning(
            "tenant delivered exclusion failed tenant=%s err=%s",
            tenant_company_id,
            type(exc).__name__,
        )
        raise DeliveryCheckError(DELIVERY_CHECK_FAILED) from exc

    for em, slug, li_url, phone, wa in rows:
        if em:
            emails.add(str(em).strip().lower())
        s = (slug or "").strip().lower()
        if not s and li_url:
            from app.services.lead_sourcing.linkedin_identity import linkedin_slug_key

            s = (linkedin_slug_key(li_url) or "").strip().lower()
        if s:
            linkedin.add(s)
        phones |= phone_identity_keys(phone, wa)
    return emails, linkedin, phones


def tenant_delivered_person_ids(db: Session, tenant_company_id: int) -> set[str]:
    """person_id de Prospeo ya entregados a este cliente."""
    ids: set[str] = set()
    try:
        rows = db.execute(
            select(
                NexusContactCache.source_person_id,
                NexusContactCache.source_external_id,
            )
            .join(
                NexusContactDelivery,
                NexusContactDelivery.contact_cache_id == NexusContactCache.id,
            )
            .where(NexusContactDelivery.tenant_company_id == int(tenant_company_id))
        ).all()
    except Exception as exc:  # noqa: BLE001
        _logger.warning(
            "tenant delivered person_ids failed tenant=%s err=%s",
            tenant_company_id,
            type(exc).__name__,
        )
        raise DeliveryCheckError(DELIVERY_CHECK_FAILED) from exc
    for pid, ext in rows:
        for raw in (pid, ext):
            s = (raw or "").strip()
            if s:
                ids.add(s)
    return ids


def check_contact_delivered_to_tenant(
    db: Session,
    tenant_company_id: int,
    *,
    email: str | None = None,
    linkedin_url: str | None = None,
    phone: str | None = None,
    whatsapp: str | None = None,
    source_person_id: str | None = None,
) -> str:
    """Estado de entrega: delivered | not_delivered. Raises DeliveryCheckError."""
    pid = (source_person_id or "").strip()
    if pid and pid in tenant_delivered_person_ids(db, tenant_company_id):
        return DELIVERY_DELIVERED
    em_set, li_set, ph_set = tenant_delivered_exclusion_sets(db, tenant_company_id)
    em = sanitize_stored_email(email)
    if em and em.lower() in em_set:
        return DELIVERY_DELIVERED
    from app.services.lead_sourcing.linkedin_identity import linkedin_slug_key

    slug = (linkedin_slug_key(linkedin_url) or "").strip().lower()
    if slug and slug in li_set:
        return DELIVERY_DELIVERED
    from app.services.prospect_ingestion import phone_identity_keys

    if phone_identity_keys(phone, whatsapp) & ph_set:
        return DELIVERY_DELIVERED
    return DELIVERY_NOT_DELIVERED


def contact_delivered_to_tenant(
    db: Session,
    tenant_company_id: int,
    *,
    email: str | None = None,
    linkedin_url: str | None = None,
    phone: str | None = None,
    whatsapp: str | None = None,
    source_person_id: str | None = None,
) -> bool:
    """True si este cliente ya recibió ese contacto. Raises DeliveryCheckError si no se pudo verificar."""
    return (
        check_contact_delivered_to_tenant(
            db,
            tenant_company_id,
            email=email,
            linkedin_url=linkedin_url,
            phone=phone,
            whatsapp=whatsapp,
            source_person_id=source_person_id,
        )
        == DELIVERY_DELIVERED
    )


def merge_exclusion_sets(
    *sets_triple: tuple[set[str], set[str], set[str]],
) -> tuple[set[str], set[str], set[str]]:
    emails: set[str] = set()
    linkedin: set[str] = set()
    phones: set[str] = set()
    for em, li, ph in sets_triple:
        emails |= em
        linkedin |= li
        phones |= ph
    return emails, linkedin, phones


def find_cached_leads_for_campaign(
    db: Session,
    campaign: Any,
    *,
    limit: int = 20,
    exclude_emails: set[str] | None = None,
    exclude_linkedin: set[str] | None = None,
    exclude_phones: set[str] | None = None,
) -> tuple[list[Any], dict[str, Any]]:
    """Devuelve leads del cache Nexus que matchean ICP y NO fueron entregados a este tenant."""
    return _find_cached_leads(
        db,
        campaign,
        limit=limit,
        exclude_emails=exclude_emails,
        exclude_linkedin=exclude_linkedin,
        exclude_phones=exclude_phones,
    )


def bucket_cached_leads_for_campaign(
    db: Session,
    campaign: Any,
    *,
    limit: int = 20,
    exclude_emails: set[str] | None = None,
    exclude_linkedin: set[str] | None = None,
    exclude_phones: set[str] | None = None,
) -> tuple[dict[str, list[Any]], dict[str, Any]]:
    """Contactos cacheados agrupados por nivel de cargo, sin mezclar cupos."""
    buckets, diag = _find_cached_leads(
        db,
        campaign,
        limit=max(int(limit), 1),
        exclude_emails=exclude_emails,
        exclude_linkedin=exclude_linkedin,
        exclude_phones=exclude_phones,
        group_by_tier=True,
    )
    if not isinstance(buckets, dict):
        return {}, diag
    return buckets, diag


def _normalize_company_match_key(name: str | None) -> str:
    s = re.sub(r"\s+", " ", (name or "").strip().lower())
    return s[:180]


_LEGAL_COMPANY_TOKENS = frozenset(
    {
        "sa",
        "sas",
        "sac",
        "srl",
        "sl",
        "ltda",
        "ltd",
        "inc",
        "llc",
        "gmbh",
        "corp",
        "corporation",
        "company",
        "co",
        "cia",
        "eirl",
        "spa",
        "bv",
        "scs",
        "saic",
    }
)


def _person_name_identity_key(name: str | None) -> str:
    raw = unicodedata.normalize("NFKD", str(name or ""))
    raw = "".join(ch for ch in raw if not unicodedata.combining(ch))
    tokens = re.findall(r"[a-z0-9]+", raw.lower())
    return " ".join(tokens)[:180]


def _company_legal_name_key(name: str | None) -> str:
    """Razón social comparable: minúsculas, sin acentos, sin sufijo legal final."""
    raw = unicodedata.normalize("NFKD", str(name or ""))
    raw = "".join(ch for ch in raw if not unicodedata.combining(ch))
    tokens = re.findall(r"[a-z0-9]+", raw.lower())
    while tokens and tokens[-1] in _LEGAL_COMPANY_TOKENS:
        tokens.pop()
    return " ".join(tokens)[:180]


def _same_company_for_person_identity(
    *,
    row_domain: str | None,
    row_name: str | None,
    target_domain: str | None,
    target_name: str | None,
) -> bool:
    """Misma empresa para hidratar a una persona: dominio igual o razón social equivalente."""
    td = normalize_domain(target_domain) or ""
    rd = normalize_domain(row_domain) or ""
    if td and rd:
        return td == rd
    tn = _company_legal_name_key(target_name)
    rn = _company_legal_name_key(row_name)
    return bool(tn and rn and len(tn) >= 3 and tn == rn)


def _company_identity_match(
    *,
    row_domain: str | None,
    row_name: str | None,
    target_domain: str | None,
    target_name: str | None,
) -> bool:
    td = normalize_domain(target_domain) or ""
    rd = normalize_domain(row_domain) or ""
    if td and rd and td == rd:
        return True
    tn = _normalize_company_match_key(target_name)
    rn = _normalize_company_match_key(row_name)
    if tn and rn and len(tn) >= 3 and (tn == rn or tn in rn or rn in tn):
        return True
    return False


def _contact_passes_icp_and_exclusions(
    row: NexusContactCache,
    campaign: Any,
    *,
    excl_em: set[str],
    excl_li: set[str],
    excl_phones: set[str],
    diag: dict[str, Any],
) -> tuple[bool, int, str | None]:
    from app.services.campaign_icp import is_icp_token_empty
    from app.services.lead_sourcing.icp_import_gate import (
        icp_identity_hard_reason,
        is_noisy_prospect,
    )
    from app.services.lead_sourcing.linkedin_identity import is_personal_linkedin_url, linkedin_slug_key
    from app.services.prospect_ingestion import phone_identity_keys
    from app.services.lead_sourcing.role_alignment import (
        best_icp_role_match,
        classify_role_tier,
    )

    em = (row.email or "").strip().lower() or None
    li = (row.linkedin_url or "").strip() or None
    slug = (row.linkedin_slug or "").strip().lower() or linkedin_slug_key(li) or ""
    if not em and not is_personal_linkedin_url(li):
        diag["skipped_no_channel"] = int(diag.get("skipped_no_channel") or 0) + 1
        return False, 0, None
    phone_keys = phone_identity_keys(row.phone, row.whatsapp)
    if (em and em in excl_em) or (slug and slug in excl_li) or (phone_keys & excl_phones):
        diag["skipped_exclude"] = int(diag.get("skipped_exclude") or 0) + 1
        return False, 0, None

    role = (row.role or "").strip()
    target_role = (getattr(campaign, "target_role", None) or "").strip()
    role_tier = None
    if target_role and not is_icp_token_empty(target_role):
        role_tier = classify_role_tier(target_role, role)
        if role_tier is None:
            diag["skipped_role"] = int(diag.get("skipped_role") or 0) + 1
            return False, 0, None
        role_score, _ = best_icp_role_match(target_role, role)
    else:
        role_score = 70
        role_tier = "exact"

    if is_noisy_prospect(
        role=role,
        company_name=row.company_name,
        company_domain=row.company_domain,
        linkedin_url=li,
    ):
        diag["skipped_noisy"] = int(diag.get("skipped_noisy") or 0) + 1
        return False, 0, None

    from app.services.lead_sourcing.location_check import (
        assess_person_geo,
        cache_country_inputs,
    )

    person_c, company_c = cache_country_inputs(row)
    geo = assess_person_geo(
        campaign_region=getattr(campaign, "target_country", None),
        person_country=person_c,
        person_location=getattr(row, "city", None),
        company_country=company_c,
        phone=row.phone or row.whatsapp,
    )
    if geo.status == "contradictory":
        diag["skipped_geo"] = int(diag.get("skipped_geo") or 0) + 1
        return False, 0, None
    # Cache con sede fuera de la región ICP: no reutilizar aunque falte país de persona.
    from app.services.lead_sourcing.location_check import country_in_campaign_region

    if country_in_campaign_region(company_c, getattr(campaign, "target_country", None)) is False:
        diag["skipped_geo"] = int(diag.get("skipped_geo") or 0) + 1
        return False, 0, None
    if (
        geo.status in ("review", "incomplete")
        and country_in_campaign_region(geo.resolved_country, getattr(campaign, "target_country", None))
        is False
    ):
        diag["skipped_geo"] = int(diag.get("skipped_geo") or 0) + 1
        return False, 0, None

    from app.services.lead_sourcing.firmographics import cache_firmographic_inputs

    firm_in = cache_firmographic_inputs(row)
    emp_raw = firm_in.get("employee_count")
    try:
        emp_i = int(emp_raw) if emp_raw is not None else None
    except (TypeError, ValueError):
        emp_i = None
    hard = icp_identity_hard_reason(
        campaign_industry=getattr(campaign, "target_industry", None),
        campaign_country=getattr(campaign, "target_country", None),
        campaign_company_size=getattr(campaign, "target_company_size", None),
        prospect_industry=firm_in.get("industry"),
        prospect_country=geo.resolved_country,
        company_size=firm_in.get("company_size"),
        employee_count=emp_i,
        industry_origin=firm_in.get("industry_origin"),
        size_origin=firm_in.get("size_origin"),
    )
    if hard:
        blob = (hard or "").lower()
        if "ubicación" in blob or "geo" in blob:
            diag["skipped_geo"] = int(diag.get("skipped_geo") or 0) + 1
        elif "tamaño" in blob:
            diag["skipped_size"] = int(diag.get("skipped_size") or 0) + 1
        elif "industria" in blob:
            diag["skipped_industry"] = int(diag.get("skipped_industry") or 0) + 1
        else:
            diag["skipped_icp"] = int(diag.get("skipped_icp") or 0) + 1
        return False, 0, None

    return True, role_score, role_tier


def _row_to_cached_lead(
    row: NexusContactCache,
    *,
    role_score: int,
    role_match_tier: str | None = None,
    campaign: Any | None = None,
) -> Any:
    from app.schemas.lead_sourcing import LeadCandidateRead
    from app.services.lead_sourcing.firmographics import cache_firmographic_inputs
    from app.services.lead_sourcing.location_check import (
        assess_person_geo,
        cache_country_inputs,
    )
    from app.services.lead_sourcing.prospeo_lead_fit import score_prospeo_contact_fit
    from app.services.outreach_display_names import is_placeholder_company_name

    em = (row.email or "").strip().lower() or None
    li = (row.linkedin_url or "").strip() or None
    role = (row.role or "").strip()
    ind = (row.industry or "").strip()

    score = int(role_score)
    breakdown_text = f"rol cache {role_score}%"
    if campaign is not None:
        person_c, company_c = cache_country_inputs(row)
        geo_pre = assess_person_geo(
            campaign_region=getattr(campaign, "target_country", None),
            person_country=person_c,
            person_location=getattr(row, "city", None),
            company_country=company_c,
            phone=row.phone or row.whatsapp,
        )
        firm_pre = cache_firmographic_inputs(row)
        emp_raw = firm_pre.get("employee_count")
        try:
            emp_i = int(emp_raw) if emp_raw is not None else None
        except (TypeError, ValueError):
            emp_i = None
        score, breakdown_text = score_prospeo_contact_fit(
            email=em,
            company_domain=row.company_domain,
            company_icp_score=score,
            role=role,
            fit_threshold=70,
            icp_target_role=getattr(campaign, "target_role", None),
            icp_target_industry=getattr(campaign, "target_industry", None),
            icp_target_country=getattr(campaign, "target_country", None),
            icp_target_company_size=getattr(campaign, "target_company_size", None),
            prospect_industry=firm_pre.get("industry") or ind or None,
            prospect_country=geo_pre.resolved_country,
            company_size=firm_pre.get("company_size"),
            employee_count=emp_i,
            industry_origin=firm_pre.get("industry_origin"),
            size_origin=firm_pre.get("size_origin"),
            linkedin_url=li,
        )

    person_c, company_c = cache_country_inputs(row)
    geo = assess_person_geo(
        campaign_region=getattr(campaign, "target_country", None) if campaign else None,
        person_country=person_c,
        person_location=getattr(row, "city", None),
        company_country=company_c,
        phone=row.phone or row.whatsapp,
    )
    raw_company = (row.company_name or "").strip()
    company_name = "" if is_placeholder_company_name(raw_company) else raw_company
    firm_in = cache_firmographic_inputs(row)
    return LeadCandidateRead(
        external_id=f"nexus-cache-{row.id}",
        provider="nexus_cache",
        name=(row.full_name or "").strip() or "—",
        company_name=company_name or "—",
        role=role or None,
        role_normalized=(getattr(row, "role_normalized", None) or "").strip() or None,
        industry=firm_in.get("industry") or ind or None,
        country=geo.resolved_country,
        city=(getattr(row, "city", None) or "").strip() or None,
        company_country=geo.company_country,
        geo_status=geo.status,
        geo_reason=geo.reason,
        email=em,
        linkedin_url=li,
        phone=row.phone,
        whatsapp=row.whatsapp or row.phone,
        whatsapp_number=row.whatsapp or row.phone,
        company_domain=row.company_domain,
        company_website=(
            f"https://{row.company_domain}" if row.company_domain else None
        ),
        company_size=firm_in.get("company_size"),
        employee_count=firm_in.get("employee_count"),
        industry_origin=firm_in.get("industry_origin"),
        size_origin=firm_in.get("size_origin"),
        source_person_id=(getattr(row, "source_person_id", None) or "").strip() or None,
        role_match_tier=role_match_tier,
        compatibility_score=score,
        fit_tier="good" if score >= 70 else "low_fit",
        has_email=bool(em),
        has_phone=bool(row.phone or row.whatsapp),
        has_linkedin=bool(li),
        email_verified=bool(em),
        mobile_verified=bool(row.whatsapp),
        enrichment_source="nexus_cache",
        enrichment_confidence=80,
        contact_kind="person",
        visible_in_panel=True,
        score_breakdown=breakdown_text,
    )


def _prefer_mobile_within(leads: list[Any], *, prefer_mobile: bool) -> list[Any]:
    if not prefer_mobile:
        return leads
    with_m = [lead for lead in leads if getattr(lead, "has_phone", False)]
    without = [lead for lead in leads if not getattr(lead, "has_phone", False)]
    return with_m + without


def _find_cached_leads(
    db: Session,
    campaign: Any,
    *,
    limit: int = 20,
    exclude_emails: set[str] | None = None,
    exclude_linkedin: set[str] | None = None,
    exclude_phones: set[str] | None = None,
    company_domain: str | None = None,
    company_name: str | None = None,
    group_by_tier: bool = False,
) -> tuple[Any, dict[str, Any]]:
    from app.services.lead_sourcing.linkedin_identity import linkedin_slug_key

    diag: dict[str, Any] = {
        "source": "nexus_cache",
        "scanned": 0,
        "kept": 0,
        "skipped_delivered": 0,
        "skipped_exclude": 0,
        "skipped_role": 0,
        "skipped_geo": 0,
        "skipped_size": 0,
        "skipped_industry": 0,
        "skipped_noisy": 0,
        "skipped_icp": 0,
        "skipped_no_channel": 0,
        "skipped_company": 0,
    }
    limit = max(0, int(limit))
    if limit <= 0:
        return [], diag

    try:
        tenant_id = int(campaign.company_id)
    except Exception:  # noqa: BLE001
        return [], diag

    excl_em = {(e or "").strip().lower() for e in (exclude_emails or set()) if e}
    excl_li: set[str] = set()
    for u in exclude_linkedin or set():
        key = linkedin_slug_key(u) or str(u or "").strip().lower()
        if key:
            excl_li.add(key)
    excl_phones = {str(p).strip() for p in (exclude_phones or set()) if p}

    delivered_ids = select(NexusContactDelivery.contact_cache_id).where(
        NexusContactDelivery.tenant_company_id == tenant_id
    )
    q = (
        select(NexusContactCache)
        .where(NexusContactCache.id.notin_(delivered_ids))
        .order_by(NexusContactCache.id.desc())
        .limit(max(120, limit * 12))
    )
    try:
        rows = list(db.scalars(q).all())
    except Exception as exc:  # noqa: BLE001
        _logger.info(
            "nexus cache lookup failed campaign=%s: %s",
            getattr(campaign, "id", None),
            exc,
        )
        diag["error"] = str(exc)[:200]
        return [], diag

    prefer_mobile = False
    try:
        from app.services.campaign_sequence_channels import campaign_requires_whatsapp

        prefer_mobile = bool(campaign_requires_whatsapp(campaign))
    except Exception:  # noqa: BLE001
        prefer_mobile = False

    from app.services.lead_sourcing.role_alignment import ROLE_TIER_ORDER

    classified: list[Any] = []
    buckets: dict[str, list[Any]] = {tier: [] for tier in ROLE_TIER_ORDER}
    for row in rows:
        diag["scanned"] += 1
        if company_domain or company_name:
            if not _company_identity_match(
                row_domain=row.company_domain,
                row_name=row.company_name,
                target_domain=company_domain,
                target_name=company_name,
            ):
                diag["skipped_company"] = int(diag.get("skipped_company") or 0) + 1
                continue
        ok, role_score, role_tier = _contact_passes_icp_and_exclusions(
            row,
            campaign,
            excl_em=excl_em,
            excl_li=excl_li,
            excl_phones=excl_phones,
            diag=diag,
        )
        if not ok:
            continue
        lead = _row_to_cached_lead(
            row,
            role_score=role_score,
            role_match_tier=role_tier,
            campaign=campaign,
        )
        classified.append(lead)
        if role_tier in buckets:
            buckets[role_tier].append(lead)

    for tier in ROLE_TIER_ORDER:
        buckets[tier] = _prefer_mobile_within(
            buckets[tier], prefer_mobile=prefer_mobile
        )
    diag["cache_with_mobile"] = sum(
        1 for lead in classified if getattr(lead, "has_phone", False)
    )
    diag["role_tiers"] = {tier: len(buckets[tier]) for tier in ROLE_TIER_ORDER}

    if group_by_tier:
        diag["kept"] = sum(len(items) for items in buckets.values())
        return buckets, diag

    leads: list[Any] = []
    for tier in ROLE_TIER_ORDER:
        remain = limit - len(leads)
        if remain <= 0:
            break
        leads.extend(buckets[tier][:remain])

    diag["kept"] = len(leads)
    return leads, diag


def find_cached_contacts_for_company(
    db: Session,
    campaign: Any,
    *,
    company_domain: str | None,
    company_name: str | None,
    limit: int = 3,
    exclude_emails: set[str] | None = None,
    exclude_linkedin: set[str] | None = None,
    exclude_phones: set[str] | None = None,
) -> tuple[list[Any], dict[str, Any]]:
    """Contactos cacheados para una empresa concreta (company-first enrich)."""
    return _find_cached_leads(
        db,
        campaign,
        limit=limit,
        exclude_emails=exclude_emails,
        exclude_linkedin=exclude_linkedin,
        exclude_phones=exclude_phones,
        company_domain=company_domain,
        company_name=company_name,
    )


def find_cached_companies_for_campaign(
    db: Session,
    campaign: Any,
    *,
    limit: int = 20,
) -> tuple[list[Any], dict[str, Any]]:
    """Empresas deducidas del cache (con contactos reutilizables) — antes de Brave."""
    from app.schemas.lead_sourcing import CompanyCandidateRead
    from app.services.lead_sourcing.company_relevance import canonical_company_key

    diag: dict[str, Any] = {
        "source": "nexus_company_cache",
        "scanned": 0,
        "kept": 0,
        "skipped_no_company": 0,
    }
    limit = max(0, int(limit))
    if limit <= 0:
        return [], diag

    try:
        tenant_id = int(campaign.company_id)
    except Exception:  # noqa: BLE001
        return [], diag

    delivered_ids = select(NexusContactDelivery.contact_cache_id).where(
        NexusContactDelivery.tenant_company_id == tenant_id
    )
    rows = list(
        db.scalars(
            select(NexusContactCache)
            .where(NexusContactCache.id.notin_(delivered_ids))
            .order_by(NexusContactCache.id.desc())
            .limit(max(150, limit * 12))
        ).all()
    )

    grouped: dict[str, dict[str, Any]] = {}
    filter_diag = dict(diag)
    for row in rows:
        diag["scanned"] += 1
        ok, role_score, _role_tier = _contact_passes_icp_and_exclusions(
            row,
            campaign,
            excl_em=set(),
            excl_li=set(),
            excl_phones=set(),
            diag=filter_diag,
        )
        if not ok:
            continue
        dom = normalize_domain(row.company_domain)
        name = (row.company_name or "").strip()
        if not dom and not name:
            diag["skipped_no_company"] = int(diag.get("skipped_no_company") or 0) + 1
            continue
        key = dom or _normalize_company_match_key(name)
        if not key:
            continue
        bucket = grouped.get(key)
        row_industry = (row.industry or "").strip() or None
        row_size = (row.company_size or "").strip() or None
        row_emp = getattr(row, "employee_count", None)
        row_ind_origin = getattr(row, "industry_origin", None)
        row_sz_origin = getattr(row, "size_origin", None)
        if bucket is None:
            web = f"https://{dom}" if dom else None
            grouped[key] = {
                "domain": dom,
                "name": name or dom or "—",
                "industry": row_industry,
                "industry_origin": row_ind_origin,
                "company_size": row_size,
                "employee_count": row_emp,
                "size_origin": row_sz_origin,
                "country": (row.country or "").strip() or None,
                "website": web,
                "best_role_score": role_score,
                "contacts": 1,
            }
        else:
            from app.services.lead_sourcing.firmographics import (
                should_write_industry,
                should_write_size,
            )

            bucket["contacts"] += 1
            bucket["best_role_score"] = max(int(bucket["best_role_score"]), role_score)
            if should_write_industry(
                incoming=row_industry,
                incoming_origin=row_ind_origin,
                stored=bucket.get("industry"),
                stored_origin=bucket.get("industry_origin"),
            ):
                bucket["industry"] = row_industry
                bucket["industry_origin"] = row_ind_origin
            if should_write_size(
                incoming_size=row_size,
                incoming_count=row_emp,
                incoming_origin=row_sz_origin,
                stored_size=bucket.get("company_size"),
                stored_count=bucket.get("employee_count"),
                stored_origin=bucket.get("size_origin"),
            ):
                bucket["company_size"] = row_size
                bucket["employee_count"] = row_emp
                bucket["size_origin"] = row_sz_origin
            if not bucket.get("country") and row.country:
                bucket["country"] = (row.country or "").strip() or None

    from app.services.lead_sourcing.location_check import country_in_campaign_region

    campaign_country = getattr(campaign, "target_country", None)
    companies: list[CompanyCandidateRead] = []
    for key, meta in sorted(
        grouped.items(),
        key=lambda kv: (-int(kv[1]["contacts"]), -int(kv[1]["best_role_score"])),
    ):
        if len(companies) >= limit:
            break
        company_country = meta.get("country")
        # No reusar empresas de otro país cuando la campaña tiene región explícita.
        if country_in_campaign_region(company_country, campaign_country) is False:
            diag["skipped_geo"] = int(diag.get("skipped_geo") or 0) + 1
            continue
        dom = meta.get("domain")
        name = str(meta.get("name") or "—")
        web = meta.get("website")
        score = max(60, min(88, int(meta.get("best_role_score") or 70)))
        canon = canonical_company_key(web or (f"https://{dom}" if dom else ""), name)
        companies.append(
            CompanyCandidateRead(
                external_id=f"nexus-co-{key[:40]}",
                provider="nexus_cache",
                name=name[:255],
                website_url=web,
                industry=meta.get("industry"),
                industry_origin=meta.get("industry_origin"),
                country=company_country,
                company_domain=dom,
                domain_source="nexus_cache",
                domain_trust="verified" if dom else "unresolved",
                icp_relevance_score=score,
                confidence=score,
                canonical_key=canon,
                normalized_company_name=name[:255],
                result_kind="company",
                enrichment_source="nexus_cache",
                enrichment_confidence=80,
                company_size=meta.get("company_size"),
                employee_count=meta.get("employee_count"),
                size_origin=meta.get("size_origin"),
            )
        )

    from app.services.lead_sourcing.firmographics import annotate_companies_for_icp

    companies = annotate_companies_for_icp(
        companies,
        campaign_industry=getattr(campaign, "target_industry", None),
        campaign_company_size=getattr(campaign, "target_company_size", None),
        drop_contradictory=True,
    )
    diag["kept"] = len(companies)
    return companies, diag
