"""Reopen only private uploads owned by this login and linked to its customer."""

import frappe

from commerce_studio_360.api import _file, _portal_customer
from commerce_studio_360.attachments import sheet


def source(order, customer):
	batch = frappe.db.get_value("Commerce Order", dict(name=order, customer=customer), "import_batch")
	if batch:
		url = frappe.db.get_value("Commerce Import Batch", dict(name=batch, customer=customer), "source_file")
		if url:
			doc, path, kind = _file(url, owner=frappe.session.user, require_import_permission=False)
			if frappe.db.exists(
				"File",
				dict(
					file_url=url,
					owner=frappe.session.user,
					is_private=1,
					attached_to_doctype="Commerce Import Batch",
					attached_to_name=batch,
				),
			):
				return doc, path, kind
	frappe.throw("Source unavailable", frappe.PermissionError)


@frappe.whitelist()
def history():
	customer = _portal_customer()
	orders = frappe.get_all(
		"Commerce Order",
		filters={"customer": customer},
		fields=[
			"name",
			"external_order_id",
			"marketplace",
			"status",
			"creation",
			"import_batch",
			"tracking_number",
			"carrier",
			"shipment_status", "shipment_updated",
			"source_pages",
			"sales_order",
		],
		order_by="creation desc",
		limit_page_length=50,
	)
	links = list({o.sales_order for o in orders if o.sales_order})
	confirmed = (
		set(
			frappe.get_all(
				"Sales Order",
				filters={"name": ["in", links], "customer": customer, "docstatus": 1},
				pluck="name",
			)
		)
		if links
		else set()
	)
	for o in orders:
		if o.sales_order not in confirmed:
			o.sales_order = None
	ids = list({o.import_batch for o in orders if o.import_batch})
	if ids:
		batches = {
			b.name: b.source_file
			for b in frappe.get_all(
				"Commerce Import Batch",
				filters={"name": ["in", ids], "customer": customer},
				fields=["name", "source_file"],
			)
		}
		for f in frappe.get_all(
			"File",
			filters=dict(
				owner=frappe.session.user,
				is_private=1,
				attached_to_doctype="Commerce Import Batch",
				attached_to_name=["in", ids],
			),
			fields=["attached_to_name", "file_url", "file_name", "file_size"],
		):
			if batches.get(f.attached_to_name) != f.file_url:
				continue
			for o in orders:
				if o.import_batch == f.attached_to_name:
					o.attachment = f.file_name
					o.bytes = f.file_size
	return orders


@frappe.whitelist()
def view(order: str):
	doc, path, kind = source(order, _portal_customer())
	if kind in ("CSV", "XLSX"):
		return sheet(path)
	if kind != "PDF":
		frappe.throw("Unsupported format")
	frappe.local.response.update(
		type="download", filename=doc.file_name, filecontent=path.read_bytes(), content_type="application/pdf"
	)
