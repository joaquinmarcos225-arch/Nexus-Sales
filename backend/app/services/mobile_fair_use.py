"""Uso razonable de WhatsApp: celulares pagados vs secuencias iniciadas en el mes."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.explorar import CompanyMobileUsage
from app.models.prospect import Prospect


def fair_use_ratio() -> float:
    try:
        return max(0.05, min(1.0, float(os.getenv("NEXUS_WA_FAIR_USE_RATIO", "0.5"))))
    except ValueError:
        return 0.5


def _month(now: datetime | None = None) -> str:
    return (now or datetime.now(timezone.utc)).strftime("%Y-%m")


def _month_start(month: str) -> datetime:
    y, m = month.split("-")
    return datetime(int(y), int(m), 1, tzinfo=timezone.utc)


def record_mobile_paid(db: Session, company_id: int, *, now: datetime | None = None) -> None:
    month = _month(now)
    row = db.get(CompanyMobileUsage, (company_id, month))
    if row is None:
        row = CompanyMobileUsage(company_id=company_id, month=month, paid_count=0)
        db.add(row)
    row.paid_count = int(row.paid_count or 0) + 1
    db.flush()


def mobile_usage_status(db: Session, company_id: int, *, now: datetime | None = None) -> dict[str, Any]:
    month = _month(now)
    row = db.get(CompanyMobileUsage, (company_id, month))
    paid = int(row.paid_count) if row is not None else 0
    started = int(
        db.scalar(
            select(func.count(Prospect.id)).where(
                Prospect.company_id == company_id,
                Prospect.sequence_started_at >= _month_start(month),
            )
        )
        or 0
    )
    ratio = fair_use_ratio()
    share = (paid / started) if started else 0.0
    return {
        "month": month,
        "mobile_paid": paid,
        "sequences_started": started,
        "share": round(share, 3),
        "fair_use_ratio": ratio,
        "over_fair_use": started >= 20 and share > ratio,
    }
