import sqlite3
c=sqlite3.connect("/app/data/nexus_sales.db"); c.row_factory=sqlite3.Row
print("prospects4", c.execute("SELECT count(*) FROM prospects WHERE company_id=4").fetchone()[0])
print("campaigns4", [dict(r) for r in c.execute("SELECT id,name FROM campaigns WHERE company_id=4").fetchall()])
print("usage", dict(c.execute("SELECT * FROM explorar_usage WHERE company_id=4").fetchone() or {}))
