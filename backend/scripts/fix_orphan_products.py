from app.core.database import SessionLocal
from app.models.product import Product
from app.models.branch import Branch

db = SessionLocal()
main_branch = db.query(Branch).first()

if main_branch:
    print(f"Targeting Branch: {main_branch.name}")
    
    # 1. Fix Products with NULL branch_id
    orphan_products = db.query(Product).filter(Product.branch_id == None).all()
    for p in orphan_products:
        p.branch_id = main_branch.id
    db.commit()
    print(f"Fixed {len(orphan_products)} products missing a branch.")
    
else:
    print("No branches found!")
db.close()