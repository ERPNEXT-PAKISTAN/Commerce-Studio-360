"""Sanitized checks for variant courier and marketplace layouts."""

import os
import unittest
from pathlib import Path
from types import SimpleNamespace

from commerce_studio_360.importers import layouts
from commerce_studio_360.importers.pdf import _items, analyze_pdf


class LayoutTests(unittest.TestCase):
	def test_multiple_goods(self):
		body = """Product Details
Ordered
First quilt
Goods SKU ID:012345 2
Product SKU ID:A
Contribution SKU:Red
Attributes:King
Second quilt
1
Goods SKU ID:67890
Product SKU ID:B
Contribution SKU:Blue"""
		rows = _items(body)
		self.assertEqual(
			[(i["product_name"], i["qty"], i["variant"]) for i in rows],
			[("First quilt", 2, "Red"), ("Second quilt", 1, "Blue")],
		)

	def test_split_dpd_reference(self):
		result = layouts.dpd(
			SimpleNamespace(chars=[]),
			"Consignment 7654321098\nSender\nRef 1123456789012345678\n123456789012345678\n1234 5678 9012 34T TWO DAY\nTrack Service",
		)
		self.assertEqual(result["external_order_id"], "123456789012345678")
		self.assertEqual(result["tracking_number"], "12345678901234")

	def test_multiline_label(self):
		doc = "Cross Border\nDuvet, blue, 2\nCase, 1\nDestination COU-PNET\nReference 1 ABC-901"
		data = layouts.cross_border(doc)
		self.assertEqual([i["qty"] for i in data["items"]], [2, 1])
		self.assertNotIn("external_order_id", data)

	def test_royal_multiplier(self):
		page = SimpleNamespace(
			width=280,
			height=425,
			chars=[
				dict(top=350, fontname="Helvetica", size=7, x0=14, text="2 * TEST"),
				dict(top=357, fontname="Label", size=8, x0=14, text="1234567890123456789-112233"),
				dict(top=359, fontname="Helvetica", size=7, x0=14, text=" CASE"),
			],
		)
		result = layouts.royal(page)
		self.assertEqual(result["items"][0]["qty"], 2)
		self.assertTrue(result["errors"])
		self.assertEqual(result["fulfillment_reference"], "1234567890123456789-112233")

	@unittest.skipUnless(os.getenv("COMMERCE_GUK_DIR"), "Requires authorized local order files")
	def test_local_extraction_snapshot(self):
		totals = [0] * 4
		for path in sorted(Path(os.environ["COMMERCE_GUK_DIR"]).glob("*.pdf")):
			preview = analyze_pdf(path)
			orders = preview["orders"]
			self.assertEqual(
				sorted(n for o in orders for n in o["pages"]), list(range(1, preview["page_count"] + 1))
			)
			self.assertTrue(all(o["items"] and o["quantity_total"] > 0 for o in orders))
			values = [
				preview["page_count"],
				len(orders),
				sum(len(o["items"]) for o in orders),
				sum(o["quantity_total"] for o in orders),
			]
			if path.name == "test print PDF.js viewer.pdf":
				self.assertEqual(values, [2, 1, 2, 3])
				self.assertTrue(orders[0]["tracking_number"] and orders[0]["external_order_id"])
			else:
				totals = [a + b for a, b in zip(totals, values, strict=True)]
		self.assertEqual(totals, [175, 114, 146, 171])

	def test_large_pdf_crosses_chunk_boundary(self):
		from tempfile import TemporaryDirectory
		from unittest.mock import patch

		from reportlab.pdfgen.canvas import Canvas

		with TemporaryDirectory() as folder:
			path = Path(folder) / "large.pdf"
			canvas = Canvas(str(path), pagesize=(225, 300))
			for i in range(12):
				ref = 9 if i == 10 else i
				canvas.drawString(10, 250, f"Test packing Order ID: {410000000000000 + ref}")
				canvas.showPage()
			canvas.save()
			raw = path.read_bytes()
			pos = raw.rfind(b"startxref")
			path.write_bytes(raw[:pos] + b"%" + b"x" * (4 * 1024 * 1024) + b"\n" + raw[pos:])
			progress = []
			with patch("commerce_studio_360.importers.pdf._barcodes", return_value=([], "")):
				result = analyze_pdf(path, on_page=lambda n, total: progress.append((n, total)))
			self.assertEqual(len(result["orders"]), 11)
			self.assertEqual(result["orders"][9]["pages"], [10, 11])
			self.assertEqual(progress, [(n, 12) for n in range(1, 13)])
