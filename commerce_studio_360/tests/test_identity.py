import unittest

from commerce_studio_360.identity import order_identity


class TestOrderIdentity(unittest.TestCase):
	def test_source_formats_do_not_change_order_identity(self):
		csv_order = order_identity("UK Company", "Demo Reseller", "Temu", "PO-100")
		pdf_order = order_identity("UK Company", "Demo Reseller", "temu", "PO-100")
		self.assertEqual(csv_order, pdf_order)

	def test_distinct_external_orders_remain_distinct(self):
		keys = {order_identity("UK Company", "Demo Reseller", "Temu", f"PO-{number}") for number in range(100)}
		self.assertEqual(len(keys), 100)

	def test_company_customer_and_marketplace_scope(self):
		base = order_identity("UK Company", "Demo Reseller", "Temu", "PO-100")
		self.assertNotEqual(base, order_identity("Other Company", "Demo Reseller", "Temu", "PO-100"))
		self.assertNotEqual(base, order_identity("UK Company", "Another Customer", "Temu", "PO-100"))
		self.assertNotEqual(base, order_identity("UK Company", "Demo Reseller", "eBay", "PO-100"))

	def test_missing_identity_is_held(self):
		self.assertIsNone(order_identity("UK Company", "Demo Reseller", "Temu", " "))

	def test_customer_is_required_for_order_identity(self):
		self.assertIsNone(order_identity("UK Company", "", "Temu", "PO-100"))
