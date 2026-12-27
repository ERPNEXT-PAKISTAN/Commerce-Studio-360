import unittest
from unittest.mock import patch

import frappe

from commerce_studio_360.item_verification import snapshot
from commerce_studio_360.matching import resolve


class TestItemComparison(unittest.TestCase):
	def test_snapshot_invalidation(self):
		doc = frappe._dict(customer="Reseller", marketplace="Example")
		row = frappe._dict(product_name="Quilt", variant="Single", qty=2, item_code="Q1", external_sku="AB")
		original = snapshot(doc, row)
		for key, value in [("qty", 1), ("variant", "Double"), ("item_code", "Q2"), ("external_sku", "XY")]:
			self.assertNotEqual(original, snapshot(doc, frappe._dict({**row, key: value})))
		self.assertNotEqual(original, snapshot(frappe._dict(customer="Other"), row))

	@patch("frappe.db.get_value", return_value=0)
	@patch("frappe.get_all")
	def test_reseller_name_requires_same_variant(self, lookup, db):
		def get(dt, **kw):
			if dt != "Item Ecommerce SKU":
				return []
			self.assertEqual(kw["filters"]["customer"], "Reseller")
			return [
				dict(
					parent="Q1", marketplace="Shop", external_product_name="Quilt", external_variant="Single"
				)
			]

		lookup.side_effect = get
		line = dict(product_name="Quilt", variant="Single")
		self.assertEqual(resolve("Reseller", line, marketplace="Shop"), "Q1")
		self.assertIsNone(resolve("Reseller", line, marketplace="Other"))
		self.assertIsNone(resolve("Reseller", dict(line, variant="Double"), marketplace="Shop"))
