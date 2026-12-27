"""Restore an open, customer-owned review without duplicating the source file."""

import frappe

from commerce_studio_360.submissions import OPEN, get, private_file


@frappe.whitelist()
def resume(receipt: str):
	doc = get(receipt)
	if doc.status not in OPEN:
		frappe.throw("Check the current receipt status before editing.")
	file, path = private_file(doc)
	if path.suffix.lower() != ".pdf":
		frappe.throw("Select a PDF receipt.")
	return dict(receipt=doc.name, file_url=file.file_url, file_name=doc.file_name, status=doc.status)
