"""Reproduce filtros pesados de Explorar vs Prospeo + post-filtro local."""
from __future__ import annotations

from app.services.explorar import (
    build_filters,
    hit_matches_filters,
    parse_hit,
    search_plan,
    assess_explorar_firmographics,
    _explorar_geo,
)
from app.services.lead_sourcing.providers.prospeo_mvp import _PROSPEO_SEARCH_PERSON, _post_json_result

filters = build_filters(
    titles=["Head of Sales", "CEO", "Founder", "Gerente comercial"],
    location="LATAM (sin Brasil)",
    industries=[
        "Software Development",
        "Technology, Information and Internet",
        "IT Services and IT Consulting",
        "Online and Mail Order Retail",
        "Marketing Services",
        "Restaurants",
    ],
    seniorities=["Founder/Owner", "C-Suite", "Head", "Director", "Manager"],
    departments=["Sales", "C-Suite", "Marketing"],
    headcounts=["11-20", "21-50", "51-100", "101-200", "201-500"],
)
print("titles", len(filters.get("person_job_title", {}).get("include", [])))
print("locs", filters.get("person_location_search"))
plan = search_plan(filters)
print("phases", len(plan))
phase0, counted0 = plan[0]
print("phase0_counted", counted0, "has_contact", "person_contact_details" in phase0)
try:
    r = _post_json_result(_PROSPEO_SEARCH_PERSON, {"page": 1, "filters": phase0})
except Exception as e:
    print("ERR", type(e).__name__, getattr(e, "error_code", None), e)
    raise SystemExit(1)
raw = (r.payload or {}).get("results") or []
pag = (r.payload or {}).get("pagination") or {}
print("prospeo_n", len(raw), "total", pag.get("total_count"))
parsed = [p for p in (parse_hit(x) for x in raw if isinstance(x, dict)) if p]
matched = [p for p in parsed if hit_matches_filters(p, filters)]
print("parsed", len(parsed), "matched", len(matched))
reasons = {"title": 0, "geo": 0, "firm": 0, "ok": 0}
for p in parsed[:25]:
    title_ok = True
    tf = filters.get("person_job_title")
    if isinstance(tf, dict) and tf.get("include"):
        from app.services.role_alignment import title_matches_loose

        title_ok = title_matches_loose(p.get("role"), list(tf["include"]))
    if not title_ok:
        reasons["title"] += 1
        continue
    if _explorar_geo(p, filters).status == "contradictory":
        reasons["geo"] += 1
        continue
    firm = assess_explorar_firmographics(p, filters)
    if firm.industry.status == "contradictory" or firm.size.status == "contradictory":
        reasons["firm"] += 1
        continue
    reasons["ok"] += 1
print("reasons", reasons)
if parsed:
    p = parsed[0]
    print(
        "sample",
        p.get("role"),
        p.get("country"),
        p.get("industry"),
        p.get("company_size"),
        p.get("departments"),
    )
    print("firm0", assess_explorar_firmographics(p, filters))
    print("geo0", _explorar_geo(p, filters))
