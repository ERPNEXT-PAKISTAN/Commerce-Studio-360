"""Customer order intake and traceability."""
import frappe
from commerce_studio_360.api import _approved_item, customer_order_defaults


@frappe.whitelist(methods=['POST'])
def receive(customer: str, external_order_id: str, items: list, marketplace: str = 'Direct', details: dict | None = None):
    defaults = customer_order_defaults(customer)
    if not items or len(items) > 200 or not external_order_id.strip():
        frappe.throw('Supply an order reference and 1 to 200 items')
    details = details or {}
    from commerce_studio_360.importers.courier import FIELDS
    fields = (*FIELDS, 'shipping_service', 'package_id', 'company', 'warehouse', 'recipient_name', 'shipping_address', 'city', 'country',
              'postcode', 'tracking_number', 'carrier', 'order_date', 'fulfillment_reference')
    values = {key: details.get(key) or defaults.get(key) for key in fields}
    rows = []
    for item in items:
        row = {key: item.get(key) for key in ('product_name', 'variant', 'external_sku',
               'seller_sku', 'contribution_sku', 'attributes', 'barcode', 'qty', 'marketplace_retail_price', 'item_code')}
        row['item_code'] = row['item_code'] or _approved_item(customer, row, None, marketplace)
        rows.append(row)
    order = frappe.get_doc(dict(values, doctype='Commerce Order', customer=customer,
        marketplace=marketplace or 'Direct', external_order_id=external_order_id,
        items=rows, extraction_json=frappe.as_json(dict(source='API', items=items, details=details))))
    order.insert()
    return dict(order=order.name, status=order.status)


def sync_batch(batch):
    if not batch:
        return
    statuses = frappe.get_all('Commerce Order', filters={'import_batch': batch}, pluck='status')
    if not statuses:
        return
    ready = all(s in ('Ready for Draft', 'Draft Created') for s in statuses)
    complete = all(s == 'Draft Created' for s in statuses)
    errors = frappe.db.get_value('Commerce Import Batch', batch, 'error_count')
    status = 'Needs Review' if errors or not ready else ('Completed' if complete else 'Ready')
    frappe.db.set_value('Commerce Import Batch', batch, 'status', status, update_modified=False)
    for job in frappe.get_all('Commerce Import Job', filters={'batch': batch,
            'status': ['in', ['Awaiting Review', 'Completed']]}, pluck='name'):
        frappe.db.set_value('Commerce Import Job', job, 'status',
                            'Completed' if status == 'Completed' else 'Awaiting Review')


@frappe.whitelist()
def trace(doctype: str, name: str):
    if doctype not in ('Commerce Order', 'Commerce Import Job', 'Commerce Import Batch'):
        frappe.throw('Invalid document')
    doc = frappe.get_doc(doctype, name)
    doc.check_permission('read')
    batch = name if doctype == 'Commerce Import Batch' else doc.get('batch') or doc.get('import_batch')
    links = []
    def add(dt, key):
        if key and (dt, key) != (doctype, name) and frappe.has_permission(dt, 'read', doc=key):
            links.append([dt, key, frappe.db.get_value(dt, key, 'status')])
    if batch:
        add('Commerce Import Batch', batch)
        for job in frappe.get_all('Commerce Import Job', filters={'batch': batch}, pluck='name'):
            add('Commerce Import Job', job)
    orders = [name] if doctype == 'Commerce Order' else (
        frappe.get_all('Commerce Order', filters={'import_batch': batch}, pluck='name') if batch else [])
    for order in orders:
        if not frappe.has_permission('Commerce Order', 'read', doc=order):
            continue
        add('Commerce Order', order)
        so = frappe.db.get_value('Commerce Order', order, 'sales_order')
        if so and frappe.has_permission('Sales Order', 'read', doc=so):
            add('Sales Order', so)
            for dt, field in [('Delivery Note', 'against_sales_order'), ('Sales Invoice', 'sales_order')]:
                for key in sorted(set(frappe.get_all(dt + ' Item', filters={field: so}, pluck='parent'))):
                    add(dt, key)
    return links
