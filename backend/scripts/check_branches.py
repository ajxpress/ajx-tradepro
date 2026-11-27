# backend/scripts/check_branches.py
from app.core.database import SessionLocal
from app.models.product import Product
from app.models.branch import Branch
from app.models.user import User

db = SessionLocal()

print("--- BRANCHES ---")
branches = db.query(Branch).all()
for b in branches:
    print(f"Branch ID: {b.id} | Name: {b.name}")

print("\n--- USERS ---")
users = db.query(User).all()
for u in users:
    print(f"User: {u.email} | Role: {u.role} | Active Branch ID: {u.branch_id}")

print("\n--- PRODUCTS ---")
products = db.query(Product).all()
for p in products:
    print(f"Product: {p.name} | SKU: {p.sku} | Branch ID: {p.branch_id}")

db.close()