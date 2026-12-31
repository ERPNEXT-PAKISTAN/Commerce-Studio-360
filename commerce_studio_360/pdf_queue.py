"""Private, read-only PDF previews. The long worker never stages an order."""

import hashlib
import re
import time
from pathlib import Path

import frappe
from pypdf import PdfReader
from werkzeug.utils import secure_filename

from commerce_studio_360.api import _digest, _file, _portal_customer, _setting
from commerce_studio_360.importers.pdf import analyze_pdf

BLOCK = 4 * 1024 * 1024
TTL = 3600


def key_for(path):
	from commerce_studio_360.importers.courier import configured_rules

	rules = hashlib.sha256(repr(configured_rules()).encode()).hexdigest()
	return "c360-pdf-v6-" + rules + "-" + _digest(path)


def store(key, value):
	frappe.cache.set_value(key, value, user=True, expires_in_sec=TTL)


def load(key):
	return frappe.cache.get_value(key, user=True, use_local_cache=False)


def pages(path):
	with path.open("rb") as file:
		reader = PdfReader(file)
		if reader.is_encrypted:
			frappe.throw("Upload a decrypted PDF.")
		count = len(reader.pages)
	if not 1 <= count <= 1000:
		frappe.throw("Use 1 to 1,000 pages per PDF. Keep related labels and slips together.")
	return count


def extract(path, key, callback=None):
	result = analyze_pdf(path, on_page=callback)
	for page in result["pages"]:
		page.pop("text", None)
	store(key, result)
	return result


def cached_preview(path):
	key = key_for(path)
	result = load(key)
	if result is not None:
		return result
	if pages(path) > _setting("max_interactive_pages", 50):
		frappe.throw("Run the background PDF preview first. Refresh the preview if it expired.")
	return extract(path, key)


def checked(file_url, portal):
	if portal:
		_portal_customer()
	_, path, kind = _file(
		file_url, owner=frappe.session.user if portal else None, require_import_permission=not portal
	)
	if kind != "PDF":
		frappe.throw("Choose a PDF")
	return path


@frappe.whitelist(methods=["POST"])
def prepare(file_url: str, portal: int = 0):
	path = checked(file_url, portal)
	key = key_for(path)
	if load(key) is not None:
		return {"state": "Ready"}
	total = pages(path)
	if total <= min(_setting("max_interactive_pages", 50), 20) and path.stat().st_size <= BLOCK:
		return {"state": "Ready"}
	token = hashlib.sha256((frappe.session.user + key).encode()).hexdigest()
	label = "c360-preview-" + token
	from frappe.utils.background_jobs import is_job_enqueued

	if not is_job_enqueued(label):
		store(label, dict(state="Queued", current=0, total=total))
		frappe.enqueue(
			"commerce_studio_360.pdf_queue.run",
			queue="long",
			timeout=3600,
			job_id=label,
			deduplicate=True,
			enqueue_after_commit=True,
			file_url=file_url,
			portal=portal,
			key=key,
			label=label,
			total=total,
		)
	return dict(token=token, state="Queued", current=0, total=total)


def run(file_url, portal, key, label, total):
	def progress(current, count):
		if current == 1 or current % 5 == 0 or current == count:
			store(label, dict(state="Processing", current=current, total=count))

	try:
		path = checked(file_url, portal)
		if key != key_for(path):
			frappe.throw("Source changed")
		extract(path, key, progress)
		store(label, dict(state="Ready", current=total, total=total))
	except Exception:
		store(label, dict(state="Failed", total=total))
		raise


@frappe.whitelist()
def progress(token: str):
	if not re.fullmatch("[a-f0-9]{64}", token):
		frappe.throw("Invalid progress token")
	return load("c360-preview-" + token) or dict(state="Expired")


@frappe.whitelist(methods=["POST"])
def chunk(filename: str, total: int, offset: int, token: str = "", portal: int = 0):
	"""One in-progress upload per user. Validate the assembled PDF before registering it."""
	customer = _portal_customer() if portal else None
	if not portal and not frappe.has_permission("Commerce Import Batch", "create"):
		frappe.throw("Import permission required", frappe.PermissionError)
	filename = secure_filename(filename)
	if not filename.lower().endswith(".pdf") or not 0 < total <= _setting("max_file_mb", 100) * 1024 * 1024:
		frappe.throw("Check the PDF extension and configured Commerce file size limit.")
	content = frappe.request.files["file"].stream.read(BLOCK + 1)
	if len(content) != min(total - offset, BLOCK) or not content or offset < 0 or offset % BLOCK:
		frappe.throw("Unexpected upload offset or size")
	user = hashlib.sha256(frappe.session.user.encode()).hexdigest()
	root = Path(frappe.get_site_path("private", "commerce_parts"))
	root.mkdir(mode=0o700, exist_ok=True)
	part = root / (user + ".part")
	meta = "commerce-part-" + user
	with frappe.cache.lock(frappe.cache.make_key(meta), timeout=120, blocking_timeout=10):
		if not offset:
			if not content.startswith(b"%PDF-"):
				frappe.throw("Expected a PDF")
			for old in root.glob("*.part"):
				if old.stat().st_mtime < time.time() - 86400:
					old.unlink(missing_ok=True)
			token = frappe.generate_hash(length=32)
			store(meta, [token, total, filename, portal])
			part.unlink(missing_ok=True)
		elif (
			load(meta) != [token, total, filename, portal]
			or not part.exists()
			or part.stat().st_size != offset
		):
			frappe.throw("Upload expired or interrupted. Select the file again.")
		with part.open("ab") as stream:
			stream.write(content)
		if offset + len(content) < total:
			return dict(token=token)
		try:
			pages(part)
			# Commerce enforces its own configured aggregate quota above.
			# HTTP requests remain below the site and proxy limits.
			doc = frappe.get_doc(
				dict(
					doctype="File",
					is_private=1,
					file_name=filename,
					folder="Home/Attachments",
					content=part.read_bytes(),
				)
			)
			doc.flags.skip_file_size_check = True
			doc.insert(ignore_permissions=bool(portal))
			info = dict(file_url=doc.file_url, file_name=doc.file_name)
			if portal:
				from commerce_studio_360.submissions import register

				d = register(doc, customer)
				info.update(receipt=d.name, batch=d.batch, status=d.status, reason=d.reason)
			return info
		finally:
			part.unlink(missing_ok=True)
			store(meta, None)
