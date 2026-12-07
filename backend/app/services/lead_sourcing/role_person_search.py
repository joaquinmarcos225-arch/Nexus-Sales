"""B2B rol-first: Prospeo search-person por cargo + región (sin industria de empresa).

Over-fetch barato: muchas búsquedas (search), enrich-person solo si falta email
y el rol ya alineó con ICP. Importa solo los que pasan gate de calidad.
"""

from __future__ import annotations

import logging
import time
from typing import Any
from uuid import uuid4

from app.models.campaign import Campaign
from app.schemas.lead_sourcing import LeadCandidateRead
from app.services.lead_sourcing.b2c_person_search import resolve_canonical_locations
from app.services.lead_sourcing.icp_import_gate import is_noisy_prospect, role_tier_passes
from app.services.lead_sourcing.linkedin_identity import is_personal_linkedin_url, linkedin_slug_key
from app.services.lead_sourcing.prospeo_contact_validation import is_forbidden_email
from app.services.lead_sourcing.prospeo_lead_fit import score_prospeo_contact_fit
from app.services.lead_sourcing.prospeo_phone import (
    apply_enrich_mobile_result,
    contact_details_filter,
    decide_enrich_mobile,
    merge_contact_channels,
    person_email_verified,
    person_has_usable_mobile,
    person_indicates_mobile_available,
    person_mobile_verified,
    person_phone_preview_is_landline,
    search_mobile_sort_key,
)
from app.services.lead_sourcing.providers.prospeo_mvp import (
    _person_display,
    _search_person_raw,
    enrich_person_by_id,
    extract_email_phone,
)
from app.services.lead_sourcing.role_alignment import (
    ROLE_TIER_ORDER,
    classify_role_tier,
    person_role_from_hit,
    prospeo_equivalent_title_includes,
    prospeo_role_title_includes,
    select_by_role_tiers,
)
from app.services.lead_sourcing.timeouts_config import PROSPEO_SEARCH_THROTTLE_SEC

_logger = logging.getLogger(__name__)


def build_role_first_filter_variants(
    campaign: Campaign,
    *,
    require_mobile: bool = False,
    titles: list[str] | None = None,
) -> tuple[list[tuple[str, dict[str, Any]]], dict[str, Any]]:
    country_raw = (getattr(campaign, "target_country", None) or "").strip()
    # LATAM / multi-país: más ubicaciones (6 dejaba afuera casi toda la región).
    max_locations = 10 if "latam" in country_raw.lower() else 6
    locations = resolve_canonical_locations(
        campaign.target_country, max_locations=max_locations
    )
    titles = (
        list(titles)
        if titles is not None
        else prospeo_role_title_includes(campaign.target_role)
    )
    from app.services.lead_sourcing.icp_industry_search import industry_search_terms

    ind_raw = (getattr(campaign, "target_industry", None) or "").strip()
    # Prospeo company_industry espera labels de taxonomía exactos.
    # No partir por coma a ciegas: "Technology, Information and Internet" es UN label.
    from app.services.lead_sourcing.industry_aliases import parse_prospeo_industry_labels

    industry_keywords: list[str] = parse_prospeo_industry_labels(ind_raw, limit=6)
    # Nunca mandar keywords Brave crudas a company_industry (INVALID_FILTERS → 0 leads).
    if ind_raw and not industry_keywords:
        from app.services.explorar_filter_catalog import sanitize_industry_values

        industry_keywords = sanitize_industry_values(
            list(industry_search_terms(ind_raw)[:6]),
            limit=6,
        )

    # Primer toque LI/WA: priorizar variantes sin filtro email (más hits; enrich lazy).
    prefer_email_first = True
    try:
        from app.services.campaign_sequence_channels import first_touch_channel

        first_ch = (first_touch_channel(campaign) or "").strip().lower()
        if first_ch in ("linkedin", "li", "whatsapp", "wa", "phone"):
            prefer_email_first = False
    except Exception:  # noqa: BLE001
        prefer_email_first = True

    meta = {
        "locations_resolved": locations,
        "titles_resolved": titles,
        "industry_keywords": industry_keywords,
        "target_role": (campaign.target_role or "").strip(),
        # prefer_free_mobile se aplica en sort/fill; search nunca filtra mobile VERIFIED
        # (enrich móvil es lazy al toque WA).
        "require_mobile": False,
        "prefer_free_mobile": bool(require_mobile),
        "prefer_email_first": prefer_email_first,
        "max_locations": max_locations,
    }
    variants: list[tuple[str, dict[str, Any]]] = []
    contact_email = contact_details_filter(require_mobile=False, require_email=True)

    def _loc() -> dict[str, Any]:
        from app.services.lead_sourcing.location_check import company_hq_search_filter

        out: dict[str, Any] = {}
        if locations:
            out["person_location_search"] = {"include": locations[:max_locations]}
        out.update(
            company_hq_search_filter(
                getattr(campaign, "target_company_hq", None),
                max_locations=max_locations,
            )
        )
        return out

    def _industry(labels: list[str] | None = None) -> dict[str, Any]:
        labs = list(labels) if labels is not None else list(industry_keywords)
        if not labs:
            return {}
        # Prospeo ignora en silencio company.industry; el filtro válido es de primer nivel.
        return {"company_industry": {"include": labs[:6]}}

    def _pair(label_base: str, filt_base: dict[str, Any]) -> None:
        """Agrega variante con/sin email según el primer canal de la campaña."""
        with_email = {
            **filt_base,
            **contact_email,
        }
        if prefer_email_first:
            variants.append((f"{label_base}+email", with_email))
            variants.append((label_base, dict(filt_base)))
        else:
            variants.append((label_base, dict(filt_base)))
            variants.append((f"{label_base}+email", with_email))

    if titles and locations:
        if industry_keywords:
            # 1) Industria completa (estricto).
            _pair(
                "loc+titles+industry",
                {
                    **_loc(),
                    **_industry(),
                    "person_job_title": {"include": titles[:10], "match_mode": "CONTAINS"},
                },
            )
            # 2) Una industria a la vez (evita INVALID_FILTERS / intersección vacía del lote).
            for ind in industry_keywords[:3]:
                _pair(
                    f"loc+titles+industry:{ind[:24]}",
                    {
                        **_loc(),
                        **_industry([ind]),
                        "person_job_title": {
                            "include": titles[:10],
                            "match_mode": "CONTAINS",
                        },
                    },
                )
            # 3) Relajación final sin industria: el import gate sigue filtrando ICP.
            # Sin esto, ICPs retail/LATAM quedaban en 0 hits para siempre (Uber piloto).
            _pair(
                "loc+titles+relaxed",
                {
                    **_loc(),
                    "person_job_title": {"include": titles[:10], "match_mode": "CONTAINS"},
                },
            )
        else:
            _pair(
                "loc+titles",
                {
                    **_loc(),
                    "person_job_title": {"include": titles[:10], "match_mode": "CONTAINS"},
                },
            )
    elif titles:
        _pair(
            "titles",
            {"person_job_title": {"include": titles[:10], "match_mode": "CONTAINS"}},
        )

    seen: set[str] = set()
    unique: list[tuple[str, dict[str, Any]]] = []
    for label, filt in variants:
        if not filt or label in seen:
            continue
        seen.add(label)
        unique.append((label, filt))
    # Más variantes (industria unitaria + relax); tope un poco más alto.
    return unique[:14], meta


FREE_MOBILE_TIEBREAK_POINTS = 4


def order_by_fit_with_free_mobile_tiebreak(
    candidates: list[tuple[Any, bool]],
) -> list[tuple[Any, bool]]:
    """Ordena por fit ICP; el celular gratis del search solo desempata (< 5 puntos de diferencia)."""

    def _key(item: tuple[Any, bool]) -> tuple[int, int]:
        lead, free_mobile = item
        score = int(getattr(lead, "compatibility_score", 0) or 0)
        bonus = FREE_MOBILE_TIEBREAK_POINTS if free_mobile else 0
        return (-(score + bonus), -score)

    return sorted(candidates, key=_key)


def _org_blob(person: dict[str, Any], *, include_search: bool = True) -> dict[str, Any]:
    org = person.get("company") if isinstance(person.get("company"), dict) else {}
    if not org:
        org = person.get("organization") if isinstance(person.get("organization"), dict) else {}
    if not org:
        job = person.get("current_job") if isinstance(person.get("current_job"), dict) else {}
        job_co = job.get("company") if isinstance(job.get("company"), dict) else {}
        if job_co:
            org = job_co
        elif job.get("company_name"):
            org = {"name": job.get("company_name")}
    org = dict(org) if isinstance(org, dict) else {}
    if include_search:
        search = (
            person.get("_search_company")
            if isinstance(person.get("_search_company"), dict)
            else {}
        )
        if search:
            for key, value in search.items():
                if value in (None, "", [], {}):
                    continue
                if org.get(key) in (None, "", [], {}):
                    org[key] = value
    return org


def _email_usable(email: str | None) -> bool:
    e = (email or "").strip()
    return bool(e and "@" in e and not is_forbidden_email(e))


def _maybe_enrich_if_needed(
    person: dict[str, Any],
    *,
    require_mobile: bool = False,
    defer_email: bool = False,
    db: Any | None = None,
) -> dict[str, Any]:
    """Enrich cuando falta email usable, empresa, o móvil completo (WhatsApp).

    COGS: hidrata cache propia antes de pagar enrich_person_by_id.
    Si defer_email (primer toque ≠ email), no paga enrich solo por mail faltante.
    Si search ya trajo móvil usable, no pedimos enrich_mobile otra vez (solo email/empresa).
    """
    if db is not None:
        try:
            from app.services.nexus_contact_cache import hydrate_person_dict_from_cache

            person = hydrate_person_dict_from_cache(db, person)
        except Exception:  # noqa: BLE001
            pass

    email, _ = extract_email_phone(person)
    org = _org_blob(person)
    company = str(org.get("name") or person.get("company_name") or "").strip()
    need_email = (not _email_usable(email)) and not defer_email
    need_company = not company
    # Con LI/ancla y email diferido, no pagar enrich solo por empresa vacía.
    if defer_email and not need_email:
        li = str(
            person.get("linkedin_url")
            or person.get("linkedin")
            or person.get("profile_url")
            or ""
        ).strip()
        if li:
            need_company = False
    want_mobile = bool(require_mobile) and not person_has_usable_mobile(person)
    need_mobile = decide_enrich_mobile(person, want_mobile=want_mobile)
    if want_mobile and not need_mobile and person_phone_preview_is_landline(person):
        marked = dict(person)
        marked["_nexus_skip_mobile_enrich"] = True
        if not need_email and not need_company:
            return marked
        person = marked
    if not need_email and not need_company and not need_mobile:
        return person
    pid = str(person.get("person_id") or person.get("id") or "").strip()
    if not pid:
        return person
    try:
        enriched = enrich_person_by_id(pid, require_mobile=need_mobile)
        return apply_enrich_mobile_result(
            person,
            enriched if isinstance(enriched, dict) else None,
            requested_mobile=need_mobile,
        )
    except Exception as e:  # noqa: BLE001
        _logger.debug("role-first enrich-person skipped for %s: %s", pid, e)
        if need_mobile:
            return apply_enrich_mobile_result(person, None, requested_mobile=True)
    return person


def person_dict_to_role_lead(
    person: dict[str, Any],
    *,
    campaign: Campaign,
    idx: int,
    fit_threshold: int = 70,
) -> LeadCandidateRead | None:
    name = _person_display(person)
    if not name or name == "?":
        return None
    role = person_role_from_hit(person)
    role_tier = classify_role_tier(campaign.target_role, role)
    if campaign.target_role and role_tier is None:
        return None

    linkedin_pre = (
        person.get("linkedin_url")
        or person.get("linkedin")
        or person.get("profile_url")
        or ""
    )
    from app.services.lead_sourcing.icp_import_gate import is_noisy_prospect

    if is_noisy_prospect(role=role, linkedin_url=str(linkedin_pre).strip() or None):
        return None

    email, _ = extract_email_phone(person)
    if email and is_forbidden_email(email):
        email = None
    channels = merge_contact_channels(person)
    phone = channels.get("mobile_phone") or channels.get("phone")
    landline = channels.get("landline_phone")
    whatsapp = channels.get("whatsapp_number")
    linkedin = (
        person.get("linkedin_url")
        or person.get("linkedin")
        or person.get("profile_url")
        or ""
    )
    linkedin = str(linkedin).strip() or None
    if not email and not is_personal_linkedin_url(linkedin):
        return None

    org = _org_blob(person)
    raw_company = str(org.get("name") or person.get("company_name") or "").strip()
    domain = (
        str(org.get("domain") or org.get("website") or person.get("company_domain") or "")
        .strip()
        .lower()
        .removeprefix("www.")
        or None
    )
    from app.services.outreach_display_names import (
        is_placeholder_company_name,
        resolve_prospect_company_name,
    )

    company_name = resolve_prospect_company_name(
        company_name=raw_company,
        email=email,
        domain=domain,
    )
    if not company_name:
        company_name = "" if is_placeholder_company_name(raw_company) else raw_company
    # País de persona ≠ país de empresa. Nunca stampiar el label ICP.
    from app.services.lead_sourcing.location_check import (
        assess_person_geo_from_hit,
        person_city,
        person_country,
    )

    geo = assess_person_geo_from_hit(
        person,
        campaign_region=campaign.target_country,
        org=org if isinstance(org, dict) else None,
        phone=phone or whatsapp,
    )
    if geo.status == "contradictory":
        return None
    country = geo.resolved_country
    city = person_city(person)
    # Scoring: industria de org del hit, no de _search_company (taxonomía distinta al ICP).
    industry_for_score = _org_blob(person, include_search=False).get("industry")
    industry = (
        org.get("industry")
        or industry_for_score
        or person.get("industry")
    )
    company_size = (
        org.get("company_size")
        or org.get("employee_range")
        or org.get("size")
        or person.get("company_size")
        or None
    )
    emp_raw = (
        org.get("employee_count")
        or org.get("employees_count")
        or org.get("employees")
        or person.get("employee_count")
    )
    try:
        employee_count = int(emp_raw) if emp_raw is not None else None
    except (TypeError, ValueError):
        employee_count = None

    # Región: hard filter solo con evidencia. Tamaño/industria: clasificador central.
    # Hits de search-person a menudo no traen country/size aunque el filtro
    # person_location_search ya restringió la geo → no descartar por "desconocido".
    from app.services.campaign_icp import is_icp_token_empty
    from app.services.lead_sourcing.firmographics import assess_company_firmographics

    if campaign.target_country and not is_icp_token_empty(campaign.target_country):
        from app.services.lead_sourcing.location_check import country_allowed

        explicit_country = person_country(person)
        if explicit_country and not country_allowed(
            explicit_country,
            resolve_canonical_locations(campaign.target_country, max_locations=6),
        ):
            return None
        # INCOMPLETE/REVIEW: no se presentan como confirmados; no se descartan acá.

    hq_raw = getattr(campaign, "target_company_hq", None)
    if hq_raw and not is_icp_token_empty(hq_raw):
        from app.services.lead_sourcing.location_check import (
            company_country_from_org,
            company_hq_matches,
        )

        # org ya trae _search_company mergeado (_org_blob); domain cubre ccTLD (.pe).
        domain_for_hq = domain
        if not domain_for_hq and email and "@" in str(email):
            domain_for_hq = str(email).rsplit("@", 1)[-1].strip().lower() or None
        if not company_hq_matches(
            company_country=company_country_from_org(org if isinstance(org, dict) else None),
            campaign_hq=hq_raw,
            company_domain=domain_for_hq,
        ):
            return None

    size_text = str(company_size) if company_size else None
    industry_origin = "prospeo" if industry else None
    size_origin = "prospeo" if (size_text or employee_count is not None) else None
    firm = assess_company_firmographics(
        campaign_industry=getattr(campaign, "target_industry", None),
        campaign_company_size=getattr(campaign, "target_company_size", None),
        industry=str(industry) if industry else None,
        industry_origin=industry_origin,
        company_size=size_text,
        employee_count=employee_count,
        size_origin=size_origin,
    )
    if firm.contradicts_icp:
        return None

    from app.services.lead_sourcing.icp_import_gate import (
        ICP_TIER_NEAR,
        ICP_TIER_REJECT,
        assess_icp_identity,
    )

    id_tier, _, id_reason = assess_icp_identity(
        campaign_industry=getattr(campaign, "target_industry", None),
        campaign_country=getattr(campaign, "target_country", None),
        campaign_company_size=getattr(campaign, "target_company_size", None),
        prospect_industry=str(industry) if industry else None,
        prospect_country=str(country) if country else None,
        company_size=size_text,
        employee_count=employee_count,
        industry_origin=industry_origin,
        size_origin=size_origin,
    )
    if id_tier == ICP_TIER_REJECT:
        # Role-first sin país en el hit: conservar lead (dims vacías), no import final.
        region_only_unknown = "ubicación desconocida (ICP región configurada)"
        if (
            id_reason == region_only_unknown
            and is_personal_linkedin_url(linkedin)
            and not (str(country or "").strip())
        ):
            id_tier = ICP_TIER_NEAR
        else:
            return None

    compat, breakdown = score_prospeo_contact_fit(
        email=email,
        company_domain=domain,
        company_icp_score=60,
        role=role,
        fit_threshold=fit_threshold,
        icp_target_role=campaign.target_role,
        icp_target_industry=campaign.target_industry,
        icp_target_country=campaign.target_country,
        icp_target_company_size=campaign.target_company_size,
        prospect_industry=str(industry or industry_for_score or person.get("industry") or "") or None,
        prospect_country=str(country) if country else None,
        company_size=size_text,
        employee_count=employee_count,
        industry_origin=industry_origin,
        size_origin=size_origin,
        linkedin_url=linkedin,
    )
    raw_pid = str(person.get("person_id") or person.get("id") or "").strip()
    pid = raw_pid or uuid4().hex[:12]
    from app.services.intent_signals import raw_from_company
    from app.services.lead_sourcing.role_alignment import normalized_role_for_persist

    role_text = str(role)[:255] if role else None
    return LeadCandidateRead(
        company_signals=raw_from_company(org),
        external_id=f"role-prospeo-{campaign.id}-{pid}-{idx}",
        provider="prospeo",
        first_name=(person.get("first_name") or "").strip() or None,
        last_name=(person.get("last_name") or "").strip() or None,
        name=name[:255],
        company_name=company_name[:255],
        role=role_text,
        role_normalized=normalized_role_for_persist(
            role_text, icp_target_role=campaign.target_role
        ),
        industry=str(industry)[:128] if industry else None,
        industry_origin=industry_origin,
        country=str(country)[:128] if country else None,
        city=str(city)[:128] if city else None,
        company_country=str(geo.company_country)[:128] if geo.company_country else None,
        geo_status=geo.status,
        geo_reason=geo.reason,
        email=email,
        phone=phone,
        landline_phone=landline,
        whatsapp=whatsapp,
        whatsapp_number=whatsapp,
        linkedin_url=linkedin,
        company_domain=domain,
        company_website=f"https://{domain}" if domain else None,
        company_size=str(company_size)[:64] if company_size else None,
        employee_count=employee_count,
        size_origin=size_origin,
        source_person_id=raw_pid or None,
        role_match_tier=role_tier,
        compatibility_score=compat,
        fit_tier="good" if compat >= fit_threshold else "low_fit",
        score_breakdown=f"Rol-first · {breakdown}",
        has_email=bool(email),
        has_phone=bool(phone) or person_indicates_mobile_available(person),
        has_linkedin=is_personal_linkedin_url(linkedin),
        email_verified=bool(email) and person_email_verified(person),
        mobile_verified=person_mobile_verified(person),
        enriched_by_prospeo=True,
        enrichment_source="prospeo_role_first",
        enrichment_confidence=compat,
        contact_kind="person",
        visible_in_panel=True,
    )


def search_role_first_people(
    campaign: Campaign,
    *,
    limit: int = 40,
    max_enrich: int = 10,
    exclude_emails: set[str] | None = None,
    exclude_linkedin: set[str] | None = None,
    exclude_phones: set[str] | None = None,
    require_mobile: bool = False,
    db: Any | None = None,
    titles: list[str] | None = None,
    skip_tier_fill: bool = False,
) -> tuple[list[LeadCandidateRead], dict[str, Any]]:
    """
    Busca por rol ICP + región.
    Search over-fetch (hasta ~2.5× limit); enrich-person si falta email/empresa
    (email diferido si el primer toque no es mail). Móvil WA: lazy en channel enrich.
    exclude_* = contactos ya en la empresa (otras campañas) → se saltan para traer gente nueva.
    require_mobile: solo prioriza hits con móvil gratis del search (no filtra VERIFIED).
    """
    from app.services.campaign_sequence_channels import first_touch_channel
    from app.services.prospect_ingestion import phone_identity_keys

    variants, build_meta = build_role_first_filter_variants(
        campaign, require_mobile=require_mobile, titles=titles
    )
    first_ch = first_touch_channel(campaign)
    defer_email = bool(first_ch) and first_ch not in ("email", "mail")
    excl_em = {(e or "").strip().lower() for e in (exclude_emails or set()) if e}
    excl_li = set()
    for u in exclude_linkedin or set():
        key = linkedin_slug_key(u) or str(u or "").strip().lower()
        if key:
            excl_li.add(key)
    excl_phones = {str(p).strip() for p in (exclude_phones or set()) if p}
    diag: dict[str, Any] = {
        "mode": "role_first",
        "filters_tried": 0,
        "raw_hits": 0,
        "role_rejected": 0,
        "company_dupes_skipped": 0,
        "enriched": 0,
        "cache_hydrated": 0,
        "email_deferred": 0,
        "errors": [],
        "attempts": [],
        "exclude_emails": len(excl_em),
        "exclude_linkedin": len(excl_li),
        "exclude_phones": len(excl_phones),
        "require_mobile": require_mobile,
        "defer_email": defer_email,
        "mobile_rejected": 0,
        "mobile_deferred": 0,
        **build_meta,
    }
    if not variants:
        diag["errors"].append(
            {"code": "NO_FILTERS", "msg": "Falta rol ICP para búsqueda person-first."}
        )
        return [], diag

    seen: set[str] = set()
    people_raw: list[dict[str, Any]] = []
    # Si hay muchos ya usados en la empresa, over-fetch más y más páginas.
    exclude_pressure = len(excl_em) + len(excl_li)
    from app.services.lead_sourcing.sourcing_efficiency import (
        search_cap_for_need,
        search_pages_for_need,
    )

    search_cap = search_cap_for_need(limit=limit, exclude_pressure=exclude_pressure)
    pages = search_pages_for_need(exclude_pressure=exclude_pressure)

    rate_limited = False
    for label, filters in variants:
        if len(people_raw) >= search_cap or rate_limited:
            break
        for page in pages:
            if len(people_raw) >= search_cap or rate_limited:
                break
            diag["filters_tried"] += 1
            hits, err, err_code, status, _preview = _search_person_raw(
                filters=filters, page=page
            )
            diag["attempts"].append(
                {
                    "label": label,
                    "page": page,
                    "hits": len(hits),
                    "error": err,
                    "error_code": err_code,
                    "status": status,
                }
            )
            # No quemar el cupo Prospeo: con 429 paramos y usamos lo ya juntado.
            if int(status or 0) == 429 or "rate limit" in str(err_code or err or "").lower():
                rate_limited = True
                diag["rate_limited"] = True
                break
            if err and not hits:
                diag["errors"].append({"code": err_code or "ERR", "msg": err[:200]})
                if err_code and "RATE_LIMIT" in str(err_code).upper():
                    break
                continue
            diag["raw_hits"] += len(hits)
            for person in hits:
                pid = str(person.get("person_id") or person.get("id") or "").strip()
                dedupe = pid or (
                    f"{person.get('linkedin_url')}|{person.get('first_name')}|"
                    f"{person.get('last_name')}"
                )
                if not dedupe or dedupe in seen:
                    continue
                role = person_role_from_hit(person)
                if not role_tier_passes(campaign.target_role, role):
                    diag["role_rejected"] += 1
                    continue
                email_early, phone_early = extract_email_phone(person)
                em_key = (email_early or "").strip().lower()
                li_key = linkedin_slug_key(
                    person.get("linkedin_url")
                    or person.get("linkedin")
                    or person.get("profile_url")
                ) or ""
                phone_keys = phone_identity_keys(phone_early, person.get("whatsapp"))
                if (
                    (em_key and em_key in excl_em)
                    or (li_key and li_key in excl_li)
                    or (phone_keys & excl_phones)
                ):
                    diag["company_dupes_skipped"] += 1
                    continue
                seen.add(dedupe)
                people_raw.append(person)
            if PROSPEO_SEARCH_THROTTLE_SEC > 0:
                time.sleep(PROSPEO_SEARCH_THROTTLE_SEC)

    # Enrich selectivo de email/empresa. Móvil WA: lazy en channel enrich al activar
    # (no gastar 10 créditos Prospeo acá; si search ya trajo número, se usa gratis).
    enrich_budget = max(0, int(max_enrich))
    _tier_rank = {tier: idx for idx, tier in enumerate(ROLE_TIER_ORDER)}

    def _people_raw_key(person: dict[str, Any]) -> tuple:
        tier = classify_role_tier(campaign.target_role, person_role_from_hit(person))
        rank = _tier_rank.get(tier or "", 99)
        if require_mobile:
            return (rank, *search_mobile_sort_key(person))
        return (rank,)

    people_raw.sort(key=_people_raw_key)
    # L13: no pagar enrich si el hit no pasaría el piso de import (rol/ruido/ancla).
    enriched_raw: list[dict[str, Any]] = []
    for person in people_raw:
        if db is not None:
            try:
                from app.services.nexus_contact_cache import hydrate_person_dict_from_cache

                before = person
                person = hydrate_person_dict_from_cache(db, person)
                if person is not before and person.get("_nexus_from_cache"):
                    diag["cache_hydrated"] = int(diag.get("cache_hydrated") or 0) + 1
            except Exception:  # noqa: BLE001
                pass
        email, _ = extract_email_phone(person)
        org = _org_blob(person)
        company = str(org.get("name") or person.get("company_name") or "").strip()
        need_email = not _email_usable(email)
        if defer_email and need_email:
            diag["email_deferred"] = int(diag.get("email_deferred") or 0) + 1
            need_email = False
        need_company = not company
        if defer_email:
            linkedin_pre_early = str(
                person.get("linkedin_url")
                or person.get("linkedin")
                or person.get("profile_url")
                or ""
            ).strip()
            if linkedin_pre_early:
                need_company = False
        role = person_role_from_hit(person)
        linkedin_pre = str(
            person.get("linkedin_url")
            or person.get("linkedin")
            or person.get("profile_url")
            or ""
        ).strip()
        enrich_ok = (
            role_tier_passes(campaign.target_role, role)
            and not is_noisy_prospect(role=role, linkedin_url=linkedin_pre or None)
            and bool(linkedin_pre or company or _email_usable(email))
        )
        if (need_email or need_company) and enrich_budget > 0 and enrich_ok:
            person = _maybe_enrich_if_needed(
                person,
                require_mobile=False,
                defer_email=defer_email,
                db=None,  # ya hidratamos arriba
            )
            enrich_budget -= 1
            diag["enriched"] += 1
            if PROSPEO_SEARCH_THROTTLE_SEC > 0:
                time.sleep(PROSPEO_SEARCH_THROTTLE_SEC)
        elif enrich_budget > 0 and not enrich_ok and (
            need_email or need_company or linkedin_pre
        ):
            diag["enrich_skipped_icp"] = int(diag.get("enrich_skipped_icp") or 0) + 1
        if require_mobile and not person_has_usable_mobile(person):
            diag["mobile_deferred"] = int(diag.get("mobile_deferred") or 0) + 1
        enriched_raw.append(person)

    leads: list[LeadCandidateRead] = []
    candidates: list[tuple[LeadCandidateRead, bool]] = []
    for idx, person in enumerate(enriched_raw):
        lead = person_dict_to_role_lead(person, campaign=campaign, idx=idx)
        if lead is not None:
            candidates.append((lead, person_has_usable_mobile(person)))
    if require_mobile:
        diag["search_mobile_free"] = sum(1 for _, free in candidates if free)
        candidates = order_by_fit_with_free_mobile_tiebreak(candidates)
    eligible: list[LeadCandidateRead] = []
    for lead, _free in candidates:
        em_key = (lead.email or "").strip().lower()
        li_key = linkedin_slug_key(lead.linkedin_url) or ""
        phone_keys = phone_identity_keys(
            getattr(lead, "phone", None), getattr(lead, "whatsapp", None)
        )
        if (
            (em_key and em_key in excl_em)
            or (li_key and li_key in excl_li)
            or (phone_keys & excl_phones)
        ):
            diag["company_dupes_skipped"] += 1
            continue
        eligible.append(lead)
    if skip_tier_fill:
        leads = eligible
    else:
        leads = select_by_role_tiers(
            eligible,
            icp_role=campaign.target_role,
            get_role=lambda item: getattr(item, "role", None),
            limit=limit,
        )
    diag["kept"] = len(leads)
    diag["role_tiers"] = {
        tier: sum(1 for lead in leads if getattr(lead, "role_match_tier", None) == tier)
        for tier in ROLE_TIER_ORDER
    }
    return leads, diag


def _lead_identity_key(lead: LeadCandidateRead) -> str:
    pid = (getattr(lead, "source_person_id", None) or "").strip()
    if pid:
        return f"pid:{pid}"
    slug = linkedin_slug_key(getattr(lead, "linkedin_url", None)) or ""
    if slug:
        return f"li:{slug}"
    email = (getattr(lead, "email", None) or "").strip().lower()
    if email:
        return f"em:{email}"
    return f"ext:{getattr(lead, 'external_id', '')}"


def collect_role_first_people_progressive(
    campaign: Campaign,
    *,
    limit: int = 40,
    max_enrich: int = 10,
    exclude_emails: set[str] | None = None,
    exclude_linkedin: set[str] | None = None,
    exclude_phones: set[str] | None = None,
    require_mobile: bool = False,
    db: Any | None = None,
) -> tuple[list[LeadCandidateRead], dict[str, Any]]:
    """Exactos (cache + búsqueda), después equivalentes, después similares. Para si llena el cupo."""
    limit = max(0, int(limit))
    diag: dict[str, Any] = {
        "mode": "role_first_progressive",
        "provider_queries": 0,
        "stopped_at": None,
        "nexus_cache": {},
        "attempts": [],
    }
    if limit <= 0:
        return [], diag

    buckets: dict[str, list[Any]] = {tier: [] for tier in ROLE_TIER_ORDER}
    if db is not None:
        try:
            from app.services.nexus_contact_cache import bucket_cached_leads_for_campaign

            buckets, cache_diag = bucket_cached_leads_for_campaign(
                db,
                campaign,
                limit=limit,
                exclude_emails=exclude_emails,
                exclude_linkedin=exclude_linkedin,
                exclude_phones=exclude_phones,
            )
            diag["nexus_cache"] = cache_diag
        except Exception as exc:  # noqa: BLE001
            diag["nexus_cache"] = {"error": str(exc)[:200]}
            buckets = {tier: [] for tier in ROLE_TIER_ORDER}

    selected: list[LeadCandidateRead] = []
    seen: set[str] = set()
    search_leads: list[LeadCandidateRead] = []

    def _take(leads: list[Any], *, tier: str) -> bool:
        from app.services.lead_sourcing.icp_import_gate import is_noisy_prospect

        for lead in leads:
            if getattr(lead, "role_match_tier", None) not in (tier, None):
                if classify_role_tier(campaign.target_role, getattr(lead, "role", None)) != tier:
                    continue
            # No llenar el cupo de selección con recruiters/staffing: si no, progressive
            # corta en exact_search y el asiento final (29/30) queda vacío.
            if is_noisy_prospect(
                role=getattr(lead, "role", None),
                company_name=getattr(lead, "company_name", None),
                company_domain=getattr(lead, "company_domain", None),
                linkedin_url=getattr(lead, "linkedin_url", None),
            ):
                continue
            key = _lead_identity_key(lead)
            if not key or key in seen:
                continue
            if getattr(lead, "role_match_tier", None) is None:
                try:
                    lead.role_match_tier = tier  # type: ignore[misc]
                except Exception:  # noqa: BLE001
                    pass
            seen.add(key)
            selected.append(lead)
            if len(selected) >= limit:
                return True
        return False

    # Cache solo como semilla chica: si llena el cupo, Prospeo nunca corre y
    # campañas nuevas (p.ej. España) se quedan con basura de otra región.
    cache_seed = max(0, min(3, limit // 5))
    if cache_seed:
        _take((buckets.get("exact") or [])[:cache_seed], tier="exact")

    remain = limit - len(selected)
    exact_titles = prospeo_role_title_includes(campaign.target_role)
    if remain > 0 and exact_titles:
        exact_found, exact_diag = search_role_first_people(
            campaign,
            limit=remain,
            max_enrich=max_enrich,
            exclude_emails=exclude_emails,
            exclude_linkedin=exclude_linkedin,
            exclude_phones=exclude_phones,
            require_mobile=require_mobile,
            db=db,
            titles=exact_titles,
            skip_tier_fill=True,
        )
        diag["provider_queries"] += 1
        diag["attempts"].extend(exact_diag.get("attempts") or [])
        diag["exact_search"] = {
            "raw_hits": exact_diag.get("raw_hits"),
            "filters_tried": exact_diag.get("filters_tried"),
            "enriched": exact_diag.get("enriched"),
        }
        search_leads.extend(exact_found)
        _take(
            [lead for lead in exact_found if getattr(lead, "role_match_tier", None) == "exact"],
            tier="exact",
        )
        if len(selected) >= limit:
            diag["stopped_at"] = "exact_search"
            diag["kept"] = len(selected)
            return selected, diag

    if cache_seed:
        _take((buckets.get("equivalent") or [])[:cache_seed], tier="equivalent")

    _take(
        [lead for lead in search_leads if getattr(lead, "role_match_tier", None) == "equivalent"],
        tier="equivalent",
    )

    remain = limit - len(selected)
    equiv_titles = prospeo_equivalent_title_includes(campaign.target_role)
    if remain > 0 and equiv_titles:
        equiv_found, equiv_diag = search_role_first_people(
            campaign,
            limit=remain,
            max_enrich=max_enrich,
            exclude_emails=exclude_emails,
            exclude_linkedin=exclude_linkedin,
            exclude_phones=exclude_phones,
            require_mobile=require_mobile,
            db=db,
            titles=equiv_titles,
            skip_tier_fill=True,
        )
        diag["provider_queries"] += 1
        diag["attempts"].extend(equiv_diag.get("attempts") or [])
        diag["equivalent_search"] = {
            "raw_hits": equiv_diag.get("raw_hits"),
            "filters_tried": equiv_diag.get("filters_tried"),
            "enriched": equiv_diag.get("enriched"),
        }
        search_leads.extend(equiv_found)
        _take(
            [lead for lead in equiv_found if getattr(lead, "role_match_tier", None) == "equivalent"],
            tier="equivalent",
        )
        if len(selected) >= limit:
            diag["stopped_at"] = "equivalent_search"
            diag["kept"] = len(selected)
            return selected, diag

    if cache_seed:
        _take((buckets.get("similar") or [])[:cache_seed], tier="similar")

    _take(
        [lead for lead in search_leads if getattr(lead, "role_match_tier", None) == "similar"],
        tier="similar",
    )
    diag["stopped_at"] = "similar_leftover" if selected else "exhausted"
    diag["kept"] = len(selected)
    diag["role_tiers"] = {
        tier: sum(1 for lead in selected if getattr(lead, "role_match_tier", None) == tier)
        for tier in ROLE_TIER_ORDER
    }
    return selected, diag
