import unittest
from decimal import Decimal

from commerce_studio_360.payout_accounting import classify


class TestCompanyDeductions(unittest.TestCase):
	def setUp(self):
		self.row = dict(gross="40", fees="3", shipping="1", net_paid="36", refunds="0", issues=[])

	def test_reseller_deductions_are_not_expensed_twice(self):
		self.assertEqual(classify(self.row, Decimal("36")), "net")

	def test_gross_basis(self):
		self.assertEqual(classify(self.row, Decimal("40")), "gross")

	def test_manual_review(self):
		self.assertIsNone(classify(self.row, Decimal("35")))
		for change in (dict(refunds="1"), dict(issues=["Repeated reference"]), dict(net_paid="0")):
			self.assertIsNone(classify(dict(self.row, **change), Decimal("40")))
