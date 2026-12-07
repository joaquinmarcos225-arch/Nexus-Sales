"""Validación de emails aptos para envío real por Gmail (no demo / no simulación)."""

from __future__ import annotations

import logging
import os
import re
import time
from typing import Any

import httpx

logger = logging.getLogger(__name__)

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

_BLOCKED_DOMAINS = (
    "mail.nexus-sales.local",
    "nexus-sales.local",
    "example.com",
    "example.org",
    "test.com",
    "localhost",
)

_BLOCKED_LOCAL_PREFIXES = (
    "demo.prospect.",
    "demo.",
    "test.",
    "fake.",
)

_BLOCKED_TLDS = (
    ".local",
    ".invalid",
    ".test",
    ".example",
    ".localhost",
)

# Destinos que casi nunca son un humano que responde (rebote / spam trap).
_BLOCKED_LOCALS = frozenset(
    {
        "noreply",
        "no-reply",
        "donotreply",
        "do-not-reply",
        "mailer-daemon",
        "postmaster",
        "bounce",
        "bounces",
        "abuse",
    }
)

# Desechables comunes — sin proveedor pago.
_DISPOSABLE_DOMAINS = frozenset(
    {
        "mailinator.com",
        "guerrillamail.com",
        "guerrillamail.org",
        "sharklasers.com",
        "grr.la",
        "yopmail.com",
        "tempmail.com",
        "temp-mail.org",
        "10minutemail.com",
        "trashmail.com",
        "discard.email",
        "mailnesia.com",
        "getnada.com",
        "moakt.com",
        "throwaway.email",
    }
)

# Cache MX: domain → (expires_monotonic, records|None|[])
_MX_CACHE: dict[str, tuple[float, list[str] | None]] = {}
_MX_CACHE_TTL_OK = 6 * 3600
_MX_CACHE_TTL_EMPTY = 1800
_MX_CACHE_TTL_ERR = 300


def is_real_deliverable_email(email: str | None) -> bool:
    """True solo si el email puede recibir correo real (no seeds demo ni dominios internos)."""
    return deliverable_email_skip_reason(email) is None


def _mx_check_enabled() -> bool:
    raw = (os.getenv("NEXUS_EMAIL_MX_CHECK") or "").strip().lower()
    if raw in ("0", "false", "no", "off"):
        return False
    if raw in ("1", "true", "yes", "on"):
        return True
    # Default: en modo real sí; en demo/local sin red no bloqueamos por MX fallido.
    from app.services import outreach_metrics as om

    return bool(om.is_real_mode())


def _mx_via_doh(domain: str) -> list[str] | None:
    res = httpx.get(
        "https://dns.google/resolve",
        params={"name": domain, "type": "MX"},
        timeout=6.0,
    )
    res.raise_for_status()
    data = res.json()
    status = int(data.get("Status", -1))
    if status == 3:  # NXDOMAIN
        return []
    if status != 0:
        return None
    out: list[str] = []
    for ans in data.get("Answer") or []:
        if int(ans.get("type", 0)) != 15:
            continue
        raw = str(ans.get("data") or "").strip()
        # "10 smtp.google.com."
        host = raw.split(None, 1)[-1].rstrip(".").lower() if raw else ""
        if host:
            out.append(host)
    return out


def _mx_via_dnspython(domain: str) -> list[str] | None:
    import dns.resolver

    try:
        answers = dns.resolver.resolve(domain, "MX", lifetime=6.0)
    except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
        return []
    out: list[str] = []
    for r in answers:
        exch = getattr(r, "exchange", None)
        host = str(exch).rstrip(".").lower() if exch is not None else ""
        if host:
            out.append(host)
    return out


def lookup_mx_hosts(domain: str) -> list[str] | None:
    """
    Hosts MX del dominio.
    [] = dominio sin MX (no entregable).
    None = no se pudo consultar (no bloquear envío).
    """
    dom = (domain or "").strip().lower().rstrip(".")
    if not dom:
        return []
    now = time.monotonic()
    hit = _MX_CACHE.get(dom)
    if hit and hit[0] > now:
        return hit[1]

    records: list[str] | None = None
    for lookup in (_mx_via_doh, _mx_via_dnspython):
        try:
            got = lookup(dom)
        except Exception:
            logger.debug("mx lookup failed domain=%s via=%s", dom, lookup.__name__, exc_info=True)
            continue
        if got is not None:
            records = got
            break

    if records is None:
        ttl = _MX_CACHE_TTL_ERR
    elif not records:
        ttl = _MX_CACHE_TTL_EMPTY
    else:
        ttl = _MX_CACHE_TTL_OK
    _MX_CACHE[dom] = (now + ttl, records)
    return records


def clear_mx_cache() -> None:
    _MX_CACHE.clear()


def deliverable_email_skip_reason(email: str | None, *, check_mx: bool | None = None) -> str | None:
    em = (email or "").strip().lower()
    if not em:
        return "sin email"
    if not _EMAIL_RE.match(em):
        return "formato inválido"
    local, _, domain = em.partition("@")
    if not local or not domain:
        return "formato inválido"
    if domain in _BLOCKED_DOMAINS:
        return f"dominio de prueba ({domain})"
    for tld in _BLOCKED_TLDS:
        if domain.endswith(tld):
            return f"dominio no entregable ({domain})"
    for prefix in _BLOCKED_LOCAL_PREFIXES:
        if local.startswith(prefix):
            return "email demo de simulación"
    if "nexus-sales" in domain:
        return "dominio interno Nexus"
    local_base = local.split("+", 1)[0]
    if local_base in _BLOCKED_LOCALS:
        return f"casilla no humana ({local_base}@)"
    if domain in _DISPOSABLE_DOMAINS or any(domain.endswith(f".{d}") for d in _DISPOSABLE_DOMAINS):
        return f"dominio descartable ({domain})"

    do_mx = _mx_check_enabled() if check_mx is None else bool(check_mx)
    if do_mx:
        mx = lookup_mx_hosts(domain)
        if mx is not None and len(mx) == 0:
            return f"sin servidor de correo (MX) en {domain}"
    return None


def real_email_guard_enabled() -> bool:
    """En modo real, por defecto solo emails entregables (salvo override explícito)."""
    override = (os.getenv("NEXUS_ALLOW_DEMO_EMAIL_SEND") or "").strip().lower()
    if override in ("1", "true", "yes", "on"):
        return False
    from app.services import outreach_metrics as om

    return om.is_real_mode() or (os.getenv("NEXUS_REAL_EMAIL_ONLY") or "1").strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
    )


def assert_real_deliverable_email(email: str | None) -> None:
    if not real_email_guard_enabled():
        return
    reason = deliverable_email_skip_reason(email)
    if reason:
        raise ValueError(
            f"Email no apto para envío real ({reason}). "
            "Usá un correo real del prospecto o desactivá NEXUS_REAL_EMAIL_ONLY."
        )


def deliverability_snapshot(email: str | None) -> dict[str, Any]:
    """Diagnóstico liviano (tests / UI futura)."""
    reason = deliverable_email_skip_reason(email, check_mx=False)
    em = (email or "").strip().lower()
    domain = em.split("@", 1)[1] if "@" in em else ""
    mx: list[str] | None = None
    if domain and reason is None:
        mx = lookup_mx_hosts(domain)
        if mx is not None and len(mx) == 0:
            reason = f"sin servidor de correo (MX) en {domain}"
    return {
        "email": em or None,
        "ok": reason is None,
        "skip_reason": reason,
        "mx_hosts": mx,
    }
