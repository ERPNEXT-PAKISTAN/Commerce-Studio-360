"""Reserve one real import batch per private upload before any order is staged."""

from pathlib import Path

import frappe

DT = "Commerce Import Batch"


def pending(batch):
	return (
		batch.status == "Pending"
		and not batch.total_orders
		and not frappe.db.exists("Commerce Order", {"import_batch": batch.name})
	)


def lookup(customer, digest):
	return frappe.db.get_value(
		DT,
		{"customer": customer, "file_sha256": digest},
		["name", "status", "total_orders", "source_file"],
		as_dict=True,
	)


def reserve(file, customer, digest, portal=False):
	existing = frappe.db.get_value(DT, {"file_sha256": digest}, ["name", "customer"], as_dict=True)
	if existing:
		if existing.customer != customer or (
			not portal and not frappe.has_permission(DT, "read", doc=existing.name)
		):
			frappe.throw("This file is unavailable for the selected customer.", frappe.PermissionError)
		return existing.name, False
	kind = Path(file.file_name or file.file_url).suffix[1:].upper()
	if not file.is_private or kind not in ("PDF", "CSV", "XLSX", "ZIP"):
		frappe.throw("Choose a supported private file")
	batch = frappe.get_doc(
		dict(
			doctype=DT,
			customer=customer,
			source_file=file.file_url,
			file_sha256=digest,
			source_type=kind,
			status="Pending",
			total_orders=0,
		)
	)
	batch.insert(ignore_permissions=portal)
	return batch.name, True


@frappe.whitelist(methods=["POST"])
def desk(file_url: str, customer: str):
	from commerce_studio_360.api import _file, _digest, customer_order_defaults

	customer_order_defaults(customer)
	file, path, _ = _file(file_url, owner=frappe.session.user)
	name, _ = reserve(file, customer, _digest(path))
	return name


def backfill():
	"""Explicit one-time repair for open receipts from before upload numbering."""
	from commerce_studio_360.submissions import DT as SUBMISSION, OPEN, private_file

	updated = []
	for name in frappe.get_all(
		SUBMISSION,
		filters={"batch": ["is", "not set"], "status": ["in", [*OPEN, "Manual review", "Accepted"]]},
		pluck="name",
		order_by="creation asc",
	):
		d = frappe.get_doc(SUBMISSION, name, for_update=True)
		if d.batch:
			continue
		file, _ = private_file(d)
		batch, _ = reserve(file, d.customer, d.digest, portal=True)
		d.db_set("batch", batch, update_modified=False)
		updated.append((name, batch))
	return updated
