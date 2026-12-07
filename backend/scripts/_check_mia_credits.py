import sqlite3
c = sqlite3.connect("/app/data/nexus_sales.db")
c.row_factory = sqlite3.Row
cur = c.cursor()
print("company", dict(cur.execute("SELECT id,name FROM companies WHERE id=4").fetchone() or {}))
print("user10", dict(cur.execute("SELECT id,email,company_id,name,role FROM users WHERE id=10").fetchone() or {}))
for t in ("credit_wallets","credit_allocations","credit_ledger","company_credit_wallets","wallets"):
    try:
        cols = [r[1] for r in cur.execute(f"PRAGMA table_info({t})").fetchall()]
        if cols:
            print("table", t, cols)
    except Exception as e:
        pass
tables = [r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE '%credit%'").fetchall()]
print("credit_tables", tables)
