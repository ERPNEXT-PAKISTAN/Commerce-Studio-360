"""One current stage per order, with separate cumulative courier counts."""


def stage(order, sale_status, invoices, claims):
	if order.status == "Rejected":
		return "Rejected"
	if any(c.status in ("Open", "Approved") for c in claims):
		return "Claim open"
	if not order.sales_order and not sale_status:
		return {"Reviewed": "Verified", "Ready for Draft": "Approved"}.get(order.status, "Needs review")
	if sale_status in ("Cancelled", "Closed", "On Hold"):
		return sale_status
	if not sale_status or sale_status == "Draft":
		return "Sales draft"
	if not order.handed_over_on:
		return "Packed" if order.packed_on else "Printed" if order.printed_on else "Sales submitted"
	if not any(not i.is_return for i in invoices):
		return "Awaiting invoice"
	if any((i.outstanding_amount or 0) > 0 for i in invoices):
		return "Awaiting payment"
	if sale_status != "Completed":
		return "Check fulfilment"
	return "Complete"


def summarize(orders):
	groups = {}
	for row in orders:
		if not row.import_batch:
			continue
		group = groups.setdefault(
			row.import_batch,
			dict(batch=row.import_batch, total=0, dispatched=0, complete=0, rejected=0, stages={}),
		)
		group["total"] += 1
		group["dispatched"] += bool(row.handed_over_on)
		group["complete"] += row.stage == "Complete"
		group["rejected"] += row.stage == "Rejected"
		stages = group["stages"]
		stages[row.stage] = stages.get(row.stage, 0) + 1
	return list(groups.values())
