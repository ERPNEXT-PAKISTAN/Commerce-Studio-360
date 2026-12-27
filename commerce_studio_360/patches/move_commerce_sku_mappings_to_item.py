"""Move legacy SKU aliases to their ERPNext Item Ecommerce child rows."""
import frappe


def execute():
    from commerce_studio_360.install import setup_item_ecommerce_fields
    setup_item_ecommerce_fields()
    if not frappe.db.exists("DocType", "Commerce SKU Mapping"):
        return
    for mapping in frappe.get_all("Commerce SKU Mapping", fields=["name", "store", "external_sku", "seller_sku", "barcode", "marketplace_product_id", "platform_variant_id", "item_code", "approved"]):
        if not mapping.item_code or not frappe.db.exists("Item", mapping.item_code):
            continue
        customer = frappe.db.get_value("Commerce Store", mapping.store, "reseller") if mapping.store else None
        store = frappe.db.get_value("Commerce Store", mapping.store, ["marketplace"], as_dict=True) if mapping.store else None
        if not customer:
            continue
        item = frappe.get_doc("Item", mapping.item_code)
        duplicate = any(row.customer == customer and row.store == mapping.store and row.external_sku == mapping.external_sku and row.seller_sku == mapping.seller_sku for row in item.get("ecommerce_skus", []))
        if not duplicate:
            item.append("ecommerce_skus", {"customer": customer, "store": mapping.store, "marketplace": (store or {}).get("marketplace"), "external_sku": mapping.external_sku, "seller_sku": mapping.seller_sku, "barcode": mapping.barcode, "marketplace_product_id": mapping.marketplace_product_id, "platform_variant_id": mapping.platform_variant_id, "enabled": mapping.approved})
            item.save(ignore_permissions=True)
    frappe.delete_doc("DocType", "Commerce SKU Mapping", force=True, ignore_permissions=True)
    frappe.db.commit()
