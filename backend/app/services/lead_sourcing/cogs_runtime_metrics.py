"""Contadores en proceso por módulo (Prospeo / Brave / OpenAI / imports / WA).

Sin DB: se resetean al reiniciar el proceso. Ver GET /health/cogs-metrics.
L15: también acumula por prospect_id (ring buffer en memoria).
"""

from __future__ import annotations

import logging
import threading
from collections import OrderedDict
from typing import Any

_logger = logging.getLogger(__name__)
_lock = threading.Lock()

# Precios de lista aproximados (CostGuard / Prospeo Starter / Brave / gpt-4.1-mini).
_PROSPEO_CREDIT_USD = 0.0245
_BRAVE_QUERY_USD = 0.005
_OPENAI_INPUT_PER_MTOK_USD = 0.40
_OPENAI_OUTPUT_PER_MTOK_USD = 1.60
_MAX_PROSPECT_BUCKETS = 800

_prospeo_search = 0
_enrich_mobile_calls = 0
_enrich_email_only_calls = 0
_prospeo_enrich_company = 0
_brave_queries = 0
_web_search_other = 0  # serpapi / ddg
_nexus_fetch_calls = 0
_research_skipped = 0
_openai_calls = 0
_openai_input_tokens = 0
_openai_output_tokens = 0
_openai_skipped_trivial = 0
_imports = 0
_wa_sent = 0
_central_reused = 0
_central_provider_new = 0
_central_skipped_duplicates = 0
_central_skipped_already_delivered = 0
_central_provider_calls_avoided = 0
_log_every = 25

# prospect_id -> counters (LRU-ish via OrderedDict move_to_end)
_by_prospect: OrderedDict[int, dict[str, int]] = OrderedDict()


def _empty_prospect_bucket() -> dict[str, int]:
    return {
        "prospeo_search": 0,
        "enrich_mobile": 0,
        "enrich_email_only": 0,
        "prospeo_enrich_company": 0,
        "brave_queries": 0,
        "web_search_other": 0,
        "openai_calls": 0,
        "openai_input_tokens": 0,
        "openai_output_tokens": 0,
        "imports": 0,
        "wa_sent": 0,
    }


def _touch_prospect(prospect_id: int | None) -> dict[str, int] | None:
    if prospect_id is None:
        return None
    try:
        pid = int(prospect_id)
    except (TypeError, ValueError):
        return None
    if pid <= 0:
        return None
    bucket = _by_prospect.get(pid)
    if bucket is None:
        while len(_by_prospect) >= _MAX_PROSPECT_BUCKETS:
            _by_prospect.popitem(last=False)
        bucket = _empty_prospect_bucket()
        _by_prospect[pid] = bucket
    else:
        _by_prospect.move_to_end(pid)
    return bucket


def _event_total() -> int:
    return (
        _prospeo_search
        + _enrich_mobile_calls
        + _enrich_email_only_calls
        + _brave_queries
        + _openai_calls
        + _imports
        + _wa_sent
    )


def _maybe_log() -> None:
    total = _event_total()
    if total <= 0 or total % _log_every != 0:
        return
    snap = snapshot()
    _logger.info(
        "[cogs-metrics] prospeo_search=%s enrich_mobile=%s enrich_email=%s "
        "brave=%s openai_calls=%s openai_tok=%s imports=%s wa_sent=%s "
        "est_total_usd=%.3f est_per_import=%.3f",
        snap["prospeo_search_calls"],
        snap["enrich_mobile_calls"],
        snap["enrich_email_only_calls"],
        snap["brave_queries"],
        snap["openai_calls"],
        snap["openai_total_tokens"],
        snap["imports"],
        snap["wa_sent"],
        snap["est_total_usd"],
        snap["est_cogs_per_import_usd"],
    )


def record_prospeo_search(n: int = 1, *, prospect_id: int | None = None) -> None:
    global _prospeo_search
    if n <= 0:
        return
    with _lock:
        _prospeo_search += int(n)
        bucket = _touch_prospect(prospect_id)
        if bucket is not None:
            bucket["prospeo_search"] += int(n)
    _maybe_log()


def record_prospeo_enrich_company(n: int = 1, *, prospect_id: int | None = None) -> None:
    global _prospeo_enrich_company
    if n <= 0:
        return
    with _lock:
        _prospeo_enrich_company += int(n)
        bucket = _touch_prospect(prospect_id)
        if bucket is not None:
            bucket["prospeo_enrich_company"] += int(n)
    _maybe_log()


def record_enrich(*, enrich_mobile: bool, prospect_id: int | None = None) -> None:
    global _enrich_mobile_calls, _enrich_email_only_calls
    with _lock:
        if enrich_mobile:
            _enrich_mobile_calls += 1
        else:
            _enrich_email_only_calls += 1
        bucket = _touch_prospect(prospect_id)
        if bucket is not None:
            if enrich_mobile:
                bucket["enrich_mobile"] += 1
            else:
                bucket["enrich_email_only"] += 1
    _maybe_log()


def record_nexus_fetch(n: int = 1) -> None:
    """Fetch HTTP directo a sitio corporativo (sin Brave)."""
    global _nexus_fetch_calls
    if n <= 0:
        return
    with _lock:
        _nexus_fetch_calls += int(n)
    _maybe_log()


def record_web_search(
    *,
    backend: str = "brave",
    n: int = 1,
    prospect_id: int | None = None,
) -> None:
    global _brave_queries, _web_search_other
    if n <= 0:
        return
    name = (backend or "").strip().lower()
    with _lock:
        if name == "brave":
            _brave_queries += int(n)
        else:
            _web_search_other += int(n)
        bucket = _touch_prospect(prospect_id)
        if bucket is not None:
            if name == "brave":
                bucket["brave_queries"] += int(n)
            else:
                bucket["web_search_other"] += int(n)
    _maybe_log()


def record_research_skipped(n: int = 1) -> None:
    """Investigación omitida (follow-up / brief ya guardado)."""
    global _research_skipped
    if n <= 0:
        return
    with _lock:
        _research_skipped += int(n)
    _maybe_log()


def record_openai_skipped_trivial(n: int = 1) -> None:
    """OpenAI evitado: tarea resuelta con heurísticas / plantillas."""
    global _openai_skipped_trivial
    if n <= 0:
        return
    with _lock:
        _openai_skipped_trivial += int(n)
    _maybe_log()


def record_openai(
    *,
    input_tokens: int | None = None,
    output_tokens: int | None = None,
    total_tokens: int | None = None,
    prospect_id: int | None = None,
) -> None:
    global _openai_calls, _openai_input_tokens, _openai_output_tokens
    inp = int(input_tokens or 0)
    out = int(output_tokens or 0)
    if inp <= 0 and out <= 0 and total_tokens:
        # Split desconocido: atribuir todo a input para no inflar output.
        inp = int(total_tokens)
    with _lock:
        _openai_calls += 1
        _openai_input_tokens += max(0, inp)
        _openai_output_tokens += max(0, out)
        bucket = _touch_prospect(prospect_id)
        if bucket is not None:
            bucket["openai_calls"] += 1
            bucket["openai_input_tokens"] += max(0, inp)
            bucket["openai_output_tokens"] += max(0, out)
    _maybe_log()


def record_import(n: int = 1, *, prospect_id: int | None = None) -> None:
    global _imports
    if n <= 0:
        return
    with _lock:
        _imports += int(n)
        bucket = _touch_prospect(prospect_id)
        if bucket is not None:
            bucket["imports"] += int(n)
    _maybe_log()


def record_central_repo(
    *,
    reused: int = 0,
    provider_new: int = 0,
    skipped_duplicates: int = 0,
    skipped_already_delivered: int = 0,
    provider_calls_avoided: int = 0,
) -> None:
    """Contadores locales de reuso. No equivalen a créditos Prospeo ahorrados."""
    global _central_reused, _central_provider_new
    global _central_skipped_duplicates, _central_skipped_already_delivered
    global _central_provider_calls_avoided
    with _lock:
        _central_reused += max(0, int(reused or 0))
        _central_provider_new += max(0, int(provider_new or 0))
        _central_skipped_duplicates += max(0, int(skipped_duplicates or 0))
        _central_skipped_already_delivered += max(0, int(skipped_already_delivered or 0))
        _central_provider_calls_avoided += max(0, int(provider_calls_avoided or 0))


def record_wa_sent(n: int = 1, *, prospect_id: int | None = None) -> None:
    global _wa_sent
    if n <= 0:
        return
    with _lock:
        _wa_sent += int(n)
        bucket = _touch_prospect(prospect_id)
        if bucket is not None:
            bucket["wa_sent"] += int(n)
    _maybe_log()


def _usd_from_counts(
    *,
    search: int,
    mobile: int,
    email_only: int,
    enrich_co: int,
    brave: int,
    oai_in: int,
    oai_out: int,
) -> dict[str, float]:
    prospeo_credits = search + email_only + (mobile * 10) + enrich_co
    prospeo_usd = round(prospeo_credits * _PROSPEO_CREDIT_USD, 4)
    brave_usd = round(brave * _BRAVE_QUERY_USD, 4)
    openai_usd = round(
        (oai_in / 1_000_000) * _OPENAI_INPUT_PER_MTOK_USD
        + (oai_out / 1_000_000) * _OPENAI_OUTPUT_PER_MTOK_USD,
        4,
    )
    total_usd = round(prospeo_usd + brave_usd + openai_usd, 4)
    return {
        "prospeo_credits_est": float(prospeo_credits),
        "est_prospeo_usd": prospeo_usd,
        "est_brave_usd": brave_usd,
        "est_openai_usd": openai_usd,
        "est_total_usd": total_usd,
    }


def snapshot() -> dict[str, Any]:
    with _lock:
        search = _prospeo_search
        mobile = _enrich_mobile_calls
        email_only = _enrich_email_only_calls
        enrich_co = _prospeo_enrich_company
        brave = _brave_queries
        web_other = _web_search_other
        nexus_fetch = _nexus_fetch_calls
        research_skipped = _research_skipped
        oai_calls = _openai_calls
        oai_in = _openai_input_tokens
        oai_out = _openai_output_tokens
        oai_skipped = _openai_skipped_trivial
        imports = _imports
        wa = _wa_sent
        central_reused = _central_reused
        central_provider_new = _central_provider_new
        central_skipped_dup = _central_skipped_duplicates
        central_skipped_delivered = _central_skipped_already_delivered
        central_avoided = _central_provider_calls_avoided
        prospect_buckets = len(_by_prospect)

    money = _usd_from_counts(
        search=search,
        mobile=mobile,
        email_only=email_only,
        enrich_co=enrich_co,
        brave=brave,
        oai_in=oai_in,
        oai_out=oai_out,
    )

    return {
        "prospeo_search_calls": search,
        "enrich_mobile_calls": mobile,
        "enrich_email_only_calls": email_only,
        "prospeo_enrich_company_calls": enrich_co,
        "prospeo_credits_est": int(money["prospeo_credits_est"]),
        "brave_queries": brave,
        "nexus_fetch_calls": nexus_fetch,
        "research_skipped": research_skipped,
        "web_search_other_queries": web_other,
        "openai_calls": oai_calls,
        "openai_skipped_trivial": oai_skipped,
        "openai_input_tokens": oai_in,
        "openai_output_tokens": oai_out,
        "openai_total_tokens": oai_in + oai_out,
        "imports": imports,
        "wa_sent": wa,
        "prospect_buckets": prospect_buckets,
        "mobile_per_import": round(mobile / imports, 3) if imports else 0.0,
        "mobile_per_wa_sent": round(mobile / wa, 3) if wa else 0.0,
        "est_prospeo_usd": money["est_prospeo_usd"],
        "est_brave_usd": money["est_brave_usd"],
        "est_openai_usd": money["est_openai_usd"],
        "est_total_usd": money["est_total_usd"],
        "est_cogs_per_import_usd": (
            round(money["est_total_usd"] / imports, 3) if imports else 0.0
        ),
        "unit_costs_usd": {
            "prospeo_credit": _PROSPEO_CREDIT_USD,
            "brave_query": _BRAVE_QUERY_USD,
            "openai_input_per_mtok": _OPENAI_INPUT_PER_MTOK_USD,
            "openai_output_per_mtok": _OPENAI_OUTPUT_PER_MTOK_USD,
        },
        "central_repo": {
            "reused": central_reused,
            "provider_new": central_provider_new,
            "skipped_duplicates": central_skipped_dup,
            "skipped_already_delivered": central_skipped_delivered,
            "provider_calls_avoided": central_avoided,
        },
    }


def snapshot_for_prospect(prospect_id: int) -> dict[str, Any] | None:
    """COGS estimado atribuido a un prospecto (si hubo telemetría con prospect_id)."""
    try:
        pid = int(prospect_id)
    except (TypeError, ValueError):
        return None
    with _lock:
        bucket = _by_prospect.get(pid)
        if bucket is None:
            return None
        data = dict(bucket)
    money = _usd_from_counts(
        search=data["prospeo_search"],
        mobile=data["enrich_mobile"],
        email_only=data["enrich_email_only"],
        enrich_co=data["prospeo_enrich_company"],
        brave=data["brave_queries"],
        oai_in=data["openai_input_tokens"],
        oai_out=data["openai_output_tokens"],
    )
    return {
        "prospect_id": pid,
        "prospeo_search_calls": data["prospeo_search"],
        "enrich_mobile_calls": data["enrich_mobile"],
        "enrich_email_only_calls": data["enrich_email_only"],
        "brave_queries": data["brave_queries"],
        "openai_calls": data["openai_calls"],
        "openai_total_tokens": data["openai_input_tokens"] + data["openai_output_tokens"],
        "imports": data["imports"],
        "wa_sent": data["wa_sent"],
        **money,
    }


def reset_for_tests() -> None:
    global _prospeo_search, _enrich_mobile_calls, _enrich_email_only_calls
    global _prospeo_enrich_company, _brave_queries, _web_search_other, _nexus_fetch_calls
    global _research_skipped
    global _openai_calls, _openai_input_tokens, _openai_output_tokens, _openai_skipped_trivial
    global _imports, _wa_sent
    global _central_reused, _central_provider_new
    global _central_skipped_duplicates, _central_skipped_already_delivered
    global _central_provider_calls_avoided
    with _lock:
        _prospeo_search = 0
        _enrich_mobile_calls = 0
        _enrich_email_only_calls = 0
        _prospeo_enrich_company = 0
        _brave_queries = 0
        _web_search_other = 0
        _nexus_fetch_calls = 0
        _research_skipped = 0
        _openai_calls = 0
        _openai_input_tokens = 0
        _openai_output_tokens = 0
        _openai_skipped_trivial = 0
        _imports = 0
        _wa_sent = 0
        _central_reused = 0
        _central_provider_new = 0
        _central_skipped_duplicates = 0
        _central_skipped_already_delivered = 0
        _central_provider_calls_avoided = 0
        _by_prospect.clear()
