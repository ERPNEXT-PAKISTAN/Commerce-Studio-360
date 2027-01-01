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
			"date name import_batch external_order_id marketplace stage progress confirmed carrier tracking_number shipment_updated",
			"Date|Order|Batch|Your reference|Marketplace|Order stage|Status|Sales Order|Courier|Tracking number|Last status update",
		),
		(
			"sales",
			"Sales orders",
			"order",
			"transaction_date name trace status delivery_date grand_total",
			"Date|Sales Order|Batch / Order|Status|Delivery date|Total",
		),
		(
			"deliveries",
			"Deliveries",
			"delivery",
			"posting_date name trace status",
			"Date|Delivery Note|Batch / Order|Status",
		),
		(
			"invoices",
			"Invoices & credits",
			"invoice",
			"posting_date name trace status due_date grand_total outstanding_amount",
			"Date|Invoice|Batch / Order|Status|Due date|Total|Outstanding",
		),
		(
			"payments",
			"Payments",
			"",
			"posting_date name trace payment_type value",
			"Date|Payment Entry|Batch / Order|Type|Amount",
		),
	]
