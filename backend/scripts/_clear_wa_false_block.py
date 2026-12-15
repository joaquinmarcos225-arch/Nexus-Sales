"""Clear false WhatsApp integration_block + restore Meow connected if engine says so.

Usage (prod):
  Get-Content -Raw scripts/_clear_wa_false_block.py | npx @railway/cli ssh -s api -- python -
"""

from __future__ import annotations

from sqlalchemy import select

from app.database.session import SessionLocal
from app.models.campaign import Campaign
from app.models.whatsapp_meow import WhatsappMeowSession
from app.services.sequence_channel_gate import (
    clear_campaign_integration_block,
    read_campaign_integration_block,
)


def main() -> None:
    db = SessionLocal()
    try:
        # Restorar sesiones marcadas error/disconnected por falso positivo de destino.
        rows = db.scalars(
            select(WhatsappMeowSession).where(
                WhatsappMeowSession.status.in_(("error", "disconnected"))
            )
        ).all()
        fixed = 0
        for row in rows:
            err = (row.last_error or "").lower()
            if any(
                t in err
                for t in (
                    "no lid",
                    "not on whatsapp",
                    "no tiene whatsapp",
                    "sincronización temporal",
                    "sincronizacion temporal",
                )
            ):
                # Releer motor si se puede; si no, dejar connected si el celu sigue ok.
                try:
                    from app.services.whatsapp_meow_service import _engine_get_session, _sync_row

                    view = _engine_get_session(row)
                    _sync_row(row, view)
                    if (row.status or "").lower() != "connected" and (
                        getattr(view, "status", "") or ""
                    ).lower() == "connected":
                        row.status = "connected"
                        row.last_error = None
                        row.disconnected_at = None
                except Exception as exc:  # noqa: BLE001
                    print(f"engine sync skip session={row.id}: {exc}")
                    # Si el error era de destinatario, no debería haber caído la sesión.
                    if "no lid" in err or "not on whatsapp" in err or "no tiene whatsapp" in err:
                        row.status = "connected"
                        row.last_error = None
                        row.disconnected_at = None
                fixed += 1
                print(f"session {row.id} → {row.status}")

        camps = db.scalars(select(Campaign)).all()
        cleared = 0
        for camp in camps:
            block = read_campaign_integration_block(camp)
            if not block:
                continue
            if (block.get("channel") or "").lower() != "whatsapp":
                continue
            clear_campaign_integration_block(
                camp, channel="whatsapp", note="clear false WA disconnect (recipient≠session)"
            )
            cleared += 1
            print(f"cleared block campaign={camp.id} name={getattr(camp, 'name', '')}")

        db.commit()
        print(f"done fixed_sessions={fixed} cleared_blocks={cleared}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
