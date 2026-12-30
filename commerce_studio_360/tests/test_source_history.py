import io
import unittest
from hashlib import sha256
from unittest.mock import patch

from pypdf import PdfReader, PdfWriter

from commerce_studio_360 import source_history as history


class TestOrderPages(unittest.TestCase):
	def setUp(self):
		writer = PdfWriter()
		for width in (120, 240, 360):
			writer.add_blank_page(width=width, height=450)
		out = io.BytesIO()
		writer.write(out)
		self.content = out.getvalue()
		self.digest = sha256(self.content).hexdigest()

	def test_only_assigned_pages_in_recorded_order(self):
		data = history._order_pdf(self.content, self.digest, history._pages("3, 1,3"))
		pages = PdfReader(io.BytesIO(data)).pages
		self.assertEqual([page.mediabox.width for page in pages], [360, 120])

	def test_invalid_pages_or_replaced_source_fail_closed(self):
		with patch.object(history.frappe, "throw", side_effect=PermissionError):
			for text in ("", "0", "-1", "1,x", "4", "1,"):
				with self.subTest(text=text), self.assertRaises(PermissionError):
					history._order_pdf(self.content, self.digest, history._pages(text))
			with self.assertRaises(PermissionError):
				history._order_pdf(self.content, "changed", [1])
