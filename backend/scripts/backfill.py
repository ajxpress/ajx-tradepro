from app.core.database import SessionLocal
from app.models.product import Product
from app.models.branch import Branch

db = SessionLocal()
first_branch = db.query(Branch).first()
if first_branch:
    print(f"Assigning existing products to: {first_branch.name}")
    db.query(Product).filter(Product.branch_id == None).update({'branch_id': first_branch.id})
    db.commit()
    print("Done!")
else:
    print("No branches found!")
db.close()