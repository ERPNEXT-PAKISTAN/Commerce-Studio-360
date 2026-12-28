"""Profit on visible invoice lines linked to Commerce Sales Orders."""

from collections import defaultdict
from decimal import Decimal

import frappe
from frappe.utils import getdate


def group_lines(lines, orders, invoices):
	groups = defaultdict(lambda: [Decimal(0), Decimal(0)])
	for line in lines:
		if line.indent != 1 or line.parent_invoice not in invoices or line.sales_order not in orders:
			continue
		order = orders[line.sales_order]
		if order.customer != invoices[line.parent_invoice]:
			continue
		totals = groups[(order.customer, order.marketplace or "Unassigned", line.item_code or "Unassigned")]
		totals[0] += Decimal(str(line.base_amount or 0))
		totals[1] += Decimal(str(line.buying_amount or 0))
	return [
		dict(
			customer=key[0],
			marketplace=key[1],
			item=key[2],
			sales=sales,
			cost=cost,
			profit=sales - cost,
			margin=round((sales - cost) * 100 / sales, 2) if sales > 0 else None,
		)
		for key, (sales, cost) in sorted(groups.items(), key=lambda pair: pair[1][0] - pair[1][1])
	]


@frappe.whitelist()
def report(company: str, start: str, end: str, customer: str = ""):
	frappe.only_for(["System Manager", "Accounts Manager"])
	frappe.get_doc("Company", company).check_permission("read")
	if not frappe.get_doc("Report", "Gross Profit").is_permitted():
		frappe.throw("Gross Profit permission required", frappe.PermissionError)
	if not start or not end or not 0 <= (getdate(end) - getdate(start)).days <= 365:
		frappe.throw("Choose up to 366 days.")
	filters = dict(company=company, status=["!=", "Rejected"], sales_order=["is", "set"])
	if customer:
		filters["customer"] = customer
	orders = {}
	for order in frappe.get_list(
		"Commerce Order",
		filters=filters,
		fields=["sales_order", "marketplace", "customer"],
		limit_page_length=0,
	):
		if order.sales_order in orders:
			frappe.throw("Resolve duplicate Sales Order links before comparing margins.")
		orders[order.sales_order] = order
	currency = frappe.get_cached_value("Company", company, "default_currency")
	invoices = dict(
		frappe.get_list(
			"Sales Invoice",
			filters=dict(company=company, docstatus=1, posting_date=["between", [start, end]]),
			fields=["name", "customer"],
			as_list=True,
			limit_page_length=0,
		)
	)
	if not invoices or not orders:
		return dict(currency=currency, rows=[])
	from erpnext.accounts.report.gross_profit.gross_profit import GrossProfitGenerator

	engine = GrossProfitGenerator(
		frappe._dict(company=company, from_date=start, to_date=end, group_by="Invoice", currency=currency)
	)
	return dict(currency=currency, rows=group_lines(engine.si_list, orders, invoices))
