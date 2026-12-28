"""Internal courier case log. No courier requests or financial postings."""

from decimal import Decimal, InvalidOperation

import frappe

TRANSITIONS = {"": ["Filed"], "Filed": ["Approved", "Declined"], "Approved": ["Received"]}


def validate_transition(current, status, requested, awarded):
	if status not in TRANSITIONS.get(current or "", []):
		frappe.throw("Reload this claim and check the next courier action.")
	try:
		total, value = Decimal(str(requested)), Decimal(str(awarded))
	except InvalidOperation:
		frappe.throw("Enter valid compensation amounts.")
	if not total.is_finite() or not value.is_finite() or total <= 0 or value < 0 or value > total:
		frappe.throw("Check the requested and awarded amounts.")
	if (status in ("Approved", "Received")) != (value > 0):
		frappe.throw("Only approved or received compensation needs a positive award.")


@frappe.whitelist(methods=["POST"])
def record(name: str, status: str, reference: str, note: str, requested: float = 0, awarded: float = 0):
	from commerce_studio_360.claims import locked

	claim, order = locked(name)
	if claim.status not in ("Approved", "Resolved") or not note.strip() or not reference.strip():
		frappe.throw("Use an approved or resolved claim and provide a courier reference and note.")
	if len(reference) > 140 or len(note) > 1000:
		frappe.throw("Use up to 140 characters for the reference and 1000 for the note.")
	if claim.courier_case and reference.strip() != claim.courier_case:
		frappe.throw("The courier reference changed. Reload the claim.")
	if status != "Filed":
		requested = claim.recovery_requested
	if status == "Received":
		awarded = claim.recovery_awarded
	validate_transition(claim.recovery_status, status, requested, awarded)
	currency = claim.recovery_currency or frappe.get_cached_value(
		"Company", order.company, "default_currency"
	)
	claim.db_set(
		dict(
			courier_case=reference.strip(),
			recovery_status=status,
			recovery_currency=currency,
			recovery_requested=requested,
			recovery_awarded=awarded,
			recovery_updated=frappe.utils.now(),
		)
	)
	claim.add_comment(
		"Comment",
		frappe.utils.escape_html(
			f"Courier {reference} · {status} · {currency} {awarded} of {requested} · {note}"
		),
	)


def refunds(claims, staff=False):
	lookup = frappe.get_list if staff else frappe.get_all
	keys = {c.credit_note for c in claims if c.credit_note}
	if not keys:
		return
	credits = {
		i.name: i
		for i in lookup(
			"Sales Invoice",
			limit_page_length=0,
			filters={"name": ["in", list(keys)], "is_return": 1, "docstatus": 1},
			fields=["name", "customer", "company", "outstanding_amount"],
		)
	}
	refs = frappe.get_all(
		"Payment Entry Reference",
		filters={
			"parenttype": "Payment Entry",
			"reference_doctype": "Sales Invoice",
			"reference_name": ["in", list(keys)],
			"docstatus": 1,
			"allocated_amount": ["<", 0],
		},
		fields=["reference_name", "parent"],
	)
	payments = (
		{
			p.name: p
			for p in lookup(
				"Payment Entry",
				limit_page_length=0,
				filters={
					"name": ["in", [r.parent for r in refs]],
					"party_type": "Customer",
					"payment_type": "Pay",
					"docstatus": 1,
				},
				fields=["name", "party", "company"],
			)
		}
		if refs
		else {}
	)
	paid = set()
	for r in refs:
		p = payments.get(r.parent)
		i = credits.get(r.reference_name)
		if p and i and p.party == i.customer and p.company == i.company:
			paid.add(i.name)
	for c in claims:
		i = credits.get(c.credit_note)
		if i and i.customer == c.customer:
			c.refund_status = (
				("Refund recorded · credit remaining" if i.outstanding_amount < 0 else "Refund recorded")
				if i.name in paid
				else ("Open credit" if i.outstanding_amount < 0 else "Credit settled")
			)


@frappe.whitelist()
def register():
	rows = frappe.get_list(
		"Commerce Claim",
		fields="name customer commerce_order item_code qty reason request_type status creation return_note credit_note replacement exchange_item recovery_status courier_case recovery_awarded recovery_currency".split(),
		order_by="creation desc",
		limit_page_length=0,
	)
	if frappe.has_permission("Sales Invoice", "read") and frappe.has_permission("Payment Entry", "read"):
		refunds(rows, staff=True)
	return rows
