import frappe
from commerce_studio_360.api import _portal_customer

no_cache = 1


def get_context(context):
    context.no_cache = 1
    context.title = 'Returns and claims'
    context.guest = frappe.session.user == 'Guest'
    if not context.guest:
        try:
            context.customer = _portal_customer()
        except frappe.PermissionError:
            context.customer = None
