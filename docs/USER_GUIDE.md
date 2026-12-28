# Customer orders

Open Commerce Order → Add Commerce Order. Select the ERPNext Customer and click Upload and Process. Upload a private PDF, CSV or XLSX. For ZIP use Process in background. The Import Center opens for review. You can also start there by selecting Customer before uploading. Use one customer per file. Store setup is optional.

Check each order and item against the original. Save orders for review creates one numbered Commerce Order per new order. Background imports also create a job. Open the batch or job to see its order numbers. Each series starts at 00001.

In the Import Center choose Review beside a voucher. Check company, warehouse, recipient, item codes and quantities. Enter a genuine customer order reference if the marketplace ID is unavailable. Leave uncertain references unverified. Direct is used when no marketplace was detected. Save review, then Approve for Draft, then Create Sales Order Draft. Editing an approved order requires fresh approval. Open the draft in ERPNext to check prices, taxes, delivery date and shipping address before submission. Documents shows linked records and their current statuses. Batch completion means every order has a draft. It does not imply delivery or payment.

## Incoming API

POST JSON to /api/method/commerce_studio_360.workflow.receive with ERPNext token authentication for a user allowed to read the Customer and create Commerce Orders. Send one order per request.

    {"customer":"CUSTOMER-ID","external_order_id":"PO-123","marketplace":"Direct",
     "details":{"company":"COMPANY","warehouse":"WAREHOUSE","recipient_name":"Recipient"},
     "items":[{"seller_sku":"SKU-1","qty":2}]}

The response message contains order and status. Review the voucher in the same Import Center. Use a stable company, customer, marketplace and order reference for duplicate checks. API intake does not create an ERPNext Sales Order.

## Daily dispatch

Use Commerce Dashboard to compare customer volumes and open work. Select a bar to filter orders. Order Processing shows the next action. Order Status shows linked documents, print state and outstanding invoice balances. Refresh after another operator posts a document.

1. Import the file in Commerce Import Center and send it to review. Open Order Processing for both API and uploaded orders.
2. Review, approve, create a draft and open the Sales Order. Check rates, dates and quantities before submitting it in ERPNext.
3. Preview the original courier PDF. Select only the source pages needed for the parcel. For orders without PDF pages use Attach courier PDF after Sales Order submission. Use a private PDF containing only that order.
4. Use Print PDF. Check the physical print and barcode before selecting Confirm printed. Cancelled or unsuccessful prints must remain unconfirmed. Reprints are recorded in the timeline. Printing outside this workflow does not change the status.
5. Open the Delivery Note action and check the warehouse and quantities before saving and submitting the ERPNext form for actual dispatch. Continue with the Sales Invoice, then record payment when funds arrive. Existing drafts appear as Open actions. ERPNext permissions apply.
6. Batch and job completion describes import processing. The form summary and Order Status report show downstream progress separately. Payment status is based on linked Sales Invoices. Complete requires full delivery, billing and no positive outstanding invoice balance.

## Order register and customer uploads

Open /desk/commerce-register for one row per order. Filter, tick individual rows or use Select all filtered. Each action shows its eligible count. Review next and Print next open one selected order at a time. Approve selected and Create drafts require separate confirmation and report the result per row. Open next handles the remaining ERPNext forms individually. No bulk action submits stock or accounting records.

Resellers sign in at /commerce-order-upload with a website user linked under Customer → Portal Users. Choose one or several private PDF, CSV or XLSX files. Select the files to preview, check the items and quantities, and submit the selected files. Selection applies to whole files, including every order inside each selected file. Keep matching packing slips and labels in the same PDF. A failed file can be retried separately. Returning customers can see their latest 50 staged orders.

## Analysis

Use the workspace Analytics section. Select daily, monthly or yearly intervals and a date range. Change Group by to compare customer, item, marketplace, courier, shipping service, geography, status, individual order or payment. Click a group or chart bar to open the linked orders. These are operational counts and quantities. One order containing two different products is counted once in each product group.

## Dispatch Center

Open /desk/commerce-dispatch. Filter by customer, courier, action or print state. Select orders and use Picking list to compare stock units against on-hand quantities less explicit reservations for other orders. This snapshot does not reserve stock. The Manifest prints selected rows, including their packing and handover timestamps. A manifest alone does not mark a parcel dispatched.

On Customer → Ecommerce, configure the company, warehouse and courier fallback. Set Default Price List using the standard Customer field. On a saved Commerce Order use Save customer SKU to associate a seller SKU (or external SKU when absent) with an Item for that customer and marketplace. Only save stable product identifiers.

Commerce Settings → Dispatch controls has two optional checks, both off initially. The stock check blocks approval and packing if stock is short. The packing option makes scanning and handover the next workflow actions in Commerce. It does not restrict direct stock or accounting actions elsewhere in ERPNext.

Bulk PDF accepts up to 30 selected unprinted, submitted orders with valid original PDF pages. It includes every assigned page, including packing slips. Use individual preview to choose fewer pages. Confirm only after all pages printed successfully. Reprints require a reason. Scan one barcode per unit in Verify packing. After the full Delivery Note is submitted, scan the courier tracking number in Courier handover. Each dispatch reference can be confirmed once. For partial shipments use standard ERPNext handling.

## Returns, replacements and claims

A reseller signs in at /commerce-claims or uses Returns and claims on the upload page. Select one ordered product, quantity, reason and request. Submit separate claims for different products. An order must have mapped items. Open, approved and resolved product claims count against the original quantity. Rejected claims and Other issue requests do not consume units.

Staff open /desk/commerce-claims or New claim on a Commerce Order. Check the evidence, original order and quantity. Attach private evidence if needed. Approve or reject with a response visible to the customer. Approval records a decision only.

- Return and credit requires a submitted return Delivery Note before a credit note. Return only requires just the return Delivery Note.
- Credit only creates a financial credit against a submitted invoice without stock movement. A credit note does not pay out a refund.
- Replacement creates a no-charge draft Sales Order for the same item. Check delivery, warehouse and totals before submitting.
- Other issue can be resolved with a written response.

Use Next document for each draft. Review and submit separately in ERPNext. For serialized items, bundles or fixed adjustments, prepare the single-item return in ERPNext and use Link existing return. The product, quantity, UOM and original order must match. Resolve after the required documents have been submitted. The customer sees the latest response and status.

## Reseller account

Sign in with a portal user linked to exactly one enabled Customer. Open
[My account](/commerce-account) from Upload orders or Returns and claims.

1. Choose **Upload orders**. For CSV, download the template and use one row per item. Repeat the same order ID on all lines of that order. Use a different ID for each separate order.
2. Return to **Tracking** and search by your order reference or courier tracking number. Orders awaiting confirmation can show Under review. A confirmed Sales Order number appears after submission.
3. Open **Sales orders**, **Deliveries** or **Invoices & credits** to download submitted documents. Drafts are private. **Payments** lists posted payments.
4. In **Statement**, select a date range and press **Apply dates** before printing or downloading CSV. Earlier activity is included in the opening balance. Balances are separate for each company and account currency. A negative balance is a credit. The invoice card adds positive outstanding amounts only. Unallocated payments can make the statement balance differ from this card.

These pages do not submit ERPNext documents or allocate payments.

## Dashboard and marketplace intake

Open **Commerce Dashboard** and filter by creation dates, marketplace or courier.
The handover metrics measure time from Commerce Order creation to recorded
handover. The 24-hour percentage includes only completed handovers with valid
timestamps. A dash means there is no measured handover. Reset filters restores
all visible orders. For direct shop imports see [WooCommerce setup](MARKETPLACES.md).

## Reviewing attachments and downloading customer PDFs

On [Submit orders](/commerce-order-upload), choose files or drop them into the upload area.
Use **View** to inspect the file. Viewing CSV or Excel uploads a private copy.
Excel previews use the active sheet and saved cell values. A preview shows up to 100
rows and 40 columns, with up to 300 characters per cell. Extraction reads the full
supported data range. Save legacy XLS files as XLSX first.

1. Select the files to process. Click **Extract selected files**. Keep matching pages
   together in one PDF. For a JPG, PNG or WebP image the portal generates a private
   single-page PDF for OCR. The saved attachment is the PDF copy.
2. Compare the original and extracted data. Check source pages, quantities, recipient,
   shipping address, tracking, references, variants and SKUs. Use **Expand** for a
   larger view. Use **Add item** or **Remove item** to correct missing or extra lines.
3. Check each selected file and click **Submit selected files**. Files with missing
   lines must be corrected or deselected. Unknown order references can remain blank
   for staff review. Only the original uploader can reopen an attached source from
   recent orders while still linked to that Customer.
4. Under [My account](/commerce-account) use **Customer PDF** on submitted orders,
   invoices and deliveries or **Statement PDF** after applying dates. The QR code
   contains the document reference. The Code 128 barcode carries the same reference
   or a short identifier printed below it for long or non-ASCII names. Neither grants
   access to documents. The standard ERPNext PDF remains available.

The new PDF layout requires DejaVu Sans regular and bold (fonts-dejavu-core on Ubuntu).

## Upload receipts and decisions

Customers open [My uploads & status](/commerce-submissions) from My account or
Submit orders. Each file saved through the portal has a C360-UPL number. Selecting a
local file alone does not upload it. Extracting files or previewing spreadsheets
saves a private copy that company reviewers can see. Use the status cards, dates
and search to filter. Expand Activity & order details for customer-visible reasons,
batch, orders, courier milestones and submitted delivery and billing references.

- **Uploaded / Ready to submit** means a private file exists. Check the submission
  timestamp before assuming it reached the company queue.
- **Needs attention / Extraction failed / Submission failed** means review the
  explanation. Correct the preview on the upload page or use **Send for manual
  review** from the receipt. A group is a parser result, not a confirmed order.
- **Manual review** means the company has a request. **Accepted** means a reviewer
  agreed to process the file. This step creates no transaction.
- **Submitted** means orders have entered staff review. **Partial** includes skipped
  duplicates. **Duplicate** can link the original batch. **Rejected** includes a
  reason in the activity. **Approved** means ready for draft or already drafted.
  Check individual order details for downstream progress.

Staff open [Submission inbox](/commerce-submissions?staff=1) from Commerce Dashboard.
System Managers and Sales Managers can inspect submissions. Filter by Manual review,
view the file, then accept for processing, reject, or mark duplicate with a customer-safe
reason. Accepted files have **Process in Import Center**. Verify order boundaries,
customer, references, quantities and prices before proceeding. For staged orders expand
the activity, open the Commerce Order and complete review. The inbox supports rejection
before approval and approval of Reviewed orders. Reasons entered here appear to the
customer. Keep private notes in ERPNext. Refresh to see changes.

Existing records recovered from private files retain the original attachment date.
Reanalysis is dated when it ran. A missing submission date means no submission event
was recorded. Earlier unrecorded clicks and staff decisions cannot be reconstructed.

## Large PDF orders

In [Submit orders](/commerce-order-upload) or [Commerce Import Center](/desk/commerce-import-center)
select the original PDF. Keep the browser page open to see background progress.
PDFs larger than 4 MiB are sent privately in 4 MiB chunks. The Commerce Settings
file limit applies to the assembled PDF. The default is 100 MiB. Only one large
transfer per login should be active at a time. Choose a decrypted PDF of at most
1,000 pages for the preview. Long jobs have a one-hour timeout. Image-heavy scans
can require smaller batches. Split between orders, keeping all parcel labels and
packing slip pages together.

A long-queue worker is required. For more than 20 pages, files over 4 MiB, or
files above the interactive page setting, the preview shows queue and page
progress. The original is unchanged. Preview results are cached privately for
up to an hour. If interrupted, open [My uploads](/commerce-submissions) and use
**Review saved PDF** on an open receipt to extract again. Edits made only in a
browser are not saved until submission. Check the batch status before retrying.

- DPD labels and slips can be separated. Compare the order and tracking references
  and verify that the marketplace and destination are correct.
- For Temu compare every goods SKU and variant. A purchase order can have several
  parcels. The review notes list their tracking numbers. A split parcel order needs
  manual fulfilment review. Do not confirm single-label dispatch for a split shipment.
- On Royal Mail labels compare printed multipliers and overprinted product names
  with the original. A fulfilment or tracking number is not proof of an order ID.
- Resolve missing slip pages and uncertain quantities before approval. Duplicate
  references can occur across different files. File counts are not sales totals.

## Compare source items with ERPNext

For a new upload, choose **Compare all items** in the Import Center. Select a line to inspect its source page and edit the ERPNext selection before staging.

For an existing import, open **Commerce Import Batch → Compare items**. Open the same action on a Commerce Order to focus on one order. Avoid uploading the same file again.

1. Filter by **Missing** or **Suggested**. Compare the source name, SKU, variant and quantity against the PDF. Check any packing-slip warnings before approving.
2. Choose **Select item** for a blank line or **Correct** for a wrong selection. Check the ERPNext name, group and unit. Select the specific sellable variant.
3. Keep **This row only** for a one-off correction. To reuse a stable identifier, choose **Remember SKU for customer**. This uses Seller SKU first and falls back to External SKU. Where no reliable SKU exists, remember the name and variant together. Saving a mapping requires Item write access.
4. Click **Save & verify item**. Check other suggested rows individually. A changed selection requires order review again. Check the wholesale rate, quantity and order identity before approval. Rejected orders and orders linked to a Sales Order are locked here.

To maintain mappings manually, open **Item → Ecommerce → Reseller and Marketplace SKUs**. Add a row for each reseller and variant. Match the marketplace spelling and leave Store empty for a customer-wide mapping within that marketplace. For Temu, copy Goods SKU ID to External SKU and Product SKU ID to Seller SKU. Alternatively copy PDF Product Name and PDF Variant exactly, including a blank variant when none was imported. Enable automatic matching and save. Reserve Item → Barcodes for shared product identifiers. Never enter a courier tracking number as a product barcode.

## Courier and product tracing

In Item Review search for the tracking number to see every product row on that shipment. Compare **Contribution SKU** and **Attributes** in Source identifiers with the ERPNext item barcodes. A matching barcode is labelled separately. A reseller can use a different Contribution SKU for each Attributes value. Enter them together on Item → Ecommerce and choose the customer and marketplace. Do not use a tracking number as a product identifier.

Open Commerce Order → Delivery for the shipping address, printed destination and decoded destination when available. Inspect **Courier and delivery details** for route codes, package count, references, service, label weight in kg and return address. **Source evidence** retains the extracted label and packing slip text. Check the private original for illegible or omitted fields. Restrict access to staff handling orders because the source contains personal data.

Royal Mail, Evri and DPD layouts have sample-based extraction. For other carriers, the generic reader requires a recognised carrier heading and a single labelled tracking reference. Verify these shipments manually. For spreadsheets and incoming API requests use tracking_number, carrier, shipping_service, weight_kg, reference_1, reference_2, consignment_number, service_code, routing_details and return_address. Preserve leading zeros in identifiers by formatting columns as text.

## Verify several missing items

Open a batch and choose **Compare items**. Filter to the customer or product you want. The preview uses all matching filtered rows across pages, up to 100 per request.

- **Preview suggestions** shows missing lines with a unique current match.
- **Match same SKU** lets you select an ERPNext Item once for repeated lines with the same customer, marketplace, store, identifiers, description and variant. The selection applies only to this batch. Save reusable mappings on Item → Ecommerce.
- Check the source, tracking number, quantity, ERPNext item, unit and wholesale rate. Tick individual rows or use the header checkbox. Click **Save & verify selected**.

Rows with warnings, existing selections or linked Sales Orders require individual review. If an order or price has changed, refresh and preview again. A missing wholesale price still requires correction before approval. This action does not approve an order or create a Sales Order.

## Check orders before approval

Open **Order Register**, filter by batch or customer, select up to 100 orders and choose **Check selected**. The dialog lists missing references, ERPNext items, quantities, warehouse, price list and wholesale rates. Missing tracking numbers are displayed separately. Duplicate tracking numbers block approval, draft creation, courier printing and handover. Matching ignores case, spaces and hyphens across active orders. Inspect the carrier labels and resolve duplicate orders before proceeding.

Use **Fill missing prices** to copy available positive rates from the selling price list into checked orders. Existing positive rates stay unchanged. When a price is unavailable, maintain the ERPNext selling Item Price for the correct customer, unit and price list, then check again. Review updated orders before approving.

**Approve selected** applies to reviewed orders. **Create drafts** applies to approved orders. Each dialog starts with all boxes clear. Check the warnings against the original PDF and select only the orders you intend to process. Each order is saved separately. A failure leaves earlier successful orders intact. ERPNext performs additional validation at save time. Draft creation does not submit the Sales Order.

## Additional courier labels

In **Commerce Settings → Courier PDF recognition**, add one literal rule per line, using the carrier name, printed heading and tracking field label separated by vertical bars.

    Example Express | EXAMPLE PARCEL | Shipment no.

For this example the heading must start a line. A line like `Shipment no. 0012345678` supplies the tracking number. The identifier must contain 8 to 32 letters, digits or hyphens. Use up to 40 rules. Ambiguous matches stay unresolved. A generic match requires manual verification and does not replace a built-in carrier parser. Preview the PDF again after changing rules. Existing orders are unchanged.

## Dispatch and shipment tracking

1. In Dispatch Center choose **Scan parcel** and scan the courier tracking number. The scanner opens a single matching active order. If two records share that number, resolve the duplicate first.
2. Submit the Sales Order in ERPNext and confirm printing of the original courier PDF. Use **Verify packing** and scan each product barcode on its own line. Submit the Delivery Note for the complete shipment.
3. Select packed and delivered orders. **Manifest** creates one printable section per company and courier. Check missing weights and obtain a signature. Printing the manifest leaves handover unconfirmed.
4. Choose **Courier handover** and scan the parcel label. Use **Shipment update** to record an observed status and evidence. The order timeline retains the update. Customers see the shipment status and date in their account. Internal notes stay with staff.
5. Use **Returns** for a claim. Verify the order, item and quantity before approving. Use **Next document** to prepare the return and credit documents for ERPNext review. For an approved or resolved claim with a submitted credit note and outstanding customer credit, **Review refund** opens an unsaved Payment Entry. Confirm the recipient, bank, currency and amount before saving. Allocated credits and duplicate draft refunds require separate review.

### Optional AfterShip lookup

Tracking is disabled by default. Use only with an authorised AfterShip account where the shipments are already registered. The hourly job reads up to 50 handed-over shipments per run, oldest check first. It sends the tracking numbers to the [AfterShip tracking list API](https://www.aftership.com/docs/tracking/2026-07/jh865r66gc6hi-get-trackings). It does not register shipments or send addresses.

An administrator must provision the site configuration key `commerce_aftership_key` through the server's secret-management process. Set `commerce_aftership_carriers` to a JSON object mapping each exact Commerce carrier name to its verified AfterShip slug. Keep credentials out of the repository. Enable hourly lookup in **Commerce Settings** only after checking the account, mapping, permissions and provider terms. Verify the scheduler is active. A unique carrier and tracking match is required. Last tracking check indicates a lookup attempt, not confirmation by the courier. Delivered, returned and expired records stop polling. Inspect Scheduled Job Log for failures.

### Margins and settlements

Open **Margins and settlements** as a System Manager or Accounts Manager with ERPNext Gross Profit and Sales Invoice access. Select a company, optional customer and invoice posting dates, then refresh. The report includes all submitted sales channels for customers with a visible non-rejected Commerce Order. Compare gross profit in company currency with current receivables grouped by party account currency. Expand the document count to review invoices and credits. These balances do not include separate marketplace payout reconciliation, platform fees or courier charges unless reflected in the underlying ERPNext figures.

### Tracking without a subscription

Leave **Enable hourly AfterShip lookup** off. In Dispatch Center, Order Register or Commerce Order, use **Track parcel** beside the tracking number. Customers can use the same links in My Commerce Account or the upload history. Evri and Royal Mail links include the parcel reference when opened. If the courier asks for the tracking number, click **Copy number** and paste it on the official site. Evri may request the delivery postcode. DPD UK, DHL, UPS and FedEx open their official pages. Unknown couriers have a copy button only.

The courier page opens separately. Checking a parcel does not change ERPNext. For a printed shipment with a submitted Sales Order, use **Dispatch Center → Shipment update** to record the status and evidence. The customer can then see the saved status.

Use **Copy link** to copy the parcel link when available, or the courier website for manual entry. To enter a number yourself, use **Copy number**, click the courier domain (for example, **evri.com**) and paste the number into the new tab. Only share a parcel link with the intended recipient.

### Check a marketplace payout CSV

In **Margins and settlements**, select the company and reseller customer, then click **Check payout CSV** and download the header template. The file defines the period independently of the report date filters. Use one row per external order and format order IDs as text to preserve leading zeros. Use UTF-8 CSV up to 500 rows and 500 KB.

```csv
marketplace,external_order_id,currency,gross,fees,shipping,refunds,net_paid
Demo,0001,GBP,25.50,1.10,2.30,0,22.10
```

Enter fees, shipping deductions and refunds as positive amounts. Expected net is gross less all three deductions. A negative difference means the reported payment is lower than expected. Review repeated references and split payouts manually. Matching checks company, customer, marketplace and external order ID. A matched row confirms statement arithmetic and the order reference only. It does not confirm bank receipt, compare ERPNext invoices or post transactions.

### Save and revisit a payout

After previewing a CSV, choose **Save statement** and enter the provider reference and statement date. This stores a numbered Commerce Payout Statement, including flagged rows, without posting or allocating amounts. Use **Saved statements** in Margins and settlements to reopen it. Duplicate references and equivalent file contents are blocked within a company and customer, even when rows are reordered. Partially overlapping statements still require manual review.

The statement keeps its original data and initial exception count. Open it again to see current order checks, submitted Sales Orders, linked submitted invoices, credit notes and Payment Entries within your permissions. Totals are separate for each currency and include repeated rows. Whole-invoice outstanding balances may cover several orders. Marketplace gross and deductions are separate from wholesale amounts. A payment link alone does not prove that the marketplace payout cleared the bank.

## Match a marketplace deposit

1. Import the bank statement into ERPNext. Open a saved Commerce Payout Statement and choose **Bank matching**.
2. Check the invoices and bank reference. Select the correct unallocated deposit for the exact payout amount. Candidates cover seven days before through thirty days after the payout date.
3. If the invoice equals gross sales, choose company expense accounts for commission and shipping and a cost center. If the invoice already equals the net payout, reseller deductions stay off the company ledger.
4. Choose **Review unsaved Payment Entry**. Verify the customer, bank, invoice allocations and deductions in ERPNext before saving and submitting. Close without saving to discard.
5. Reopen **Bank matching** and confirm **Reconcile submitted payment** only after checking the bank transaction. This updates bank clearance. The linked deposit appears on subsequent reviews.

Use ERPNext directly for partial settlements, refunds, currency conversions and statements over 100 rows. Resolve mismatches before recording a receipt. With Gross Profit access and matching totals, contribution estimates invoice net sales less product cost and company deductions. It excludes overhead.

## Finance dashboard

Open Margins and settlements at /desk/commerce-settlements. Select a company, optional customer and dates, then click Refresh. Invoice posting dates filter sales and balances across all channels for Commerce customers. Aging uses current outstanding balances and today's date. Credits appear separately.

The marketplace table uses statement dates. Reported fees and shipping can include reseller expenses. Open invoices are already part of receivables when both date filters include them. Repeated invoice links within the selection and uncertain matches go to review. Click a statement to inspect it. For more than 50 statements, narrow the selection.

## Customer finances

From Submit orders or My account choose **My finances** (/commerce-finance). Sign in with the portal user linked to one Customer. Open invoices and credits cover all dates and are grouped by company and account currency. Click an invoice number for a customer PDF.

Choose From and Through and click **Apply dates** to filter payments and statement downloads. The PDF and CSV include ledger opening and closing balances. These can differ from open invoice totals because the ledger includes advances and other entries.

## Credit review and payment reminders

In Margins and settlements select Company and Customer, then click **Credit review**. Accounts Managers and System Managers can review ERPNext exposure and the credit limit. The reminder covers visible overdue invoices across all dates, including the grace period. Review the text and use **Copy reminder** to share it manually. Customers see overdue balances on My finances. No automatic messages are sent.

In Commerce Settings under Customer Credit Controls, both holds start off. Enable them independently.

- Overdue hold blocks approval and draft creation when a submitted invoice still has a positive balance beyond the grace period. With five grace days, the first blocked day is six days after the due date.
- Credit hold checks ERPNext exposure plus wholesale items before taxes against the effective customer, group or company limit. It respects Sales Order bypass. Foreign pricing is held when a limit applies. Unsubmitted drafts do not reserve credit.

After Accounts resolves the balance, retry the action. Existing ERPNext documents remain unchanged. ERPNext submission checks still apply.

## Exchanges and courier claims

Customers can open /commerce-claims, choose Exchange and describe the desired item. Use Replacement for the same product without a required return. For damaged or lost parcels, choose the corresponding reason.

In /desk/commerce-claims open the request, check the order and evidence, and approve or reject with a customer response. For an exchange, choose a saleable item with the original unit of measure. Use Next document to draft the return Delivery Note or link an existing submitted return. After submission, use Next document again for the no-charge replacement Sales Order. Check and submit separately before resolving. Handle price differences manually in ERPNext.

For approved or resolved claims, use Courier: Filed after filing with the carrier. Enter the case reference, requested amount in company currency and an internal note. Record approval with the awarded amount or record a decline. After receipt, record Received with the receipt reference. These updates log events only. Reconcile actual receipts separately in ERPNext.

The customer sees the approved exchange item and credit or refund progress. A settled credit alone does not establish a refund. Refund recorded requires a submitted outgoing customer payment allocated to the credit note. Courier compensation is internal.

## Warehouse checks

In Dispatch Center (/desk/commerce-dispatch), select orders and choose **Picking list**. Print the sheet. Each stock item shows the warehouse, available stock, shortage and quantity allocated to each order. Tick the paper checklist as you pick. Printing does not reserve stock.

After confirming the courier label print, open **Verify packing** for one submitted Sales Order. Scan one ERPNext Item Barcode per line. A barcode with a pack UOM counts its converted stock quantity. Delete a line to undo it. Missing, excess, unknown, ambiguous or unexpected scans block confirmation. The server rechecks all quantities when you confirm. Closing before confirmation discards the scans.

After packing and full delivery, select shipments and open **Manifest**. Optionally scan tracking numbers and press Enter to check parcels against the selection. Duplicate scans do not increase the tally. This tally lasts only while the dialog is open. Print the courier sheets for signature and use **Courier handover** on each order to record the actual transfer.

## Scheduled WooCommerce staging

System Managers can configure an optional [read-only WooCommerce connection](MARKETPLACES.md#optional-hourly-staging) in Commerce Store. Check **Sync history** for completed and failed runs. Use **Retry import** on a failed run. Review staged orders in Order Register before creating drafts.

## Customer email alerts

As System Manager, open Finance dashboard → Customer alerts or /desk/commerce-customer-alert. Create a subscription for one company, customer and enabled Website User. The email address must be that user's login and the login must belong to exactly one customer. Use a separate subscription for each authorized recipient.

1. Select daily order updates, weekly payment reminders or both. Enter the number of extra days after the due date to allow before a reminder.
2. Leave Enable scheduled email unchecked, save and choose Preview email. Preview includes eligible overdue balances even within the seven-day waiting period.
3. After verifying the address, outgoing mail configuration and recipient authorization, enable and save. Order changes are tracked from activation. The daily job includes up to 50 recently changed orders. Reminders include open overdue invoices for the company and customer across all sales channels, grouped by account currency.
4. Check Last result and Latest queued email. Queued means the message entered ERPNext Email Queue. Verify delivery there. Disable the subscription to stop future checks. Review any previously queued messages separately.

## Courier, returns and item performance

Open Returns & Claims → Courier & returns. Select company, optional customer and import dates, then Refresh. The report groups current outcomes by courier and marketplace. Claim rate counts each order once even with several claims. Damage and open claim counts use individual claims. Awards awaiting receipt count approved courier claims. Rejected records are excluded.

System Managers can also open Courier & returns from the Finance dashboard. Item margins is available there to authorized finance users with Gross Profit access. This report uses invoice posting dates and includes only ERPNext Gross Profit item rows linked to Commerce Sales Orders for the same customer. Rows without a matching Sales Order are excluded. Gross profit excludes marketplace fees and overhead. Check Bank matching for statement-specific contribution.

## Orders from ERPNext email

Use the existing ERPNext Email Account for incoming mail. A dedicated orders address is useful for keeping order files separate from signatures and correspondence. If the mailbox fetches unread messages only, let ERPNext fetch the message before opening it in another mail client. No mailbox credentials belong in Commerce Studio.

1. Open **Commerce Import Center → From email** as System Manager or Sales Manager with mailbox, attachment and import permissions.
2. Search by sender or subject and adjust the received dates. The initial range covers the last month. Each page checks up to 50 incoming messages. Open the original email by clicking its subject.
3. Verify the sender and choose the ERPNext Customer explicitly. Select up to 20 attachments belonging to that customer. A sender address alone does not prove customer identity.
4. Choose **Open selected for review**. This replaces the current sources, so finish any pending corrections first. Select each source in turn. Check order separation, items, quantities and addresses before using **Send to review**. Use **Process in background** for ZIP and large documents.
5. The staged batch has a link back to the original message in its timeline. The email keeps its attachment. The inbox shows the linked batch when the original file URL matches. Image conversions have a separate PDF URL. Exact duplicate files are checked again at staging.

Supported private files are PDF, CSV, XLSX and ZIP. Turn on **Include images** for single-frame JPEG, PNG or WebP images up to 18 megapixels. This can include signatures. Convert older XLS spreadsheets to XLSX. Files without a supported extension and public attachments are excluded.

For a manual reply, open the original message in ERPNext and use Reply after checking the recipient. For scheduled emails, use **Commerce Customer Alert**. Review the preview and enable it only for an authorized recipient. ERPNext handles outgoing mail through Email Account and Email Queue. Selecting or staging an attachment never sends a reply or submits a Sales Order.
