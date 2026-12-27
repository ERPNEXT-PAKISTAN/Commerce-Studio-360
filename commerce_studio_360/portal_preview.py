"""Read only the signed-in reseller's own private source files."""
import frappe

from commerce_studio_360.api import (
    _portal_customer, _file, _customer_order_defaults, _analyze, _portal_order_defaults, _approved_item
)

@frappe.whitelist()
def portal_analyze(file_url: str):
    customer = _portal_customer()
    file_doc, path, source_type = _file(file_url, owner=frappe.session.user,
                                       require_import_permission=False)
    if source_type == 'ZIP':
        frappe.throw('ZIP archives are not yet available in customer upload. Upload the contained PDF, CSV, or XLSX files.')
    defaults = _customer_order_defaults(customer)
    result = _analyze(path, source_type, defaults=defaults, interactive=True)
    for order in result.get('orders', []):
        order['customer'] = customer
        order_defaults = _portal_order_defaults(customer, order.get('marketplace'))
        for field in ('store', 'company', 'warehouse'):
            order[field] = order.get(field) or order_defaults.get(field)
        for item in order.get('items', []):
            item['item_code'] = _approved_item(customer, item, order.get('store'), order.get('marketplace'))
            if item['item_code']:
                item['item_code_match_reason'] = 'Exact ERPNext product match'
    return {'file_name': file_doc.file_name, 'source_type': source_type,
            'orders': result.get('orders', []),
            'pages': [{key: value for key, value in page.items() if key != 'text'}
                      for page in result.get('pages', [])],
            'headers': result.get('headers', []), 'row_count': result.get('row_count', 0),
            'mapping': result.get('mapping') or {}}
