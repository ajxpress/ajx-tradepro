import os
import uuid
from typing import Generator

# --- Load .env BEFORE reading any env vars ---
from dotenv import load_dotenv
load_dotenv()

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

# Test DB — REQUIRES an explicit TEST_DATABASE_URL.
TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL", "")
assert TEST_DATABASE_URL, (
    "TEST_DATABASE_URL is not set. Add it to backend/.env pointing at a "
    "dedicated Neon test branch. Never point TEST_DATABASE_URL at your "
    "main/dev branch — the test suite DROPs the public schema."
)

# Extra safety net: refuse to run if the URL looks like the dev branch.
if TEST_DATABASE_URL == os.getenv("DATABASE_URL"):
    raise RuntimeError(
        "TEST_DATABASE_URL and DATABASE_URL are identical. Refusing to run "
        "because tests wipe the public schema. Use a separate Neon branch."
    )

from app.core.database import Base, get_db  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models.enums import BusinessType, Role  # noqa: E402
from app.models.organization import Organization  # noqa: E402
from app.models.user import User  # noqa: E402

engine = create_engine(TEST_DATABASE_URL, future=True)
TestingSessionLocal = sessionmaker(
    bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
)

# Patch app.core.database so middleware and services use the test DB
import app.core.database as _app_db
_app_db.SessionLocal = TestingSessionLocal
_app_db.engine = engine

# Patch SessionLocal globally so middleware sees the test DB
import app.core.database as app_db
app_db.SessionLocal = TestingSessionLocal
app_db.engine = engine

@pytest.fixture(scope="session", autouse=True)
def _schema():
    with engine.connect() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
        conn.commit()
    Base.metadata.create_all(bind=engine)
    yield
    with engine.connect() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
        conn.commit()

@pytest.fixture()
def db() -> Generator[Session, None, None]:
    s = TestingSessionLocal()
    try:
        yield s
    finally:
        s.close()

@pytest.fixture()
def client(db: Session):
    def _override():
        yield db
    app.dependency_overrides[get_db] = _override
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()

@pytest.fixture()
def two_orgs_with_owners(db: Session):
    def make(slug: str, email: str):
        org = Organization(
            name=slug.title(),
            slug=slug,
            business_type=BusinessType.WHOLESALE_RETAIL,
        )
        db.add(org)
        db.flush()
        owner = User(
            organization_id=org.id,
            email=email,
            full_name="Owner " + slug,
            role=Role.OWNER,
            password_hash=hash_password("Password123!"),
        )
        db.add(owner)
        db.flush()
        return org, owner

    a = make("alpha-" + uuid.uuid4().hex[:6], f"owner-{uuid.uuid4().hex[:6]}@alphastore.com")
    b = make("beta-" + uuid.uuid4().hex[:6], f"owner-{uuid.uuid4().hex[:6]}@betastore.com")
    db.commit()
    return a, b