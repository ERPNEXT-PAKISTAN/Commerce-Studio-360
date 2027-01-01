"""Batch source access and lightweight dashboard totals."""
import frappe

from commerce_studio_360.item_review import allowed


@frappe.whitelist()
def source(order: str):
	allowed()
	doc = frappe.get_doc("Commerce Order", order)
	doc.check_permission("read")
	batch = frappe.get_doc("Commerce Import Batch", doc.import_batch)
	batch.check_permission("read")
	if doc.customer != batch.customer or batch.source_type != "PDF" or not batch.source_file:
		frappe.throw("No original PDF for this order")
	from commerce_studio_360.api import _file

	file, _, kind = _file(batch.source_file, require_import_permission=False)
	if kind != "PDF" or not file.file_url.startswith("/private/files/"):
		frappe.throw("Original PDF unavailable")
	return file.file_url


@frappe.whitelist()
def counts():
	allowed()
	from commerce_studio_360.readiness import collisions

	orders = frappe.get_list(
		"Commerce Order", fields=["name", "tracking_number", "status"], limit_page_length=0
	)
	names = [order.name for order in orders]
	result = {}
	if names:
		duplicates = collisions([order for order in orders if order.status != "Rejected"])
		result = {
			name: dict(lines=0, units=0, missing=0, unpriced=0, duplicate=int(name in duplicates))
			for name in names
		}
		for line in frappe.get_all(
			"Commerce Order Item",
			filters={"parenttype": "Commerce Order", "parentfield": "items", "parent": ["in", names]},
			fields=["parent", "qty", "item_code", "wholesale_rate"],
		):
			totals = result[line.parent]
			totals["lines"] += 1
			totals["units"] += line.qty or 0
			totals["missing"] += int(not line.item_code)
			if line.item_code and (line.wholesale_rate or 0) <= 0:
				totals["unpriced"] += 1
	return result
