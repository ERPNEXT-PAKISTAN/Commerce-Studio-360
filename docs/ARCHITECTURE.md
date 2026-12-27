# Architecture

## Modules

- `commerce_studio_360/commerce_studio_360/doctype`: reseller stores, SKU mapping, import batches, staged orders, and item rows.
- `commerce_studio_360/commerce_studio_360/page/commerce_import_center`: Desk review page with original-file preview and editable extraction.
- `commerce_studio_360/importers/pdf.py`: local text/table/barcode extraction and reference-based page grouping.
- `commerce_studio_360/importers/tabular.py`: streaming CSV and read-only XLSX mapping and grouping.
- `commerce_studio_360/api.py`: authenticated private-file preview and review-only staging.
- `commerce_studio_360/install.py`: idempotent desktop launcher setup.

A source adapter returns one normalized record per external order. PDF pages are joined by exact order ID, purchase order ID, package ID or tracking number, never by page position or shipping address. The normalized identity is `(company, marketplace, store, external_order_id)`. Missing or ambiguous identity stays in staging. A unique database key and application validation prevent duplicate scoped orders, including CSV/PDF retries. The source file SHA-256 prevents staging the same complete file twice.

## Trust boundaries

Reseller is an ERPNext Customer; the shipping recipient is separate. Store settings link Company, price list, warehouse, and customer. Marketplace retail price and wholesale rate are distinct staged item fields. Only approved exact SKU mappings can fill an ERPNext Item automatically; ambiguous matches stay unmapped. System Manager and Sales Manager are the initial internal roles. Reseller portal access is deferred until backend record isolation is implemented.

Files must be private and within the site's private upload directory. The interactive preview limits sources to 25 MB and PDFs to 20 pages. Large-batch background processing and OCR are future work. No customer document is sent to an external AI service. No Sales Order or ledger entry is created by any available API.

## OCR fallback

The PDF adapter extracts native text and tables first. If a page has fewer than four useful native text tokens, it renders that page locally and runs Tesseract English OCR while also decoding barcodes. It marks OCR-derived pages for review. The source PDF remains private and unchanged. This is a page-level fallback, not a confidence-calibrated document classifier; weak native text that passes the token threshold may still need manual correction.

## Pending Phase 2B components

`Commerce Import Template` stores validated JSON header mappings for CSV/XLSX files. `Commerce Settings` holds operator limits. `Commerce Import Job` tracks a Frappe `long` queue task and links to a review-only Commerce Import Batch. The worker uses the existing parser and staging path and checks cancellation between PDF pages. It writes generic failures into the job record; customer data is never deliberately copied into error summaries. Site schema sync and service reload are required before these components operate in production. The worker currently holds a whole-document parser result in memory; a bounded streaming implementation is still required for very large PDFs.

The ZIP adapter validates central-directory metadata before extraction and streams each allowed entry into an automatically cleaned temporary directory. It stages each entry's orders through the existing scoped identity path. A failed entry can leave other valid entries available for review, but retry/export management is still pending.

Store context supplies company and warehouse defaults. The Item suggestion API uses an existing approved store mapping first, then exact ERPNext Item code and a capped fuzzy name search. Suggestions require a user selection and do not create an approved mapping. A Commerce Order validates warehouse company before saving.

## Draft Sales Order handoff

A Commerce Order must have its source-confirmed external order identity checked by an operator, an enabled Commerce Store with its existing reseller Customer and matching Company, a valid warehouse, mapped ERPNext Items and positive quantities. `Mark Ready for Draft` enforces those conditions. `Create Sales Order Draft` calls a permission-checked backend method that builds and inserts one ERPNext Sales Order in draft state, sets item quantities/UOM/warehouse, records the Commerce identity in remarks, links the Sales Order to the Commerce Order and copies its private source file when available. The operation is idempotent through the Commerce Order link and scoped identity key. It never submits the Sales Order.
