# Commerce Studio 360 release checks

Use a dedicated ERPNext v16 staging bench. Review local changes, installed apps,
ERPNext and Frappe versions and dependency conflicts first. Verify OCR languages
with tesseract --list-langs. Confirm sufficient disk space. Protect private files,
database backups and site encryption keys and test restore on a separate bench.

Run from the bench root replacing site1.local with the target staging site. Review the output
and stop on failure at each step. Run migration only for reviewed schema changes.
It invokes hooks from every installed application. The current release
adds composite indexes. Allow time for index creation on large tables.

```sh
bench --site site1.local backup --with-files
bench --site site1.local list-apps
bench --site site1.local migrate
bench build --app commerce_studio_360
bench --site site1.local clear-cache
bench --site site1.local execute commerce_studio_360.release_check.run
env/bin/python -m commerce_studio_360.tests.benchmark_orders
bench doctor
```

Verify asset links, web and worker health, queues, Socket.IO, error logs, restricted
portal access and document downloads. Check the dashboard as a sales manager.
Rehearse duplicate upload, an unmapped SKU, wrong customer access, dispatch and
returns on disposable data. Compare the statement with the ERPNext ledger.
Measure full staging and report response time with realistic volumes separately
from CSV parsing. Verify the [marketplace connection](MARKETPLACES.md) on an
authorized test store. Do not enable unattended sync or posting.

For a production change obtain maintenance approval and record each deployed Git
revision. Reload only approved services when required. On failure disable the
connector and revert to the recorded release. For schema changes rehearse restoring
matching database and file backups in isolation before any approved cutover.

## Client acceptance

1. Confirm the expected company, selling currency, warehouse, reseller Customer, portal login and selling price list. Configure reseller aliases in Item → Ecommerce. A fresh installation does not transfer source-site records.
2. Run the deployment helper in verify mode as the bench owner. Check the scheduler, short and long workers, worker logs and the Commerce Studio 360 desktop icon. Keep a protected copy of the backup off-server.
3. Test a synthetic multi-order attachment on staging. Compare quantities and item mappings, stage it twice and verify the second import skips duplicates. Do not submit stock, sales or accounting fixtures on the live company.
4. Test a restricted customer login. Check that only that customer's orders, invoices and statements appear. Check staff access separately.
5. For email intake configure the client's incoming Email Account and mailbox permissions. Check a private sample attachment in Import Center → From email. Verify the original message retains its attachment. Test outbound mail with an authorized recipient and confirm delivery independently of queue status.
6. Keep shop writes, scheduled imports and customer notifications disabled until their owners approve the recipient, credentials and sandbox results. The private marketplace configuration lives outside the app and outside the standard files backup. Provision it separately for each server.
7. Keep the pre-change revision, site encryption key, database and file archives together under restricted access. Stop on errors. Before rollback, assess any new transactions and restore the matching code, configuration and data on an isolated bench first.

## Check spreadsheet preview

Download [client-preview.csv](client-preview.csv). In Commerce Import Center, select a Customer, leave Store blank and preview the file. Expect two orders with three item rows and four units total. DEMO-A has three units and DEMO-B has one. Unmapped demo SKUs are expected. Stop at preview and discard the sample without staging it.

## Isolated acceptance checks for approval and fulfilment

Use a disposable staging database, private files and isolated queues with outbound email, integrations and scheduling disabled. Use synthetic orders. Never submit test vouchers on a client company.

1. Upload a two-order CSV from a linked portal user. Repeat the same file under another filename. Confirm the duplicate points to the original batch and the order count stays at two. Verify a second reseller cannot open the receipt or see its vouchers.
2. Use an already mapped item with a catalog rate of 600. Enter a reviewed wholesale rate of 100 for two units without changing the item or price list. Finalize and create the draft. Confirm the approved order and draft both retain 100. A changed price during approval must stop approval for review.
3. Submit the Sales Order, attach a synthetic courier PDF, confirm printing, scan both units, submit the Delivery Note and confirm handover. Verify stock ledger quantity −2. Submit the invoice and payment. Check that invoice and payment debits equal credits, the balance is zero and the order shows Complete.
4. Return one unit for credit. Submit the return and credit note using the original rate. Refund the credit and check the claim shows Refund recorded. Cancel the refund and verify the credit reopens. Exchange the second unit and confirm the replacement order is free. Check the courier recovery log separately from financial postings.
5. Cancel an independent submitted Sales Order before dispatch. Confirm that the next action opens the linked order and does not allow dispatch.
6. Select a private CSV attachment on a received Communication and preview its orders. Verify live inbound mail, outbound notifications, physical printing and authenticated marketplace operations separately with the client.
