import sqlite3, json
c=sqlite3.connect("/app/data/nexus_sales.db"); c.row_factory=sqlite3.Row
cur=c.cursor()
# recent explorar usage / cache for company 4
tables=[r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE '%explorar%'").fetchall()]
print("tables", tables)
for t in tables:
    cols=[x[1] for x in cur.execute(f"PRAGMA table_info({t})").fetchall()]
    print(t, cols[:20])
    try:
        rows=cur.execute(f"SELECT * FROM {t} WHERE company_id=4 ORDER BY id DESC LIMIT 5").fetchall()
        for r in rows:
            d=dict(r)
            for k,v in list(d.items()):
                if isinstance(v,str) and len(v)>180: d[k]=v[:180]+"..."
            print(" ", d)
    except Exception as e:
        print(" err", t, e)
