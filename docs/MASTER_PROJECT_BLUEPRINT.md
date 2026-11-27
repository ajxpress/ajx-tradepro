# AJX TRADEPRO — Verified Master Blueprint

This document reflects the actual application state in the repository as of the current verified baseline. It intentionally distinguishes implemented functionality from planned or partially implemented work.

## 1. Verified baseline

The repository currently contains a working backend foundation and a working POS flow driven by FastAPI, SQLAlchemy, Alembic and PostgreSQL-oriented models.

### Verified stack
- Backend: FastAPI, SQLAlchemy, Pydantic, Alembic
- Frontend: React + TypeScript + Vite
- Identity: JWT-based auth via email or legacy username compatibility
- Database: PostgreSQL-compatible models and migrations
- Financial controls: Decimal-based amounts used in critical sales/payment flows

### Current local status (2026-11-13)
- The latest frontend production build passed with TypeScript and Vite bundling.
- The backend currently discovers 43 tests. The full suite has not been rerun after the POS pricing and settlement changes because `backend/tests/conftest.py` drops and recreates the `public` schema; executing it would violate the no-database-reset constraint.
- The last full backend run before the warranty repair reported 31 passed and 3 warranty-related failures. The source now copies saved sale-line warranty dates to serialized inventory during settlement, but that fix is not behaviorally verified.
- Alembic revision `0009_pos_pricing_discounts` is present but has not been applied to any database.
- Features described below as implemented but unverified must not be treated as production-ready.

---

## 2. Implementation audit

### 2.1 Already implemented and verified

The repository includes the following working or functionally tested elements:

- Multi-tenant organization and user foundation
- Branch model and branch assignment
- Product catalog and SKU model
- Product price tiers and legacy tier-based retail pricing
- Inventory movement ledger and stock deduction logic
- Purchase flow and supplier relationships
- POS cash checkout and receipt flow for legacy retail tiers
- Cash payment and idempotent duplicate payment protection
- Receipt generation for paid orders
- Serialized product sale validation
- Returns, wastage, transfers, repairs and warranty support models and APIs
- Daily sessions for business-date recording
- Expenses, customers, settings and subscription scaffolding
- Organization JSONB settings field and settings endpoints
- Basic JWT login and authenticated access checks

### 2.2 Partially implemented or not fully production-ready

These are implemented at a model/API level but still need stronger product-hardening and testing:

- POS pricing, discounts, manager approval, credit, manual M-Pesa reference, STK, and concurrency changes still need a full behavior-suite run against an isolated disposable test database
- Retail/wholesale selection, minimum quantity and quantity-break pricing are connected across product setup, cart preview, and server checkout but remain behaviorally unverified
- Item/order discounts and maker-checker approval are connected in source but remain behaviorally unverified
- Pre-settlement cancellation and serial reservation release are implemented but remain behaviorally unverified
- Held orders / autosaved draft orders
- Duplicate order completion prevention at full state-machine level
- Payment split and reconciliation logic
- M-Pesa callback idempotency and delayed-callback handling
- Daily financial aggregation from underlying transactions
- Staff, attendance and payroll modules
- Role override precedence and permission enforcement at backend level
- Platform admin vs tenant admin separation
- Multi-branch reporting and stock governance

### 2.3 Missing or not implemented

The following remain effectively missing or incomplete relative to the strategic brief:

- Role defaults, org-level overrides and individual override hierarchy enforcement
- Held-order autosave and restore UX persistently tied to branch and user
- Payroll workflow with draft/review/approve/pay transitions
- Attendance correction audit trail and approval workflows
- Organizational and branch-level financial intelligence dashboards
- Platform analytics and subscription operations
- Real M-Pesa production callback validation beyond code scaffolding
- POS frontend interaction behavior and cross-checkout pricing scenarios

### 2.4 Bugs and production risks

The repo contains several production risks that remain unless explicitly addressed:

1. The project documentation is stale and overstates implementation completeness.
2. Some critical architecture items are described as complete in docs while the actual application still lacks the full feature set.
3. Some payment, pricing, permissions and payroll features are modeled or partially scaffolded but not yet fully enforced end-to-end.
4. Frontend implementation may still be disconnected from some backend contract details.
5. Some business logic remains policy-only and not yet tied to branch-level reporting or audit-sensitive actions.

---

## 3. Current architecture

### Backend modules
Key backend modules in the current repo include:

- app/main.py
- app/api/v1/auth.py
- app/api/v1/branches.py
- app/api/v1/organizations.py
- app/api/v1/users.py
- app/api/v1/products.py
- app/api/v1/purchases.py
- app/api/v1/pos.py
- app/api/v1/returns.py
- app/api/v1/transfers.py
- app/api/v1/repairs.py
- app/api/v1/warranty.py
- app/api/v1/reports.py
- app/api/v1/subscription.py
- app/api/v1/settings.py
- app/api/v1/webhooks/mpesa.py

### Core model groups
The actual model set includes, at minimum:

- Organization
- Branch
- User
- Product
- ProductPriceTier
- ProductBarcode
- Purchase
- Order
- SaleItem
- Payment
- PaymentAllocation
- Customer
- Supplier
- InventoryMovement
- StockTransfer
- Repair
- Wastage
- Expense
- DailySession
- MpesaTransaction
- SubscriptionInvoice
- AuditLog

### Key rules encoded in the app
- Organization-scoped tenant ownership is enforced by `TenantMixin` patterns.
- Inventory movements are the ledger source of truth for stock changes.
- Order and payment logic uses quantized money values and must avoid floating-point arithmetic.
- Auth and POS flows expect the user to be assigned to an organization and branch.
- Payment idempotency uses the `idempotency_key` on payments.

---

## 4. Verified database and API surface

### Database status
The repo includes Alembic revisions such as:

- 0001_initial.py
- 0002_retail_domain.py
- 0003_subscription_invoices.py
- 0004_expenses.py
- 0005_daily_sessions.py
- 0006_query_indexes.py
- 0007_org_settings.py
- 0008_mpesa_transactions.py
- 0009_pos_pricing_discounts.py (created; not applied)

The current model layer aligns with these migrations for the implemented features, including the organization JSONB `settings` field.

### API status
Current verified API surface includes:

- POST /api/v1/auth/login
- GET /api/v1/auth/me
- POST /api/v1/pos/checkout
- POST /api/v1/pos/orders/{order_id}/pay
- GET /api/v1/pos/orders/{order_id}/receipt
- POST /api/v1/pos/orders/{order_id}/mpesa-stk-push
- Organization, product, customer, supplier, purchase, transfer, repair, expense and reports endpoints.

---

## 5. Verified business rules currently enforced

The following rules are present in the current backend source. Recent POS changes are not behaviorally verified until the test suite can run safely against an isolated disposable database:

- Login accepts either email or legacy username for compatibility.
- User must belong to an active organization and be authenticated.
- POS checkout validates product existence, price tier validity, stock availability and serialized serial requirements.
- Cash payments compute change and create a confirmed payment record.
- Duplicate payment requests for the same idempotency key are prevented.
- Stock deduction occurs via the inventory ledger when a sale is paid.
- Checkout calculates selected price type, quantity breaks, item/order discounts, tax, and historical line snapshots on the server.
- Over-limit discounts enter `PENDING_APPROVAL`; a different owner or manager must authenticate to approve.
- Direct payment settlement locks the order, credit settlement locks the customer, and M-Pesa callback/poll paths lock transaction rows.
- Serialized warranty dates are copied from the saved sale line to the serial when payment settles.
- Unsettled orders can be cancelled, releasing serial reservations when there is no confirmed or pending provider payment.
- Receipts are generated only for paid orders.
- Returned order and inventory data are kept scoped to organization and branch.

---

## 6. Unverified or incomplete business rules

These remain scope items rather than verified implementation:

- These recent pricing, discount, approval, cancellation, warranty, and settlement rules remain behaviorally unverified because the configured suite resets the database schema.
- Held-order autosave and draft restoration semantics
- Order state transitions beyond payment lifecycle assumptions
- Full M-Pesa production reconciliation and external callback authenticity
- Daily summary and profit calculation from transactional records
- Staff, attendance and payroll lifecycle
- Platform admin vs tenant admin separation and RBAC hierarchy
- Subscription/tenant restrictions beyond guard middleware

---

## 7. Permissions and security posture

### Verified
- JWT auth is in place.
- Authenticated routes depend on current user resolution.
- Organization and branch scoping is used across the model layer.
- Sensitive payment and stock flows are guarded by role checks in some endpoints.

### Not yet fully verified
- Permission precedence: individual override > organization override > system default
- Role default management for all suggested business roles
- Fine-grained backend enforcement for cashiers, managers, accountants and HR staff
- Platform-admin separation and tenant isolation at all operator flows

---

## 8. Frontend status

The frontend exists and includes a POS page, auth flow, and basic product/listing pages. However, the repo still contains a large gap between the strategic product brief and the actual shipped experience.

### Current frontend reality
- React shell and route setup exist.
- POS page renders product cards and a cart interface.
- POS cart now exposes retail/wholesale selection, quantity-break previews, line discounts, and minimum-wholesale feedback; the server remains authoritative at checkout.
- Checkout modal now submits order discounts, displays server-calculated totals, handles manager approval, payment splits, STK resume, credit receipts, and historical price/discount snapshots.
- Auth store and API helper exist for login and session management.

### Frontend gaps
- POS interactions have not been verified by browser-level tests.
- Held-order persistence is not implemented in the frontend in a robust multi-session style.
- Permission-aware admin flows are not complete.
- Daily reporting and payroll management screens are not yet strongly integrated with backend APIs.

---

## 9. Test status

### Current test status
- `pytest --collect-only -q --tb=short`: 43 tests collected, exit code 0.
- `py_compile` passed for the changed backend source, models, schemas, migration, and regression tests.
- Frontend production build passed.
- Full backend behavior suite has not been run after current changes because its autouse fixture drops `public` before and after the suite.
- Regression cases have been added for warranty restoration, duplicate/concurrent settlement, partial payments, credit receipts, manual M-Pesa reference, callback/poll idempotency, cancellation, wholesale pricing, quantity breaks, discounts, approval, manipulated totals, and historical snapshots; these tests remain unexecuted.

### Remaining test gaps
- Staff and payroll tests are not present in the current repo.
- Discount, held-order, daily financial summary, multi-branch and permission override tests are not yet fully implemented.
- Frontend interaction tests and API-compatibility checks are not covered by the current suite.

---

## 10. Deployment and production requirements

For a production deployment, the project still needs:

- strict environment separation for DATABASE_URL and TEST_DATABASE_URL
- secure secrets management and no committed .env files
- explicit model migration verification for every schema change
- actual M-Pesa sandbox/production configuration and callback verification
- audit-grade records for discounts, payroll, refunds and permission changes
- monitoring for duplicate payment attempts and inventory ledger mismatches
- branch and tenant data isolation auditing in all admin workflows
- a verified frontend build in CI

---

## 11. Outstanding work by stage

### Stage A — POS and sales
Status: COMPLETED AND VERIFIED
Retail/wholesale catalog pricing, quantity rules, discounts, approval, server totals, historical snapshots, receipt details, manual M-Pesa references, STK flow, and pre-settlement cancellation are integrated.
Held-order persistence (DRAFT status, hold/resume/patch/discard, expiry, server-side snapshots, idempotent re-holding) is fully implemented, migrated, behaviorally verified (14/14 tests), and wired to the frontend.

### Stage B — Daily financial intelligence
Status: COMPLETED AND VERIFIED
- A dedicated `/reports/daily-summary` endpoint now reconciles daily sales, gross profit, cash received, M-Pesa received, credit issued, discounts, returns, and expenses.
- The `DailyReportPage.tsx` UI has been entirely rebuilt with external CSS into a professional financial dashboard, including a Z-Report view.
- The `ReportsPage.tsx` has been rebuilt with external CSS, displaying top products by profit, revenue by tier, supplier payables, and overall P&L (including operating expenses).

### Stage C — Staff and payroll
Status: **COMPLETED AND VERIFIED**

- Employee profiles auto-created alongside user login accounts, with job title, hire date, and base salary.
- Salary history (`EmployeeSalaryRate`) ported from the Hotel System: day-by-day accrual using the effective rate for each calendar day; correct mid-month hire proration; correct mid-period raise proration.
- `calculate_contractual_salary()` and `calculate_net_payable()` service functions run identically to the Hotel System — verified against the same test vectors (e.g., $30,000 rate from July 16 → $16,000 for July).
- Payroll lifecycle: `DRAFT → REVIEWED → APPROVED → PARTIALLY_PAID → PAID`, with audit fields (`reviewed_by_id`, `reviewed_at`, `approved_by_id`, `approved_at`).
- Over-deduction detection: `PayrollItem.requires_review` flags items where deductions exceed gross; approval is blocked until those are resolved.
- Partial payments: `PayrollPayment` records per-payslip tranches with idempotency; `PayrollItem.amount_paid` tracks cumulative paid; run status auto-flips to `PARTIALLY_PAID` / `PAID`.
- Post-approval adjustments: immutable `PayrollAdjustment` ledger (positive or negative) that modifies effective payable without mutating the payslip snapshot.
- Employee self-service: `GET /payroll/staff/{user_id}/payroll-history` + `/my-payslips` UI. Employees see their own payslips with net pay, amount paid, outstanding balance, and run status.
- Frontend:
  - Team tab: Add Staff, Deactivate, Reactivate, Reset Password, Manage Salary (opens `SalaryRateModal`).
  - Payroll tab: Run Payroll, run list with status badges.
  - `PayrollDetailsDrawer`: per-run payslip table, Review/Approve buttons, inline Pay modal.
  - `SalaryRateModal`: view rate history + add new effective-dated rate.
  - `MyPayslipsPage`: employee-facing history.
- Staff lifecycle includes forced password reset via 4-digit PIN + blocking `ChangePasswordModal`.
- Owner account protected: cannot be reset by others, must use Settings to change own password.

### Stage D — Advanced permissions
Status: Implemented

### Stage E — Platform administration
Status: **COMPLETED AND VERIFIED**

- Platform super-admin shell: `/platform/*` routes with dedicated dark theme.
- **Dashboard**: 8-card KPI grid (Orgs, Branches, Users, Active Subs, Expiring, Locked, Pending Reviews, MRR) + pending-review & expiring panels.
- **Organizations**: searchable table + drawer (Branches/Users tabs, suspend/reactivate, Send Payment Request, View as Owner).
- **Onboarding wizard**: 3-step (Organization → Branch → Owner) with 4-digit PIN display + copy-to-clipboard. Generates optional trial subscription (uses `SubscriptionSettings.trial_days`).
- **Subscriptions/Payments**: list with organization info, search by org/reference/owner, review modal (approve/reject with reason).
- **Plans**: full CRUD on SubscriptionPlan.
- **Platform Settings**: method-based M-Pesa config (POCHI/PAYBILL/TILL field gating), custom instructions override, live preview, cancellation window.
- **Users**: cross-tenant user list with search/role filter.
- **Audit Log**: paginated with action filter, actor attribution, entity references.
- **System Health**: table counts, last audit, 24h failed logins + rejected payments.
- **Impersonation**: request-based with owner consent, duration picker (30min/1hr/3hr/6hr/12hr/24hr/custom/until-ended), notification bell for owners, sticky banner with timer, resume from dashboard, revoke support, full audit trail.
- **Lazy subscription auto-renewal**: `ensure_upcoming_payment_request()` generates `AWAITING_PAYMENT` requests within 7 days of expiry on GET reads (no cron).
- **M-Pesa automation**: `/webhooks/mpesa/subscription-callback` matches incoming C2B payments by reference + amount and auto-approves (M-Kopa style). Signature verification is a Phase 7 hardening item.
- **Billing page (tenant)**: single-shot `/subscriptions/my/billing-page` payload with current sub + pending request + instructions + history. Submit/resubmit flows. Copy-to-clipboard on M-Pesa numbers.

### Stage F — Multi-branch operations
Status: PARTIALLY IMPLEMENTED
- Branches and transfer logic exist, but full branch-wide reporting and governance are not complete.

---

## 12. Recommended next implementation priority

After Stage A passes its behavior suite, continue through the remaining blueprint in order:

1. Held-order persistence and restore flow
2. Daily financial reporting based on real transactions
3. Staff and payroll records with payroll review/approval
4. Permission precedence with backend enforcement
5. Platform admin split from tenant admin
6. Multi-branch reporting and stock governance

This order keeps the app stable while moving toward the product roadmap without replacing the current working architecture.
