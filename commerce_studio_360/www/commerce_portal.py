import frappe

from commerce_studio_360.api import _portal_customer

no_cache = 1
sitemap = 0


def get_context(context):
	context.no_cache = 1
	context.title = "Customer portal"
	context.customer = _portal_customer()
	context.recent = frappe.get_all(
		"Commerce Order",
		filters={"customer": context.customer},
		fields=["name", "external_order_id", "creation", "status", "shipment_status", "tracking_number"],
		order_by="creation desc",
		limit_page_length=5,
	)
