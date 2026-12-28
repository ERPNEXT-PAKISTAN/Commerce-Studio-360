# Marketplace order intake

The WooCommerce adapter is a local test implementation pending authorized store verification.
It reads processing orders only. It does not update the store, submit ERP documents,
reserve stock, issue refunds, or sync inventory. Manual imports still work without a store.

## Connect one store

1. As System Manager open **Commerce Store**, select the reseller Customer, Company,
   Currency and Warehouse, set Marketplace to WooCommerce and give the shop a unique
   External Store Account ID. Save and enable the record. Note its voucher number.
2. On an authorized WooCommerce test shop issue a **Read** REST API key using the
   [official guide](https://developer.woocommerce.com/docs/apis/rest-api/authentication/).
   Check the [orders API](https://woocommerce.github.io/woocommerce-rest-api-docs/#list-all-orders).
3. As the bench owner, provision a file at sites/SITE/private/marketplaces.json with
   owner-only mode 0600. Keep this outside private/files, Git and chat. Restrict backups
   and use a secrets manager to provision it where available. This is a plaintext file.
   Use the shop root over HTTPS with no redirects. Use the actual ERPNext document IDs.

```json
{
  "C360-STR-00001": {
    "company": "Example Company",
    "reseller": "Example Customer",
    "external_account_id": "shop-01",
    "url": "https://shop.example.org",
    "key": "REPLACE",
    "secret": "REPLACE"
  }
}
```

4. Reopen the store. Choose **Preview WooCommerce orders**, a date range of up to 31
   days in shop local time and page 1. Compare references and quantities with the shop.
   Choose **Stage new orders for review** and confirm. Repeat for each page. Re-preview
   if the source changes or the shop rate limits requests. Check adjacent dates at midnight.
5. Open **Order register**. Verify identity, destination, shipping details, item matches,
   quantities and wholesale prices. A remote line price is retail information.
   For corrections to an existing order use manual review. Previously staged orders
   are skipped by company, reseller, marketplace and order number. Shops that reuse
   numbers for the same reseller and marketplace require manual comparison.
6. To disconnect, disable the store, revoke the remote key and remove its local entry.

## Adapter contract

Register a lowercase marketplace name in commerce_studio_360.connectors.REGISTRY.
Adapters take operator-controlled config, start date, exclusive end date, page and
currency. Return normalized order dictionaries and page count. Keep credentials out
of order metadata. Validate each platform against an authorized sandbox before use.

## Optional hourly staging

Test the manual preview first. Only a System Manager can enable **Stage processing orders hourly for review** in Commerce Store. Save the enabled WooCommerce store. The scheduler queues a separate long job for each opted-in shop. **Stage now** requests the same job without waiting for the next hour. This setting is independent of courier tracking.

Each run uses yesterday and today by site date, interpreted as shop calendar dates. It reads up to five pages of 25 processing orders, checking each page with new orders again before staging. Existing identities are skipped. New orders still require staff review. No Sales Orders are created by the job.

Use **Sync history** on the store or open /desk/commerce-sync-log. A completed run shows staged and skipped counts. The summary lists new Commerce Order numbers. **Store orders** opens the store's full order list. Logs are saved when processing ends. For a missing log, check the long queue and scheduler logs.

- A page failure rolls back that run's staged orders. Check the shop and use **Preview WooCommerce orders** to diagnose the problem. Choose **Retry import** on the failed log to request the original date range with current shop data. The next hourly run checks its normal rolling window.
- For more than five pages, delayed changes to older orders, time-zone boundaries or downtime beyond the rolling window, check the affected dates manually. A successful run cannot establish that every order in a changing remote shop has been seen.
- Disable hourly staging to stop new automatic runs. Disabling the store also stops manual pulls. Neither change reverses records already staged.

Before production use, compare a sandbox shop with the imported references, dates, currencies and quantities. Verify a second run skips prior references, then test revocation and retry. No working store credentials are included.
