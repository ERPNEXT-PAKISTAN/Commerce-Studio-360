import frappe

from commerce_studio_360.api import _portal_customer
from commerce_studio_360.submissions import staff_check

no_cache = 1


def get_context(context):
	context.no_cache = 1
	context.staff = frappe.form_dict.get("staff") == "1"
	context.title = "Submission inbox" if context.staff else "My uploads"
	context.guest = frappe.session.user == "Guest"
	if context.guest:
		return
	if context.staff:
		staff_check()
	else:
		context.customer = _portal_customer()
