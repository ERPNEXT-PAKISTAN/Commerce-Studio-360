"""Resolve customer selling rates independently of marketplace retail amounts."""
import frappe
from frappe.utils import flt, today
from erpnext.stock.get_item_details import get_conversion_factor, get_price_list_rate_for


def default_list(customer):
    return ((customer and frappe.db.get_value('Customer', customer, 'default_price_list'))
            or frappe.db.get_single_value('Selling Settings', 'selling_price_list')
            or frappe.db.exists('Price List', {'name': 'Standard Selling', 'enabled': 1, 'selling': 1}))


def currency(price_list):
    code = frappe.db.get_value('Price List', {'name': price_list, 'enabled': 1, 'selling': 1}, 'currency')
    if not code:
        frappe.throw('Select an enabled Selling Price List')
    return code


def lookup(customer, price_list, item, qty, uom):
    stock = frappe.db.get_value('Item', item, 'stock_uom')
    uom = uom or stock
    factor = 1 if uom == stock else get_conversion_factor(item, uom, throw_if_missing=True)['conversion_factor']
    ctx = frappe._dict(customer=customer, price_list=price_list, qty=flt(qty) or 1,
                       transaction_date=today(), uom=uom, stock_uom=stock, conversion_factor=factor)
    return flt(get_price_list_rate_for(ctx, item))


@frappe.whitelist()
def quote(customer: str, price_list: str, item: str, qty: float | str = 1, uom: str | None = None):
    if not frappe.has_permission('Item Price', 'read') or not frappe.has_permission('Commerce Order', 'write'):
        frappe.throw('Item Price and Commerce Order access required', frappe.PermissionError)
    frappe.get_doc('Customer', customer).check_permission('read')
    frappe.get_doc('Item', item).check_permission('read')
    return dict(currency=currency(price_list), rate=lookup(customer, price_list, item, qty, uom))


def apply_rates(doc):
    old = doc.get_doc_before_save()
    if not doc.selling_price_list:
        doc.selling_price_list = default_list(doc.customer)
    if not doc.selling_price_list:
        return
    currency(doc.selling_price_list)
    previous = {r.name: r for r in old.items} if old else {}
    for row in doc.items:
        if getattr(doc, "flags", {}).get("bulk_item_rows") and row.name not in doc.flags.bulk_item_rows:
            continue
        if not row.item_code:
            row.wholesale_rate = 0
            continue
        prior = previous.get(row.name)
        changed = prior and (old.customer != doc.customer or old.selling_price_list != doc.selling_price_list
                             or prior.item_code != row.item_code or prior.uom != row.uom or prior.qty != row.qty)
        if not prior or changed or not row.wholesale_rate:
            rate = lookup(doc.customer, doc.selling_price_list, row.item_code, row.qty, row.uom)
            row.wholesale_rate = rate or (0 if changed and prior.wholesale_rate == row.wholesale_rate else row.wholesale_rate)


def require_prices(order):
    code = currency(order.selling_price_list)
    for row in order.items:
        if not flt(row.wholesale_rate) > 0:
            frappe.throw(f'Row {row.idx}: set a positive Wholesale Rate or add a selling Item Price before approval')
    return code
