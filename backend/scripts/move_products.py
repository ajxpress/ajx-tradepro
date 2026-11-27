from app.core.database import SessionLocal
from app.models.product import Product
from app.models.branch import Branch

db = SessionLocal()

# Find the two branches
main_branch = db.query(Branch).filter(Branch.name == "Main Branch").first()
main_shop = db.query(Branch).filter(Branch.name == "Main Shop").first()

if main_branch and main_shop:
    print(f"Moving products from '{main_branch.name}' to '{main_shop.name}'...")
    
    # Update all products currently in Main Branch to Main Shop
    updated_count = db.query(Product).filter(Product.branch_id == main_branch.id).update(
        {'branch_id': main_shop.id}
    )
    db.commit()
    
    print(f"Successfully moved {updated_count} products to '{main_shop.name}'.")
else:
    print("Could not find one or both branches. Check the branch names.")

db.close()