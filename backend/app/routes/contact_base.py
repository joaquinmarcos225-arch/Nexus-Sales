"""Base propia de contactos (nexus_contact_cache): ver y exportar. Solo equipo Nexus."""

from __future__ import annotations

import csv
import io
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user
from app.database.session import get_db
from app.models.nexus_contact_cache import NexusContactCache, NexusContactDelivery
from app.models.user import User
from app.services.support import is_nexus_support_ops

router = APIRouter(tags=["contact-base"])

_FIELDS = (
    "full_name",
    "role",
    "company_name",
    "company_domain",
    "country",
    "industry",
    "email",
    "phone",
    "whatsapp",
    "linkedin_url",
    "source_provider",
    "created_at",
    "updated_at",
)

_CSV_HEADERS = (
    "Nombre",
    "Cargo",
    "Empresa",
    "Dominio",
    "País",
    "Industria",
    "Email",
    "Teléfono",
    "WhatsApp",
    "LinkedIn",
    "Fuente",
    "Guardado",
    "Actualizado",
)


def _require_ops(user: User) -> None:
    if not is_nexus_support_ops(user):
        raise HTTPException(status_code=403, detail="Solo el equipo Nexus puede ver la base de contactos.")


def _filtered(q: str | None, with_email: bool, with_phone: bool):
    stmt = select(NexusContactCache)
    text = (q or "").strip()
    if text:
        like = f"%{text.lower()}%"
        stmt = stmt.where(
            or_(
                func.lower(NexusContactCache.full_name).like(like),
                func.lower(func.coalesce(NexusContactCache.company_name, "")).like(like),
                func.lower(func.coalesce(NexusContactCache.role, "")).like(like),
                func.lower(func.coalesce(NexusContactCache.email, "")).like(like),
                func.lower(func.coalesce(NexusContactCache.company_domain, "")).like(like),
            )
        )
    if with_email:
        stmt = stmt.where(func.coalesce(NexusContactCache.email, "") != "")
    if with_phone:
        stmt = stmt.where(
            or_(
                func.coalesce(NexusContactCache.phone, "") != "",
                func.coalesce(NexusContactCache.whatsapp, "") != "",
            )
        )
    return stmt


def _value(row: NexusContactCache, field: str):
    v = getattr(row, field)
    if isinstance(v, datetime):
        return v.isoformat()
    return v


def _count_if(cond):
    return func.sum(case((cond, 1), else_=0))


@router.get("/ops/contact-base")
def list_contact_base(
    q: str | None = Query(default=None, max_length=200),
    with_email: bool = False,
    with_phone: bool = False,
    page: int = Query(default=1, ge=1, le=100_000),
    page_size: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    _require_ops(user)
    stmt = _filtered(q, with_email, with_phone)
    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = db.scalars(
        stmt.order_by(NexusContactCache.id.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    delivered = {
        cid: n
        for cid, n in db.execute(
            select(NexusContactDelivery.contact_cache_id, func.count())
            .where(NexusContactDelivery.contact_cache_id.in_([r.id for r in rows] or [0]))
            .group_by(NexusContactDelivery.contact_cache_id)
        ).all()
    }
    summary = db.execute(
        select(
            func.count(),
            _count_if(func.coalesce(NexusContactCache.email, "") != ""),
            _count_if(
                or_(
                    func.coalesce(NexusContactCache.phone, "") != "",
                    func.coalesce(NexusContactCache.whatsapp, "") != "",
                )
            ),
            _count_if(func.coalesce(NexusContactCache.linkedin_url, "") != ""),
        ).select_from(NexusContactCache)
    ).one()
    return {
        "page": page,
        "page_size": page_size,
        "total": total,
        "summary": {
            "contacts": int(summary[0] or 0),
            "with_email": int(summary[1] or 0),
            "with_phone": int(summary[2] or 0),
            "with_linkedin": int(summary[3] or 0),
        },
        "results": [
            {"id": r.id, **{f: _value(r, f) for f in _FIELDS}, "campaigns": int(delivered.get(r.id, 0))}
            for r in rows
        ],
    }


@router.get("/ops/contact-base/export.csv")
def export_contact_base(
    q: str | None = Query(default=None, max_length=200),
    with_email: bool = False,
    with_phone: bool = False,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    _require_ops(user)
    stmt = _filtered(q, with_email, with_phone).order_by(NexusContactCache.id.desc())

    # BOM + ";" para que Excel en español lo abra con acentos y columnas bien separadas.
    buf = io.StringIO()
    buf.write("\ufeff")
    writer = csv.writer(buf, delimiter=";")
    writer.writerow(_CSV_HEADERS)
    for row in db.scalars(stmt):
        writer.writerow(["" if _value(row, f) is None else _value(row, f) for f in _FIELDS])

    stamp = datetime.now().strftime("%Y-%m-%d")
    return Response(
        content=buf.getvalue().encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="nexus-contactos-{stamp}.csv"'},
    )
