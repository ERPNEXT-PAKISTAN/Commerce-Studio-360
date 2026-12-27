import unittest
from unittest.mock import patch

import frappe

from commerce_studio_360.bulk_items import identity, process


class BulkItemTests(unittest.TestCase):
	def test_group_requires_identifier_customer_and_variant(self):
		doc = frappe._dict(customer="Example", marketplace="Shop")
		row = frappe._dict(product_name="Sheet", attributes="Blue")
		self.assertIsNone(identity(doc, row))
		row.seller_sku = "A"
		first = identity(doc, row)
		self.assertIsNotNone(first)
		row.attributes = "Green"
		self.assertNotEqual(first, identity(doc, row))
		row.attributes = "Blue"
		doc.customer = "Other"
		self.assertNotEqual(first, identity(doc, row))

	@patch("commerce_studio_360.bulk_items.item_review.allowed")
	def test_json_duplicate_rejected(self, access):
		row = dict(order="O", row="R", modified="M")
		with self.assertRaises(frappe.ValidationError):
			process("B", frappe.as_json([row, row]), "suggested")
