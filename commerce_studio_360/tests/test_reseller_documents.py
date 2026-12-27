from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import frappe
import zxingcpp
from openpyxl import Workbook
from pdf2image import convert_from_bytes
from PIL import Image

from commerce_studio_360.attachments import image_pdf, sheet
from commerce_studio_360.customer_pdf import build, download, fonts, text


class TestDocuments(TestCase):
	def test_codes(self):
		fonts()
		ref = "TEST-INV-00042"
		page = convert_from_bytes(build("Sales Invoice", ref, "Demo", [text("Demo")]), dpi=230)[0]
		codes = zxingcpp.read_barcodes(page)
		self.assertEqual({str(c.format) for c in codes if c.text == ref}, {"Code 128", "QR Code"})

	def test_private(self):
		with (
			patch("commerce_studio_360.customer_pdf._portal_customer", return_value="DEMO"),
			patch("frappe.db.exists", return_value=False) as exists,
		):
			with self.assertRaises(frappe.PermissionError):
				download("invoice", "TEST-0001")
			exists.assert_called_once_with(
				"Sales Invoice", dict(name="TEST-0001", customer="DEMO", docstatus=1)
			)

	def test_image(self):
		raw = BytesIO()
		Image.new("RGBA", (300, 400), "white").save(raw, "PNG")
		pdf = image_pdf(raw.getvalue())
		self.assertTrue(pdf.startswith(b"%PDF"))
		self.assertEqual(pdf, image_pdf(raw.getvalue()))

	def test_sheet(self):
		with TemporaryDirectory() as tmp:
			path = Path(tmp) / "orders.csv"
			path.write_text("sku,qty\n" + "0012,2\n" * 101)
			data = sheet(path)
			self.assertTrue(data["limited"])
			self.assertEqual(len(data["rows"]), 100)
			self.assertEqual(data["rows"][0], ["0012", "2"])
			xlsx = path.with_suffix(".xlsx")
			workbook = Workbook()
			workbook.active.append(["sku", "qty"])
			workbook.active.append(["0012", 2])
			workbook.save(xlsx)
			self.assertEqual(sheet(xlsx)["rows"], [["0012", "2"]])
