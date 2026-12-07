"""Corregir Posibles clientes del producto Lanza: España (no LATAM)."""
from __future__ import annotations

import json
from app.database.session import SessionLocal
from app.models.product import Product

db = SessionLocal()
try:
    p = db.get(Product, 4)
    if p is None:
        print("NO_PRODUCT")
        raise SystemExit(1)
    print("before", json.dumps(p.potential_filters, ensure_ascii=False)[:500] if p.potential_filters else None)
    filters = {
        "titles": [
            "Founder",
            "Head of Sales",
            "Gerente Comercial",
            "Sales Manager",
            "Director Comercial",
            "VP Sales",
        ],
        "industries": [
            "Software Development",
            "IT Services and IT Consulting",
            "Technology, Information and Internet",
        ],
        "headcounts": ["1-10", "11-20", "21-50", "51-100", "101-200"],
        "seniorities": ["Founder/Owner", "C-Suite", "Head", "Director", "Manager"],
        "departments": [],
        "location": "España",
        "summary": (
            "Buscamos fundadores y responsables comerciales de empresas SaaS B2B "
            "en España (software / IT)."
        ),
    }
    p.potential_filters = filters
    p.potential_filters_hash = None
    db.commit()
    print("after", json.dumps(p.potential_filters, ensure_ascii=False)[:500])
finally:
    db.close()
print("DONE")
