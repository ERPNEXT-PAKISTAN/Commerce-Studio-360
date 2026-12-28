import unittest
from datetime import date
from unittest.mock import patch

import frappe

from commerce_studio_360 import alerts, performance, product_profit


class AlertAndReportTests(unittest.TestCase):
	@patch.object(alerts, "_portal_customer", return_value="Wrong")
	@patch.object(alerts.frappe.db, "get_value")
	def test_invalid_binding(self, lookup, customer):
		lookup.return_value = frappe._dict(email="a@example.org", enabled=1, user_type="Website User")
		with self.assertRaises(frappe.PermissionError):
			alerts.recipient(frappe._dict(portal_user="a@example.org", customer="Right"))

	def test_cooldown(self):
		doc = frappe._dict(payment_reminders=1, last_reminder=date(2026, 12, 23))
		self.assertEqual(alerts.compose(doc, date(2026, 12, 28)), ("", False))

	def test_claim_count(self):
		orders = [frappe._dict(name="O", carrier="C", shipment_status="Returned")]
		claims = [
			frappe._dict(commerce_order="O", status=s, reason="Damaged")
			for s in ("Approved", "Open", "Rejected")
		]
		r = performance.summarize(orders, claims)[0]
		self.assertEqual((r["open"], r["damaged"], r["claimed"], r["returned"]), (2, 2, 1, 1))

	def test_margin_scope(self):
		row = frappe._dict(
			indent=1, parent_invoice="I", sales_order="S", item_code="X", base_amount=100, buying_amount=70
		)
		orders = {"S": frappe._dict(customer="C", marketplace="M")}
		invoices = {"I": "C"}
		result = product_profit.group_lines(
			[row, frappe._dict(row, parent_invoice="Hidden"), frappe._dict(row, indent=2)], orders, invoices
		)
		self.assertEqual((result[0]["profit"], result[0]["margin"]), (30, 30))
		self.assertFalse(product_profit.group_lines([row], orders, {"I": "Another"}))
