"""Marca phone_source=prospeo_available en prospectos Prospeo sin número revelado.

Solo toca filas de campañas que usan WhatsApp (sabemos que el número existe
pero se revela lazy al toque WA).
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy import or_

from app.database.session import SessionLocal
from app.models.campaign import Campaign
from app.models.prospect import Prospect
from app.services.campaign_sequence_channels import campaign_requires_whatsapp


def main() -> None:
    db = SessionLocal()
    try:
        rows = (
            db.query(Prospect)
            .filter(
                or_(Prospect.phone.is_(None), Prospect.phone == ""),
                or_(Prospect.whatsapp.is_(None), Prospect.whatsapp == ""),
                or_(Prospect.phone_source.is_(None), Prospect.phone_source == ""),
                Prospect.source_provider.ilike("prospeo%"),
            )
            .all()
        )
        updated = 0
        skipped = 0
        for p in rows:
            camp = getattr(p, "campaign", None)
            if camp is None and getattr(p, "campaign_id", None):
                camp = db.get(Campaign, p.campaign_id)
            if not campaign_requires_whatsapp(camp):
                skipped += 1
                continue
            p.phone_source = "prospeo_available"
            updated += 1
        db.commit()
        print(f"updated={updated} skipped_no_wa={skipped} scanned={len(rows)}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
