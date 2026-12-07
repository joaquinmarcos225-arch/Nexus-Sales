from app.services.lead_sourcing import b2c_person_search as b2c


def test_spanish_region_aliases():
    assert b2c._location_queries("Latinoamérica") == b2c._location_queries("LATAM")
    assert b2c._location_queries("Cono Sur") == ["Argentina", "Chile", "Uruguay", "Paraguay"]
    assert "Brazil" not in b2c._location_queries("Sudamérica")
    assert "Brasil" not in b2c._location_queries("LATAM")


def test_multiple_regions_union():
    assert b2c._location_queries("Argentina, Chile") == ["Argentina", "Chile"]
    assert b2c._location_queries("España y Portugal") == ["Spain", "Portugal"]
    assert b2c._location_queries("Argentina, Cono Sur") == ["Argentina", "Chile", "Uruguay", "Paraguay"]


def test_latam_minus_brasil_is_single_region():
    assert b2c._location_queries("LatAm - Brasil") == b2c._location_queries("LATAM")
    assert b2c._location_queries("LATAM (sin Brasil)") == b2c._location_queries("LATAM")
    assert "Brazil" not in b2c._location_queries("LATAM (sin Brasil)")


def test_free_text_passthrough():
    assert b2c._location_queries("Buenos Aires") == ["Buenos Aires"]


def test_resolve_falls_back_to_country_list_when_suggestions_empty(monkeypatch):
    monkeypatch.setattr(b2c, "suggest_locations", lambda q, limit=8: [])
    out = b2c.resolve_canonical_locations("LATAM (sin Brasil)", max_locations=6)
    assert out == ["Argentina", "Mexico", "Colombia", "Chile", "Peru", "Uruguay"]
    assert "LATAM (sin Brasil)" not in out
    assert "Brazil" not in out


def test_multi_country_takes_one_suggestion_each(monkeypatch):
    def fake_suggest(query, limit=8):
        return [query, f"{query} City", f"{query} Province", f"{query} North"][:limit]

    monkeypatch.setattr(b2c, "suggest_locations", fake_suggest)
    out = b2c.resolve_canonical_locations("LATAM", max_locations=6)
    assert out == ["Argentina", "Mexico", "Colombia", "Chile", "Peru", "Uruguay"]
