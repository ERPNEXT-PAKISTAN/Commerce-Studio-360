"""Read-only statement arithmetic and customer-scoped Commerce Order matching."""

import csv
import io
import re
from collections import Counter
from decimal import Decimal

import frappe

COLUMNS = ("marketplace", "external_order_id", "currency", "gross", "fees", "shipping", "refunds", "net_paid")


def parse(statement):
	if len(statement.encode()) > 500_000:
		raise ValueError("Use a UTF-8 CSV smaller than 500 KB.")
	reader = csv.DictReader(io.StringIO(statement.lstrip("\ufeff")), strict=True)
	if sorted(reader.fieldnames or []) != sorted(COLUMNS):
		raise ValueError("Use the template headings exactly once each.")
	rows = []
	for n, raw in enumerate(reader, 2):
		if n > 501:
			raise ValueError("Check up to 500 rows per file.")
		if None in raw or None in raw.values():
			raise ValueError(f"Row {n} has the wrong column count.")
		r = {k: v.strip() for k, v in raw.items()}
		if not all(0 < len(r[k]) <= 140 for k in ("marketplace", "external_order_id")) or not re.fullmatch(
			"[A-Z]{3}", r["currency"]
		):
			raise ValueError(f"Row {n} needs a marketplace, order ID and three-letter currency.")
		for key in COLUMNS[3:]:
			if not re.fullmatch(r"-?[0-9]{1,14}(?:\.[0-9]{1,4})?", r[key]) or (
				key != "net_paid" and r[key].startswith("-")
			):
				raise ValueError(f"Check {key} on row {n}. Use decimal amounts with positive deductions.")
		gross, fees, shipping, refunds, paid = (Decimal(r[k]) for k in COLUMNS[3:])
		expected = gross - fees - shipping - refunds
		rows.append(dict(r, row=n, expected=str(expected), difference=str(paid - expected)))
	if not rows:
		raise ValueError("The statement contains no payout rows.")
	return rows


def key(row):
	return (row["marketplace"].casefold(), row["external_order_id"])


def compare(rows, orders):
	index = {}
	for order in orders:
		if order.get("marketplace") and order.get("external_order_id"):
			index.setdefault(key(order), []).append(order)
	counts = Counter(map(key, rows))
	for row in rows:
		ref = key(row)
		found = index.get(ref, [])
		issues = []
		if counts[ref] > 1:
			issues.append("Repeated statement reference")
		if len(found) != 1:
			issues.append("Ambiguous order" if found else "Order not found")
		else:
			order = found[0]
			row["order"] = order["name"]
			if order["status"] == "Rejected":
				issues.append("Rejected order")
			elif not order["identity_verified"]:
				issues.append("Unverified order ID")
		if Decimal(row["difference"]):
			issues.append("Net difference")
		row["issues"] = issues
	return rows


@frappe.whitelist(methods=["POST"])
def preview(company: str, customer: str, statement: str):
	frappe.only_for(["System Manager", "Accounts Manager"])
	for dt, name in (("Company", company), ("Customer", customer)):
		if not name:
			frappe.throw("Select company and customer.")
		frappe.get_doc(dt, name).check_permission("read")
	try:
		rows = parse(statement)
	except (ValueError, csv.Error) as exc:
		frappe.throw(frappe.utils.escape_html(str(exc)))
	orders = frappe.get_list(
		"Commerce Order",
		filters={
			"company": company,
			"customer": customer,
			"external_order_id": ["in", list({r["external_order_id"] for r in rows})],
		},
		fields=["name", "marketplace", "external_order_id", "identity_verified", "status"],
		limit_page_length=0,
	)
	return compare(rows, orders)
