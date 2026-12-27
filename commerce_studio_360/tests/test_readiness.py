import unittest
from unittest.mock import patch

import frappe

from commerce_studio_360.dispatch import step
from commerce_studio_360.importers.courier import generic_label, parse_rules
from commerce_studio_360.readiness import issues, tracking_key


class ReadinessTests(unittest.TestCase):
	def test_tracking(self):
		self.assertEqual(tracking_key(" ab-123 4 "), "AB1234")
		self.assertEqual(tracking_key(None), "")

	def test_problems(self):
		from types import SimpleNamespace

		doc = SimpleNamespace(
			get=lambda key: None, sales_order=None, status="Needs Review", external_order_id=None
		)
		doc.items = [frappe._dict(idx=1, item_code="Demo", qty=1, wholesale_rate=0)]
		reasons = issues(doc, True)
		self.assertIn("Duplicate tracking number", reasons)
		self.assertIn("Row 1 needs a price", reasons)
		self.assertIn("Verify external order ID", reasons)

	def test_bad_rule(self):
		with self.assertRaises(ValueError):
			parse_rules("Heading only")

	@patch(
		"commerce_studio_360.importers.courier.configured_rules",
		return_value=[("Sample", "UK.Express", "Label #")],
	)
	def test_custom_literal_label(self, rules):
		row = {"kind": "unknown"}
		generic_label("UKXExpress\nLabel # 000123456", row)
		self.assertNotIn("carrier", row)
		generic_label("UK.Express\nLabel # 000123456", row)
		self.assertEqual(row["tracking_number"], "000123456")
		self.assertTrue(row["errors"])

	def test_dispatch_through_payment(self):
		r = frappe._dict(status="Reviewed", pdf=True, packing_required=True, deliveries=[], invoices=[])
		self.assertEqual(step(r, None), "Approve for Draft")
		r.status = "Ready for Draft"
		self.assertEqual(step(r, None), "Create Sales Order Draft")
		r.sales_order = "SO"
		so = frappe._dict(docstatus=1, per_delivered=0, per_billed=0)
		self.assertEqual(step(r, so), "Print PDF")
		r.printed_on = True
		self.assertEqual(step(r, so), "Verify packing")
		r.packed_on = True
		self.assertEqual(step(r, so), "Create Delivery Note")
		r.deliveries = [frappe._dict(docstatus=0)]
		self.assertEqual(step(r, so), "Open Delivery Note")
		r.deliveries[0].docstatus = 1
		so.per_delivered = 100
		self.assertEqual(step(r, so), "Courier handover")
		r.handed_over_on = True
		self.assertEqual(step(r, so), "Create Sales Invoice")
		r.invoices = [frappe._dict(docstatus=0, outstanding_amount=1)]
		self.assertEqual(step(r, so), "Open Sales Invoice")
		r.invoices[0].docstatus = 1
		so.per_billed = 100
		self.assertEqual(step(r, so), "Record payment")
		r.invoices[0].outstanding_amount = 0
		self.assertEqual(step(r, so), "Complete")
