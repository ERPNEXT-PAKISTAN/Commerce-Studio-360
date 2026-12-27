"""Company-currency gross margins and separately grouped receivable balances."""

import frappe
from frappe.utils import getdate


@frappe.whitelist()
def report(company: str, start: str, end: str, customer: str = ""):
	frappe.only_for(["System Manager", "Accounts Manager"])
	if not frappe.get_doc("Report", "Gross Profit").is_permitted():
		frappe.throw("ERPNext Gross Profit report permission required", frappe.PermissionError)
	frappe.has_permission("Sales Invoice", ptype="read", throw=True)
	company_doc = frappe.get_doc("Company", company)
	company_doc.check_permission("read")
	if not start or not end or not 0 <= (getdate(end) - getdate(start)).days <= 365:
		frappe.throw("Choose up to 366 days in date order")
	filters = dict(company=company, status=["!=", "Rejected"])
	if customer:
		filters["customer"] = customer
	customers = set(
		frappe.get_list("Commerce Order", filters=filters, pluck="customer", limit_page_length=0)
	) - {None, ""}
	result = dict(currency=company_doc.default_currency, margins=[], accounts=[])
	if not customers:
		return result
	invoices = frappe.get_list(
		"Sales Invoice",
		filters={
			"company": company,
			"customer": ["in", list(customers)],
			"docstatus": 1,
			"posting_date": ["between", [start, end]],
		},
		fields=[
			"customer",
			"name",
			"is_return",
			"posting_date",
			"currency",
			"grand_total",
			"outstanding_amount",
			"party_account_currency",
			"status",
		],
		order_by="posting_date desc",
		limit_page_length=0,
	)
	if not invoices:
		return result
	from erpnext.accounts.report.gross_profit.gross_profit import GrossProfitGenerator

	engine = GrossProfitGenerator(
		frappe._dict(
			company=company, from_date=start, to_date=end, group_by="Customer", currency=result["currency"]
		)
	)
	visible = {i.customer for i in invoices}
	for row in engine.grouped_data:
		if row.customer in visible:
			result["margins"].append(
				dict(
					customer=row.customer,
					sales=row.base_amount,
					cost=row.buying_amount,
					profit=row.gross_profit,
					percent=row.gross_profit_percent,
				)
			)
	grouped = {}
	for inv in invoices:
		key = (inv.customer, inv.party_account_currency or result["currency"])
		account = grouped.setdefault(
			key, dict(customer=key[0], currency=key[1], due=0, credit=0, documents=[])
		)
		amount = inv.outstanding_amount or 0
		account["due"] += max(amount, 0)
		account["credit"] += max(-amount, 0)
		account["documents"].append(inv)
	result["accounts"] = list(grouped.values())
	return result


@frappe.whitelist(methods=["POST"])
def refund(claim: str):
	"""Prepare an unsaved ERPNext payment for review. Never submit or transfer funds."""
	from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry

	doc = frappe.get_doc("Commerce Claim", claim)
	doc.check_permission("read")
	if doc.status not in ("Approved", "Resolved") or not doc.credit_note:
		frappe.throw("An approved claim with a submitted credit note is required")
	inv = frappe.get_doc("Sales Invoice", doc.credit_note)
	inv.check_permission("read")
	if not inv.is_return or inv.docstatus != 1 or inv.customer != doc.customer or inv.outstanding_amount >= 0:
		frappe.throw("No refundable credit remains on this submitted credit note")
	if frappe.db.exists(
		"Payment Entry Reference",
		dict(reference_doctype="Sales Invoice", reference_name=inv.name, docstatus=0),
	):
		frappe.throw("Review the existing draft Payment Entry first")
	payment = get_payment_entry("Sales Invoice", inv.name)
	if (
		payment.payment_type != "Pay"
		or payment.party != doc.customer
		or not any(r.reference_name == inv.name for r in payment.references)
	):
		frappe.throw("Review the credit note in ERPNext")
	return payment
