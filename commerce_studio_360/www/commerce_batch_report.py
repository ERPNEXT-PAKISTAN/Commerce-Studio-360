"""Read-only batch and line report. Scope orders before reading their children."""

from collections import defaultdict
from urllib.parse import urlencode

import frappe
from frappe.utils import cint

from commerce_studio_360.api import _portal_customer
from commerce_studio_360.item_review import allowed

no_cache = 1
sitemap = 0
PAGE_SIZE = 100


def _value(key):
	value = frappe.form_dict.get(key) or ""
	if not isinstance(value, str) or len(value) > 140:
		frappe.throw("Invalid report filter")
	return value.strip()


def get_context(context):
	context.title = "Batch and item report"
	context.no_cache = 1
	context.staff = _value("staff") == "1"
	if context.staff:
		allowed()
		customer = _value("customer")
	else:
		customer = _portal_customer()
	context.customer = customer
	context.batch = _value("batch")
	context.order = _value("order")
	page = max(1, cint(_value("page")))
	filters = {}
	if customer:
		filters["customer"] = customer
	if context.batch:
		filters["import_batch"] = context.batch
	search = (
		{field: context.order for field in ("name", "external_order_id", "tracking_number")}
		if context.order
		else {}
	)
	fetch = frappe.get_list if context.staff else frappe.get_all
	rows = fetch(
		"Commerce Order",
		filters=filters,
		or_filters=search,
		fields="name customer import_batch external_order_id tracking_number creation status recipient_name shipping_address city postcode country source_pages".split(),
		order_by="creation desc, name desc",
		limit_start=(page - 1) * PAGE_SIZE,
		limit_page_length=PAGE_SIZE + 1,
	)
	context.orders = rows[:PAGE_SIZE]
	params = dict(batch=context.batch, order=context.order)
	if context.staff:
		params.update(staff=1, customer=customer)
	context.previous_url = "?" + urlencode(params, doseq=True) + f"&page={page - 1}" if page > 1 else ""
	context.next_url = "?" + urlencode(params) + f"&page={page + 1}" if len(rows) > PAGE_SIZE else ""
	context.page_number = page
	context.line_count = context.units = context.unmatched = 0
	if not rows:
		return
	names = [o.name for o in context.orders]
	lines = frappe.get_all(
		"Commerce Order Item",
		filters={"parenttype": "Commerce Order", "parentfield": "items", "parent": ["in", names]},
		fields="parent product_name external_sku seller_sku barcode contribution_sku attributes variant item_code qty uom".split(),
		order_by="idx asc",
		limit_page_length=0,
	)
	batches = list({o.import_batch for o in context.orders if o.import_batch})
	context.review_batches = []
	if (
		batches
		and context.staff
		and frappe.has_permission("Commerce Submission", "read")
		and ({"System Manager", "Sales Manager"} & set(frappe.get_roles()))
	):
		context.review_batches = frappe.get_list(
			"Commerce Submission",
			filters={"batch": ["in", batches], "status": ["in", ["Accepted", "Submitted", "Partial"]]},
			pluck="batch",
			limit_page_length=0,
		)
	files = {}
	if batches:
		for b in fetch(
			"Commerce Import Batch",
			filters={"name": ["in", batches]},
			fields=["name", "customer", "source_file"],
			limit_page_length=0,
		):
			files[(b.name, b.customer)] = (b.source_file or "").rsplit("/", 1)[-1]
	codes = list({line.item_code for line in lines if line.item_code})
	items = (
		{
			r.name: r
			for r in fetch(
				"Item",
				filters={"name": ["in", codes]},
				fields=["name", "item_name", "stock_uom"],
				limit_page_length=0,
			)
		}
		if codes
		else {}
	)
	grouped = defaultdict(list)
	for line in lines:
		grouped[line.parent].append(line)
		item = items.get(line.item_code)
		line.erp_name = item.item_name if item else ""
		line.unit = line.uom or (item.stock_uom if item else "")
		line.identifiers = " · ".join(
			dict.fromkeys(
				v
				for v in (
					line.external_sku,
					line.seller_sku,
					line.contribution_sku,
					line.barcode,
					line.variant,
					line.attributes,
				)
				if v and v != line.product_name
			)
		)
		context.units += line.qty or 0
		context.unmatched += int(not line.item_code)
	context.line_count = len(lines)
	for o in context.orders:
		o.lines = grouped[o.name]
		o.filename = files.get((o.import_batch, o.customer))
		o.address = ", ".join(
			dict.fromkeys(v for v in (o.shipping_address, o.city, o.postcode, o.country) if v)
		)
