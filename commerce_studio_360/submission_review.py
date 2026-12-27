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
