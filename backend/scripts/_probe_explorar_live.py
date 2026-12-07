"""Simula búsquedas Explorar típicas y loguea qué responde Prospeo."""
from __future__ import annotations

import json
import traceback

from app.database.session import SessionLocal
from app.services import explorar as svc
from app.services.lead_sourcing.providers.prospeo_mvp import _PROSPEO_SEARCH_PERSON, _post_json_result


def try_fetch(label: str, filters: dict) -> None:
    print("===", label)
    print("filters", json.dumps(filters, ensure_ascii=False)[:500])
    try:
        out = svc._fetch_page(filters, 1)
        print("fetch n", len(out.get("results") or []), "total", out.get("total_count"), "pages", out.get("total_pages"))
    except Exception as e:
        print("fetch ERR", type(e).__name__, e)


cases = []

# Sin ubicación forzada — solo cargo
cases.append(("titles_only", svc.build_filters(titles=["CEO", "Head of Sales", "Gerente comercial"])))

# Default LATAM
cases.append(
    (
        "titles_latam",
        svc.build_filters(
            titles=["CEO", "Head of Sales"],
            location="LATAM (sin Brasil)",
        ),
    )
)

# Muchos filtros (caso Mia)
cases.append(
    (
        "heavy",
        svc.build_filters(
            titles=["CEO", "Founder", "Head of Sales", "Gerente comercial", "Director comercial"],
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
            headcounts=["11-20", "21-50", "51-100", "101-200", "201-500", "501-1000"],
        ),
    )
)

# phase0 del plan (con contact details)
for label, filters in cases:
    plan = svc.search_plan(filters)
    try_fetch(label + "_raw", filters)
    try_fetch(label + "_phase0", plan[0][0])

# Search end-to-end company 4 user 10
db = SessionLocal()
try:
    filters = svc.build_filters(
        titles=["CEO", "Head of Sales"],
        location="LATAM (sin Brasil)",
        industries=["Software Development", "Technology, Information and Internet"],
    )
    print("=== e2e search company4")
    out = svc.search(db, company_id=4, user_id=10, filters=filters, page=1)
    print(
        "results",
        len(out.get("results") or []),
        "total",
        out.get("total_count"),
        "from_cache",
        out.get("from_cache"),
        "usage",
        out.get("usage"),
    )
    db.commit()
except Exception:
    db.rollback()
    traceback.print_exc()
finally:
    db.close()
