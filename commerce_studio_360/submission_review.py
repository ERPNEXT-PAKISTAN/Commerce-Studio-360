"""Record customer-visible decisions separately from internal review notes."""

import frappe

from commerce_studio_360.api import mark_order_ready_for_draft
from commerce_studio_360.submissions import get, record
from commerce_studio_360.workflow import sync_batch


@frappe.whitelist(methods=["POST"])
def decide_order(receipt: str, order: str, decision: str, reason: str):
	d = get(receipt, staff=True, lock=True)
	if d.status not in ("Accepted", "Submitted", "Partial") or decision not in ("Approve", "Reject"):
		frappe.throw("Review this submission first")
	if not 4 <= len(reason.strip()) <= 500:
		frappe.throw("Enter a public reason of 4 to 500 characters")
	batch = frappe.db.get_value(
		"Commerce Import Batch", dict(customer=d.customer, file_sha256=d.digest), "name"
	)
	doc = frappe.get_doc("Commerce Order", order, for_update=True)
	doc.check_permission("write")
	if (
		not batch
		or doc.import_batch != batch
		or doc.customer != d.customer
		or doc.sales_order
		or doc.status in ("Rejected", "Ready for Draft", "Draft Created")
	):
		frappe.throw("Order unavailable for this decision")
	if decision == "Approve":
		if doc.status != "Reviewed":
			frappe.throw("Complete order review before approval")
		mark_order_ready_for_draft(doc.name)
		outcome = "Approved for draft"
	else:
		doc.db_set(
			dict(status="Rejected", identity_verified=0, identity_verified_by=None, identity_verified_on=None)
		)
		sync_batch(batch)
		outcome = "Rejected"
	d.batch = batch
	return record(
		d, "Partial" if d.status == "Partial" else "Submitted", f"{order} · {outcome} · {reason.strip()}"
	)


def _review_order(receipt, order, lock=False):
	d = get(receipt, staff=True, lock=lock)
	if d.status not in ("Accepted", "Submitted", "Partial") or not d.batch:
		frappe.throw("This receipt is closed or has not been submitted.", frappe.PermissionError)
	doc = frappe.get_doc("Commerce Order", order, for_update=lock)
	doc.check_permission("write")
	if (
		doc.customer != d.customer
		or doc.import_batch != d.batch
		or not frappe.db.exists(
			"Commerce Import Batch", {"name": d.batch, "customer": d.customer, "file_sha256": d.digest}
		)
	):
		frappe.throw("Order does not belong to this receipt.", frappe.PermissionError)
	return d, doc


@frappe.whitelist()
def detail(receipt: str, order: str):
	_, doc = _review_order(receipt, order)
	fields = "name company marketplace warehouse selling_price_list customer external_order_id fulfillment_reference carrier identity_verified recipient_name shipping_address city postcode country tracking_number source_pages status sales_order".split()
	data = {k: doc.get(k) for k in fields}
	data["modified"] = str(doc.modified)
	data["lines"] = [
		{
			k: row.get(k)
			for k in "name product_name external_sku seller_sku variant barcode attributes contribution_sku item_code qty wholesale_rate".split()
		}
		for row in doc.items
	]
	return data


@frappe.whitelist(methods=["POST"])
def advance(receipt: str, order: str, modified: str, action: str, changes: str = "{}", reason: str = ""):
	from math import isfinite
	from commerce_studio_360.api import create_sales_order_draft
	from commerce_studio_360.order_review import save_review

	d, doc = _review_order(receipt, order, lock=True)
	if str(doc.modified) != modified or doc.sales_order or doc.status == "Rejected":
		frappe.throw("This order is closed or changed. Reopen the review.")
	if action in ("Approve", "Reject"):
		return decide_order(receipt, order, action, reason)
	if action == "Draft":
		if doc.status != "Ready for Draft":
			frappe.throw("Approve this order before creating a draft.")
		result = create_sales_order_draft(order, modified)
		record(
			d, "Partial" if d.status == "Partial" else "Submitted", f"{order} · Sales Order draft prepared."
		)
		return result
	if action not in ("Verify", "Finalize") or doc.status == "Ready for Draft":
		frappe.throw("This step is unavailable.")
	values = frappe.parse_json(changes)
	if not (values.get("external_order_id") or "").strip() or values.get("identity_verified") != 1:
		frappe.throw("Verify the external order ID against the original customer order.")
	lines = values.get("items") or []
	if not lines or [row.get("name") for row in lines] != [row.name for row in doc.items]:
		frappe.throw("Check the order lines before saving.")
	for row in lines:
		for field in ("qty", "wholesale_rate"):
			v = float(row.get(field) or 0)
			if not isfinite(v) or v < 0 or (field == "qty" and not v):
				frappe.throw("Check quantity and wholesale rate.")
		item = frappe.get_doc("Item", row.get("item_code"))
		item.check_permission("read")
		if item.disabled or item.has_variants or not item.is_sales_item:
			frappe.throw("Choose an enabled sales item or variant.")
	values["items"] = [{k: row[k] for k in ("name", "item_code", "qty", "wholesale_rate")} for row in lines]
	status = save_review(order, modified, values)
	if action == "Finalize":
		if status != "Reviewed":
			frappe.throw(f"{order} needs further review ({status}). No approval saved.")
		checked = frappe.get_doc("Commerce Order", order)
		if any(
			float(old["wholesale_rate"]) != line.wholesale_rate
			for old, line in zip(lines, checked.items, strict=True)
		):
			frappe.throw("Prices changed. Save verification only and review the new rates before approving.")
		decide_order(receipt, order, "Approve", "Company review complete. Ready for a Sales Order draft.")
		return {"status": "Ready for Draft"}
	if status == "Reviewed":
		record(
			d,
			"Partial" if d.status == "Partial" else "Submitted",
			f"{order} · Verification complete. Awaiting approval.",
		)
	return {"status": status}


@frappe.whitelist()
def choices(field: str, query: str = "", company: str = ""):
	from commerce_studio_360.submissions import staff_check

	staff_check()
	sources = {
		"item_code": ("Item", dict(disabled=0, has_variants=0, is_sales_item=1)),
		"warehouse": ("Warehouse", dict(disabled=0, is_group=0, company=company)),
		"selling_price_list": ("Price List", dict(enabled=1, selling=1)),
		"company": ("Company", dict(is_group=0)),
	}
	if field not in sources:
		frappe.throw("Unsupported field")
	doctype, filters = sources[field]
	fields = ["name", "item_name"] if field == "item_code" else ["name"]
	return frappe.get_list(
		doctype,
		filters=filters,
		fields=fields,
		or_filters={key: ["like", f"%{query[:80]}%"] for key in fields},
		limit_page_length=25,
	)


@frappe.whitelist(methods=["POST"])
def batch_review(receipt: str, selection: str, verify: int = 0, approve: int = 0):
	"""Approve only on an explicit combined review request. Never create sales documents here."""
	rows = frappe.parse_json(selection)
	if not isinstance(rows, list) or not 1 <= len(rows) <= 100:
		frappe.throw("Select 1–100 orders.")
	if len({row["name"] for row in rows}) != len(rows):
		frappe.throw("Each order can only be selected once.")
	result = []
	for row in rows:
		name = row["name"]
		d = detail(receipt, name)
		if d["sales_order"] or d["status"] in ("Rejected", "Reviewed", "Ready for Draft", "Draft Created"):
			frappe.throw(f"{name} is no longer awaiting verification. Refresh the inbox.")
		if not verify:
			result.append(d)
			continue
		if row.get("confirmed") != 1:
			frappe.throw("Confirm the selected order IDs first.")
		warehouse = row.get("warehouse") or d["warehouse"]
		if not warehouse or not frappe.db.exists(
			"Warehouse", dict(name=warehouse, company=d["company"], disabled=0, is_group=0)
		):
			frappe.throw(f"Choose a valid warehouse for {name}.")
		if (
			not d["marketplace"]
			or not d["lines"]
			or any(not line["item_code"] or (line["wholesale_rate"] or 0) <= 0 for line in d["lines"])
		):
			frappe.throw(f"Check marketplace, items and wholesale prices on {name}.")
		changes = dict(
			warehouse=warehouse,
			external_order_id=row.get("reference", "").strip(),
			identity_verified=1,
			items=d["lines"],
		)
		outcome = advance(
			receipt, name, row["modified"], "Finalize" if approve else "Verify", frappe.as_json(changes)
		)
		if outcome["status"] != ("Ready for Draft" if approve else "Reviewed"):
			frappe.throw(f"Review {name} individually. No orders were verified.")
		result.append(name)
	return result
