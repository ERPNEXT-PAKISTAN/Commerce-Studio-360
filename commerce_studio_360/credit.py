"""Optional preflight checks. ERPNext remains responsible for submission."""

from collections import defaultdict
from decimal import Decimal

import frappe
from frappe.utils import add_days, cint, getdate


def policy():
	settings = frappe.get_single("Commerce Settings")
	return (
		bool(cint(settings.hold_overdue)),
		max(0, cint(settings.overdue_grace_days)),
		bool(cint(settings.hold_credit_limit)),
	)


def overdue_filters(company, customer, grace):
	return dict(
		company=company,
		customer=customer,
		docstatus=1,
		outstanding_amount=[">", 0],
		due_date=["<", add_days(getdate(), -grace)],
	)


def credit_status(company, customer):
	from erpnext.selling.doctype.customer.customer import get_credit_limit_settings, get_customer_outstanding

	limit, bypass = get_credit_limit_settings(customer, company)
	return dict(
		limit=limit,
		bypass=bypass,
		exposure=get_customer_outstanding(customer, company),
		currency=frappe.get_cached_value("Company", company, "default_currency"),
	)


def check_order(order, currency):
	overdue, grace, credit = policy()
	if overdue and frappe.db.exists("Sales Invoice", overdue_filters(order.company, order.customer, grace)):
		frappe.throw("Order on hold. Ask Accounts to review invoices past the overdue grace period.")
	if not credit:
		return
	status = credit_status(order.company, order.customer)
	if status["bypass"] or status["limit"] <= 0:
		return
	if currency != status["currency"]:
		frappe.throw("Order on hold. Credit review requires company-currency pricing.")
	total = sum(Decimal(str(r.qty)) * Decimal(str(r.wholesale_rate)) for r in order.items)
	if Decimal(str(status["exposure"])) + total > Decimal(str(status["limit"])):
		frappe.throw(
			"Order on hold. Current exposure plus wholesale items exceeds the credit limit. Contact Accounts."
		)


def reminder(rows):
	totals = defaultdict(Decimal)
	lines = []
	for row in rows:
		unit = row.party_account_currency or row.currency
		value = Decimal(str(row.outstanding_amount))
		totals[unit] += value
		lines.append(f"{row.name} · due {row.due_date} · {unit} {value:,.2f}")
	if not lines:
		return ""
	summary = ", ".join(f"{key} {value:,.2f}" for key, value in sorted(totals.items()))
	return "\n".join(
		[
			"Hello,",
			"",
			f"Our records show overdue invoices totaling {summary}.",
			"",
			*lines,
			"",
			"Please arrange payment or share the payment reference if already paid.",
			"Thank you.",
		]
	)


@frappe.whitelist()
def review(company: str, customer: str):
	frappe.only_for(["System Manager", "Accounts Manager"])
	for kind, name in [("Company", company), ("Customer", customer)]:
		frappe.get_doc(kind, name).check_permission("read")
	frappe.has_permission("Sales Invoice", ptype="read", throw=True)
	overdue, grace, credit = policy()
	rows = frappe.get_list(
		"Sales Invoice",
		filters=overdue_filters(company, customer, 0),
		fields=["name", "due_date", "outstanding_amount", "party_account_currency", "currency"],
		order_by="due_date asc",
		limit_page_length=0,
	)
	return dict(
		**credit_status(company, customer),
		hold_credit=credit,
		hold_overdue=overdue,
		grace=grace,
		past_grace=sum(getdate(row.due_date) < add_days(getdate(), -grace) for row in rows),
		count=len(rows),
		message=reminder(rows),
	)
