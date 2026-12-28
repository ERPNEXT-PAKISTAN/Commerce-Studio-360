"""Customer self-service. The session determines the party for every document."""

from urllib.parse import urlencode

import frappe
from frappe.utils import getdate

from commerce_studio_360.account import amount, date_range, listed
from commerce_studio_360.api import _portal_customer
from commerce_studio_360.finance import bucket

no_cache = 1


def balances(invoices, today):
	groups = {}
	for doc in invoices:
		value = amount(doc.outstanding_amount)
		if not value:
			continue
		key = (doc.company, doc.party_account_currency or doc.currency)
		group = groups.setdefault(
			key,
			dict(
				company=key[0],
				currency=key[1],
				due=0,
				overdue=0,
				credit=0,
				current=0,
				early=0,
				late=0,
				old=0,
				unknown=0,
				documents=[],
			),
		)
		group["documents"].append(doc)
		if value < 0:
			group["credit"] -= value
			doc.age_label = "Credit"
			continue
		age = bucket(doc.due_date, today)
		group[age] += value
		group["due"] += value
		if age in ("early", "late", "old"):
			group["overdue"] += value
		doc.age_label = {
			"current": "Not overdue",
			"unknown": "No due date",
			"early": "1-30 days overdue",
			"late": "31-60 days overdue",
			"old": "61+ days overdue",
		}[age]
	return list(groups.values())


def get_context(context):
	context.no_cache = 1
	context.title = "My finances"
	context.guest = frappe.session.user == "Guest"
	if context.guest:
		return
	try:
		customer = _portal_customer()
	except frappe.PermissionError:
		context.customer = None
		return
	context.customer = customer
	start, end = date_range(frappe.form_dict.get("start"), frappe.form_dict.get("end"))
	context.period = dict(start=str(start or ""), end=str(end))
	context.query = urlencode(context.period)
	context.as_of = getdate()
	invoices = listed(
		"Sales Invoice",
		dict(customer=customer, docstatus=1),
		"name company currency party_account_currency posting_date due_date outstanding_amount",
		"due_date asc, name asc",
	)
	context.balances = balances(invoices, context.as_of)
	filters = dict(
		party_type="Customer",
		party=customer,
		docstatus=1,
		posting_date=["between", [start, end]] if start else ["<=", end],
	)
	payments = listed(
		"Payment Entry",
		filters,
		"name company posting_date payment_type paid_amount received_amount paid_from_account_currency paid_to_account_currency",
		"posting_date desc, name desc",
	)
	by_name = {p.name: p for p in payments}
	for p in payments:
		p.allocations = []
		p.value, p.currency = (
			(p.paid_amount, p.paid_from_account_currency)
			if p.payment_type == "Receive"
			else (p.received_amount, p.paid_to_account_currency)
		)
	if payments:
		allowed = {i.name: i.company for i in invoices}
		for ref in listed(
			"Payment Entry Reference",
			dict(
				parenttype="Payment Entry",
				parentfield="references",
				parent=["in", list(by_name)],
				reference_doctype="Sales Invoice",
				docstatus=1,
			),
			"parent reference_name allocated_amount",
			"idx asc",
		):
			p = by_name[ref.parent]
			if allowed.get(ref.reference_name) == p.company:
				p.allocations.append(ref)
	context.receipts = payments
