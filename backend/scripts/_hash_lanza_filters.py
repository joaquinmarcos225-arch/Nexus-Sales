from app.database.session import SessionLocal
from app.models.product import Product
from app.services.explorar_potential_customers import _product_hash, potential_customer_filters

db = SessionLocal()
try:
    p = db.get(Product, 4)
    p.potential_filters_hash = _product_hash(p)
    db.commit()
    print("hash", p.potential_filters_hash)
    print("location", potential_customer_filters(db, p).get("location"))
finally:
    db.close()
print("DONE")
