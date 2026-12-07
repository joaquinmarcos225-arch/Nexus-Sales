from app.core.security import hash_password
import sqlite3

DB = "/app/data/nexus_sales.db"
EMAIL = "mia.alvarez@humand.co"
PASSWORD = "HumandMia2026!"
pwd_hash = hash_password(PASSWORD)
c = sqlite3.connect(DB)
c.row_factory = sqlite3.Row
cur = c.cursor()

# Free email if on another row
for r in cur.execute(
    "SELECT id, email, company_id FROM users WHERE lower(email) = lower(?)",
    (EMAIL,),
):
    if int(r["id"]) != 10:
        cur.execute(
            "UPDATE users SET email = ?, is_active = 0 WHERE id = ?",
            (f"eliminado+{r['id']}+humand.co", int(r["id"])),
        )

cur.execute(
    """
    UPDATE users
    SET email = ?,
        password_hash = ?,
        is_active = 1
    WHERE id = 10 AND company_id = 4
    """,
    (EMAIL, pwd_hash),
)
c.commit()
print("rowcount", cur.rowcount)
print(dict(cur.execute(
    "SELECT id, email, company_id, name, role, is_active FROM users WHERE id = 10"
).fetchone()))
print("LOGIN_EMAIL", EMAIL)
print("LOGIN_PASSWORD", PASSWORD)
