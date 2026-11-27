# Import & LC Management (`lc_flow`)

An end-to-end **Import & Letter of Credit (LC) Management** module for **Odoo 20**, designed around the **Bangladesh commercial import workflow**—from Indent and Proforma Invoice to Commercial Bank LC, Partial Shipments, ASYCUDA Bill of Entry Customs Clearance, Warehouse Receiving, Landed Cost Allocation, and Financial Analytics.

---

## Key Features

- **Pre-Import & Procurement:**
  - **Import Indents (`lc.indent`):** Optional local indentor offers converted to Proforma Invoices.
  - **Proforma Invoices (`lc.proforma.invoice`):** Foreign supplier PI terms, Incoterms, HS Codes, POL/POD, and one-click creation of native `purchase.order` and `lc.application`.
- **LC Master & Amendments:**
  - **Letter of Credit (`lc.application`):** Issuing/Advising bank, Sight/Usance/Deferred LC types, expiry & latest shipment tracking, LC Margin %/Paid/Refund, Bank Charges, and live shipment utilization %.
  - **LC Amendments (`lc.amendment`):** Non-destructive audit history (old vs. new values, reason, approval workflow) logged in chatter.
- **Logistics, Documents & Bangladesh Customs:**
  - **Partial Shipments (`lc.shipment`):** Multiple shipments per LC (Sea/Air/Land), BL/AWB, Vessel/Flight, Container, ETD/ETA, over-shipment & partial-shipment guards.
  - **Trade Document Checklist (`lc.document`):** Attachment-based tracking & verification for CI, PL, BL/AWB, COO, Insurance, and B/E.
  - **Customs Clearance (`lc.customs.clearance`):** C&F Agent, IGM, ASYCUDA Bill of Entry (B/E), Assessable Value (BDT), configurable CD/RD/SD/VAT/AIT/AT duty lines, and Customs Release automation.
- **Warehouse, Landed Cost & Accounting:**
  - **Goods Receipt (`stock.picking`):** Linked incoming receipts with Shipped / Received / Damaged / Short quantity tracking.
  - **Vendor Bills & Landed Cost (`account.move`, `stock.landed.cost`):** Tag supplier, freight, insurance, C&F, and duty bills to LC/Shipment; one-click Landed Cost creation; live BDT Landed Cost Sheet per shipment.
- **Modern OWL 3 Workspace & Reporting:**
  - **Homepage Command Center (`lc.dashboard`):** 6-stage import pipeline, KPIs, LC expiry watch, live shipment/B/E table, document readiness, and BDT cost breakdown.
  - **Split-Screen Inventory Explorer (`lc.inventory.explorer`):** Left location list with stock balances; right product-wise stock, unit/total cost, vendor, and Product Ledger.
  - **Configurable UI:** Switch between **Left Sidebar Drawer** and **Top Navigation Bar**, plus **Collapsible Slide-Out Chatter** (hidden by default for full-width forms).
  - **PDF Reports & BI Analytics:** QWeb PDFs (Shipment Landed Cost Sheet, LC Summary, PI Summary) and Pivot/Graph analytics views.

---

## Requirements

- **Odoo:** Version `20.0` (Community or Enterprise)
- **Python:** `3.12+`
- **Database:** PostgreSQL
- **Odoo Core Dependencies:** `purchase_stock`, `stock`, `stock_landed_costs`, `account`, `mail`

---

## Installation

### 1. Clone the Repository into Your Odoo Addons Path

Navigate to your Odoo custom addons directory (e.g. `addons/`) and clone the repository as `lc_flow`:

```bash
cd /path/to/odoo/addons
git clone https://github.com/Srijond/import_lc_module_odoo.git lc_flow
```

*(Alternatively, clone anywhere and include that parent folder in `--addons-path`.)*

### 2. Install the Module via CLI (Recommended)

Run Odoo with `-i lc_flow` targeting your database:

```bash
./odoo-bin --addons-path=addons,odoo/addons -d <your_database> -i lc_flow --stop-after-init
```

Then start the Odoo server normally:

```bash
./odoo-bin --addons-path=addons,odoo/addons -d <your_database> --http-port=8069
```

### 3. Or Install via Odoo Web UI

1. Restart the Odoo server so it detects the new `lc_flow` directory.
2. Log in as an Administrator and enable **Developer Mode** (Settings → Activate the developer mode).
3. Go to **Apps → Update Apps List** and click **Update**.
4. Remove the `Apps` filter if needed, search for **`Import & LC Management (LCFlow)`**, and click **Activate**.

### 4. Upgrading the Module After Pulling Updates

```bash
cd /path/to/odoo/addons/lc_flow
git pull origin master
cd /path/to/odoo
./odoo-bin --addons-path=addons,odoo/addons -d <your_database> -u lc_flow --stop-after-init
```

---

## Post-Installation Setup

1. **User Permissions:**
   - Assign users to **Import & LC User** or **Import & LC Manager** under **Settings → Users & Companies → Users**.
2. **UI & Layout Preferences:**
   - Go to **Import & LC → Configuration → UI & Layout Settings** to choose:
     - **Navigation Menu Layout:** `Left Sidebar Drawer` (default) or `Top Navigation Bar`
     - **Collapsible Chatter Drawer:** `Hide Chatter Panel by Default` (checked by default for full-width forms with a right-edge slide-out arrow)
3. **Master Data:**
   - Default **LC Types** (Sight, Usance 90/180, Deferred) and **Ports** (Chattogram, Mongla, Dhaka HSIA, Kamalapur ICD, Benapole, Shenzhen, Shanghai) are pre-loaded automatically. Add more under **Import & LC → Configuration**.

---

## License

This module is licensed under **LGPL-3**.
