"""Operator-selected private email attachments. Never poll or send mail here."""

from html import escape
from pathlib import Path

import frappe
from frappe.utils import add_days, getdate

from commerce_studio_360.api import ALLOWED_EXTENSIONS, _setting

IMAGES = {".jpg", ".jpeg", ".png", ".webp"}
INCOMING = {
	"communication_medium": "Email",
	"sent_or_received": "Received",
	"communication_type": "Communication",
}


def staff():
	frappe.only_for(["Sales Manager", "System Manager"])
	frappe.has_permission("Commerce Import Batch", "create", throw=True)
	frappe.has_permission("Communication", "read", throw=True)


def supported(file, images):
	suffix = Path(file.file_name or "").suffix.lower()
	return bool(
		file.is_private
		and (file.file_url or "").startswith("/private/files/")
		and (suffix in ALLOWED_EXTENSIONS or (images and suffix in IMAGES))
		and Path(file.file_url).suffix.lower() == suffix
	)


def checked(key):
	staff()
	file = frappe.get_doc("File", key)
	if file.attached_to_doctype != "Communication" or not file.attached_to_name or not supported(file, True):
		frappe.throw("Choose a supported private email attachment.", frappe.PermissionError)
	# get_list enforces mailbox access in addition to reference-document permissions.
	if not frappe.get_list("Communication", filters=dict(INCOMING, name=file.attached_to_name), pluck="name"):
		frappe.throw("Incoming message unavailable.", frappe.PermissionError)
	message = frappe.get_doc("Communication", file.attached_to_name)
	message.check_permission("read")
	file.check_permission("read")
	path = Path(file.get_full_path()).resolve()
	if (
		not path.is_relative_to(Path(frappe.get_site_path("private", "files")).resolve())
		or not path.is_file()
	):
		frappe.throw("Attachment unavailable.")
	if path.stat().st_size > _setting("max_file_mb", 25) * 1024 * 1024:
		frappe.throw("Attachment exceeds the configured upload limit.")
	return file, path


@frappe.whitelist()
def inbox(start: str, end: str, search: str = "", images: int = 0, offset: int = 0):
	staff()
	if not start or not end or not 0 <= (getdate(end) - getdate(start)).days <= 365 or offset < 0:
		frappe.throw("Choose up to 366 days.")
	filters = dict(INCOMING, has_attachment=1, communication_date=["between", [getdate(start), getdate(end)]])
	search = search.strip()[:100]
	terms = {k: ["like", f"%{search}%"] for k in ("sender", "subject")} if search else {}
	messages = frappe.get_list(
		"Communication",
		filters=filters,
		or_filters=terms,
		fields=["name", "sender", "subject", "communication_date"],
		order_by="communication_date desc, name desc",
		limit_start=offset,
		limit_page_length=51,
	)
	visible = {
		m.name: m
		for m in messages[:50]
		if frappe.has_permission("Communication", "read", doc=frappe.get_doc("Communication", m.name))
	}
	rows = []
	if visible:
		files = frappe.get_all(
			"File",
			filters=dict(
				attached_to_doctype="Communication", attached_to_name=["in", list(visible)], is_private=1
			),
			fields=["name", "attached_to_name", "file_name", "file_url", "file_size", "is_private"],
			order_by="creation desc",
		)
		urls = [f.file_url for f in files if supported(f, images)]
		batches = (
			{
				b.source_file: b.name
				for b in frappe.get_list(
					"Commerce Import Batch",
					filters={"source_file": ["in", urls]},
					fields=["source_file", "name"],
					limit_page_length=0,
				)
			}
			if urls and frappe.has_permission("Commerce Import Batch", "read")
			else {}
		)
		for file in files:
			if not supported(file, images) or not frappe.has_permission(
				"File", "read", doc=frappe.get_doc("File", file.name)
			):
				continue
			m = visible[file.attached_to_name]
			rows.append(
				dict(
					key=file.name,
					message=m.name,
					sender=m.sender,
					subject=m.subject,
					date=m.communication_date,
					filename=file.file_name,
					size=file.file_size,
					batch=batches.get(file.file_url),
				)
			)
	return dict(rows=rows, more=len(messages) > 50)


@frappe.whitelist(methods=["POST"])
def select(files: list, customer: str):
	from frappe.utils.file_manager import save_file

	from commerce_studio_360.attachments import image_pdf

	staff()
	frappe.get_doc("Customer", customer).check_permission("read")
	if not 1 <= len(files) <= 20 or not all(isinstance(key, str) for key in files):
		frappe.throw("Choose 1 to 20 attachments.")
	selected = []
	for key in dict.fromkeys(files):
		file, path = checked(key)
		name = file.file_name
		url = file.file_url
		if path.suffix.lower() in IMAGES:
			name += ".pdf"
			url = save_file(name, image_pdf(path.read_bytes()), None, None, is_private=1).file_url
		selected.append(
			dict(name=name, url=url, email_file=key, message=file.attached_to_name, customer=customer)
		)
	return selected


def attach(batch, file, source):
	import hashlib

	from commerce_studio_360.api import _digest
	from commerce_studio_360.attachments import image_pdf

	original, path = checked(source)
	if file.file_url != original.file_url:
		if path.suffix.lower() not in IMAGES or hashlib.sha256(
			image_pdf(path.read_bytes())
		).hexdigest() != _digest(Path(file.get_full_path())):
			frappe.throw("The selected file no longer matches the message.")
	else:
		file = original
	file.create_attachment_copy("Commerce Import Batch", batch.name)
	message = original.attached_to_name
	batch.add_comment(
		"Comment",
		f'Imported from <a href="/desk/communication/{escape(message)}">email {escape(message)}</a> · {escape(original.file_name)}',
	)
