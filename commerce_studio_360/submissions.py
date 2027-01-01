"""A private upload receipt precedes order extraction, staging and fulfilment."""

import json
from pathlib import Path

import frappe
from frappe.utils import now_datetime

from commerce_studio_360.api import _digest, _file, _portal_customer, portal_stage
from commerce_studio_360.attachments import sheet
from commerce_studio_360.attachments import upload as save_upload
from commerce_studio_360.portal_preview import portal_analyze
from commerce_studio_360.upload_batch import lookup, pending, reserve

DT = "Commerce Submission"
OPEN = ("Uploaded", "Needs attention", "Ready to submit", "Extraction failed", "Submission failed")


def record(doc, status, reason, at=None):
	doc.status = status
	doc.reason = reason
	events = json.loads(doc.events or "[]")
	events.append(dict(time=str(at or now_datetime())[:19], status=status, reason=reason))
	doc.events = json.dumps(events, ensure_ascii=False)
	if doc.is_new():
		doc.insert(ignore_permissions=True)
	else:
		doc.save(ignore_permissions=True)
	return dict(receipt=doc.name, status=status, reason=reason, batch=doc.batch)


def register(file, customer):
	existing = frappe.db.get_value(DT, {"source": file.name}, "name")
	if existing:
		receipt = frappe.get_doc(DT, existing)
		if receipt.customer != customer or receipt.uploader != file.owner:
			frappe.throw("Receipt unavailable", frappe.PermissionError)
		return receipt
	digest = _digest(Path(file.get_full_path()))
	d = frappe.get_doc(
		dict(
			doctype=DT,
			source=file.name,
			file_name=file.file_name,
			file_size=file.file_size,
			uploaded_on=file.creation,
			uploader=file.owner,
			customer=customer,
			digest=digest,
		)
	)
	d.batch, created = reserve(file, customer, digest, portal=True)
	record(d, "Uploaded", f"{d.batch} saved privately. Not submitted yet.", file.creation)
	if not created:
		record(d, "Duplicate", f"Identical file already registered as {d.batch}. Follow the original batch.")
	return d


def staff_check():
	frappe.only_for(["System Manager", "Sales Manager"])
	if not frappe.has_permission(DT, "read"):
		frappe.throw("No access", frappe.PermissionError)


def get(receipt, staff=False, lock=False):
	d = frappe.get_doc(DT, receipt, for_update=lock)
	if staff:
		staff_check()
		d.check_permission("read")
	elif d.customer != _portal_customer() or d.uploader != frappe.session.user:
		frappe.throw("Receipt unavailable", frappe.PermissionError)
	return d


def private_file(d):
	f = frappe.get_doc("File", d.source)
	path = Path(f.get_full_path()).resolve()
	root = Path(frappe.get_site_path("private", "files")).resolve()
	if (
		not f.is_private
		or f.owner != d.uploader
		or not path.is_relative_to(root)
		or _digest(path) != d.digest
	):
		frappe.throw("Attachment unavailable", frappe.PermissionError)
	return f, path


@frappe.whitelist(methods=["POST"])
def upload():
	customer = _portal_customer()
	info = save_upload()
	f, _, _ = _file(info["file_url"], owner=frappe.session.user, require_import_permission=False)
	d = register(f, customer)
	return dict(info, receipt=d.name, batch=d.batch, status=d.status, reason=d.reason)


def findings(d, result):
	orders = result.get("orders", [])
	missing = sum(not o.get("items") for o in orders)
	ids = sum(not o.get("external_order_id") for o in orders)
	pages = len(result.get("pages", []))
	note = f"{pages} pages · " if pages else ""
	note += f"{len(orders)} detected groups, {missing} without items, {ids} without an order ID. "
	flagged=sum(bool(o.get('errors')) for o in orders)
	if flagged:
		note+=f'{flagged} groups with source warnings. '
	if not orders or missing:
		return record(d, "Needs attention", note + "Add missing items or send the file for manual review.")
	return record(
		d,
		"Ready to submit",
		note + "Check the details and submit. Unconfirmed IDs require staff verification.",
	)


@frappe.whitelist(methods=["POST"])
def process(receipt: str, action: str, corrections: str = "{}"):
	d = get(receipt, lock=True)
	if d.status not in OPEN:
		return dict(receipt=d.name, status=d.status, reason=d.reason, batch=d.batch, closed=True)
	f, _path = private_file(d)
	previous = lookup(d.customer, d.digest)
	if previous and not (pending(previous) and d.batch == previous.name and previous.source_file == f.file_url):
		d.batch = previous.name
		return record(d, "Duplicate", "Already registered in " + previous.name + ". No new order created.")
	if action == "manual":
		d.submitted_on = now_datetime()
		return record(d, "Manual review", "Sent to the company for manual review. No order created yet.")
	if action not in ("extract", "submit"):
		frappe.throw("Invalid action")
	frappe.db.savepoint("receipt_work")
	try:
		if action == "extract":
			result = portal_analyze(f.file_url)
			findings(d, result)
			return result
		result = portal_stage(f.file_url, corrections)
	except Exception as exc:
		frappe.db.rollback(save_point="receipt_work")
		frappe.clear_messages()
		if "No new orders found" in str(exc):
			return record(d, "Duplicate", "All order references already exist. No new orders were created.")
		if action == "extract":
			return record(
				d,
				"Extraction failed",
				"Could not read the file. Check the format and page limit or request manual review.",
			)
		reason = (
			"Check product quantities, order references and the shipping address, or request manual review."
		)
		if "Country" in str(exc):
			reason = "Check the country name against the ERPNext country list."
		if "positive" in str(exc):
			reason = "Each product needs a positive quantity."
		return record(d, "Submission failed", reason)
	d.batch = result["batch"]
	d.submitted_on = now_datetime()
	d.duplicates = json.dumps(result["duplicates"])
	status = "Duplicate" if result["already_staged"] else ("Partial" if result["duplicates"] else "Submitted")
	return record(
		d,
		status,
		f"{len(result['created'])} orders sent for review. {len(result['duplicates'])} duplicate references skipped.",
	)


@frappe.whitelist(methods=["POST"])
def decide(receipt: str, status: str, reason: str):
	d = get(receipt, staff=True, lock=True)
	if (
		d.status not in ("Manual review", "Accepted")
		or status not in ("Accepted", "Rejected", "Duplicate")
		or d.status == status
	):
		frappe.throw("Refresh the inbox and check the submission status")
	if not frappe.has_permission("Commerce Order", "write") or not frappe.has_permission(
		"Commerce Import Batch", "create"
	):
		frappe.throw("Review permission required", frappe.PermissionError)
	batch = lookup(d.customer, d.digest)
	if batch and not pending(batch):
		frappe.throw("Already staged. Review the orders instead.")
	if not 4 <= len(reason.strip()) <= 500:
		frappe.throw("Enter a customer-facing reason of 4 to 500 characters")
	if batch and batch.name == d.batch and status in ("Rejected", "Duplicate"):
		frappe.db.set_value("Commerce Import Batch", batch.name, {"status":"Cancelled","file_sha256":None})
	return record(d, status, reason.strip())


@frappe.whitelist()
def attachment(receipt: str, staff: int = 0):
	d = get(receipt, staff)
	f, path = private_file(d)
	if path.suffix.lower() in (".csv", ".xlsx"):
		return sheet(path)
	if path.suffix.lower() != ".pdf":
		frappe.throw("Unsupported format")
	frappe.local.response.update(
		type="download", filename=f.file_name, filecontent=path.read_bytes(), content_type="application/pdf"
	)


def order_info(batch, customer, staff):
	rows = frappe.get_all(
		"Commerce Order",
		filters=dict(import_batch=batch, customer=customer),
		fields="name external_order_id status creation identity_verified_on printed_on packed_on handed_over_on tracking_number sales_order".split(),
		order_by="creation asc",
	)
	from commerce_studio_360.recovery import refunds
	from commerce_studio_360.batch_progress import stage

	by_order = {}
	if rows:
		claims = frappe.get_all(
			"Commerce Claim",
			filters={"customer": customer, "commerce_order": ["in", [row.name for row in rows]]},
			fields=["name", "customer", "commerce_order", "request_type", "status", "credit_note"],
			limit_page_length=0,
		)
		refunds(claims, staff=staff)
		for claim in claims:
			claim.pop("credit_note", None)
			by_order.setdefault(claim.commerce_order, []).append(claim)
	for r in rows:
		r.claims = by_order.get(r.name, [])
		if staff and not frappe.has_permission("Commerce Order", "read", r.name):
			continue
		sale = (
			frappe.db.get_value(
				"Sales Order",
				dict(name=r.sales_order, customer=customer),
				["name", "docstatus", "status", "creation"],
				as_dict=True,
			)
			if r.sales_order
			else None
		)
		r.sales_order = None
		r.reason = {
			"Needs Identity Review": "Staff must verify the external order reference.",
			"Needs SKU Mapping": "Staff must match the product to an ERP item.",
			"Needs Review": "Awaiting product and price checks.",
			"Reviewed": "Review completed. Approval pending.",
			"Ready for Draft": "Approved for draft creation.",
			"Draft Created": "Accepted. Sales Order prepared.",
			"Rejected": "Rejected. Contact the company with this order number.",
		}.get(r.status, "")
		if sale:
			r.sale_status = "Draft" if sale.docstatus == 0 else sale.status
			r.sale_date = sale.creation
			if sale.docstatus == 1 or staff:
				r.sales_order = sale.name
			if sale.docstatus == 1:
				r.documents = []
				for dt, key in [("Delivery Note", "against_sales_order"), ("Sales Invoice", "sales_order")]:
					names = frappe.get_all(
						dt + " Item", filters={key: sale.name, "docstatus": 1}, pluck="parent"
					)
					if names:
						for doc in frappe.get_all(
							dt,
							filters=dict(name=["in", names], customer=customer, docstatus=1),
							fields=["name", "posting_date", "status", "is_return"]
							+ (["outstanding_amount"] if dt == "Sales Invoice" else []),
						):
							doc.kind = dt
							r.documents.append(doc)
		r.stage = stage(r, r.sale_status, [d for d in r.documents or [] if d.kind == "Sales Invoice"], r.claims)
		yield r


@frappe.whitelist()
def dashboard(staff: int = 0):
	if staff:
		staff_check()
	filters = {} if staff else dict(customer=_portal_customer(), uploader=frappe.session.user)
	rows = frappe.get_list(
		DT,
		filters=filters,
		fields=["*"],
		order_by="uploaded_on desc",
		limit_page_length=0,
		ignore_permissions=not staff,
	)
	result = []
	for d in rows:
		batch = d.batch or frappe.db.get_value(
			"Commerce Import Batch", dict(customer=d.customer, file_sha256=d.digest), "name"
		)
		orders = list(order_info(batch, d.customer, staff)) if batch and d.status != "Duplicate" else []
		status = d.status
		reason = d.reason
		if orders and status == "Accepted":
			status = "Submitted"
			reason = "Manual import staged. See individual orders."
		if orders and status == "Submitted":
			if all(r.status == "Rejected" for r in orders):
				status = "Rejected"
				reason = "All orders were rejected."
			elif all(r.status in ("Ready for Draft", "Draft Created") for r in orders):
				status = "Approved"
				reason = "All orders approved. See individual fulfilment details."
		data = dict(
			receipt=d.name,
			customer=d.customer,
			file=d.file_name,
			size=d.file_size,
			uploaded=d.uploaded_on,
			submitted=d.submitted_on,
			status=status,
			reason=reason,
			events=json.loads(d.events),
			batch=batch,
			orders=orders,
			manual=status in OPEN and not orders,
			duplicates=json.loads(d.duplicates or "[]"),
		)
		if staff:
			data.update(uploader=d.uploader, source=d.source)
		result.append(data)
	return result


@frappe.whitelist()
def import_source(receipt: str):
	d = get(receipt, staff=True)
	if d.status != "Accepted":
		frappe.throw("Accept this file for processing first")
	f, _ = private_file(d)
	f.check_permission("read")
	return dict(customer=d.customer, source_file=f.file_url, batch=d.batch)
