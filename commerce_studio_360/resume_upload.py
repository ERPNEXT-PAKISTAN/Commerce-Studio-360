"""Restore an open, customer-owned review without duplicating the source file."""

import frappe

from commerce_studio_360.submissions import OPEN, get, private_file


@frappe.whitelist()
def resume(receipt: str):
	doc = get(receipt)
	if doc.status not in OPEN:
		frappe.throw("Check the current receipt status before editing.")
	file, path = private_file(doc)
	if path.suffix.lower() not in (".pdf", ".csv", ".xlsx"):
		frappe.throw("Unsupported file type.")
	return dict(
		receipt=doc.name,
		batch=doc.batch,
		file_url=file.file_url,
		file_name=doc.file_name,
		file_size=doc.file_size,
		status=doc.status,
	)
