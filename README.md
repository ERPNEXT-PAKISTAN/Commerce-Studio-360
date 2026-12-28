# Commerce Studio 360

Bring marketplace orders into **ERPNext v16** from a reseller upload, a spreadsheet, a courier PDF or an authenticated API request.

![Marketplace intake paths and order review](docs/intake.svg)

## Choose an import method

| Source | How to import |
| --- | --- |
| Temu and TikTok Shop | Upload supported packing slips and courier labels in **Commerce Import Center**. Matching references link pages to each order. |
| CSV and Excel | Upload CSV or XLSX, map columns and reuse the mapping. Repeat the order reference for additional products. |
| Customer uploads | Give a linked customer access to `/commerce-order-upload` to submit private files. |
| WooCommerce | [Configure manual or hourly read-only order import](docs/MARKETPLACES.md). Live shop verification is pending. |
| Other marketplaces | Send one order per authenticated POST to the [incoming order API](docs/USER_GUIDE.md#incoming-api). |

Temu and TikTok Shop support is file-based. For a new PDF layout, check the source pages and extracted quantities before approval.

![Illustrative item comparison with sample values](docs/comparison.svg)

Open **Commerce Item Review** to find an order by tracking number and compare source SKUs, attributes and ERPNext barcodes. Save a reusable reseller mapping on **Item → Ecommerce**. Keep uncertain matches in review.

## Install on an existing ERPNext v16 bench

Use Python 3.14 and a compatible Frappe v16 environment. Replace `your-site.example` and the bench path.

```bash
sudo apt update
sudo apt install -y poppler-utils tesseract-ocr tesseract-ocr-eng
cd ~/frappe-bench
SITE=your-site.example
bench --site "$SITE" backup --with-files
bench get-app --branch main commerce_studio_360 https://github.com/ERPNEXT-PAKISTAN/Commerce-Studio-360.git
bench --site "$SITE" install-app commerce_studio_360
bench --site "$SITE" migrate
bench build --app commerce_studio_360
bench --site "$SITE" clear-cache
```

## Update an existing main checkout

Check for local edits first. Use this sequence only if the checkout tracks this repository’s main history. For older independent branches, preserve the checkout and reconcile its history first.

```bash
cd ~/frappe-bench
SITE=your-site.example
bench --site "$SITE" backup --with-files
git -C apps/commerce_studio_360 status --short --branch
git -C apps/commerce_studio_360 pull --ff-only
./env/bin/python -m pip install -e ./apps/commerce_studio_360
bench --site "$SITE" migrate
bench build --app commerce_studio_360
bench --site "$SITE" clear-cache
```

After either procedure, reload your web and background workers during an approved maintenance window. On a Bench-managed deployment, `bench restart` affects the entire bench.
