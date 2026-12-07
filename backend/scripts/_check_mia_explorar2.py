import sqlite3, json
c=sqlite3.connect("/app/data/nexus_sales.db"); c.row_factory=sqlite3.Row
cur=c.cursor()
u=cur.execute("SELECT * FROM explorar_usage WHERE company_id=4").fetchone()
print("usage", dict(u) if u else None)
rows=cur.execute("SELECT cache_key, created_at, length(payload_json) AS n, substr(payload_json,1,500) AS head FROM explorar_search_cache WHERE company_id=4 ORDER BY created_at DESC LIMIT 8").fetchall()
print("cache_n", len(rows))
for r in rows:
    print("---", r["created_at"], "len", r["n"])
    try:
        p=json.loads(cur.execute("SELECT payload_json FROM explorar_search_cache WHERE cache_key=?", (r["cache_key"],)).fetchone()[0])
        results=p.get("results") or p.get("people") or p.get("hits") or []
        print(" keys", list(p.keys())[:20], "results", len(results) if isinstance(results,list) else type(results))
        # try extract filters echo
        for k in ("filters","query","total","total_pages","error","detail"):
            if k in p: print(" ", k, str(p[k])[:300])
    except Exception as e:
        print(" parse", e, r["head"][:200])
