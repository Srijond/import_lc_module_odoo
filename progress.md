# Import & LC Management (`lc_flow`) — Product Context & Progress Log

This document serves as the single source of truth for **business context, architectural decisions, bug fixes, and chronological commit history** of the `lc_flow` Odoo 20 module.

> **Development & Commit Rule:**
> 1. Always explain the *reason* and *proposed solution* to the user and obtain explicit approval **before** editing code.
> 2. Before every commit, append a new entry to the **Chronological Commit Log** below explaining **Why (Problem / Business Need)**, **What Changed (Fix / Feature)**, and **Files Touched**, and push `progress.md` together with the code.

---

## 1. End-to-End Business Flow (Bangladesh Import Lifecycle)

1. **Import Indent (`lc.indent`):** Pre-PI price quotation brought by a Local Indentor on behalf of a Foreign Supplier in foreign currency (e.g., `USD`).
2. **Proforma Invoice (`lc.proforma.invoice`) & Purchase Order (`purchase.order`):**
   - **PI:** Official supplier trade document containing Supplier PI No., HS Code, Port of Loading (POL), and Port of Discharge (POD) — legally required to open an LC.
   - **PO:** Internal procurement document generated in 1 click from PI to drive Warehouse Receipts (`WH/IN`) and 3-way Vendor Bill matching.
3. **Letter of Credit (`lc.application`) & Amendments (`lc.amendment`):**
   - Tracks Bank LC Number, Issuing/Advising Bank, Tolerance %, Partial Shipment rules, 8-step Mandatory Lifecycle Progress, LC Margin Deposit, Bank Charges, and LTR/UPAS financing.
4. **Import Shipment (`lc.shipment`) & Trade Documents (`lc.document`):**
   - Supports full or partial shipments (Sea / Air / Road), BL/AWB, Vessel, Containers, ETD/ETA, Trade Document verification checklist (CI, PL, BL, COO, Insurance), and automatic CI vs PL vs BL vs PI quantity/price discrepancy control (`warn` or `block` policy).
5. **Customs Clearance & Bill of Entry (`lc.customs.clearance`):**
   - Tracks ASYCUDA B/E No., IGM, C&F Agent, Challan Ref, Release Order, and splits **Non-Recoverable Duties (`CD`, `RD`, `SD` $\rightarrow$ Inventory Cost)** from **Recoverable Taxes (`VAT`, `AIT`, `AT` $\rightarrow$ Current Asset)**.
6. **Warehouse Receipt (`stock.picking`), Clearing & Landed Cost (`stock.landed.cost`):**
   - Goods are received into inventory under `Average Cost (AVCO)`. Acquisition bills (C&F, Freight, Insurance) reconcile through `LC Landed Cost Clearing` against validated Landed Costs, updating product unit cost (`standard_price`).
7. **LC Settlement (`lc.settlement.wizard`) & Financial Summary:**
   - Settles Supplier Payable using LC Margin Deposit, LTR/UPAS Bank Loan, and/or Direct Bank Payment while automatically booking Foreign Exchange Gain/Loss (`booked_rate` vs `settlement_rate`).

---

## 2. Key Technical & Accounting Design Decisions

- **Reusing Odoo Core Accounting Engine:** Rather than replacing `account.move` / `account.account`, `lc_flow` extends them (`lc_id`, `lc_shipment_id`, `import_cost_type`) so Odoo Inventory Valuation (`stock_account`) and Landed Costs (`stock_landed_costs`) remain 100% native.
- **Odoo 20 Community Visibility Bypass (`group_account_readonly`):** In Odoo 20 Community, `Accounting: Administrator` (`group_account_manager`) only implies `group_account_invoice`, hiding `product.category` Costing fields and Vendor Bill line `account_id`. `lc_flow` explicitly exposes **Costing & Valuation (`AVCO`)** on Product Categories and **`Account`** on Invoice Lines for `lc_flow.group_lc_manager`.
- **Bangladesh Customs Tax Separation:** `CD/RD/SD` flow into Landed Cost (`not is_recoverable`), whereas `VAT` and `AIT` (`is_recoverable = True`) post via `Post VAT & AIT Entry` to `Input VAT Receivable` and `Advance Income Tax (AIT)` asset accounts so product unit cost is never inflated by recoverable taxes.
- **Clearing Account Reconciliation:** Vendor Bills for C&F/Freight/Duty default to `LC Landed Cost Clearing` (`company_id.lc_clearing_account_id`), and `button_create_landed_costs` preserves that exact clearing account on `stock.landed.cost` lines so the clearing account nets to `0.00` once validated.

---

## 3. Chronological Commit Log

### `3a8f156` — 2026-11-27
**Title:** `feat(lc_flow): initial MVP of Import & LC Management module for Odoo 20`
- **Why (Business Need):** Standard Odoo lacks commercial import workflows required by Bangladeshi importers (Indents, PIs, Bank LCs, Amendments, Multi-Shipments, B/E Customs Clearance, and LC-centric dashboards).
- **What Changed:** Built end-to-end models, views, security groups (`group_lc_user`, `group_lc_manager`), sequences, master data (ports, LC types, landed cost service products), QWeb PDF reports, OWL Dashboard, Inventory Explorer, collapsible left drawer, and slide-out chatter.
- **Files:** Initial 58 module files (`models/`, `views/`, `static/src/`, `report/`, `security/`, `data/`).

### `64ff274` — 2026-11-27
**Title:** `docs(lc_flow): add README with features, requirements, and installation guide`
- **Why:** Needed clear onboarding documentation for module setup, dependencies, and feature overview.
- **What Changed:** Added comprehensive `README.md`.
- **Files:** `README.md`.

### `45f6907` — 2026-11-27
**Title:** `feat(lc_flow): add default issuing bank on vendor and auto-select on LC`
- **Why:** Importers repeatedly open LCs through a preferred Issuing Bank for specific suppliers; selecting it manually every time was repetitive, and Beneficiary dropdowns needed clean party filtering.
- **What Changed:** Added `default_issuing_bank_id` on `res.partner` and auto-populated `issuing_bank_id` on `lc.application` via onchange, create, and PI `Apply for LC`. Filtered LC Beneficiary to vendor/untyped partners.
- **Files:** `models/res_partner.py`, `models/lc_application.py`, `models/lc_proforma_invoice.py`, `views/res_partner_views.xml`, `views/lc_application_views.xml`.

### `58bbe2c` — 2026-11-27
**Title:** `feat(lc_flow): add transport mode (Sea/Air/Road) to Customs Clearance & Dashboard`
- **Why:** Customs clearance teams and management needed visibility into arrival mode (Chattogram Sea Port vs Dhaka Airport vs Land Port) directly on B/E records and Dashboard KPIs.
- **What Changed:** Added `transport_mode` on `lc.customs.clearance` synced from `shipment_id`, exposed it in list/form/search views, and added Sea/Air/Road breakdown counts to the Dashboard Customs KPI card.
- **Files:** `models/lc_customs_clearance.py`, `views/lc_customs_clearance_views.xml`, `models/lc_dashboard.py`, `static/src/dashboard/lc_dashboard.xml`.

### `cba6648` — 2026-11-28
**Title:** `style(lc_flow): add Corporate Navy theme, two-tier navbar, and dashboard KPI fallback`
- **Why:** Default Odoo purple styling did not match commercial trade software aesthetics, and clicking Dashboard KPI cards when active/pending count was `0` showed an empty screen instead of historical records.
- **What Changed:** Added Corporate Navy (`#0F4C81`) & Teal (`#0D9488`) SCSS theme, card-style sheets, two-tier dark navy navbar, and fallback domains on Dashboard KPI cards.
- **Files:** `__manifest__.py`, `static/src/theme/primary_variables.scss`, `static/src/theme/backend_theme.scss`, `static/src/dashboard/lc_dashboard.xml`.

### `8ab8ad2` — 2026-11-28
**Title:** `build(deploy): add Dockerfile, Neon entrypoint, and Hugging Face Spaces guide`
- **Why:** Needed a zero-cost cloud deployment pipeline to host live Odoo 20 + `lc_flow` demos backed by serverless PostgreSQL (Neon.tech).
- **What Changed:** Added Ubuntu 24.04 + Odoo 20 `Dockerfile` (with `wkhtmltopdf`), `entrypoint.sh` auto-parsing `DATABASE_URL` and auto-initializing `lc_flow`, `.dockerignore`, and `DEPLOY_HUGGINGFACE.md`.
- **Files:** `Dockerfile`, `entrypoint.sh`, `.dockerignore`, `DEPLOY_HUGGINGFACE.md`.

### `0bcc096` — 2026-11-30
**Title:** `feat(accounting): add LC margin/LTR/FX entries, VAT/AIT separation, clearing reconciliation, financial summary & accounts balance list`
- **Why:**
  1. Product unit cost was not updating on Landed Cost because `Average Cost (AVCO)` on `product.category` was hidden in Odoo Community (`group_account_readonly`).
  2. Warehouse receipts (`WH/IN`) could not link to Shipments still in `draft`/`arrived` states due to overly restrictive domain on `stock_picking.py`.
  3. Commercial & Accounting teams needed automated journal entries for **LC Margin Deposit & Bank Charges**, **LTR/UPAS Loan & FX Gain/Loss settlement**, **Customs CD/RD vs Recoverable VAT/AIT separation**, **Vendor Bill ↔ Landed Cost clearing reconciliation**, **1-click LC Financial Summary PDF**, and a clean **Accounts (Balances)** list view with Type filtering.
- **What Changed:**
  - Exposed **Costing & Valuation** tab (`property_cost_method`, `property_valuation`) on `product.category` for LC Managers.
  - Relaxed `lc_shipment_id` domain on `stock.picking` to `[('state', '!=', 'cancelled')]`.
  - Added 6 default LC accounts + `Auto-Setup LC Accounts` button in Settings (`res.config.settings`).
  - Added `Post Margin & Charges` and `lc.settlement.wizard` (`Settle LC / LTR & FX`) on `lc.application`.
  - Split `non_recoverable_duty_amount` vs `recoverable_vat_amount` / `recoverable_ait_amount` and added `Post VAT & AIT Entry` on `lc.customs.clearance`.
  - Added Bill ↔ Landed Cost clearing variance tracking on `lc.shipment`, **Financial Summary** tab & PDF table on `lc.application`, and **Accounting → Accounts (Balances)** list/search view with row-level `Ledger` button.
- **Files:** 21 files across `models/`, `views/`, `report/`, `security/`, and `static/src/dashboard/`.

### `d19ba1e` — 2026-11-30
**Title:** `fix(lc_flow): compute implied FX rate from lc_amount_company and use partner_id in settlement wizard`
- **Why:** `lc.application` stores `lc_amount` and `lc_amount_company` (via `lc.company.currency.mixin`) rather than an `exchange_rate` field, and names the supplier field `partner_id` (not `supplier_id`). Opening or confirming the settlement wizard would have raised `AttributeError`.
- **What Changed:** Computed `implied_rate = lc_amount_company / lc_amount` for default wizard rates, replaced `lc.supplier_id` with `lc.partner_id`, and used `lc.issuing_bank_id` directly as partner on LTR lines.
- **Files:** `models/lc_application.py`, `models/lc_settlement_wizard.py`.

### `34e0667` — 2026-11-30
**Title:** `fix(lc_flow): auto-sync shipment received_qty, expose bill line account_id, and preserve clearing account on landed costs`
- **Why:** Discovered during end-to-end user testing:
  1. Clicking `Goods Received` on Shipment locked `line_ids` (`readonly`), preventing entry of `received_qty` and leaving `Short Qty = 1,000`.
  2. Returned receipts (`WH/IN/00004`) were still being auto-selected alongside active receipts (`WH/IN/00005`) when creating Landed Costs, splitting costs in half.
  3. Vendor Bill line `Account` column was hidden in Odoo Community (`group_account_readonly`), and Odoo core's `+ Landed Costs` button on Vendor Bills ignored the bill line's `LC Landed Cost Clearing` account and hardcoded `Expenses`.
- **What Changed:**
  - Kept `received_qty` and `damaged_qty` editable in `received` state, added automatic net receipt sync (`incoming` minus `returns`) on `Goods Received`, and added a `Sync Received Qty` header button.
  - Filtered out returned pickings when auto-populating `picking_ids` on Landed Costs.
  - Exposed `account_id` on Vendor Bill lines for `group_lc_manager`, auto-defaulted `LC Landed Cost Clearing` on LC bill/landed cost lines, and overrode `button_create_landed_costs` to preserve the bill line's `account_id` and LC/Shipment links.
- **Files:** `models/lc_shipment.py`, `views/lc_shipment_views.xml`, `models/account_move.py`, `views/account_move_views.xml`, `models/stock_landed_cost.py`.

### `0687d6b` — 2026-11-30
**Title:** `feat(lc_flow): track settled_fcy_amount and hide Settle LC button once fully settled`
- **Why:** After settling 100% of an LC (`$10,000`), the `Settle LC / LTR & FX` button remained visible on the LC header, creating a risk of accidental duplicate settlement while still needing to support multi-installment partial settlements when `< 100%` is settled.
- **What Changed:** Added `settled_fcy_amount` and computed `is_fully_settled` on `lc.application`, defaulted wizard `lc_fcy_amount` to remaining unsettled FCY, updated `settled_fcy_amount` on settlement confirmation, and hid `Settle LC / LTR & FX` once `is_fully_settled` is `True`.
- **Files:** `models/lc_application.py`, `models/lc_settlement_wizard.py`, `views/lc_application_views.xml`.

### `2db4890` — 2026-11-30
**Title:** `docs(lc_flow): add progress.md with full product context, architecture decisions, and commit history`
- **Why:** Maintain complete product, business, and engineering context inside the repository so every past and future change has a documented rationale (`Why` + `What`).
- **What Changed:** Created `progress.md` covering the end-to-end Bangladesh import flow, technical/accounting design choices, and detailed rationale for all commits from initial MVP through end-to-end verification.
- **Files:** `progress.md`.

### `4ab3cc2` — 2026-12-01
**Title:** `feat(dashboard): add 4 native Odoo Chart.js executive analytics charts to LC Command Center`
- **Why:** The Import & LC Command Center dashboard only displayed KPI tiles, tables, and static progress bars without visual BI charts for landed cost build-up, bank financing exposure, 6-month volume trends, or customs tax recovery splits.
- **What Changed:**
  - Added `_get_charts_data()` in `models/lc_dashboard.py` computing live datasets for: (1) Landed Cost & FX Waterfall (`[start, end]` floating bars), (2) Bank-wise LC Exposure, Margin Locked & LTR Loan grouped bars, (3) 6-Month LC Volume vs Landed Shipments mixed bar+line trend, and (4) Customs Non-Recoverable Duty vs Recoverable VAT & AIT doughnut split.
  - Integrated Odoo 20's native `useChart` (`@web/core/utils/chart_hook` / `Chart.js v4.5.0`) in `lc_dashboard.js`, `lc_dashboard.xml`, and `lc_dashboard.scss` with interactive click-to-drilldown and zero external JS dependencies.
- **Files:** `models/lc_dashboard.py`, `static/src/dashboard/lc_dashboard.js`, `static/src/dashboard/lc_dashboard.xml`, `static/src/dashboard/lc_dashboard.scss`, `progress.md`.

### `1e5c9f8` — 2026-12-05
**Title:** `feat(dashboard): show latest 3 Active LCs & Shipments with View All total counts`
- **Why:** Showing up to 8 rows in both Dashboard summary tables made the Command Center unnecessarily tall once more LCs and Shipments were created; management wanted to see only the latest 3 records on the dashboard and open the full list via `View All`.
- **What Changed:**
  - Changed `_get_active_lcs()` and `_get_live_shipments()` in `models/lc_dashboard.py` from `limit=8` to `order='id desc', limit=3`.
  - Added `active_lc_total` and `shipment_total` counts in `get_dashboard_data()` and displayed them on the `View All (N) →` links with updated subtitles in `static/src/dashboard/lc_dashboard.xml`.
- **Files:** `models/lc_dashboard.py`, `static/src/dashboard/lc_dashboard.xml`.

### `f2f67c2` — 2026-12-05
**Title:** `feat(stock_picking): auto-populate receipt lines from Shipment onchange and value moves from Shipment price`
- **Why:** Selecting an `Import Shipment` on a manual draft receipt (`Inventory -> Receipts`) filled `lc_id` but left `Operations` lines empty, and validating a non-PO shipment receipt in Odoo 20 left `stock.move.value = 0.0` and product `AVCO` cost (`standard_price`) stuck at `0.00`.
- **What Changed:**
  - Added `StockPicking._onchange_lc_shipment_id()` in `models/stock_picking.py` to auto-fill `lc_id`, `partner_id`, `origin`, and unreceived product lines (`move_ids`) when `move_ids` is empty on a draft receipt (preserving PO-generated moves when present).
  - Extended `StockMove._get_value_from_quotation()` to value non-PO incoming LC Shipment receipts from the shipment line's FCY price converted into company currency (BDT) at the shipment date, updating product AVCO cost on receipt validation.
- **Files:** `models/stock_picking.py`, `progress.md`.

### `Latest` — 2026-12-09
**Title:** `feat(lc_flow): add Receipts Entry Date, Shipment Vendor Bill & Landed Cost auto-fill, fix bill labels & duty double-counting`
- **Why:** Discovered during end-to-end demo entry on `SHP/2026/0012`:
  1. `/odoo/receipts` hid `Effective Date` and had no `Entry Date` column (`Scheduled Date` disappeared once `Done`).
  2. Shipment detail page hid the `Vendor Bills` stat button when `0` bills existed and lacked a 1-click `Create Vendor Bill` action.
  3. On Vendor Bill form, `lc_id`, `lc_shipment_id`, and `import_cost_type` had no left labels because they were injected inside `partner_id`'s `div.o_col`.
  4. Selecting `Foreign Supplier Commercial Invoice` on a Shipment-linked Vendor Bill required manually re-typing supplier, currency, and product lines.
  5. Clicking `Create Landed Cost` on a Shipment created an empty draft instead of pulling un-landed posted acquisition bill lines, and `_compute_cost_breakdown()` double-counted Customs Duty when billed alongside a Customs Clearance (B/E) and bucketed mixed bills by header instead of per line.
- **What Changed:**
  - Inherited `stock.vpicktree` in `views/stock_picking_views.xml` to display `Entry Date` (`create_date`, `widget="date"`) and `Effective Date` (`date_done`, `widget="date"`).
  - Added `Create Vendor Bill` header button and always-visible `Vendor Bills` stat button on `lc.shipment` (`models/lc_shipment.py`, `views/lc_shipment_views.xml`) pre-filling `LC` & `Shipment`.
  - Moved `lc_id`, `lc_shipment_id`, and `import_cost_type` into `header_left_group` on `account.view_move_form` (`views/account_move_views.xml`) so left labels render properly.
  - Added `_onchange_supplier_shipment_lines()` in `models/account_move.py` to auto-populate Foreign Supplier, Currency, Ref, and Shipment product lines (with cleared taxes) for `supplier` bills.
  - Updated `action_create_landed_cost()` in `models/lc_shipment.py` to auto-pull un-landed posted acquisition bill lines (`LC Landed Cost Clearing` account) and `vendor_bill_id`, and refactored `_compute_cost_breakdown()` to classify bill lines individually and take `max(billed_duty, clearance_duty)` so Customs Duty is never double-counted.
- **Files:** `views/stock_picking_views.xml`, `models/lc_shipment.py`, `views/lc_shipment_views.xml`, `models/account_move.py`, `views/account_move_views.xml`, `progress.md`.
