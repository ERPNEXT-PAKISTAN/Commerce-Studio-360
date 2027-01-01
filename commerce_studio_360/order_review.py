"""Record completion of review separately from draft approval."""
import frappe


@frappe.whitelist(methods=['POST'])
def save_review(name: str, modified: str, values: dict | str):
    values = frappe.parse_json(values)
    doc = frappe.get_doc('Commerce Order', name, for_update=True)
    doc.check_permission('write')
    if str(doc.modified) != modified:
        frappe.throw('This order changed. Reopen Review to load the latest details.')
    if doc.sales_order or doc.status == 'Rejected':
        frappe.throw('This order is closed for review')
    for field in ('company', 'selling_price_list', 'warehouse', 'marketplace', 'external_order_id', 'identity_verified',
                  'recipient_name', 'shipping_address', 'city', 'postcode', 'country'):
        if field in values:
            doc.set(field, values[field])
    if 'items' in values:
        existing = {row.name: row for row in doc.items}
        doc.set('items', [])
        for data in values['items']:
            row = existing.pop(data.get('name'), None)
            if not row and data.get('name') and not data.get('__islocal'):
                frappe.throw('Reopen Review to reload the original item rows')
            item = doc.append('items', row or {})
            for key in ('item_code', 'qty', 'external_sku', 'seller_sku', 'contribution_sku', 'attributes', 'variant', 'wholesale_rate', 'marketplace_retail_price'):
                if key in data:
                    item.set(key, data[key])
            item.idx = len(doc.items)
    if values.get("identity_verified") == 1 and (values.get("external_order_id") or "").strip():
        doc.flags.confirmed_in_review = True
        doc.identity_verified_by = frappe.session.user
        doc.identity_verified_on = frappe.utils.now_datetime()
    doc.save()
    if doc.status == 'Needs Review' and doc.identity_verified and doc.identity_key:
        if not doc.warehouse:
            frappe.throw('Choose a warehouse to complete review')
        if not doc.items or any(not r.item_code or not r.qty or r.qty <= 0 for r in doc.items):
            frappe.throw('Choose an ERPNext Item and a positive quantity on every row')
        if any(not r.wholesale_rate or r.wholesale_rate <= 0 for r in doc.items):
            return 'Missing Wholesale Rate'
        doc.db_set('status', 'Reviewed')
    return doc.status
