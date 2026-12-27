import unittest
from unittest.mock import patch

import frappe


class TestCustomerBasedOrderFlow(unittest.TestCase):
	def test_marketplace_order_saves_without_wrong_optional_store(self):
		order = frappe.get_doc({
			'doctype': 'Commerce Order', 'customer': 'Demo Reseller', 'company': 'Example Company',
			'marketplace': 'Temu', 'store': 'Amazon Store', 'external_order_id': 'PO-TEST-CUSTOMER',
			'status': 'Needs Identity Review', 'items': [],
		})
		with patch('commerce_studio_360.commerce_studio_360.doctype.commerce_order.commerce_order.frappe.db.exists', return_value=False), \
				patch('commerce_studio_360.commerce_studio_360.doctype.commerce_order.commerce_order.frappe.get_doc', return_value=frappe._dict(
					reseller='Demo Reseller', company='Example Company', warehouse='Demo Warehouse - EC', marketplace='Amazon'
				)):
			order.validate()
		self.assertEqual(order.customer, 'Demo Reseller')
		self.assertEqual(order.marketplace, 'Temu')
		self.assertIsNone(order.store)
		self.assertTrue(order.identity_key)
		self.assertEqual(order.status, 'Needs Identity Review')
