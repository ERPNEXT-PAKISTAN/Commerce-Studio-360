# Marketplace order intake

The connectors have been tested with simulated shop responses. Verify them with a sandbox before production. Import actions only stage orders. The separate WooCommerce publishing dialog requires explicit enablement. File imports work without a store.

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

## Single-order imports

Use a System Manager login. Set Marketplace on an enabled Commerce Store to **TikTok Shop** or **Temu**. Use separate store entries for each seller account. Add a private configuration entry as described above, retaining the exact company, reseller and external_account_id binding. The placeholders below illustrate separate entries in the same JSON file. Replace them locally. Never commit the configuration or paste credentials into chat.

```json
{
  "C360-STR-00002": {
    "company": "Example Company", "reseller": "Example Customer",
    "external_account_id": "shop-02", "platform": "tiktok shop",
    "app_key": "REPLACE", "app_secret": "REPLACE",
    "access_token": "REPLACE", "shop_cipher": "REPLACE"
  },
  "C360-STR-00003": {
    "company": "Example Company", "reseller": "Example Customer",
    "external_account_id": "shop-03", "platform": "temu",
    "app_key": "REPLACE", "app_secret": "REPLACE",
    "access_token": "REPLACE", "region": "eu",
    "unshipped_status": "REPLACE_WITH_VERIFIED_STATUS"
  }
}
```

1. Obtain authorized order-read access. Provision tokens server-side and renew them before expiry. No OAuth consent or token renewal screen is provided.
2. Choose **Preview marketplace order**. Enter the exact TikTok Shop order ID or Temu parent order number. Confirm seller, items, units and order status in the seller portal.
3. Choose **Stage for review**. The app fetches the record again and rejects a changed preview. An existing customer, company, marketplace and order reference is skipped.
4. Verify delivery data, each product and the price list in Commerce Order. Confirm identity only after comparing with the seller portal. These actions never create a Sales Order automatically.

TikTok Shop uses [Get Order Detail](https://partner.tiktokshop.com/docv2/page/order-api-overview) for orders awaiting shipment. It counts one unit per distinct line ID. Missing seller SKUs and combined listing components require review. Do not dispatch with masked or incomplete addresses.

Temu uses [bg.order.detail.v2.get](https://partner.temu.com/documentation?menu_code=fb16b05f7a904765aac4af3a24b87d4a&sub_menu_code=9bf33a25319e4d7bbaf5ece4b823b9c3). Confirm the merchant's API region (eu, us or global) and unshipped status for both parent and child orders before configuring. Map the Temu SKU ID as External SKU. Obtain the shipping label, destination and retail price separately. This adapter does not call protected shipping or settlement endpoints.

## Reviewed WooCommerce publishing

This is a manual, single-record action for System Managers. Hourly imports remain read-only. In the WooCommerce entry add `"platform": "woocommerce"`. The existing URL and read credentials are used for preview. Set `currency` to the verified shop currency and `retail_price_list` to a dedicated retail selling price list, separate from the reseller wholesale list.

- **stock** uses a simple, stock-managed product. Under Item → Ecommerce set the store, customer, external SKU and numeric marketplace product ID. The proposed quantity is on hand less the larger of reserved quantity and reserved stock, floored at zero. Verify physical availability, other-channel commitments and pending orders manually. No stock is reserved.
- **price** uses the same mapping and one current regular selling price in the stock unit, excluding batch and customer-specific rates. Check shop tax treatment before publishing. Variations and sale prices are excluded.
- **fulfillment** accepts a Commerce Order number. It proposes changing processing to completed for a verified WooCommerce order marked Delivered after handover and full ERP delivery. Check the shop and courier before approval. It does not buy labels or transmit tracking data.

Open **Preview shop update** and compare the product or order with the shop. Only after sandbox acceptance, provision separate `write_key` and `write_secret` values for that shop and set the specific JSON boolean `allow_stock`, `allow_price` or `allow_fulfillment` to true. Keep unused permissions off. Changing a live shop can trigger emails or other automations. A confirmation rechecks the preview and performs one update. Verify the result directly before retrying an ambiguous response. Successful confirmation records a store comment. Remove the write keys to disable publishing.

See WooCommerce [products](https://developer.woocommerce.com/docs/apis/rest-api/v3/products/) and [orders](https://developer.woocommerce.com/docs/apis/rest-api/v3/orders/).
