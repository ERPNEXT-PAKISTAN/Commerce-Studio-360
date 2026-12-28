"""Immutable statement imports with a fresh, permission-filtered ERP review."""

import hashlib
import json
from collections import defaultdict
from decimal import Decimal

import frappe

from commerce_studio_360.payouts import COLUMNS, preview


def digest(values):
	return hashlib.sha256(json.dumps(values, ensure_ascii=False).encode()).hexdigest()


def fingerprint(company, customer, rows):
	lines = sorted(
		[
			row["marketplace"].casefold(),
			row["external_order_id"],
			row["currency"],
			*[str(Decimal(row[k]).normalize()) if Decimal(row[k]) else "0" for k in COLUMNS[3:]],
		]
		for row in rows
	)
	return digest([company, customer, lines])


@frappe.whitelist(methods=["POST"])
def save(company: str, customer: str, statement: str, reference: str, statement_date: str):
	rows = preview(company, customer, statement)
	reference = reference.strip()
	if not reference or len(reference) > 140 or not statement_date:
		frappe.throw("Enter a statement date and a reference of up to 140 characters.")
	file_key = fingerprint(company, customer, rows)
	ref_key = digest([company, customer, reference.casefold()])
	for key, value in (("reference_key", ref_key), ("fingerprint", file_key)):
		existing = frappe.db.exists("Commerce Payout Statement", {key: value})
		if existing:
			frappe.get_doc("Commerce Payout Statement", existing).check_permission("read")
			frappe.throw(f"Statement reference or contents already saved in {existing}")
	doc = frappe.get_doc(
		dict(
			doctype="Commerce Payout Statement",
			company=company,
			customer=customer,
			statement=statement,
			statement_ref=reference,
			statement_date=statement_date,
			row_count=len(rows),
			exceptions=sum(bool(r["issues"]) for r in rows),
			fingerprint=file_key,
			reference_key=ref_key,
		)
	)
	doc.flags.from_payout_preview = True
	doc.insert()
	return doc.name


def linked(doctype, names, company, party, fields):
	if not names or not frappe.has_permission(doctype, "read"):
		return {}
	filters = {"name": ["in", list(names)], "company": company, "docstatus": 1}
	if doctype == "Payment Entry":
		filters.update(party_type="Customer", party=party)
	else:
		filters.update(customer=party)
	return {
		r.name: r
		for r in frappe.get_list(doctype, filters=filters, fields=["name", *fields], limit_page_length=0)
	}


def references(child, field, targets, filters):
	result = defaultdict(set)
	if targets:
		for row in frappe.get_all(
			child, filters={field: ["in", list(targets)], "docstatus": 1, **filters}, fields=[field, "parent"]
		):
			result[row[field]].add(row.parent)
	return result


def totals(rows):
	groups = defaultdict(lambda: defaultdict(Decimal))
	for row in rows:
		for key in (*COLUMNS[3:], "expected", "difference"):
			groups[row["currency"]][key] += Decimal(row[key])
	return {currency: {k: str(v) for k, v in values.items()} for currency, values in groups.items()}


@frappe.whitelist()
def review(name: str):
	doc = frappe.get_doc("Commerce Payout Statement", name)
	doc.check_permission("read")
	rows = preview(doc.company, doc.customer, doc.statement)
	keys = [r["order"] for r in rows if r.get("order")]
	mapped = (
		{
			o.name: o.sales_order
			for o in frappe.get_list(
				"Commerce Order",
				filters={"name": ["in", keys]},
				fields=["name", "sales_order"],
				limit_page_length=0,
			)
		}
		if keys
		else {}
	)
	sales = linked("Sales Order", set(mapped.values()) - {None, ""}, doc.company, doc.customer, [])
	invoice_refs = references("Sales Invoice Item", "sales_order", sales, {"parenttype": "Sales Invoice"})
	invoices = linked(
		"Sales Invoice",
		set().union(*invoice_refs.values()),
		doc.company,
		doc.customer,
		["status", "outstanding_amount", "party_account_currency", "currency", "grand_total", "is_return"],
	)
	payment_refs = references(
		"Payment Entry Reference",
		"reference_name",
		invoices,
		{"parenttype": "Payment Entry", "reference_doctype": "Sales Invoice"},
	)
	payments = linked("Payment Entry", set().union(*payment_refs.values()), doc.company, doc.customer, [])
	for row in rows:
		so = mapped.get(row.get("order"))
		row["sales_order"] = so if so in sales else None
		row["invoices"] = []
		for key in sorted(invoice_refs.get(so, set()) & invoices.keys()):
			row["invoices"].append(
				dict(invoices[key], payments=sorted(payment_refs.get(key, set()) & payments.keys()))
			)
	return dict(rows=rows, totals=totals(rows))
