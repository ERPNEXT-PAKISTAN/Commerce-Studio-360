from unittest import TestCase

import frappe

from commerce_studio_360.www.commerce_order_reports import group_lines


class TestOrderReports(TestCase):
	def setUp(self):
		self.orders = [
			frappe._dict(name="O1", customer="A", stage="Packed"),
			frappe._dict(name="O2", customer="B", stage="Complete"),
		]

		def line(code, qty):
			return frappe._dict(item_code=code, qty=qty, sku="sku-" + code)

		self.lines = {"O1": [line("X", 2), line("Y", 1)], "O2": [line("X", 3)], "foreign": [line("X", 100)]}

	def test_item_totals_only_include_allowed_orders(self):
		result = group_lines(self.orders, self.lines, "item", "", "")
		self.assertEqual(
			[(g["label"], g["qty"], len(g["orders"])) for g in result], [("X", 5, 2), ("Y", 1, 1)]
		)

	def test_customer_and_filters(self):
		result = group_lines(self.orders, self.lines, "customer", "SKU-x", "Packed")
		self.assertEqual([(g["label"], g["qty"]) for g in result], [("A", 2)])
		self.assertEqual(group_lines(self.orders, self.lines, "customer", "unknown", ""), [])
