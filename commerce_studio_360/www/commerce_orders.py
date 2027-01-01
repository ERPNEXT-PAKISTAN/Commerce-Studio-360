"""Customer-only order workspace. Never send private file paths or draft vouchers."""

from collections import defaultdict

import frappe

from commerce_studio_360.account import account_data
from commerce_studio_360.source_history import _attachments
from commerce_studio_360.submissions import dashboard

no_cache = 1
sitemap = 0


def get_context(context):
	context.no_cache = 1
	context.title = "My Orders"
	context.guest = frappe.session.user == "Guest"
	if context.guest:
		return
	try:
		data = account_data()
	except frappe.PermissionError:
		context.customer = None
		return
	context.customer = data["customer"]
	orders = data["orders"]
	names = [o.name for o in orders]
	lines = defaultdict(list)
	sources = {}
	if names:
		extra = frappe.get_all(
			"Commerce Order",
			filters={"customer": context.customer, "name": ["in", names]},
			fields="name import_batch source_file source_pages recipient_name shipping_address city postcode country".split(),
			limit_page_length=0,
		)
		sources = {o.name: o for o in extra}
		files = _attachments(extra, context.customer)
		items = frappe.get_all(
			"Commerce Order Item",
			filters={"parenttype": "Commerce Order", "parentfield": "items", "parent": ["in", names]},
			fields="parent product_name item_code external_sku contribution_sku seller_sku barcode qty uom".split(),
			order_by="parent, idx",
			limit_page_length=0,
		)
		codes = list({i.item_code for i in items if i.item_code})
		catalog = (
			{
				i.name: i
				for i in frappe.get_all(
					"Item",
					filters={"name": ["in", codes]},
					fields=["name", "item_name", "stock_uom"],
					limit_page_length=0,
				)
			}
			if codes
			else {}
		)
		for i in items:
			item = catalog.get(i.item_code)
			lines[i.parent].append(
				dict(
					product=i.product_name,
					sku=i.external_sku or i.seller_sku or i.contribution_sku or i.barcode,
					item=item.item_name if item else None,
					key=i.item_code,
					qty=i.qty,
					unit=i.uom or (item.stock_uom if item else ""),
				)
			)
	rows = []
	for o in orders:
		src = sources[o.name]
		match = files.get(o.name)
		rows.append(
			dict(
				name=o.name,
				batch=o.import_batch,
				date=str(o.date),
				reference=o.external_order_id,
				stage=o.stage,
				print_time=o.printed_on,
				dispatch=o.handed_over_on,
				packed=o.packed_on,
				tracking=o.tracking_number,
				carrier=o.carrier,
				shipment=o.shipment_status,
				updated=o.shipment_updated,
				sale=o.confirmed,
				pdf=bool(match and match[0].file_name.lower().endswith(".pdf")),
				address=", ".join(
					dict.fromkeys(
						v
						for v in (
							src.recipient_name,
							src.shipping_address,
							src.city,
							src.postcode,
							src.country,
						)
						if v
					)
				),
				lines=lines[o.name],
			)
		)
	docs = []
	for key, kind in (("sales", "order"), ("deliveries", "delivery"), ("invoices", "invoice")):
		for doc in data[key]:
			docs.append(
				dict(
					name=doc.name,
					kind=kind,
					status=doc.status,
					date=str(doc.get("transaction_date") or doc.posting_date),
					orders=[n for b, n in doc.trace],
					returned=bool(doc.get("is_return")),
				)
			)
	receipts = dashboard()
	history = {}
	for receipt in receipts:
		for order in receipt.pop("orders", []):
			history[order.name] = dict(claims=order.claims, sale_date=order.sale_date)
	for row in rows:
		row.update(history.get(row["name"], {}))
	context.payload = frappe.as_json(dict(orders=rows, docs=docs, receipts=receipts))
