"""Read-only dashboard for posted invoices and marketplace statements."""

from collections import Counter

import frappe
from frappe.utils import getdate

from commerce_studio_360.payout_accounting import amount, classify
from commerce_studio_360.settlements import report
from commerce_studio_360.statements import review


def bucket(due, today):
	if not due:
		return "unknown"
	days = (getdate(today) - getdate(due)).days
	if days <= 0:
		return "current"
	return "early" if days <= 30 else "late" if days <= 60 else "old"


def summarize(rows):
	counts = Counter(i["name"] for row in rows for i in row["invoices"])
	groups = {}
	for row in rows:
		key = row["statement"], row["marketplace"], row["currency"]
		group = groups.setdefault(
			key,
			dict(
				statement=key[0],
				marketplace=key[1],
				currency=key[2],
				customer=row["customer"],
				fees=0,
				shipping=0,
				net_paid=0,
				open_amount=0,
				exceptions=0,
			),
		)
		for field in ("fees", "shipping", "net_paid"):
			group[field] += amount(row[field])
		invoices = row["invoices"]
		inv = invoices[0] if len(invoices) == 1 else None
		if (
			not inv
			or counts[inv["name"]] != 1
			or inv["is_return"]
			or inv["currency"] != key[2]
			or inv["party_account_currency"] != key[2]
			or not classify(row, amount(inv["grand_total"]))
			or amount(inv["outstanding_amount"]) < 0
		):
			group["exceptions"] += 1
		else:
			group["open_amount"] += amount(inv["outstanding_amount"])
	return list(groups.values())


@frappe.whitelist()
def dashboard(company: str, start: str, end: str, customer: str = ""):
	data = report(company, start, end, customer)
	today = getdate()
	names = [d.name for a in data["accounts"] for d in a["documents"]]
	dates = (
		dict(
			frappe.get_list(
				"Sales Invoice",
				filters={"name": ["in", names]},
				fields=["name", "due_date"],
				as_list=True,
				limit_page_length=0,
			)
		)
		if names
		else {}
	)
	for account in data["accounts"]:
		aging = dict.fromkeys(("current", "early", "late", "old", "unknown"), 0)
		for doc in account["documents"]:
			doc.due_date = dates.get(doc.name)
			doc.age_group = bucket(doc.due_date, today)
			aging[doc.age_group] += max(doc.outstanding_amount or 0, 0)
		account["aging"] = aging
	filters = dict(company=company, statement_date=["between", [start, end]])
	if customer:
		filters["customer"] = customer
	statements = frappe.get_list(
		"Commerce Payout Statement",
		filters=filters,
		fields=["name", "customer"],
		order_by="statement_date desc",
		limit_page_length=51,
	)
	data["statement_limit"] = len(statements) > 50
	rows = []
	if not data["statement_limit"]:
		for statement in statements:
			for row in review(statement.name)["rows"]:
				rows.append(dict(row, statement=statement.name, customer=statement.customer))
	data.update(as_of=today, statements=summarize(rows))
	return data
