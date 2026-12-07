"""E: cache más agresivo — nombre+empresa y preferir móviles en WA."""

from __future__ import annotations

from types import SimpleNamespace

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.base import Base
from app.models.nexus_contact_cache import NexusContactCache
from app.services.nexus_contact_cache import (
    hydrate_prospect_from_cache,
    lookup_contact_by_name_company,
)


def _session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def test_lookup_and_hydrate_by_name_company():
    db = _session()
    db.add(
        NexusContactCache(
            full_name="Ana Pérez",
            company_name="Acme Latam",
            email="ana@acme.com",
            whatsapp="+5491112345678",
            phone="+5491112345678",
        )
    )
    db.commit()

    hit, reason = lookup_contact_by_name_company(
        db, full_name="Ana Pérez", company_name="Acme Latam SA"
    )
    assert reason is None
    assert hit is not None
    assert hit.email == "ana@acme.com"

    prospect = SimpleNamespace(
        name="Ana Pérez",
        company_name="Acme Latam",
        email=None,
        linkedin_url=None,
        phone=None,
        whatsapp=None,
        source_provider=None,
        source_external_id=None,
    )
    filled = hydrate_prospect_from_cache(db, prospect, missing={"email", "phone"})
    assert filled.get("email") == "ana@acme.com"
    assert filled.get("phone") == "+5491112345678"
    assert prospect.email == "ana@acme.com"
