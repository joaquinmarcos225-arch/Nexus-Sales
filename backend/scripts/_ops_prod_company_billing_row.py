from sqlalchemy import select
from app.database.session import SessionLocal
from app.models.company import Company

db = SessionLocal()
for co in db.scalars(select(Company).order_by(Company.id)).all():
    print(
        co.id,
        repr(co.name[:22]),
        "plan",
        co.plan,
        "status",
        co.billing_status,
        "provider",
        co.billing_provider,
    )
db.close()