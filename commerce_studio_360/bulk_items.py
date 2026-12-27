"""Verify selected missing lines within a single staged batch. No downstream posting."""

from collections import defaultdict

import frappe

from commerce_studio_360 import item_review, pricing
from commerce_studio_360.item_verification import snapshot
from commerce_studio_360.matching import resolve


def identity(doc, row):
	if not doc.customer or not (row.seller_sku or row.external_sku or row.barcode):
		return None
	return (
		doc.customer,
		doc.marketplace,
		doc.store,
		row.seller_sku,
		row.external_sku,
		row.barcode,
		row.contribution_sku,
		row.attributes,
		row.variant,
		row.product_name,
	)


@frappe.whitelist(methods=["POST"])
def process(batch: str, selection: list | str, mode: str, code: str = "", apply: int = 0):
	item_review.allowed()
	if isinstance(selection, str):
		selection = frappe.parse_json(selection)
	if not isinstance(selection, list) or apply not in (0, 1):
		frappe.throw("Invalid bulk request")
	if not batch or not 1 <= len(selection) <= 100 or mode not in ("suggested", "same"):
		frappe.throw("Choose a batch and 1 to 100 rows")
	if mode == "same" and not code:
		frappe.throw("Choose an ERPNext Item")
	grouped = defaultdict(dict)
	for entry in selection:
		if not isinstance(entry, dict) or not all(
			isinstance(entry.get(k), str) and entry[k] for k in ("order", "row", "modified")
		):
			frappe.throw("Invalid row selection")
		if entry["row"] in grouped[entry["order"]]:
			frappe.throw("Repeated item row")
		grouped[entry["order"]][entry["row"]] = entry
	anchor = None
	preview = []
	for name, entries in sorted(grouped.items()):
		doc = frappe.get_doc("Commerce Order", name, for_update=bool(apply))
		doc.check_permission("write")
		if (
			doc.import_batch != batch
			or str(doc.modified) != next(iter(entries.values()))["modified"]
			or doc.sales_order
			or doc.review_notes
			or not doc.customer
			or doc.status not in ("Needs Identity Review", "Needs Review", "Needs SKU Mapping")
		):
			frappe.throw(f"Refresh {name} and review its status or warnings individually")
		lines = {r.name: r for r in doc.items}
		for key, entry in entries.items():
			line = lines.get(key)
			if (
				not line
				or line.item_code
				or not line.qty
				or line.qty <= 0
				or entry["modified"] != str(doc.modified)
			):
				frappe.throw("Row changed or invalid. Refresh Item Review.")
			exact = resolve(doc.customer, line, doc.store, doc.marketplace)
			if mode == "same":
				signature = identity(doc, line)
				if not signature or (anchor and signature != anchor) or (exact and exact != code):
					frappe.throw(
						"Choose identical reseller, marketplace, store, SKU and variant without conflicting suggestions"
					)
				anchor = signature
			target = code if mode == "same" else exact
			if not target:
				frappe.throw("An item no longer has a unique suggestion. Refresh Item Review.")
			item = frappe.get_doc("Item", target)
			item.check_permission("read")
			if item.disabled or item.has_variants or not item.is_sales_item:
				frappe.throw("Choose an enabled sellable Item variant")
			price_list = doc.selling_price_list or pricing.default_list(doc.customer)
			rate = (
				pricing.lookup(doc.customer, price_list, target, line.qty, item.stock_uom)
				if price_list
				else 0
			)
			if apply and (
				entry.get("target") != target
				or entry.get("rate") != rate
				or entry.get("price_list") != price_list
				or entry.get("unit") != item.stock_uom
			):
				frappe.throw("Item or rate changed. Preview again.")
			preview.append(
				dict(
					order=name,
					row=key,
					modified=str(doc.modified),
					target=target,
					unit=item.stock_uom,
					item_name=item.item_name,
					qty=line.qty,
					price_list=price_list,
					rate=rate,
				)
			)
			if apply:
				line.item_code, line.uom, line.wholesale_rate = target, item.stock_uom, rate
				line.match_checked_by = frappe.session.user
				line.match_checked_on = frappe.utils.now_datetime()
				line.checked_source = snapshot(doc, line)
		if apply:
			doc.flags.bulk_item_rows = set(entries)
			doc.save()
	return preview
