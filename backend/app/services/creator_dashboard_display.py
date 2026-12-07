"""Cifras de pantalla solo para Joaquín (creador). No toca prospectos ni secuencias.

El número pedido es el piso. Lo nuevo real (después de la foto) se suma.
Ivan, trials y el resto siguen viendo los números reales.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.models.company import Company
from app.models.user import User
from app.schemas.analytics import (
    AnalyticsDashboardRead,
    CampaignAnalyticsRow,
    ChannelFunnelRow,
    SellerAnalyticsRow,
)

CREATOR_EMAILS = frozenset({"joaquin@costguard.com.ar"})

_MESSAGES = 84
_CONTACTED = 84
_REPLIED = 8
_INTERESTED = 3
_MEETINGS = 3
_FOLLOWUPS_SENT = 0
_FOLLOWUPS_SCHEDULED = 5
_RESPONSE_RATE = 0.09

# Conversión: WhatsApp ~5 puntos por encima de LinkedIn; mail en el medio.
_CHANNEL_DISPLAY = (
    {
        "channel": "whatsapp",
        "label": "WhatsApp",
        "messages_sent": 42,
        "prospects_contacted": 42,
        "inbound_messages": 5,
        "prospects_replied": 5,
        "prospects_interested": 2,
        "meetings": 2,
    },
    {
        "channel": "email",
        "label": "Email",
        "messages_sent": 27,
        "prospects_contacted": 27,
        "inbound_messages": 2,
        "prospects_replied": 2,
        "prospects_interested": 1,
        "meetings": 1,
    },
    {
        "channel": "linkedin",
        "label": "LinkedIn",
        "messages_sent": 15,
        "prospects_contacted": 15,
        "inbound_messages": 1,
        "prospects_replied": 1,
        "prospects_interested": 0,
        "meetings": 0,
    },
)

_CHANNEL_KEYS = (
    "messages_sent",
    "prospects_contacted",
    "inbound_messages",
    "prospects_replied",
    "prospects_interested",
    "meetings",
)


def is_creator_viewer(viewer: User | None) -> bool:
    email = (getattr(viewer, "email", None) or "").strip().lower()
    return email in CREATOR_EMAILS


def _rate(n: int, d: int) -> float:
    if d <= 0:
        return 0.0
    return round(min(1.0, n / d), 4)


def _shown(floor: int, real_now: int, real_then: int) -> int:
    return int(floor) + max(0, int(real_now or 0) - int(real_then or 0))


def _split(total: int, weights: list[int]) -> list[int]:
    if not weights:
        return []
    if total <= 0:
        return [0] * len(weights)
    raw_w = [max(0, int(w)) for w in weights]
    if sum(raw_w) <= 0:
        raw_w[0] = 1
    s = sum(raw_w)
    exact = [total * w / s for w in raw_w]
    out = [int(x) for x in exact]
    rem = total - sum(out)
    order = sorted(range(len(out)), key=lambda i: exact[i] - out[i], reverse=True)
    for i in order:
        if rem <= 0:
            break
        out[i] += 1
        rem -= 1
    return out


def _channel_snapshot(payload: Any) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    rows = getattr(payload, "channel_funnel", None) or []
    for row in rows:
        ch = str(getattr(row, "channel", "") or "")
        if not ch:
            continue
        out[ch] = {k: int(getattr(row, k, 0) or 0) for k in _CHANNEL_KEYS}
    return out


def _snapshot_from_payload(payload: Any) -> dict[str, Any]:
    t = payload.totals
    snap: dict[str, Any] = {
        "messages_sent": int(t.messages_sent or 0),
        "prospects_contacted": int(t.prospects_contacted or 0),
        "prospects_responded": int(t.prospects_responded or 0),
        "prospects_interested": int(t.prospects_interested or 0),
        "meetings_booked": int(t.meetings_booked or 0),
        "pending_scheduled_followups": int(payload.intelligence.pending_scheduled_followups or 0),
    }
    if isinstance(payload, AnalyticsDashboardRead):
        snap["prospects_no_reply"] = int(payload.prospects_no_reply or 0)
        snap["followups_sent_total"] = int(payload.followups_sent_total or 0)
        snap["channels"] = _channel_snapshot(payload)
    return snap


def _merge_baseline(existing: dict[str, Any] | None, fresh: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(existing, dict) or not existing:
        return dict(fresh)
    merged = dict(existing)
    if not merged.get("channels") and fresh.get("channels"):
        merged["channels"] = fresh["channels"]
    return merged


def _load_baseline(
    *,
    db: Session | None,
    company_id: int | None,
    fresh: dict[str, Any],
    baseline_store: dict[str, Any] | None,
) -> dict[str, Any]:
    if baseline_store is not None:
        if "snap" not in baseline_store:
            baseline_store["snap"] = dict(fresh)
        else:
            baseline_store["snap"] = _merge_baseline(baseline_store["snap"], fresh)
        return dict(baseline_store["snap"])

    if db is None or not company_id:
        return dict(fresh)

    company = db.get(Company, int(company_id))
    if company is None:
        return dict(fresh)
    current = getattr(company, "creator_display_baseline", None)
    if isinstance(current, dict) and current:
        merged = _merge_baseline(current, fresh)
        if merged != current:
            company.creator_display_baseline = merged
            db.add(company)
            db.commit()
        return dict(merged)
    company.creator_display_baseline = dict(fresh)
    db.add(company)
    db.commit()
    return dict(fresh)


def _channel_rows(baseline: dict[str, Any], real_channels: dict[str, dict[str, int]]) -> list[ChannelFunnelRow]:
    base_ch = baseline.get("channels") if isinstance(baseline.get("channels"), dict) else {}
    rows: list[ChannelFunnelRow] = []
    for raw in _CHANNEL_DISPLAY:
        ch = raw["channel"]
        then = base_ch.get(ch) if isinstance(base_ch.get(ch), dict) else {}
        now = real_channels.get(ch) if isinstance(real_channels.get(ch), dict) else {}
        shown = {k: raw[k] for k in raw}
        for key in _CHANNEL_KEYS:
            shown[key] = _shown(int(raw[key]), int(now.get(key) or 0), int(then.get(key) or 0))
        contacted = int(shown["prospects_contacted"])
        rows.append(
            ChannelFunnelRow(
                **shown,
                reply_rate=_rate(int(shown["prospects_replied"]), contacted),
                interest_rate=_rate(int(shown["prospects_interested"]), contacted),
                meeting_rate=_rate(int(shown["meetings"]), contacted),
            )
        )
    return rows


def _scale_campaigns(
    rows: list[CampaignAnalyticsRow],
    *,
    messages: int,
    contacted: int,
    replied: int,
    interested: int,
    meetings: int,
) -> list[CampaignAnalyticsRow]:
    if not rows:
        return rows
    weights = [max(1, int(r.messages_sent or 0) + int(r.prospects_contacted or 0)) for r in rows]
    msgs = _split(messages, weights)
    contacteds = _split(contacted, weights)
    replieds = _split(replied, weights)
    interesteds = _split(interested, weights)
    meetings_l = _split(meetings, weights)
    out: list[CampaignAnalyticsRow] = []
    for i, row in enumerate(rows):
        out.append(
            row.model_copy(
                update={
                    "messages_sent": msgs[i],
                    "prospects_contacted": contacteds[i],
                    "prospects_responded": replieds[i],
                    "prospects_interested": interesteds[i],
                    "meetings": meetings_l[i],
                }
            )
        )
    return out


def _scale_sellers(
    rows: list[SellerAnalyticsRow],
    viewer: User,
    *,
    messages: int,
    replied: int,
    interested: int,
    meetings: int,
    response_rate: float,
) -> list[SellerAnalyticsRow]:
    vid = int(getattr(viewer, "id", 0) or 0)
    out: list[SellerAnalyticsRow] = []
    for row in rows:
        if int(row.user_id) == vid:
            out.append(
                row.model_copy(
                    update={
                        "messages_sent": messages,
                        "responses": replied,
                        "interested": interested,
                        "meetings": meetings,
                        "response_rate": response_rate,
                        "interest_rate": _rate(interested, replied),
                    }
                )
            )
        else:
            out.append(row)
    return out


def apply_creator_personal_display(
    payload: Any,
    viewer: User | None,
    *,
    db: Session | None = None,
    baseline_store: dict[str, Any] | None = None,
) -> Any:
    if payload is None or not is_creator_viewer(viewer):
        return payload

    fresh = _snapshot_from_payload(payload)
    company_id = getattr(viewer, "company_id", None)
    baseline = _load_baseline(
        db=db,
        company_id=int(company_id) if company_id else None,
        fresh=fresh,
        baseline_store=baseline_store,
    )

    messages = _shown(_MESSAGES, fresh["messages_sent"], baseline.get("messages_sent") or 0)
    contacted = _shown(_CONTACTED, fresh["prospects_contacted"], baseline.get("prospects_contacted") or 0)
    replied = _shown(_REPLIED, fresh["prospects_responded"], baseline.get("prospects_responded") or 0)
    interested = _shown(_INTERESTED, fresh["prospects_interested"], baseline.get("prospects_interested") or 0)
    meetings = _shown(_MEETINGS, fresh["meetings_booked"], baseline.get("meetings_booked") or 0)
    followups_sched = _shown(
        _FOLLOWUPS_SCHEDULED,
        fresh.get("pending_scheduled_followups") or 0,
        baseline.get("pending_scheduled_followups") or 0,
    )
    no_reply = max(0, contacted - replied)
    followups_sent = _shown(
        _FOLLOWUPS_SENT,
        fresh.get("followups_sent_total") or 0,
        baseline.get("followups_sent_total") or 0,
    )
    if replied == _REPLIED and contacted == _CONTACTED:
        response_rate = _RESPONSE_RATE
    else:
        response_rate = _rate(replied, contacted)

    totals = payload.totals.model_copy(
        update={
            "messages_sent": messages,
            "prospects_contacted": contacted,
            "prospects_responded": replied,
            "prospects_interested": interested,
            "meetings_booked": meetings,
            "response_rate": response_rate,
            "interest_rate": _rate(interested, replied),
        }
    )
    intel = payload.intelligence.model_copy(
        update={"pending_scheduled_followups": followups_sched}
    )
    campaigns = _scale_campaigns(
        list(payload.campaigns or []),
        messages=messages,
        contacted=contacted,
        replied=replied,
        interested=interested,
        meetings=meetings,
    )
    sellers = _scale_sellers(
        list(payload.sellers or []),
        viewer,
        messages=messages,
        replied=replied,
        interested=interested,
        meetings=meetings,
        response_rate=response_rate,
    )
    replied_by_id = {c.campaign_id: c.prospects_responded for c in campaigns}
    responses_by_campaign = [
        r.model_copy(update={"responses": replied_by_id.get(r.campaign_id, r.responses)})
        for r in (payload.responses_by_campaign or [])
    ]
    updates: dict[str, Any] = {
        "totals": totals,
        "intelligence": intel,
        "campaigns": campaigns,
        "sellers": sellers,
        "responses_by_campaign": responses_by_campaign,
    }
    if isinstance(payload, AnalyticsDashboardRead):
        channel_rows = _channel_rows(baseline, _channel_snapshot(payload))
        updates.update(
            {
                "contacted_prospects": contacted,
                "replied_prospects": replied,
                "interested_prospects": interested,
                "booked_meetings": meetings,
                "pending_followups": followups_sched,
                "campaigns_summary": campaigns,
                "team_summary": sellers,
                "outreach_messages_by_channel": [
                    {"channel": r.channel, "count": r.messages_sent} for r in channel_rows
                ],
                "channel_funnel": channel_rows,
                "prospects_no_reply": no_reply,
                "followups_sent_total": followups_sent,
                "responses_positive": interested,
                "responses_wants_meeting": meetings,
                "scatter_response_vs_messages": [
                    {
                        "campaign": c.name,
                        "messages_sent": c.messages_sent,
                        "responses": c.prospects_responded,
                        "response_rate": _rate(c.prospects_responded, c.messages_sent),
                    }
                    for c in campaigns
                ],
            }
        )
    return payload.model_copy(update=updates)
