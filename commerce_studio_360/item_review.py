"""One comparison row per staged item, scoped by the user's order permissions."""

import frappe

from commerce_studio_360.fulfilment import remember
from commerce_studio_360.matching import resolve


def allowed():
	frappe.only_for(["System Manager", "Sales Manager"])
	for dt in ("Commerce Order", "Item"):
		if not frappe.has_permission(dt, "read"):
			frappe.throw("Order and Item access required", frappe.PermissionError)


def catalog(codes):
	if not codes:
		return {}
	items = {
		r.name: r
		for r in frappe.get_list(
			"Item",
			filters={"name": ["in", list(codes)]},
			fields=[
				"name",
				"item_name",
				"item_group",
				"stock_uom",
				"disabled",
				"is_sales_item",
				"has_variants",
			],
			limit_page_length=0,
		)
	}

	for item in items.values():
		item.barcodes = []
	if items:
		for row in frappe.get_all(
			"Item Barcode",
			filters={"parenttype": "Item", "parent": ["in", list(items)]},
			fields=["parent", "barcode"],
		):
			items[row.parent].barcodes.append(row.barcode)
	return items


@frappe.whitelist()
def details(codes: str):
	allowed()
	values = frappe.parse_json(codes)
	if not isinstance(values, list) or len(values) > 1000 or not all(isinstance(v, str) for v in values):
		frappe.throw("Invalid item selection")
	return catalog(values)


@frappe.whitelist()
def report(batch: str = "", order: str = ""):
	allowed()
	filters = {}
	if batch:
		filters["import_batch"] = batch
	if order:
		filters["name"] = order
	orders = frappe.get_list(
		"Commerce Order",
		filters=filters,
		fields="name customer import_batch marketplace store status modified external_order_id tracking_number carrier source_pages sales_order selling_price_list".split(),
		order_by="creation desc",
		limit_page_length=0,
	)
	if not orders:
		return []
	parents = {o.name: o for o in orders}
	lines = frappe.get_all(
		"Commerce Order Item",
		filters={"parenttype": "Commerce Order", "parentfield": "items", "parent": ["in", list(parents)]},
		fields="parent name idx product_name variant external_sku seller_sku contribution_sku attributes barcode qty item_code wholesale_rate marketplace_retail_price uom".split(),
		order_by="idx asc",
		limit_page_length=0,
	)
	by_order = {}
	codes = set()
	cache = {}
	for row in lines:
		doc = parents[row.parent]
		signature = (
			doc.customer,
			doc.store,
			doc.marketplace,
			row.external_sku,
			row.seller_sku,
			row.contribution_sku,
			row.attributes,
			row.barcode,
			row.product_name,
			row.variant,
		)
		if signature not in cache:
			cache[signature] = resolve(doc.customer, row, doc.store, doc.marketplace)
		row.suggested = cache[signature]
		codes.update(c for c in (row.suggested, row.item_code) if c)
		by_order.setdefault(row.parent, []).append(row)
	items = catalog(codes)
	output = []
	for doc in orders:
		for line in by_order.get(doc.name, []):
			if line.suggested not in items:
				line.suggested = None
			line.erp = items.get(line.item_code)
			line.suggestion = items.get(line.suggested)
			line.locked = bool(doc.sales_order or doc.status == "Rejected")
			output.append(dict(doc=doc, line=line))
	return output


@frappe.whitelist(methods=["POST"])
def change(order: str, row: str, modified: str, code: str, alias: str = ""):
	allowed()
	doc = frappe.get_doc("Commerce Order", order, for_update=True)
	doc.check_permission("write")
	if doc.sales_order or doc.status == "Rejected":
		frappe.throw("This order is locked. Review the linked documents.")
	if str(doc.modified) != modified:
		frappe.throw("Order changed. Refresh and review the latest values.")
	line = next((r for r in doc.items if r.name == row), None)
	if not line:
		frappe.throw("This row is no longer on the selected order")
	item = frappe.get_doc("Item", code)
	item.check_permission("read")
	if item.disabled or item.has_variants or not item.is_sales_item:
		frappe.throw("Choose an enabled sales item or a specific variant.")
	if alias not in ("", "sku", "title"):
		frappe.throw("Unknown mapping type")
	if line.item_code != item.name:
		line.item_code = item.name
		line.uom = item.stock_uom
		line.wholesale_rate = 0
		doc.status = "Needs Review"
		doc.save()
	if alias == "sku":
		remember(doc.name, line.name)
	elif alias == "title":
		if not doc.customer or not (line.product_name or "").strip():
			frappe.throw("Customer and source product name are required")
		master = frappe.get_doc("Item", code, for_update=True)
		master.check_permission("write")
		frappe.db.get_value("Customer", doc.customer, "name", for_update=True)
		existing = frappe.get_all(
			"Item Ecommerce SKU",
			filters=dict(customer=doc.customer, enabled=1, external_product_name=line.product_name.strip()),
			fields=["external_variant", "marketplace"],
		)
		for entry in existing:
			if (
				not entry.marketplace or entry.marketplace.casefold() == (doc.marketplace or "").casefold()
			) and (entry.external_variant or "").strip().casefold() == (
				line.variant or ""
			).strip().casefold():
				frappe.throw("This name and variant already have a mapping. Review Item → Ecommerce.")
		master.append(
			"ecommerce_skus",
			dict(
				customer=doc.customer,
				marketplace=doc.marketplace,
				enabled=1,
				external_product_name=line.product_name.strip(),
				external_variant=(line.variant or "").strip(),
			),
		)
		master.save()
	return dict(order=doc.name, code=line.item_code, rate=line.wholesale_rate, status=doc.status)
