"""Conteo de prospectos por campaña — cupo de prospecciones."""

from __future__ import annotations

from sqlalchemy import event, func, inspect, select
from sqlalchemy.orm import Session

from app.models.campaign import Campaign
from app.models.prospect import Prospect


@event.listens_for(Session, "before_flush")
def _keep_found_total_before_removal(session: Session, _ctx, _instances) -> None:
    """Antes de borrar o mover un prospecto, fijar el histórico de su campaña.

    Así borrar/mover gente ya trabajada no libera su lugar (ni devuelve el crédito).
    """
    campaign_ids: set[int] = set()
    for obj in session.deleted:
        if isinstance(obj, Prospect) and obj.campaign_id:
            campaign_ids.add(int(obj.campaign_id))
    for obj in session.dirty:
        if isinstance(obj, Prospect):
            hist = inspect(obj).attrs.campaign_id.history
            campaign_ids.update(int(x) for x in (hist.deleted or ()) if x)
    if not campaign_ids:
        return
    with session.no_autoflush:
        for cid in campaign_ids:
            camp = session.get(Campaign, cid)
            if camp is None or camp in session.deleted:
                continue
            live = count_campaign_prospects(session, cid)
            if live > int(camp.prospects_found_total or 0):
                camp.prospects_found_total = live


def count_campaign_prospects(session: Session, campaign_id: int) -> int:
    return int(
        session.scalar(
            select(func.count()).select_from(Prospect).where(Prospect.campaign_id == campaign_id)
        )
        or 0
    )


def get_campaign_prospects_found_total(
    session: Session,
    campaign_id: int,
    *,
    campaign: Campaign | None = None,
) -> int:
    """Total histórico de encontrados (persistido; backfill lazy con el conteo vivo)."""
    row = campaign if campaign is not None else session.get(Campaign, int(campaign_id))
    if row is None:
        return 0
    stored = max(0, int(getattr(row, "prospects_found_total", 0) or 0))
    live = count_campaign_prospects(session, int(campaign_id))
    found = max(stored, live)
    if found > stored:
        row.prospects_found_total = found
        session.flush()
    return found


def record_campaign_prospect_found(
    session: Session,
    campaign: Campaign,
    *,
    count: int = 1,
) -> None:
    """Incrementa el acumulado de encontrados (llamar tras insertar prospecto nuevo)."""
    n = max(0, int(count))
    if n <= 0:
        return
    stored = max(0, int(getattr(campaign, "prospects_found_total", 0) or 0))
    live = count_campaign_prospects(session, int(campaign.id))
    baseline = max(stored, live - n)
    campaign.prospects_found_total = baseline + n
    session.flush()


def campaign_prospect_slots_remaining(session: Session, campaign: Campaign) -> int:
    found = get_campaign_prospects_found_total(session, int(campaign.id), campaign=campaign)
    return max(0, int(campaign.prospect_count) - found)
