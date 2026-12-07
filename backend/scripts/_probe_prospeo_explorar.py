from app.services.lead_sourcing.providers.prospeo_mvp import _PROSPEO_SEARCH_PERSON, _post_json_result
filters={
  "person_job_title":{"include":["Head of Sales","Sales Manager","Director of Sales"],"match_mode":"CONTAINS"},
  "person_location_search":{"include":["Argentina"]},
  "company_industry":{"include":["Software Development","Technology, Information and Internet","IT Services and IT Consulting"]},
  "person_seniority":{"include":["Head","Director","Manager"]},
}
try:
  r=_post_json_result(_PROSPEO_SEARCH_PERSON,{"page":1,"filters":filters})
  p=r.payload or {}
  pag=p.get("pagination") or {}
  results=p.get("results") or []
  print("ok", "n", len(results), "total", pag.get("total_count"), "pages", pag.get("total_page"))
except Exception as e:
  print("ERR", type(e).__name__, e)
  print(getattr(e,"error_code",None), getattr(e,"status_code",None), getattr(e,"payload",None))
