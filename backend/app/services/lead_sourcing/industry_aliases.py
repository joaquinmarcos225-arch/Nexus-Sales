"""Equivalencias entre la industria ICP (como la escribe el usuario) y las industrias de LinkedIn/Prospeo.

parse_prospeo_industry_labels arma filtros Search Person (solo labels válidos).
equivalent_industry sigue usándose para puntuar fit.
"""

from __future__ import annotations

import re
import unicodedata

# Solo labels que Search Person acepta (ver explorar_filter_catalog).
# «Computer Software» / «Internet» rompen con INVALID_FILTERS y dejan la campaña en 0.
_INDUSTRY_EQUIVALENTS: dict[str, tuple[str, ...]] = {
    "saas": (
        "Software Development",
        "IT Services and IT Consulting",
        "Technology, Information and Internet",
    ),
    "software": (
        "Software Development",
        "IT Services and IT Consulting",
        "Technology, Information and Internet",
    ),
    "tecnologia": (
        "Software Development",
        "IT Services and IT Consulting",
        "Technology, Information and Internet",
    ),
    "tech": (
        "Software Development",
        "IT Services and IT Consulting",
        "Technology, Information and Internet",
    ),
    "sales enablement": ("Software Development", "IT Services and IT Consulting"),
    "revops": ("Software Development", "IT Services and IT Consulting"),
    "martech": ("Software Development", "Marketing Services", "Advertising Services"),
    "hr tech": ("Software Development", "Human Resources Services", "Staffing and Recruiting"),
    "recursos humanos": ("Human Resources Services", "Staffing and Recruiting"),
    "rrhh": ("Human Resources Services", "Staffing and Recruiting"),
    "fintech": ("Financial Services", "Banking", "Software Development", "Capital Markets"),
    "pagos": ("Financial Services", "Banking"),
    "finanzas": ("Financial Services", "Banking", "Investment Management", "Accounting"),
    "banca": ("Banking", "Financial Services"),
    "insurtech": ("Insurance", "Software Development"),
    "seguros": ("Insurance",),
    "e-commerce": (
        "Online and Mail Order Retail",
        "Internet Marketplace Platforms",
        "General Retail",
        "Retail Apparel and Fashion",
    ),
    "ecommerce": (
        "Online and Mail Order Retail",
        "Internet Marketplace Platforms",
        "General Retail",
        "Retail Apparel and Fashion",
    ),
    "retail": (
        "General Retail",
        "Retail Apparel and Fashion",
        "Online and Mail Order Retail",
        "Consumer Goods",
        "Retail Groceries",
    ),
    "logistica": (
        "Transportation, Logistics, Supply Chain and Storage",
        "Truck Transportation",
        "Warehousing and Storage",
        "Freight and Package Transportation",
    ),
    "supply chain": ("Transportation, Logistics, Supply Chain and Storage", "Warehousing and Storage"),
    "salud": (
        "Hospitals and Health Care",
        "Medical Practices",
        "Wellness and Fitness Services",
        "Pharmaceutical Manufacturing",
        "Medical Equipment Manufacturing",
    ),
    "healthtech": ("Hospitals and Health Care", "Software Development", "Medical Equipment Manufacturing"),
    "edtech": ("E-Learning Providers", "Higher Education", "Software Development"),
    "educacion": (
        "E-Learning Providers",
        "Higher Education",
        "Primary and Secondary Education",
        "Education Administration Programs",
    ),
    "manufactura": ("Industrial Machinery Manufacturing", "Machinery Manufacturing"),
    "industria": ("Industrial Machinery Manufacturing",),
    "consultoria": ("Business Consulting and Services", "IT Services and IT Consulting", "Management Consulting"),
    "inmobiliaria": ("Real Estate", "Real Estate Agents and Brokers", "Building Construction"),
    "real estate": ("Real Estate", "Real Estate Agents and Brokers"),
    "construccion": ("Building Construction", "Civil Engineering"),
    "marketing": ("Marketing Services", "Advertising Services"),
    "agencia": ("Marketing Services", "Advertising Services"),
    "publicidad": ("Advertising Services", "Marketing Services"),
    "legal": ("Law Practice", "Legal Services"),
    "abogados": ("Law Practice", "Legal Services"),
    "turismo": ("Travel Arrangements", "Hotels and Motels"),
    "hoteleria": ("Hotels and Motels",),
    "gastronomia": ("Food and Beverage Services",),
    "alimentos": ("Food and Beverage Manufacturing", "Food and Beverage Services"),
    "agro": ("Farming",),
    "energia": ("Oil and Gas", "Renewable Energy Power Generation"),
    "telecomunicaciones": ("Telecommunications",),
    "automotriz": ("Motor Vehicle Manufacturing",),
}


def _norm(text: str | None) -> str:
    raw = unicodedata.normalize("NFKD", str(text or ""))
    return re.sub(r"\s+", " ", "".join(ch for ch in raw if not unicodedata.combining(ch)).lower()).strip()


_ALIAS_PATTERNS = [
    (re.compile(rf"(?<![a-z]){re.escape(key)}(?![a-z])"), tuple(_norm(e) for e in eqs))
    for key, eqs in _INDUSTRY_EQUIVALENTS.items()
]


def equivalent_industry(campaign_industry: str | None, prospect_industry: str | None) -> bool:
    """True si la industria del contacto es un equivalente conocido de la industria ICP."""
    ci, pi = _norm(campaign_industry), _norm(prospect_industry)
    if not ci or not pi:
        return False
    for pat, eqs in _ALIAS_PATTERNS:
        if pat.search(ci) and any(eq == pi or eq in pi for eq in eqs):
            return True
    return False


def _prospeo_taxonomy_labels() -> tuple[str, ...]:
    from app.services.explorar_filter_catalog import INDUSTRY_OPTIONS, KNOWN_INVALID_INDUSTRIES

    banned = set(KNOWN_INVALID_INDUSTRIES) | {
        "Computer Software",
        "Internet",
        "Information Technology",
        "Information Technology and Services",
        "Education",
        "Manufacturing",
        "Retail",
        "Wholesale",
        "Construction",
        "Hospitality",
        "Agriculture",
        "Food Production",
        "Utilities",
        "Automotive",
        "Restaurants",
        "Accounting",
        "Consumer Goods",
        "Machinery Manufacturing",
        "Civil Engineering",
        "Farming",
    }
    labels: set[str] = set(INDUSTRY_OPTIONS)
    for eqs in _INDUSTRY_EQUIVALENTS.values():
        for eq in eqs:
            if eq not in banned:
                labels.add(eq)
    return tuple(sorted(labels, key=lambda s: (-len(s), s.lower())))


_PROSPEO_TAXONOMY_LABELS = _prospeo_taxonomy_labels()

_SAAS_FALLBACK = (
    "Software Development",
    "IT Services and IT Consulting",
    "Technology, Information and Internet",
)


def parse_prospeo_industry_labels(raw: str | None, *, limit: int = 6) -> list[str]:
    """Extrae labels válidos de taxonomía Prospeo desde el blob ICP.

    Prioriza match greedy por label completo (más largo primero) para no partir
    industrias con coma. El resto se parte por ; / | y comas sueltas.
    """
    from app.services.explorar_filter_catalog import sanitize_industry_values

    text = (raw or "").strip()
    if not text:
        return []
    found: list[str] = []
    seen_norm: set[str] = set()
    remaining = text

    def _add(label: str) -> None:
        lab = (label or "").strip()
        if not lab:
            return
        key = _norm(lab)
        if not key or key in seen_norm:
            return
        # Evitar fragmentos inválidos tipo "Technology" / "Information and Internet".
        if len(lab) < 4:
            return
        seen_norm.add(key)
        found.append(lab)

    for label in _PROSPEO_TAXONOMY_LABELS:
        if len(found) >= limit:
            break
        pat = re.compile(re.escape(label), re.IGNORECASE)
        if not pat.search(remaining):
            continue
        _add(label)
        remaining = pat.sub(" | ", remaining, count=1)

    for part in re.split(r"[;/|]+", remaining):
        if len(found) >= limit:
            break
        chunk = (part or "").strip(" ,\t\n")
        if not chunk:
            continue
        # Solo aceptar remanentes que ya sean un label conocido o no tengan coma.
        if "," in chunk:
            # Alias cortos con coma interna tipo "Software / SaaS" no aplican aquí;
            # sí aliases en el chunk completo vía _norm.
            for alias, mapped in _INDUSTRY_EQUIVALENTS.items():
                if alias in _norm(chunk):
                    for m in mapped:
                        if len(found) >= limit:
                            break
                        _add(m)
                    break
            continue
        if any(_norm(chunk) == _norm(lab) for lab in _PROSPEO_TAXONOMY_LABELS):
            _add(chunk)
            continue
        # Alias cortos (SaaS, fintech…) → expandir.
        for alias, mapped in _INDUSTRY_EQUIVALENTS.items():
            if alias in _norm(chunk):
                for m in mapped:
                    if len(found) >= limit:
                        break
                    _add(m)
                break
        else:
            # Último recurso: token sin coma, si parece label Prospeo (Title Case).
            if chunk[:1].isupper() and " " in chunk:
                _add(chunk)

    # También expandir aliases sobre el texto original (p.ej. "Software / SaaS").
    if len(found) < limit:
        n = _norm(text)
        for alias, mapped in _INDUSTRY_EQUIVALENTS.items():
            if alias in n:
                for m in mapped:
                    if len(found) >= limit:
                        break
                    _add(m)

    safe = sanitize_industry_values(found[:limit], limit=limit)
    if not safe and text:
        n = _norm(text)
        if any(k in n for k in ("saas", "software", "tecnolog", "tech")):
            safe = sanitize_industry_values(list(_SAAS_FALLBACK), limit=limit)
    return safe
