import unittest
from datetime import date, timedelta

from commerce_studio_360.finance import bucket, summarize


class TestFinance(unittest.TestCase):
	def test_aging(self):
		today = date(2026, 12, 28)
		self.assertEqual(bucket(None, today), "unknown")
		self.assertEqual(
			[bucket(today - timedelta(days=n), today) for n in (-1, 0, 1, 30, 31, 60, 61)],
			["current", "current", "early", "early", "late", "late", "old"],
		)

	def test_balances(self):
		invoice = dict(
			name="INV",
			is_return=False,
			currency="GBP",
			party_account_currency="GBP",
			grand_total=40,
			outstanding_amount=12,
		)
		row = dict(
			statement="A",
			customer="Example",
			marketplace="Shop",
			currency="GBP",
			fees="3",
			shipping="1",
			net_paid="36",
			gross="40",
			refunds="0",
			issues=[],
			invoices=[invoice],
		)
		self.assertEqual(summarize([row])[0]["open_amount"], 12)
		for group in summarize([row, dict(row, statement="B")]):
			self.assertEqual(group["open_amount"], 0)
			self.assertEqual(group["exceptions"], 1)
		groups = summarize([row, dict(row, currency="EUR", invoices=[])])
		self.assertEqual(len(groups), 2)
		self.assertEqual(groups[1]["exceptions"], 1)
		self.assertEqual(groups[0]["fees"], 3)
