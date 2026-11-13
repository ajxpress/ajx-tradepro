# AJX TRADEPRO
**Wholesale • Retail • Inventory • Accounting**  
*Every Product. Every Sale. Every Shilling.*

Multi-tenant SaaS POS for East African SMEs — wholesale shops, hardware stores,
electronics retailers, agrovets, and supermarkets.

## Status
- **Phase 1A** — Platform foundation ✅ (this repo state)
- **Phase 1B** — Retail domain models — next
- **Phase 1C** — Stock ledger engine — next
- **Phase 2–8** — Products UI, POS, purchases, returns, repairs, reports, billing

## Stack
Python 3.12 · FastAPI 0.115 · SQLAlchemy 2.0 · Pydantic 2 · Alembic 1.13 · Neon PostgreSQL

## Quick start
```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # fill DATABASE_URL and JWT_SECRET_KEY
alembic upgrade head
uvicorn app.main:app --reload
# → http://localhost:8000/health
# → http://localhost:8000/docs