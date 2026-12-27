"""Extend fulfilment rows with visible ERPNext payment references."""
import frappe
from commerce_studio_360.dispatch import orders


@frappe.whitelist()
def report(batch: str | None = None, order: str | None = None):
    rows = orders(batch=batch, order=order)
    invoices = {inv.name for row in rows for inv in row.invoices}
    refs = {}
    if invoices and frappe.has_permission('Payment Entry','read'):
        matches = frappe.get_all('Payment Entry Reference',
            filters={'reference_doctype':'Sales Invoice','reference_name':['in',list(invoices)],'docstatus':['<',2]},
            fields=['parent','reference_name'])
        if matches:
            entries = {e.name:e for e in frappe.get_list('Payment Entry',
                filters={'name':['in',list({m.parent for m in matches})]},
                fields=['name','docstatus','status'],limit_page_length=0)}
            for m in matches:
                if m.parent in entries:
                    refs.setdefault(m.reference_name, {})[m.parent] = entries[m.parent]
    for row in rows:
        payments = {}
        for inv in row.invoices:
            payments.update(refs.get(inv.name,{}))
        row.payments = list(payments.values())
        if row.action == 'Record payment' and any(p.docstatus==0 for p in row.payments):
            row.action = 'Open Payment Entry'
    return rows
