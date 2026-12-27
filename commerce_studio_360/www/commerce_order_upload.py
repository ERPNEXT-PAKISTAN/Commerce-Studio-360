import frappe

from commerce_studio_360.api import portal_context


no_cache = 1


def get_context(context):
    context.no_cache = 1
    context.title = "Submit Commerce Orders"
    context.is_logged_in = bool(frappe.session.user and frappe.session.user != "Guest")
    context.customer = None
    context.defaults = {}
    if not context.is_logged_in:
        return context
    try:
        data = portal_context()
        context.customer = data["customer"]
        context.defaults = data["defaults"]
        context.portal_ready = True
    except Exception:
        # The API returns the precise access message after the page renders.
        context.portal_ready = False
        context.portal_error = "This login is not connected to an enabled ERPNext Customer. Contact your account manager."
    return context
