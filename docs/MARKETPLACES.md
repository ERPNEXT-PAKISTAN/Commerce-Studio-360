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
The framework currently supports manual pulls only.
