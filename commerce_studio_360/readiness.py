"""Preflight selected orders and preview missing wholesale prices without posting."""

import frappe

from commerce_studio_360 import pricing


def tracking_key(value):
	return (value or "").strip().upper().replace(" ", "").replace("-", "")


def collisions(docs):
	keys = {tracking_key(d.tracking_number) for d in docs} - {""}
	if not keys:
		return set()
	# Check all active orders, including those the operator may not open.
	# Return only affected input IDs. Never expose another customer's details.
	rows = frappe.db.sql(
		"""
		SELECT name, tracking_number, dispatch_reference FROM `tabCommerce Order`
		WHERE (status != 'Rejected' OR dispatch_reference IS NOT NULL)
		AND (UPPER(REPLACE(REPLACE(tracking_number, ' ', ''), '-', '')) IN %(keys)s
		OR UPPER(REPLACE(REPLACE(dispatch_reference, ' ', ''), '-', '')) IN %(keys)s)
	""",
		{"keys": tuple(keys)},
		as_dict=True,
	)
	owners = {}
	for row in rows:
		for field in ("tracking_number", "dispatch_reference"):
			owners.setdefault(tracking_key(row[field]), set()).add(row.name)
	return {
		d.name
		for d in docs
		if owners.get(tracking_key(d.tracking_number), set()) - {d.name} and tracking_key(d.tracking_number)
	}


def guard(doc, modified=None):
	if modified and str(doc.modified) != modified:
		frappe.throw("Order changed since preview. Refresh and check again.")
	if doc.status == "Rejected":
		frappe.throw("Rejected orders cannot be processed.")
	if collisions([doc]):
		frappe.throw("Tracking number is already on another order. Check both labels before continuing.")


def issues(doc, duplicate):
	reasons = []
	if duplicate:
		reasons.append("Duplicate tracking number")
	if doc.sales_order:
		reasons.append("Sales Order already linked")
	if doc.status == "Rejected":
		reasons.append("Rejected")
	if not doc.external_order_id or not doc.identity_key or not doc.identity_verified:
		reasons.append("Verify external order ID")
	for key in ("customer", "company", "marketplace", "warehouse"):
		if not doc.get(key):
			reasons.append("Missing " + key)
	if not doc.items:
		reasons.append("No products")
	for row in doc.items:
		if not row.item_code:
			reasons.append(f"Row {row.idx} needs an Item")
		if not row.qty or row.qty <= 0:
			reasons.append(f"Row {row.idx} needs a positive quantity")
		if row.item_code and (not row.wholesale_rate or row.wholesale_rate <= 0):
			reasons.append(f"Row {row.idx} needs a price")
	return reasons


def missing(doc):
	if doc.sales_order or doc.status in ("Ready for Draft", "Rejected", "Draft Created") or not doc.customer:
		return []
	price_list = doc.selling_price_list or pricing.default_list(doc.customer)
	if not price_list or not frappe.db.exists("Price List", dict(name=price_list, enabled=1, selling=1)):
		return []
	result = []
	for line in doc.items:
		if line.item_code and not line.wholesale_rate and (line.qty or 0) > 0:
			rate = pricing.lookup(doc.customer, price_list, line.item_code, line.qty, line.uom)
			if rate > 0:
				result.append(
					dict(row=line.name, idx=line.idx, code=line.item_code, rate=rate, price_list=price_list)
				)
	return result


@frappe.whitelist(methods=["POST"])
def check(names: str | list):
	names = frappe.parse_json(names)
	if (
		not isinstance(names, list)
		or not 1 <= len(names) <= 100
		or not all(isinstance(n, str) and n for n in names)
	):
		frappe.throw("Choose 1 to 100 orders")
	docs = []
	for name in dict.fromkeys(names):
		doc = frappe.get_doc("Commerce Order", name)
		doc.check_permission("write")
		docs.append(doc)
	duplicates = collisions(docs)
	results = []
	for doc in docs:
		reasons = issues(doc, doc.name in duplicates)
		if not doc.selling_price_list or not frappe.db.exists(
			"Price List", dict(name=doc.selling_price_list, enabled=1, selling=1)
		):
			reasons.append("Check selling price list")
		try:
			rates = missing(doc)
		except frappe.ValidationError:
			rates = []
			reasons.append("Check item unit and price list")
		results.append(
			dict(
				name=doc.name,
				customer=doc.customer,
				status=doc.status,
				tracking=doc.tracking_number,
				modified=str(doc.modified),
				reasons=reasons,
				rates=rates,
				warning=doc.review_notes,
			)
		)
	return results


@frappe.whitelist(methods=["POST"])
def fill(name: str, modified: str, rates: str | list):
	doc = frappe.get_doc("Commerce Order", name, for_update=True)
	doc.check_permission("write")
	if str(doc.modified) != modified:
		frappe.throw("Order changed. Refresh the preview.")
	current = missing(doc)
	if not current or current != frappe.parse_json(rates):
		frappe.throw("Prices changed. Refresh the preview.")
	doc.selling_price_list = current[0]["price_list"]
	by_row = {r["row"]: r["rate"] for r in current}
	doc.flags.bulk_item_rows = set(by_row)
	for row in doc.items:
		if row.name in by_row:
			row.wholesale_rate = by_row[row.name]
	doc.save()
	return len(current)
