"""Private source viewer for the customer upload page."""

from io import BytesIO
from itertools import islice
from pathlib import Path
from zipfile import ZipFile

import frappe
from PIL import Image, ImageOps
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

from commerce_studio_360.api import _file, _portal_customer, _setting, portal_upload
from commerce_studio_360.importers.tabular import _rows, headers


def image_pdf(raw):
	with Image.open(BytesIO(raw), formats=["JPEG", "PNG", "WEBP"]) as source:
		if source.width * source.height > 18000000 or getattr(source, "n_frames", 1) != 1:
			frappe.throw("Choose one still image up to 18 megapixels")
		image = ImageOps.exif_transpose(source).convert("RGBA")
		paper = Image.new("RGB", image.size, "white")
		paper.paste(image, mask=image.getchannel("A"))
		scale = 792 / max(paper.size)
		size = (paper.width * scale, paper.height * scale)
		out = BytesIO()
		pdf = Canvas(out, pagesize=size, invariant=1)
		pdf.drawImage(ImageReader(paper), 0, 0, *size)
		pdf.showPage()
		pdf.save()
		return out.getvalue()


@frappe.whitelist(methods=["POST"])
def upload():
	_portal_customer()
	file = frappe.local.request.files.get("file")
	if file and Path(file.filename).suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}:
		limit = _setting("max_file_mb", 25) * 1024 * 1024
		raw = file.stream.read(limit + 1)
		if len(raw) > limit:
			frappe.throw("Image exceeds the upload limit")
		file.stream = BytesIO(image_pdf(raw))
		file.filename += ".pdf"
	return portal_upload()


def sheet(path):
	if path.suffix.lower() == ".xlsx":
		with ZipFile(path) as book:
			if sum(e.file_size for e in book.infolist()) > 80000000:
				frappe.throw("Workbook is too large. Export the order sheet as CSV.")
	cols = headers(path)

	def display(v):
		return str(v if v is not None else "")[:300]

	rows = [[display(row.get(c)) for c in cols[:40]] for row in islice(_rows(path), 101)]
	return dict(
		columns=[display(c) for c in cols[:40]], rows=rows[:100], limited=len(cols) > 40 or len(rows) > 100
	)


@frappe.whitelist()
def spreadsheet(file_url: str):
	_portal_customer()
	_doc, path, kind = _file(file_url, owner=frappe.session.user, require_import_permission=False)
	if kind not in ("CSV", "XLSX"):
		frappe.throw("Choose a CSV or XLSX file")
	return sheet(path)
