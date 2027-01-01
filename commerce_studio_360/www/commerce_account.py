import frappe

from commerce_studio_360.account import account_data

no_cache = 1


def get_context(context):
	return build_context(context, False)


def build_context(context, orders):
	context.orders_page = orders
	context.no_cache = 1
	context.title = "Orders" if orders else "Accounts"
	context.guest = frappe.session.user == "Guest"
	if context.guest:
		return
	try:
		data = account_data(frappe.form_dict.get("start"), frappe.form_dict.get("end"))
	except frappe.PermissionError:
		context.account = None
		return
	context.account = data
	context.batch_details = batch_details(data) if orders else []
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

	context.views = context.views[:3] if orders else context.views[3:]


def batch_details(data):
	"""Group only orders and posted documents from the current customer's account."""
	from collections import defaultdict

	orders = {o.name: o for o in data["orders"] if o.import_batch}
	if not orders:
		return []
	lines = frappe.get_all(
		"Commerce Order Item",
		filters={"parenttype": "Commerce Order", "parentfield": "items", "parent": ["in", list(orders)]},
		fields="parent product_name external_sku seller_sku contribution_sku barcode item_code qty uom".split(),
		order_by="parent, idx",
		limit_page_length=0,
	)
	codes = {line.item_code for line in lines if line.item_code}
	items = {}
	if codes:
		items = {
			i.name: i.item_name
			for i in frappe.get_all(
				"Item",
				filters={"name": ["in", list(codes)]},
				fields=["name", "item_name"],
				limit_page_length=0,
			)
		}
	grouped = defaultdict(list)
	for line in lines:
		line.erp_name = items.get(line.item_code)
		line.sku = line.external_sku or line.seller_sku or line.contribution_sku or line.barcode
		grouped[line.parent].append(line)
	bills = defaultdict(list)
	for invoice in data["invoices"]:
		for batch, order in invoice.trace:
			bills[(batch, order)].append(invoice)
	groups = {b["batch"]: dict(b, entries=[]) for b in data["batches"]}
	for o in orders.values():
		groups[o.import_batch]["entries"].append(
			dict(order=o, lines=grouped[o.name], bills=bills[(o.import_batch, o.name)])
		)
	return list(groups.values())
