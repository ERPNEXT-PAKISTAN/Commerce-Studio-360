"""Order-level facts with ERP permission filtering and one copy of each line."""
import frappe
from commerce_studio_360.ledger import report


@frappe.whitelist()
def facts():
    rows = report()
    if not rows:
        return []
    keys = [r.name for r in rows]
    headers = {h.name:h for h in frappe.get_list('Commerce Order',
        filters={'name':['in',keys]}, fields=['name','order_date','shipping_service','tracking_number','country','city'],
        limit_page_length=0)}
    lines = {}
    for line in frappe.get_all('Commerce Order Item',filters={'parenttype':'Commerce Order','parent':['in',keys]},
            fields=['parent','item_code','product_name','qty']):
        lines.setdefault(line.parent,[]).append(dict(item=line.item_code or line.product_name or 'Unmapped',
            qty=line.qty or 0, mapped=bool(line.item_code)))
    result = []
    for r in rows:
        h = headers.get(r.name)
        if not h:
            continue
        result.append(dict(order=r.name, reference=r.external_order_id, tracking_number=h.tracking_number, date=h.order_date or r.creation.date(),
            customer=r.customer, marketplace=r.marketplace, carrier=r.carrier, service=h.shipping_service,
            city=h.city, country=h.country, status=r.sales_status or r.status, payment=r.payment,
            printing=r.print_status, action=r.action, lines=lines.get(r.name,[])))
    return result
