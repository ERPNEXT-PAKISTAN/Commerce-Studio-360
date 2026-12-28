import unittest
from types import SimpleNamespace
from unittest.mock import patch

from commerce_studio_360 import credit


class TestCredit(unittest.TestCase):
	def setUp(self):
		self.order = SimpleNamespace(
			company="C", customer="Example", items=[SimpleNamespace(qty=2, wholesale_rate=10)]
		)

	@patch.object(credit, "policy", return_value=(False, 0, False))
	@patch.object(credit, "credit_status")
	def test_default(self, status, policy):
		credit.check_order(self.order, "GBP")
		status.assert_not_called()

	@patch.object(credit, "policy", return_value=(False, 0, True))
	@patch.object(credit, "frappe")
	@patch.object(credit, "credit_status")
	def test_credit(self, status, f, policy):
		state = dict(exposure=80, limit=100, currency="GBP", bypass=False)
		status.return_value = state
		f.throw.side_effect = ValueError
		credit.check_order(self.order, "GBP")
		with self.assertRaises(ValueError):
			credit.check_order(self.order, "EUR")
		state["exposure"] = 80.01
		with self.assertRaises(ValueError):
			credit.check_order(self.order, "GBP")
		state["bypass"] = True
		credit.check_order(self.order, "GBP")

	@patch.object(credit, "getdate", return_value="2026-12-28")
	@patch.object(credit, "policy", return_value=(True, 5, False))
	@patch.object(credit, "frappe")
	def test_grace(self, f, policy, today):
		f.db.exists.return_value = True
		credit.check_order(self.order, "GBP")
		f.throw.assert_called_once()
		filters = f.db.exists.call_args.args[1]
		self.assertEqual(filters["due_date"], ["<", "2026-12-23"])
		self.assertEqual(filters["customer"], "Example")
		self.assertEqual(filters["company"], "C")

	def test_reminder(self):
		rows = [
			SimpleNamespace(
				name="Invoice", due_date="2026-01-01", party_account_currency=unit, outstanding_amount=5
			)
			for unit in ["GBP", "GBP", "EUR"]
		]
		self.assertIn("EUR 5.00, GBP 10.00", credit.reminder(rows))
		self.assertEqual(credit.reminder([]), "")
