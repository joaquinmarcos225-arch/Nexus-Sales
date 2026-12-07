"""Términos de búsqueda por industria ICP (más específicos que el label de ventas)."""

from __future__ import annotations

import re


_INDUSTRY_SEARCH_MAP: dict[str, list[str]] = {
    "saas": [
        "B2B SaaS",
        "sales software",
        "revenue platform",
        "cloud software startup",
    ],
    "sales enablement": [
        "sales enablement SaaS",
        "sales engagement platform",
        "outbound sales software",
    ],
    "revops": [
        "RevOps software",
        "revenue operations platform",
        "CRM automation",
    ],
    "hr tech": [
        "HR tech SaaS",
        "human resources software",
        "talent management platform",
    ],
    "martech": [
        "marketing technology SaaS",
        "MarTech platform",
        "marketing automation software",
    ],
    "fintech": [
        "fintech startup",
        "payments platform",
        "financial technology",
    ],
    "pagos": [
        "payments fintech",
        "payment processing startup",
    ],
    "insurtech": [
        "insurtech startup",
        "insurance technology platform",
    ],
    "e-commerce": [
        "ecommerce startup",
        "D2C brand",
        "online retail platform",
    ],
    "logística": [
        "logistics software",
        "supply chain startup",
        "last mile delivery",
    ],
    "supply chain": [
        "supply chain software",
        "logistics technology",
    ],
    "salud": [
        "healthtech startup",
        "digital health platform",
    ],
    "healthtech": [
        "healthtech SaaS",
        "healthcare software",
    ],
    "edtech": [
        "EdTech startup",
        "education technology platform",
    ],
    "educación": [
        "EdTech company",
        "online learning platform",
    ],
    # Retail físico (no SaaS): "Retail Pharmacies" no debe disparar "retail technology".
    "retail": [
        "retail chain",
        "comercio minorista",
        "tienda retail",
    ],
    "restaurants": [
        "restaurantes",
        "restaurant chain",
        "foodservice",
    ],
    "food and beverage": [
        "food and beverage",
        "foodservice distributor",
        "gastronomía",
    ],
    "pharmac": [
        "farmacia",
        "pharmacy retail",
        "drugstore chain",
    ],
    "grocer": [
        "supermarket",
        "grocery retail",
        "supermercado",
    ],
    "manufactura": [
        "manufacturing software",
        "industrial technology startup",
    ],
    "consultoría": [
        "B2B software consultancy product",
    ],
}

# Solo si el label es tech retail (no farmacia/resto/supermercado).
_RETAIL_TECH_EXTRAS = [
    "retail technology",
    "retail software startup",
]

_PHYSICAL_RETAIL_MARKERS = (
    "pharmac",
    "grocer",
    "restaurant",
    "food and beverage",
    "food & beverage",
    "supermercado",
    "farmacia",
    "gastronom",
)


def _is_empty_industry(value: str | None) -> bool:
    if not value or not value.strip():
        return True
    return value.strip().lower() in {"no importante", "no_importante", "any"}


def _is_physical_retail_label(low: str) -> bool:
    return any(m in low for m in _PHYSICAL_RETAIL_MARKERS)


def _is_retail_tech_label(low: str) -> bool:
    if _is_physical_retail_label(low):
        return False
    return bool(
        re.search(r"\bretail\s+(tech|technology|software|saas)\b", low)
        or low.strip() in {"retail", "retail tech", "retail technology"}
    )


def _extras_for_label(low: str) -> list[str]:
    for key, extras in _INDUSTRY_SEARCH_MAP.items():
        if key not in low:
            continue
        if key == "retail":
            if _is_retail_tech_label(low):
                return list(_RETAIL_TECH_EXTRAS)
            if _is_physical_retail_label(low):
                # Farmacia/resto: ya matchean keys más específicas; no sumar SaaS retail.
                continue
            return list(extras)
        return list(extras)
    if _is_retail_tech_label(low):
        return list(_RETAIL_TECH_EXTRAS)
    return []


def industry_search_terms(industry: str | None) -> list[str]:
    """Devuelve 1–4 frases para queries web, priorizando el label ICP de ventas.

    Multi-industria: parte labels (Restaurants, Retail Pharmacies, …) para no
    mandar un blob + «retail technology» a Brave.
    """
    if _is_empty_industry(industry):
        return ["B2B software companies"]

    raw = industry.strip()
    # Solo partir multi-industria (coma). Un alias corto («B2B SaaS») no se
    # reescribe a taxonomía Prospeo: Brave necesita la frase de ventas.
    if re.search(r"[,;/|]", raw):
        try:
            from app.services.lead_sourcing.industry_aliases import (
                parse_prospeo_industry_labels,
            )

            labels = parse_prospeo_industry_labels(raw, limit=6)
        except Exception:  # noqa: BLE001
            labels = []
        if not labels:
            labels = [p.strip() for p in re.split(r"[,;/|]+", raw) if p.strip()]
    else:
        labels = [raw]
    if not labels:
        labels = [raw]

    out: list[str] = []
    for label in labels:
        if label.lower() not in {t.lower() for t in out}:
            out.append(label)
        for term in _extras_for_label(label.lower()):
            if term.lower() not in {t.lower() for t in out}:
                out.append(term)
        if len(out) >= 4:
            break

    if len(out) == 1:
        label = out[0]
        tokens = [t for t in re.split(r"[\s,/\-—]+", label) if len(t) > 2]
        # No empujar «… software» en retail físico / restaurants.
        if tokens and not _is_physical_retail_label(label.lower()):
            out.append(f"{' '.join(tokens[:3])} software")
        out.append(f"{label} companies")

    seen: set[str] = set()
    deduped: list[str] = []
    for term in out:
        k = term.lower().strip()
        if k and k not in seen:
            seen.add(k)
            deduped.append(term.strip())
    return deduped[:4]
