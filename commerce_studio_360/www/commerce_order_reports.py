"""Order lines grouped by item or customer, limited to the signed-in user's orders."""

from collections import defaultdict
from urllib.parse import urlencode

import frappe
from frappe.utils import cint

from commerce_studio_360.api import _portal_customer
from commerce_studio_360.batch_progress import stage
from commerce_studio_360.item_review import allowed
from commerce_studio_360.source_history import _attachments
from commerce_studio_360.www.commerce_batch_report import _value

no_cache = 1
sitemap = 0
PAGE_SIZE = 100


def get_context(context):
	context.no_cache = 1
	context.staff = _value("staff") == "1"
	if context.staff:
		allowed()
		customer = _value("customer")
	else:
		customer = _portal_customer()
	context.customer = customer
	context.group = "customer" if context.staff and _value("group") == "customer" else "item"
	context.title = "Orders by customer" if context.group == "customer" else ("Orders by item" if context.staff else "Order by Items")
	context.query = _value("q")
	context.batch = _value("batch")
	context.printed = _value("printed")
	context.status = _value("status")
	filters = {}
	if customer:
		filters["customer"] = customer
	if context.batch:
		filters["import_batch"] = context.batch
	if context.printed in ("Printed", "Not printed"):
		filters["printed_on"] = ["is", "set" if context.printed == "Printed" else "not set"]
	fetch = frappe.get_list if context.staff else frappe.get_all
	orders = fetch(
		"Commerce Order",
		filters=filters,
		fields="name customer import_batch external_order_id tracking_number status printed_on packed_on handed_over_on sales_order source_file source_pages courier_pdf order_date creation".split(),
		order_by="creation desc",
		limit_page_length=0,
	)
	ids = [o.name for o in orders]
	sales = list({o.sales_order for o in orders if o.sales_order})
	confirmed = (
		{
			s.name: s
			for s in fetch(
				"Sales Order",
				filters={"name": ["in", sales], "docstatus": 1},
				fields=["name", "customer", "status"],
				limit_page_length=0,
			)
		}
		if sales
		else {}
	)
	claims = defaultdict(list)
	if ids and (not context.staff or frappe.has_permission("Commerce Claim", "read")):
		for c in fetch(
			"Commerce Claim",
			filters={"commerce_order": ["in", ids], "status": ["in", ["Open", "Approved"]]},
			fields=["commerce_order", "customer", "status"],
			limit_page_length=0,
		):
			claims[(c.commerce_order, c.customer)].append(c)
	invoices = defaultdict(list)
	if confirmed and (not context.staff or frappe.has_permission("Sales Invoice", "read")):
		links = frappe.get_all(
			"Sales Invoice Item",
			filters={"parenttype": "Sales Invoice", "sales_order": ["in", list(confirmed)], "docstatus": 1},
			fields=["sales_order", "parent"],
			limit_page_length=0,
		)
		if links:
			bills = {
				i.name: i
				for i in fetch(
					"Sales Invoice",
					filters={"name": ["in", list({l.parent for l in links})], "docstatus": 1},
					fields=["name", "customer", "outstanding_amount", "is_return"],
					limit_page_length=0,
				)
			}
			for link in links:
				bill = bills.get(link.parent)
				if bill and bill.customer == confirmed[link.sales_order].customer:
					invoices[link.sales_order].append(bill)
	attachments = {} if context.staff else _attachments(orders, customer)
	lines = (
		frappe.get_all(
			"Commerce Order Item",
			filters={"parenttype": "Commerce Order", "parentfield": "items", "parent": ["in", ids]},
			fields="parent product_name external_sku seller_sku contribution_sku barcode item_code qty uom".split(),
			order_by="parent, idx",
			limit_page_length=0,
		)
		if ids
		else []
	)
	codes = list({line.item_code for line in lines if line.item_code})
	items = (
		{
			i.name: i
			for i in fetch(
				"Item",
				filters={"name": ["in", codes]},
				fields=["name", "item_name", "stock_uom"],
				limit_page_length=0,
			)
		}
		if codes
		else {}
	)
	children = defaultdict(list)
	for line in lines:
		item = items.get(line.item_code)
		line.erp_name = item.item_name if item else None
		line.unit = line.uom or (item.stock_uom if item else "")
		line.sku = " · ".join(
			dict.fromkeys(
				v for v in (line.external_sku, line.seller_sku, line.contribution_sku, line.barcode) if v
			)
		)
		children[line.parent].append(line)
	for o in orders:
		sale = confirmed.get(o.sales_order)
		o.confirmed = sale.name if sale and sale.customer == o.customer else None
		o.stage = stage(
			o, sale.status if o.confirmed else None, invoices[o.confirmed], claims[(o.name, o.customer)]
		)
		o.print_status = "Printed" if o.printed_on else "Not printed"
		if context.staff:
			o.pdf = (o.courier_pdf or o.source_file or "").lower().endswith(".pdf") and bool(
				o.courier_pdf or o.source_pages
			)
		else:
			o.pdf = o.name in attachments and attachments[o.name][0].file_name.lower().endswith(".pdf")
		o.pop("source_file", None)
		o.pop("courier_pdf", None)
	context.statuses = sorted({o.stage for o in orders if o.stage})
	groups = group_lines(orders, children, context.group, context.query, context.status)
	context.total_lines = sum(len(g["rows"]) for g in groups)
	context.total_orders = sum(1 for o in orders if o.get("matched"))
	context.total_qty = sum(g["qty"] for g in groups)
	page = min(max(1, cint(_value("page"))), max(1, (context.total_lines + PAGE_SIZE - 1) // PAGE_SIZE))
	start = (page - 1) * PAGE_SIZE
	context.groups = []
	for g in groups:
		end = start + PAGE_SIZE
		visible = g["rows"][max(start, 0) : max(end, 0)]
		start -= len(g["rows"])
		if visible:
			context.groups.append(dict(g, rows=visible))
	context.page_number = page
	args = dict(q=context.query, batch=context.batch, printed=context.printed, status=context.status)
	if context.staff:
		args.update(staff=1, customer=customer)
	context.item_url = "?" + urlencode(dict(args, group="item"))
	context.customer_url = "?" + urlencode(dict(args, group="customer"))
	args.update(group=context.group)
	context.prev_url = "?" + urlencode(dict(args, page=page - 1)) if page > 1 else ""
	context.next_url = (
		"?" + urlencode(dict(args, page=page + 1)) if page * PAGE_SIZE < context.total_lines else ""
	)


def group_lines(orders, children, group, query, status):
	groups = {}
	for o in orders:
		if status and o.stage != status:
			continue
		for line in children.get(o.name) or [frappe._dict()]:
			values = (
				o.customer,
				o.name,
				o.external_order_id,
				o.tracking_number,
				o.import_batch,
				o.confirmed,
				line.product_name,
				line.sku,
				line.item_code,
				line.erp_name,
			)
			if query and not any(query.casefold() in str(v).casefold() for v in values if v):
				continue
			o.matched = True
			key = (
				(o.customer or "Unassigned")
				if group == "customer"
				else (line.item_code or line.product_name or line.sku or "No item")
			)
			g = groups.setdefault(key, dict(label=key, qty=0, rows=[], orders=set()))
			g["rows"].append((o, line))
			g["orders"].add(o.name)
			g["qty"] += line.qty or 0
	return sorted(groups.values(), key=lambda g: g["label"].casefold())
