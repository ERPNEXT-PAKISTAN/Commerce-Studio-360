from unittest import TestCase
from unittest.mock import patch

from commerce_studio_360.connectors import normalize_woo, woo


class TestWoo(TestCase):
	def setUp(self):
		self.raw = dict(
			id=7,
			number="0007",
			currency="GBP",
			status="processing",
			date_created="2026-12-01T12:00:00",
			shipping={"country": "GB"},
			line_items=[dict(name="Sample", sku="001", quantity=2, price="12.75")],
		)

	def test_reject_invalid(self):
		for key, val in [("price", "NaN"), ("price", -1), ("quantity", 0), ("quantity", 1.5)]:
			line = dict(self.raw["line_items"][0], **{key: val})
			with self.assertRaises(ValueError):
				normalize_woo(dict(self.raw, line_items=[line]), "GBP")
		with self.assertRaises(ValueError):
			normalize_woo(self.raw, "USD")
		with self.assertRaises(ValueError):
			normalize_woo(dict(self.raw, status="cancelled"), "GBP")

	@patch("commerce_studio_360.connectors.requests.get")
	def test_page(self, get):
		response = get.return_value.__enter__.return_value
		response.status_code = 200
		response.headers = {"X-WP-TotalPages": "3"}
		response.json.return_value = [self.raw, dict(self.raw, id=8, number="0008")]
		rows, pages = woo(
			dict(url="https://shop.invalid", key="sample", secret="sample"),
			"2026-12-01",
			"2026-12-02",
			2,
			"GBP",
		)
		self.assertEqual(pages, 3)
		self.assertEqual(get.call_args.kwargs["params"]["page"], 2)
		self.assertFalse(get.call_args.kwargs["allow_redirects"])
		self.assertEqual([r["external_order_id"] for r in rows], ["0007", "0008"])
		self.assertEqual(rows[0]["items"][0]["external_sku"], "001")
