"""Read-only reseller account. All queries derive the party from the session."""

import csv
from collections import defaultdict
from decimal import Decimal
from io import StringIO
from urllib.parse import urlencode

import frappe
from frappe.utils import getdate, today

from commerce_studio_360.api import _portal_customer


def listed(dt, filters, fields, order):
	return frappe.get_all(dt, filters=filters, fields=fields.split(), order_by=order, limit_page_length=0)


def amount(value):
	return Decimal(str(value or 0))


def date_range(start=None, end=None):
	end = getdate(end or today())
	start = getdate(start) if start else None
	if start and start > end:
		frappe.throw("Choose an end date on or after the start date")
	return start, end


def statement(customer, start, end):
	entries = listed(
		"GL Entry",
		dict(party_type="Customer", party=customer, docstatus=1, is_cancelled=0, posting_date=["<=", end]),
		"company account_currency posting_date voucher_type voucher_no debit_in_account_currency credit_in_account_currency",
		"posting_date asc, creation asc, name asc",
	)
	accounts = {}
	for e in entries:
		key = (e.company, e.account_currency)
		ledger = accounts.setdefault(
			key,
			dict(
				company=e.company,
				currency=e.account_currency,
				opening=Decimal(0),
				balance=Decimal(0),
				rows=[],
			),
		)
		debit, credit = amount(e.debit_in_account_currency), amount(e.credit_in_account_currency)
		ledger["balance"] += debit - credit
		if start and e.posting_date < start:
			ledger["opening"] = ledger["balance"]
		else:
			ledger["rows"].append(
				dict(
					date=e.posting_date,
					kind=e.voucher_type,
					reference=e.voucher_no,
					debit=debit,
					credit=credit,
					balance=ledger["balance"],
				)
			)
	return list(accounts.values())


def add_traces(orders, sales, deliveries, invoices, payments, ledger):
	"""Follow only submitted vouchers already scoped to the portal customer."""
	refs = defaultdict(set)
	for row in orders:
		if row.confirmed:
			refs[("Sales Order", row.confirmed)].add((row.import_batch or "", row.name))
	for kind, rows, field in (
		("Delivery Note", deliveries, "against_sales_order"),
		("Sales Invoice", invoices, "sales_order"),
		("Payment Entry", payments, "reference_name"),
	):
		if not rows:
			continue
		payment = kind == "Payment Entry"
		child = "Payment Entry Reference" if payment else kind + " Item"
		fields = ["parent", field] + (
			["reference_doctype"] if payment else ["delivery_note"] if kind == "Sales Invoice" else []
		)
		for line in frappe.get_all(
			child,
			filters={"parenttype": kind, "parent": ["in", [r.name for r in rows]]},
			fields=fields,
			limit_page_length=0,
		):
			dst = refs[(kind, line.parent)]
			dst.update(refs.get((line.reference_doctype if payment else "Sales Order", line[field]), ()))
			if line.get("delivery_note"):
				dst.update(refs.get(("Delivery Note", line.delivery_note), ()))
		for row in rows:
			if row.get("return_against"):
				refs[(kind, row.name)].update(refs.get((kind, row.return_against), ()))
	for kind, rows in (
		("Sales Order", sales),
		("Delivery Note", deliveries),
		("Sales Invoice", invoices),
		("Payment Entry", payments),
	):
		for row in rows:
			row.trace = sorted(refs.get((kind, row.name), ()))
	for group in ledger:
		for entry in group["rows"]:
			entry["trace"] = sorted(refs.get((entry["kind"], entry["reference"]), ()))


def account_data(start=None, end=None):
	customer = _portal_customer()
	start, end = date_range(start, end)
	filters = dict(customer=customer, docstatus=1)
	invoices = listed(
		"Sales Invoice",
		filters,
		"name company posting_date due_date status currency grand_total outstanding_amount party_account_currency is_return return_against",
		"posting_date desc, creation desc",
	)
	balances = defaultdict(Decimal)
	for row in invoices:
		if row.outstanding_amount > 0:
			balances[(row.company, row.party_account_currency or row.currency)] += amount(
				row.outstanding_amount
			)
	payments = listed(
		"Payment Entry",
		dict(party_type="Customer", party=customer, docstatus=1),
		"name company posting_date payment_type paid_amount received_amount paid_from_account_currency paid_to_account_currency",
		"posting_date desc",
	)
	for p in payments:
		p.value, p.currency = (
			(p.paid_amount, p.paid_from_account_currency)
			if p.payment_type == "Receive"
			else (p.received_amount, p.paid_to_account_currency)
		)
	sales = listed(
		"Sales Order",
		filters,
		"name company transaction_date delivery_date currency grand_total status",
		"transaction_date desc",
	)
	delivery = listed(
		"Delivery Note",
		filters,
		"name company posting_date status is_return return_against",
		"posting_date desc",
	)
	orders = listed(
		"Commerce Order",
		{"customer": customer},
		"name import_batch external_order_id marketplace sales_order carrier tracking_number shipment_status shipment_updated handed_over_on printed_on packed_on order_date creation status",
		"creation desc",
	)
	confirmed = {s.name: s for s in sales}
	for row in orders:
		sale = confirmed.get(row.sales_order)
		row.date = row.order_date or row.creation.date()
		row.progress = (
			"Rejected"
			if row.status == "Rejected"
			else row.get("shipment_status")
			if row.get("shipment_status")
			else "Handed to courier"
			if row.handed_over_on
			else "Packed"
			if row.packed_on
			else sale.status
			if sale
			else "Under review"
		)
		row.confirmed = sale.name if sale else ""
	ledger = statement(customer, start, end)
	add_traces(orders, sales, delivery, invoices, payments, ledger)
	from commerce_studio_360.batch_progress import stage, summarize

	claims = listed("Commerce Claim", {"customer": customer}, "name status commerce_order", "creation desc")
	by_order = defaultdict(list)
	for invoice in invoices:
		for _, order in invoice.trace:
			by_order[order].append(invoice)
	claim_map = defaultdict(list)
	for claim in claims:
		claim_map[claim.commerce_order].append(claim)
	for row in orders:
		sale = confirmed.get(row.sales_order)
		row.stage = stage(row, sale.status if sale else None, by_order[row.name], claim_map[row.name])
	return dict(
		customer=customer,
		orders=orders,
		batches=summarize(orders),
		sales=sales,
		invoices=invoices,
		payments=payments,
		deliveries=delivery,
		outstanding=[dict(company=k[0], currency=k[1], value=v) for k, v in balances.items()],
		pending=sum(r.progress == "Under review" for r in orders),
		open_claims=sum(c.status in ("Open", "Approved") for c in claims),
		ledger=ledger,
		start=str(start or ""),
		end=str(end),
		query=urlencode(dict(start=str(start or ""), end=str(end))),
	)


@frappe.whitelist()
def export_statement(start: str = "", end: str = ""):
	customer = _portal_customer()
	output = StringIO()
	writer = csv.writer(output)

	def line(*values):
		writer.writerow(
			[
				"'" + v if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@")) else v
				for v in values
			]
		)

	line("Customer", "Company", "Currency", "Date", "Type", "Document", "Debit", "Credit", "Balance")
	start, end = date_range(start, end)
	for ledger in statement(customer, start, end):
		prefix = (customer, ledger["company"], ledger["currency"])
		line(*prefix, start or "", "Opening", "", "", "", ledger["opening"])
		for r in ledger["rows"]:
			line(*prefix, r["date"], r["kind"], r["reference"], r["debit"], r["credit"], r["balance"])
		line(*prefix, end, "Closing", "", "", "", ledger["balance"])
	frappe.local.response.update(
		type="download",
		filename="account-statement.csv",
		filecontent=output.getvalue().encode("utf-8-sig"),
		content_type="text/csv",
	)


@frappe.whitelist()
def document(kind: str, name: str):
	from frappe.utils.print_format import download_pdf

	customer = _portal_customer()
	dt = {"invoice": "Sales Invoice", "order": "Sales Order", "delivery": "Delivery Note"}.get(kind)
	if not dt or not frappe.db.exists(dt, {"name": name, "customer": customer, "docstatus": 1}):
		frappe.throw("Document unavailable", frappe.PermissionError)
	download_pdf(dt, name, format="Standard")
