import frappe

from commerce_studio_360.account import account_data

no_cache = 1


def get_context(context):
	context.no_cache = 1
	context.title = "My commerce account"
	context.guest = frappe.session.user == "Guest"
	if context.guest:
		return
	try:
		data = account_data(frappe.form_dict.get("start"), frappe.form_dict.get("end"))
	except frappe.PermissionError:
		context.account = None
		return
	context.account = data
	context.views = [
		(
			"orders",
			"Tracking",
			"",
			"date name import_batch external_order_id marketplace progress confirmed carrier tracking_number shipment_updated",
			"Date|Order|Batch|Your reference|Marketplace|Status|Sales Order|Courier|Tracking number|Last status update",
		),
		(
			"sales",
			"Sales orders",
			"order",
			"transaction_date name company status delivery_date currency grand_total",
			"Date|Sales Order|Company|Status|Delivery date|Currency|Total",
		),
		(
			"deliveries",
			"Deliveries",
			"delivery",
			"posting_date name company status",
			"Date|Delivery Note|Company|Status",
		),
		(
			"invoices",
			"Invoices & credits",
			"invoice",
			"posting_date name company status due_date currency grand_total party_account_currency outstanding_amount",
			"Date|Invoice|Company|Status|Due date|Currency|Total|Account currency|Outstanding",
		),
		(
			"payments",
			"Payments",
			"",
			"posting_date name company payment_type currency value",
			"Date|Payment Entry|Company|Type|Currency|Amount",
		),
	]
