import sqlite3
c=sqlite3.connect("/app/data/nexus_sales.db"); c.row_factory=sqlite3.Row; cur=c.cursor()
w=cur.execute("SELECT * FROM credit_wallets WHERE company_id=4").fetchone()
print("wallet", dict(w) if w else None)
allocs=cur.execute("SELECT * FROM seller_credit_allocations WHERE company_id=4").fetchall()
print("allocs", [dict(a) for a in allocs])
led=cur.execute("SELECT id,kind,amount,note,user_id,created_at FROM credit_ledger WHERE company_id=4 ORDER BY id DESC LIMIT 15").fetchall()
print("ledger", [dict(x) for x in led])
