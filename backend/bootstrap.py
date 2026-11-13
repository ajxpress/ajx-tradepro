import uuid
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.organization import Organization
from app.models.user import User
from app.models.enums import BusinessType, Role

def create_super_admin():
    db = SessionLocal()
    try:
        # Check if platform org exists
        org = db.query(Organization).filter(Organization.slug == "platform").first()
        if not org:
            print("Creating Platform Organization...")
            org = Organization(
                name="AJX Platform",
                slug="platform",
                business_type=BusinessType.GENERAL_RETAIL
            )
            db.add(org)
            db.flush()

        # Check if admin user exists
        admin = db.query(User).filter(User.email == "angelo@gmail.com").first()
        if not admin:
            print("Creating Super Admin User...")
            admin = User(
                organization_id=org.id,
                email="angelo@gmail.com",
                full_name="Platform Admin",
                password_hash=hash_password("tradepro123"),
                role=Role.SUPER_ADMIN,
                is_platform_admin=True,
                is_active=True
            )
            db.add(admin)
        else:
            print("Super Admin already exists.")

        db.commit()
        print("✅ Bootstrap complete!")
        print("Email: angelo@gmail.com")
        print("Password: tradepro123")
    except Exception as e:
        db.rollback()
        print(f"❌ Error: {e}")
    finally:
        db.close()

if __name__ == "__main__":
    create_super_admin()