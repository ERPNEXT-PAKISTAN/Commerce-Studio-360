"""Verification is valid only for the specific customer, product, variant and quantity."""

import json

import frappe

from commerce_studio_360 import item_review
from commerce_studio_360.analysis import facts


def snapshot(order, line):
	return json.dumps(
		[
			order.customer,
			order.marketplace,
			order.store,
			line.item_code,
			line.external_sku,
			line.seller_sku,
			line.contribution_sku,
			line.attributes,
			line.barcode,
			line.product_name,
			line.variant,
			float(line.qty or 0),
			line.uom,
		],
		ensure_ascii=False,
	)


@frappe.whitelist()
def report(batch: str = "", order: str = ""):
	rows = item_review.report(batch, order)
	if not rows:
		return []
	names = list({r["doc"].name for r in rows})
	notes = {
		x.name: x.review_notes
		for x in frappe.get_list(
			"Commerce Order",
			filters={"name": ["in", names]},
			fields=["name", "review_notes"],
			limit_page_length=0,
		)
	}
	checks = {
		x.name: x
		for x in frappe.get_all(
			"Commerce Order Item",
			filters={"parent": ["in", names], "parenttype": "Commerce Order", "parentfield": "items"},
			fields=["name", "match_checked_on", "match_checked_by", "checked_source"],
		)
	}
	for row in rows:
		doc, line = row["doc"], row["line"]
		doc.warning = notes.get(doc.name)
		check = checks.get(line.name)
		if check and check.checked_source == snapshot(doc, line):
			line.checked_by = check.match_checked_by
			line.checked_on = check.match_checked_on
	return rows


@frappe.whitelist(methods=["POST"])
def verify(order: str, row: str, modified: str, code: str, alias: str = ""):
	result = item_review.change(order, row, modified, code, alias)
	doc = frappe.get_doc("Commerce Order", order, for_update=True)
	line = next(r for r in doc.items if r.name == row)
	if not line.qty or line.qty <= 0:
		frappe.throw("Correct the quantity before verifying the item")
	now = frappe.utils.now_datetime()
	frappe.db.set_value(
		"Commerce Order Item",
		line.name,
		dict(match_checked_on=now, match_checked_by=frappe.session.user, checked_source=snapshot(doc, line)),
	)
	frappe.db.set_value("Commerce Order", order, "modified", now)
	return result


@frappe.whitelist()
def batch_facts():
	rows = facts()
	if not rows:
		return []
	batches = {
		o.name: o.import_batch
		for o in frappe.get_list(
			"Commerce Order",
			fields=["name", "import_batch"],
			filters={"name": ["in", [r["order"] for r in rows]]},
			limit_page_length=0,
		)
	}
	for r in rows:
		r["batch"] = batches.get(r["order"])
	return rows
