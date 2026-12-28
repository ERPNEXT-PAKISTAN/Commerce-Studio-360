"""Opt-in WooCommerce staging with bounded, atomic imports per store."""

import frappe
from frappe.utils import add_days, getdate

from commerce_studio_360.connectors import pull


class ReviewRequired(Exception):
	pass


def stage(store, start, end):
	seen = set()
	created = []
	skipped = 0
	page = 1
	pages = None
	while True:
		preview = pull(store, start, end, page)
		if pages is None:
			pages = preview["pages"]
			if pages > 5:
				raise ReviewRequired("More than 125 orders. Use manual page previews for this period.")
		if (
			pages < 0
			or pages != preview["pages"]
			or (pages == 0 and preview["rows"])
			or (pages > 0 and not preview["rows"])
		):
			raise ReviewRequired("Page count changed or a page is missing. Retry after checking the shop.")
		for row in preview["rows"]:
			key = row["reference"].strip().casefold()
			if key in seen:
				raise ReviewRequired("Repeated order reference across pages. Check the shop.")
			seen.add(key)
		if any(r["status"] == "New" for r in preview["rows"]):
			result = pull(store, start, end, page, preview["token"])
			if result["pages"] != pages:
				raise ReviewRequired("Page count changed. Retry after checking the shop.")
			created.extend(r["status"] for r in result["rows"] if r["status"] != "Existing reference")
		if page >= pages:
			break
		page += 1
	skipped = len(seen) - len(created)
	return created, skipped


def run(store, start, end, retry_of=None):
	frappe.only_for("System Manager")
	doc = frappe.get_doc("Commerce Store", store, for_update=True)
	doc.check_permission("write")
	status = "Skipped"
	summary = "Hourly staging or the store was disabled before execution."
	created = []
	skipped = 0
	if doc.enabled and doc.hourly_import and doc.marketplace.strip().lower() == "woocommerce":
		frappe.db.savepoint("woo_import")
		try:
			created, skipped = stage(store, start, end)
			status = "Completed"
			summary = "Review in Order Register: " + ", ".join(created) if created else "No new orders."
		except Exception as exc:
			frappe.db.rollback(save_point="woo_import")
			status = "Failed"
			summary = (
				str(exc)
				if isinstance(exc, ReviewRequired)
				else "No orders staged. Use Preview WooCommerce orders to check credentials, order data and shop availability."
			)
	return (
		frappe.get_doc(
			dict(
				doctype="Commerce Sync Log",
				store=store,
				from_date=start,
				through_date=end,
				status=status,
				summary=summary,
				retry_of=retry_of,
				staged=len(created),
				skipped=skipped,
			)
		)
		.insert(ignore_permissions=True)
		.name
	)


def enqueue(store, retry_of=None):
	end = getdate()
	start = add_days(end, -1)
	if retry_of:
		log = frappe.get_doc("Commerce Sync Log", retry_of)
		log.check_permission("read")
		if log.store != store or log.status != "Failed":
			frappe.throw("Select a failed run for this store.")
		start, end = log.from_date, log.through_date
	frappe.enqueue(
		run,
		queue="long",
		timeout=600,
		store=store,
		start=str(start),
		end=str(end),
		retry_of=retry_of,
		job_id=f"commerce-sync-{store}-{start}-{end}",
		deduplicate=True,
	)


@frappe.whitelist(methods=["POST"])
def request(store: str, retry_of: str = ""):
	frappe.only_for("System Manager")
	doc = frappe.get_doc("Commerce Store", store)
	doc.check_permission("write")
	if not doc.enabled or not doc.hourly_import:
		frappe.throw("Save an enabled store with hourly staging first.")
	enqueue(store, retry_of or None)


def hourly():
	for store in frappe.get_all("Commerce Store", filters={"enabled": 1, "hourly_import": 1}, pluck="name"):
		enqueue(store)
