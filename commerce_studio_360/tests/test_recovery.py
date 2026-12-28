import unittest
from unittest.mock import patch

import frappe

from commerce_studio_360 import claims, recovery


class RecoveryTests(unittest.TestCase):
	@patch.object(recovery, "frappe")
	def test_transitions(self, f):
		f.throw.side_effect = ValueError
		check = recovery.validate_transition
		check(None, "Filed", 20, 0)
		check("Filed", "Approved", 20, 15)
		check("Approved", "Received", 20, 15)
		check("Filed", "Declined", 20, 0)
		for args in [
			(None, "Received", 20, 20),
			("Filed", "Approved", 20, 21),
			("Filed", "Approved", 20, 0),
			("Received", "Received", 20, 15),
			(None, "Filed", float("nan"), 0),
		]:
			with self.assertRaises(ValueError):
				check(*args)

	@patch.object(recovery, "frappe")
	def test_payment_scope(self, f):
		for party, expected in [("Other", "Credit settled"), ("Buyer", "Refund recorded")]:
			c = frappe._dict(customer="Buyer", credit_note="CN")
			f.get_all.side_effect = [
				[frappe._dict(customer="Buyer", company="X", name="CN", outstanding_amount=0)],
				[frappe._dict(reference_name="CN", parent="PE")],
				[frappe._dict(name="PE", party=party, company="X")],
			]
			recovery.refunds([c])
			self.assertEqual(c.refund_status, expected)

	@patch.object(claims, "frappe")
	def test_exchange_requires_original_return(self, f):
		from unittest.mock import MagicMock

		c = frappe._dict(
			request_type="Exchange",
			qty=1,
			item_code="A",
			exchange_item="B",
			customer="Buyer",
			uom="Each",
			sales_order="SO",
		)
		self.assertEqual(claims.remaining(c), "return_note")
		c.return_note = "DN"
		ret = MagicMock(docstatus=1, customer="Buyer", is_return=1, return_against="Original")
		ret.items = [frappe._dict(item_code="A", qty=-1, uom="Each", against_sales_order="SO")]
		f.get_doc.return_value = ret
		self.assertEqual(claims.remaining(c), "replacement")
		c.replacement = "SO2"
		new = MagicMock(docstatus=1, customer="Buyer", grand_total=0)
		new.items = [frappe._dict(item_code="B", qty=1, uom="Each", is_free_item=1)]
		f.get_doc.side_effect = [ret, new]
		self.assertIsNone(claims.remaining(c))
		f.throw.assert_not_called()
