# Commerce Studio 360

Bring marketplace orders into **ERPNext v16** from a reseller upload, a spreadsheet, a courier PDF or an authenticated API request.

![Marketplace intake paths and order review](docs/intake.svg)

## Find your work

Open **Commerce Studio 360 → Order Center** to import orders, review uploads by batch, compare items and approve orders for draft creation. Switch between list and board views without leaving the page.
1. **Submission Inbox** shows customer uploads, attachments, batch numbers and review status.
2. **Batch Details** compares uploaded items with ERPNext items and quantities for each order.
3. **Review & approve** lets staff check selected orders and create Sales Order drafts.


| Company section | What to do |
| --- | --- |
| Dashboard | Filter by stage, missing items, missing prices or duplicate tracking numbers. |
| Order Center | Review batches, check orders and create Sales Order drafts. |
| Dispatch Center | Print courier PDFs, verify packing and record handover. |
| Finance | Review invoices, payments, margins and settlements. |
| Returns & Claims | Follow open claims and recoveries. |
| Reports | Group by item, customer or period and export CSV or print. |
| Settings | Find customer and item records, integrations, templates and import history. |

Access depends on ERPNext roles. Customers use **My Orders** and **Accounts** from `/portal`. After an update, refresh Desk and confirm the seven company shortcuts as a System Manager.

## Update an existing client server

If Commerce Studio 360 is already installed, use **update**. Skip the fresh installation steps. Replace `site1.local` with the actual site directory name. Run as the bench owner during an approved maintenance window. Check the [system requirements](#client-server-requirements) first.

```bash
cd ~/frappe-bench
bench --site site1.local list-apps
git -C apps/commerce_studio_360 status --short --branch
git -C apps/commerce_studio_360 rev-parse HEAD
```

Confirm the app is listed, the checkout is clean and the branch is main. Save the current revision for rollback. Stop if any command fails. Refresh the separate deployment helper, then review the preflight output before proceeding.

```bash
if [ -d ~/commerce-deploy/.git ]; then
  git -C ~/commerce-deploy pull --ff-only origin main
else
  git clone --depth 1 --branch main https://github.com/ERPNEXT-PAKISTAN/Commerce-Studio-360.git ~/commerce-deploy
fi
./env/bin/python ~/commerce-deploy/scripts/deploy.py check site1.local
```

The update takes a private backup, fast-forwards the app, refreshes dependencies, migrates the site, builds assets and clears its cache. Keep the backup path and encryption key safe. Shared app code affects every site on this bench.

```bash
./env/bin/python ~/commerce-deploy/scripts/deploy.py update site1.local
```

After the approved web and worker reload, run these checks.

```bash
./env/bin/python ~/commerce-deploy/scripts/deploy.py verify site1.local
bench doctor
```

Sign in as a linked customer and hard-refresh `/commerce-order-upload`. Check recent orders on desktop and mobile. Select an order number to filter My account. A confirmed Sales Order opens its customer PDF. Select a batch number to see its orders. View PDF shows only the pages recorded for the selected order, including staff uploads linked to that customer. Missing page assignments or changed files block PDF access. Spreadsheet previews require the original uploader login. See the [deployment checklist](docs/DEPLOYMENT.md) for acceptance and rollback.

## Choose an import method

| Source | How to import |
| --- | --- |
| Temu and TikTok Shop | Upload packing slips and courier labels or [preview an order by ID](docs/MARKETPLACES.md#single-order-imports) with an authorized shop connection. |
| CSV and Excel | Upload CSV or XLSX, map columns and reuse the mapping. Repeat the order reference for additional products. |
| Incoming ERPNext email | In **Commerce Import Center → From email**, select a customer and private attachments. [Email workflow](docs/USER_GUIDE.md#orders-from-erpnext-email) |
| Customer uploads | Give a linked customer access to `/commerce-order-upload` to submit private files. |
| WooCommerce | [Configure manual or hourly read-only order import](docs/MARKETPLACES.md). Live shop verification is pending. |
| Other marketplaces | Send one order per authenticated POST to the [incoming order API](docs/USER_GUIDE.md#incoming-api). |

Shop API connections require seller authorization and sandbox verification. [WooCommerce publishing](docs/MARKETPLACES.md#reviewed-woocommerce-publishing) is optional and disabled by default. For a new PDF layout, check the source pages and extracted quantities before approval.

![Illustrative item comparison with sample values](docs/comparison.svg)

Open **Commerce Item Review** to find an order by tracking number and compare source SKUs, attributes and ERPNext barcodes. Save a reusable reseller mapping on **Item → Ecommerce**. Keep uncertain matches in review.

## Client server requirements

Use an existing **Frappe v16 + ERPNext v16** bench with Python **3.14**. ERPNext is the only additional Frappe app required. The tested environment uses MariaDB, Node.js 24 and Yarn Classic 1.22. Use a Frappe build with the v16 Sidebar DocType. Run the commands on the client server as the bench owner, using sudo only for system packages. The examples use `site1.local` and `~/frappe-bench`. Replace them if your installation uses different names.

| Feature | Required software | Installation |
| --- | --- | --- |
| Scanned PDFs and images | Tesseract OCR, English language data, pytesseract, Pillow | Ubuntu + Bench |
| PDF text, tables, page rendering and splitting | Poppler (pdfinfo and pdftoppm), pdfplumber, pdf2image, pypdf | Ubuntu + Bench |
| QR, Code 128, Data Matrix and PDF417 reading | ZXing-C++ (Python package `zxing-cpp`, import `zxingcpp`) | Bench |
| Customer PDFs, barcodes and QR generation | ReportLab and DejaVu Sans regular and bold | Bench + Ubuntu |
| Excel, CSV and SKU matching | openpyxl, Python CSV and RapidFuzz | Bench |
| Scheduled imports and reminders | Active scheduler, Redis and background workers including the long queue | Existing bench |

The app declares Python packages in [pyproject.toml](pyproject.toml) and JavaScript dependencies in [package.json](package.json). Bench installs them in its own environment. QR reading does not require a separate ERPNext app, Java, ZBar or a paid service. File imports work without marketplace credentials.

### 1. Install Ubuntu packages

Run on each server that processes files or generates customer PDFs, including separate worker hosts. The OCR parser currently uses English.

```bash
sudo apt update
sudo apt install -y build-essential poppler-utils tesseract-ocr tesseract-ocr-eng fonts-dejavu-core
tesseract --list-langs
pdfinfo -v
pdftoppm -v
```

Confirm that `eng` appears. For containers, include the packages in the image used by the web and worker services.

### Deployment helper for a second server

After installing the Ubuntu packages above, use this helper **or** follow manual steps 2–5 below. Run in the target bench as its owner during an approved maintenance window. The helper works on an existing ERPNext v16 site. It does not create a site, move business records between servers, or copy credentials.

```bash
cd ~/frappe-bench
git clone --depth 1 --branch main https://github.com/ERPNEXT-PAKISTAN/Commerce-Studio-360.git ~/commerce-deploy
./env/bin/python ~/commerce-deploy/scripts/deploy.py check site1.local
```

If you already cloned the helper into this location, update it with `git -C ~/commerce-deploy pull --ff-only origin main` instead of cloning again. Review versions, available disk space and any reported conflicts. Choose one operation.

**New installation**

```bash
./env/bin/python ~/commerce-deploy/scripts/deploy.py install site1.local
```

**Upgrade an existing installation**

```bash
./env/bin/python ~/commerce-deploy/scripts/deploy.py update site1.local
```

Both operations take a full backup under the bench owner's home directory before changing the bench. Keep the private backup path printed by the command. Archive readability checks do not replace a restore test. Encrypted backups are checked for file presence and size only. Retain the encryption key separately.

The helper stops before migration if it detects new pip conflicts. It does not automatically undo earlier changes. App code, dependencies and built assets are shared by the bench. Coordinate other sites using the app. Bench get-app can reload shared processes. The helper does not run bench update or explicitly restart services.

After the approved worker reload, run the following and complete the [client acceptance checklist](docs/DEPLOYMENT.md#client-acceptance).

```bash
./env/bin/python ~/commerce-deploy/scripts/deploy.py verify site1.local
bench doctor
```

### 2. Check the bench and back up

Schedule a maintenance window. Bench can reload shared processes during app installation. Migration runs hooks from all installed apps. Check the target site carefully and stop if any command fails.

```bash
cd ~/frappe-bench
./env/bin/python --version
bench version
bench --site site1.local list-apps
./env/bin/python -m pip check
bench --site site1.local backup --with-files
```

Verify the database, site configuration and file backups are available. Keep a protected copy outside the server. Record existing dependency conflicts before installing anything. Use either step 3A or 3B.

### 3A. First installation

If the app is already in this bench, skip `get-app`. If it is already installed on the site, use 3B.

```bash
bench get-app --branch main commerce_studio_360 https://github.com/ERPNEXT-PAKISTAN/Commerce-Studio-360.git
bench --site site1.local install-app commerce_studio_360
```

### 3B. Update an existing installation

Bench may name the app remote `upstream` or `origin`. The commands below use the repository URL directly and leave your remotes unchanged. Run after the site backup in step 2. Stop if any check fails. Preserve local edits and resolve divergent history before retrying.

```bash
(
  set -e
  app=apps/commerce_studio_360
  git -C "$app" status --short --branch
  test "$(git -C "$app" branch --show-current)" = main
  test -z "$(git -C "$app" status --porcelain)"
  git -C "$app" fetch https://github.com/ERPNEXT-PAKISTAN/Commerce-Studio-360.git main
  git -C "$app" merge --ff-only FETCH_HEAD
  test "$(git -C "$app" rev-parse HEAD)" = "$(git -C "$app" rev-parse FETCH_HEAD)"
  git -C "$app" log -1 --oneline
  ./env/bin/python -m pip install -e "./$app"
  yarn --cwd "$app" install --frozen-lockfile
)
```

Continue to step 4 only after success. Check the commit printed above against GitHub main. The version in `bench list-apps` can stay the same across releases. If you previously saw `No such remote 'origin'`, repeat this section before migrating or building again.

### 4. Finish both installation and update

```bash
bench --site site1.local migrate
bench build --app commerce_studio_360
bench --site site1.local clear-cache
bench --site site1.local list-apps
./env/bin/python -m pip check
```

Reload web and background workers using the deployment's service manager during approved maintenance. On a supported Bench-managed deployment, `bench restart` affects the entire bench. Clearing the cache alone does not refresh preloaded Python code.

### 5. Verify the installation

Run from the bench root. These checks use synthetic images and read-only site checks. They do not post transactions.

```bash
bench --site site1.local execute commerce_studio_360.release_check.run
./env/bin/python -m unittest commerce_studio_360.tests.test_importers.TestBarcodes commerce_studio_360.tests.test_importers.TestPdfSeparation.test_image_only_pdf_uses_local_ocr_and_keeps_identity
bench doctor
```

Expect `checks_passed` to be true, an empty findings list and two passing tests. Review scheduler and worker status. If a Python import is missing, check the bench interpreter and the dependency installation output. If Tesseract cannot find English, verify `tesseract --list-langs` as the worker user. See the [deployment checklist](docs/DEPLOYMENT.md) for staging and rollback.

### Check optional integrations

Run this read-only check after configuring the client site. It lists mailbox and alert counts and setup issues by store voucher. It makes no remote calls and never prints account keys.

```bash
bench --site site1.local execute commerce_studio_360.release_check.integrations
```

For direct previews, use the exact marketplace names **TikTok Shop**, **Temu** or **WooCommerce**. Confirm store identity before correcting an existing record. Follow the [private connection guide](docs/MARKETPLACES.md) and verify a merchant-authorized order before enabling any scheduling. File imports work independently.

For email intake, use an approved separate sender and a synthetic CSV. After the incoming sync, check **Order Center → Import orders → From email** and compare the preview with the attachment. Frappe skips new, non-reply messages from the receiving mailbox itself.

## Trace uploaded orders

When a customer saves a private file, **Upload and extract** shows its pending batch number and upload receipt. Each distinct file keeps that batch through submission and order review. Selecting a local file alone does not send it to the server. An identical upload points to the original batch.

Search by batch, receipt, order number or file in **My uploads** at `/commerce-submissions`. Company reviewers can use `/commerce-submissions?staff=1` to search by customer too. Expand history for decisions, select **View items** for the report or resume an open file with **Review file**. A pending number does not mean the customer has submitted the order.

After a site backup, an administrator can link older open receipts with verified private files by running `bench --site site1.local execute commerce_studio_360.upload_batch.backfill`. This creates pending batches where needed and does not submit orders.

- Customer report at `/commerce-batch-report` uses the signed-in Customer.
- Sales Managers and System Managers can open `/commerce-batch-report?staff=1` from the Import Center, Commerce Import Batch or Commerce Order. Filter by Customer ID, batch, Commerce Order, external order ID or tracking number.
- Each row compares the staged source description and codes with the assigned ERPNext Item, quantity and shipping address. Corrections are reflected in the report. Page totals cover up to 100 orders. Use **Review item matches** on a selected batch for corrections.

## First use

Link the reseller login under **Customer → Portal Users** on one enabled Customer. After sign-in, open `/portal` and choose **Upload orders**. The customer can also track orders, view attachments and access statements here. **Other ERPNext services** opens the standard portal.

Open **Commerce Studio 360 → Commerce Import Center** at `/desk/commerce-import-center`. Select the reseller Customer, Company and Warehouse. Upload a non-confidential sample, compare the extracted quantities and item mappings, then review before approving a draft. Keep external connections and scheduled emails disabled until authorized.

- [User guide](docs/USER_GUIDE.md)
- [WooCommerce setup](docs/MARKETPLACES.md)
- [Dependency reference](docs/DEPENDENCIES.md)
