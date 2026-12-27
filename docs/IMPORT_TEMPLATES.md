# CSV and XLSX mapping

One source row represents one product row. Use a stable external order ID on every row of the same order. Suggested headers include `Order ID`, `SKU`, `Seller SKU`, `Product`, `Quantity`, `Recipient`, `Address`, `Postal Code`, `Tracking`, and `Marketplace`. The import page allows column choices to be corrected before preview.

For reseller orders, provide or select Company, marketplace and Commerce Store during review. Billing Customer comes from the Commerce Store; shipping recipient comes from the source order. Marketplace retail price is kept separate from wholesale rate. Blank IDs are never combined by recipient or address. Conflicting addresses within one order are flagged for review.

Saved reusable mapping templates, JSON/ZIP/email adapters and background processing remain planned.
