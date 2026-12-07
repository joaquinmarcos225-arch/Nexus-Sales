from app.services.lead_sourcing.providers.prospeo_mvp import _PROSPEO_SEARCH_PERSON, _post_json_result

def try_filters(label, filters):
  try:
    r=_post_json_result(_PROSPEO_SEARCH_PERSON,{"page":1,"filters":filters})
    p=r.payload or {}
    pag=p.get("pagination") or {}
    results=p.get("results") or []
    print(label, "n", len(results), "total", pag.get("total_count"))
  except Exception as e:
    print(label, "ERR", getattr(e,"error_code",None), getattr(e,"status_code",None), str(e)[:200])

base={"person_job_title":{"include":["Sales"],"match_mode":"CONTAINS"}}
try_filters("no_loc", dict(base))
try_filters("AR", {**base, "person_location_search":{"include":["Argentina"]}})
try_filters("LATAM_sin", {**base, "person_location_search":{"include":["LATAM (sin Brasil)"]}})
try_filters("LATAM", {**base, "person_location_search":{"include":["LATAM"]}})
try_filters("Latin America", {**base, "person_location_search":{"include":["Latin America"]}})
