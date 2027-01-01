"""Customer-scoped order pages and uploader-owned spreadsheets."""

import io
from hashlib import sha256
from pathlib import Path

import frappe
from pypdf import PdfReader, PdfWriter

from commerce_studio_360.api import _file, _portal_customer, _setting
from commerce_studio_360.attachments import sheet


def _pages(value):
	parts = (value or "").split(",")
	if not all(
		n.strip().isascii() and n.strip().isdigit() and len(n.strip()) <= 6 and int(n) > 0 for n in parts
	):
		return []
	return list(dict.fromkeys(map(int, parts)))


def _attachments(orders, customer):
	ids = list({o.import_batch for o in orders if o.import_batch})
	if not ids:
		return {}
	batches = {
		b.name: b
		for b in frappe.get_all(
			"Commerce Import Batch",
			filters={"name": ["in", ids], "customer": customer},
			fields=["name", "source_file", "file_sha256"],
		)
	}
	files = frappe.get_all(
		"File",
		filters={
			"is_private": 1,
			"attached_to_doctype": "Commerce Import Batch",
			"attached_to_name": ["in", ids],
		},
		fields=["name", "attached_to_name", "file_url", "file_name", "file_size", "owner"],
	)
	result = {}
	for f in files:
		b = batches.get(f.attached_to_name)
		if not b or b.source_file != f.file_url or not (f.file_url or "").startswith("/private/files/"):
			continue
		ext = Path(f.file_name or "").suffix.lower()
		if ext != Path(f.file_url).suffix.lower():
			continue
		for o in orders:
			if o.import_batch != b.name:
				continue
			if ext == ".pdf":
				if not b.file_sha256 or not _pages(o.source_pages):
					continue
				if o.source_file != f.file_url:
					continue
			elif ext not in (".csv", ".xlsx") or f.owner != frappe.session.user:
				continue
			result[o.name] = (f, b)
	return result


def _order_pdf(content, digest, page_numbers):
	if not page_numbers or sha256(content).hexdigest() != digest:
		frappe.throw("Source unavailable", frappe.PermissionError)
	reader = PdfReader(io.BytesIO(content))
	if min(page_numbers) < 1 or max(page_numbers) > len(reader.pages):
		frappe.throw("Source unavailable", frappe.PermissionError)
	writer = PdfWriter()
	for n in page_numbers:
		writer.add_page(reader.pages[n - 1], excluded_keys=["/Annots", "/AA", "/B", "/AF"])
	output = io.BytesIO()
	writer.write(output)
	return output.getvalue()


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
			"shipment_status",
			"shipment_updated",
			"source_pages",
			"source_file",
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
	attachments = _attachments(orders, customer)
	for o in orders:
		o.pop("source_file", None)
		if o.name in attachments:
			f, _ = attachments[o.name]
			o.attachment = f.file_name
			o.bytes = f.file_size
	return orders


@frappe.whitelist()
def view(order: str):
	customer = _portal_customer()
	row = frappe.db.get_value(
		"Commerce Order",
		{"name": order, "customer": customer},
		["name", "import_batch", "source_pages", "source_file"],
		as_dict=True,
	)
	match = _attachments([row], customer).get(order) if row else None
	if not match:
		frappe.throw("Source unavailable", frappe.PermissionError)
	f, batch = match
	if not f.file_name.lower().endswith(".pdf"):
		_, path, _ = _file(f.file_url, owner=frappe.session.user, require_import_permission=False)
		return sheet(path)
	path = Path(frappe.get_doc("File", f.name).get_full_path()).resolve()
	root = Path(frappe.get_site_path("private", "files")).resolve()
	if (
		not path.is_relative_to(root)
		or not path.is_file()
		or path.stat().st_size > _setting("max_file_mb", 25) * 1024 * 1024
	):
		frappe.throw("Source unavailable", frappe.PermissionError)
	content = _order_pdf(path.read_bytes(), batch.file_sha256, _pages(row.source_pages))
	frappe.local.response.update(
		type="download", filename=order + ".pdf", filecontent=content, content_type="application/pdf"
	)


@frappe.whitelist()
def report_pdf(order: str, staff: int = 0):
	"""Viewing an order never confirms a courier print."""
	if not staff:
		view(order)
		if not frappe.local.response.get("filecontent"):
			frappe.throw("Order PDF unavailable")
	else:
		from commerce_studio_360.dispatch import source
		from commerce_studio_360.item_review import allowed

		allowed()
		doc = frappe.get_doc("Commerce Order", order)
		doc.check_permission("read")
		reader, pages, _ = source(doc)
		writer = PdfWriter()
		for n in pages:
			writer.add_page(reader.pages[n - 1], excluded_keys=["/Annots", "/AA", "/B", "/AF"])
		output = io.BytesIO()
		writer.write(output)
		frappe.local.response.update(
			type="download",
			filename=order + ".pdf",
			filecontent=output.getvalue(),
			content_type="application/pdf",
		)
	frappe.local.response.display_content_as = "inline"
