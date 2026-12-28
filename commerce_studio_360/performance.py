"""Current shipment and return outcomes for orders imported in a given period."""

from collections import Counter

import frappe
from frappe.utils import add_days, getdate


def summarize(orders, claims):
	grouped = {}
	index = {}
	for order in orders:
		key = (order.carrier or "Unassigned", order.marketplace or "Unassigned")
		counts = grouped.setdefault(key, Counter())
		index[order.name] = counts
		counts["orders"] += 1
		if order.handed_over_on:
			counts["handed"] += 1
		if order.shipment_status == "Delivered":
			counts["delivered"] += 1
		if order.shipment_status in ("Returning", "Returned"):
			counts["returned"] += 1
		if order.shipment_status in ("Delayed", "Exception", "Failed delivery", "Expired"):
			counts["exceptions"] += 1
	claimed = set()
	for claim in claims:
		counts = index.get(claim.commerce_order)
		if counts is None or claim.status == "Rejected":
			continue
		if claim.commerce_order not in claimed:
			claimed.add(claim.commerce_order)
			counts["claimed"] += 1
		if claim.status in ("Open", "Approved"):
			counts["open"] += 1
		if claim.reason == "Damaged":
			counts["damaged"] += 1
		if claim.recovery_status == "Approved":
			counts["unpaid"] += 1
	return [dict(carrier=k[0], marketplace=k[1], **counts) for k, counts in sorted(grouped.items())]


@frappe.whitelist()
def report(company: str, start: str, end: str, customer: str = ""):
	frappe.only_for(["System Manager", "Sales Manager"])
	frappe.get_doc("Company", company).check_permission("read")
	if not start or not end or not 0 <= (getdate(end) - getdate(start)).days <= 365:
		frappe.throw("Select up to 366 days.")
	filters = [
		["company", "=", company],
		["status", "!=", "Rejected"],
		["creation", ">=", getdate(start)],
		["creation", "<", add_days(getdate(end), 1)],
	]
	if customer:
		filters.append(["customer", "=", customer])
	orders = frappe.get_list(
		"Commerce Order",
		filters=filters,
		fields=["name", "marketplace", "carrier", "shipment_status", "handed_over_on"],
		limit_page_length=0,
	)
	claims = []
	for i in range(0, len(orders), 500):
		claims.extend(
			frappe.get_list(
				"Commerce Claim",
				filters={"commerce_order": ["in", [o.name for o in orders[i : i + 500]]]},
				fields=["commerce_order", "status", "reason", "recovery_status"],
				limit_page_length=0,
			)
		)
	return summarize(orders, claims)
