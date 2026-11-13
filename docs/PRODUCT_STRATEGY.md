# 🏗️ AJX TRADEPRO — Complete Project Blueprint

This is the single source of truth for the AJX TRADEPRO project. It tracks the 8-phase build plan, architecture decisions, and current status.

---

## 📊 Current Project Status

**Backend: 100% COMPLETE (Phases 1A → 8)**
**Frontend: Not Started**

| Phase | Deliverable | Status |
|---|---|---|
| 1A | Platform Foundation (Auth, Multi-tenant, Orgs, Branches, Users) | ✅ Complete |
| 1B | Retail Domain Schema (30 tables) | ✅ Complete |
| 1C | Stock & Costing Services + Tests | ✅ Complete |
| 2 | Product & Catalog API | ✅ Complete |
| 3 | Purchases / GRN + Suppliers API | ✅ Complete |
| 4 | POS Rebuild (Cart, Checkout, Pay, Receipt) | ✅ Complete |
| 5 | Returns, Wastage, Transfers | ✅ Complete |
| 6 | Repairs & Warranty Module | ✅ Complete |
| 7 | Reports & Dashboards API | ✅ Complete |
| 8 | Subscription Billing & Middleware | ✅ Complete |

---

## 🧠 Core Architectural Rules (NON-NEGOTIABLE)

1. **Ledger First:** Every stock change writes to `inventory_movements` (append-only ledger) first, then updates `products.stock_quantity_base_units` cache — in ONE DB transaction. Never bypass the ledger.
2. **Precision:** All quantities = `Numeric(18, 6)`. All money = `Numeric(18, 2)`. All tax rates = `Numeric(6, 4)`. **NEVER use Float.**
3. **Locking:** Every money/stock endpoint must use DB transaction + row lock (`SELECT ... FOR UPDATE`) or optimistic lock via `products.version`.
4. **Order State Machine:** `DRAFT -> PENDING_PAYMENT -> PAID | PARTIALLY_PAID | CANCELLED -> REFUNDED | PARTIALLY_REFUNDED`. Order codes (`ORD-*`) generate at `PENDING_PAYMENT`.
5. **Idempotency:** Payment callbacks are idempotent via `idempotency_key`.
6. **Audit:** Every sensitive action writes to `audit_logs` (login, void, discount, refund, subscription unlock).
7. **Weighted Average:** Default cost method = `WEIGHTED_AVERAGE`. FIFO is a premium future toggle.
8. **Single Source:** The `StockService` is the **ONLY** class allowed to modify inventory.

---

## 📦 Complete Folder Structure (Backend)

```text
backend/
├── app/
│   ├── main.py
│   ├── core/
│   │   ├── config.py, database.py, security.py, exceptions.py
│   │   └── middleware/subscription_guard.py
│   ├── models/ (30 tables)
│   ├── schemas/ (per feature)
│   ├── api/v1/ (auth, orgs, branches, users, products, suppliers, purchases, pos, returns, transfers, repairs, warranty, reports, subscription)
│   ├── services/ (stock.py, costing.py, inventory_report.py, order_number.py, subscription.py)
│   └── jobs/ (reconcile_stock.py - TODO)
├── alembic/versions/
│   ├── 0001_initial.py
│   ├── 0002_retail_domain.py
│   └── 0003_subscription_invoices.py
├── tests/ (34 passing tests)
├── seed_demo.py
└── .env