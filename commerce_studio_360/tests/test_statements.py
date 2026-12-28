import unittest

from commerce_studio_360.payouts import COLUMNS, parse
from commerce_studio_360.statements import fingerprint, totals


class StatementTests(unittest.TestCase):
	def setUp(self):
		self.header = ",".join(COLUMNS) + "\n"
		self.a = "Demo,001,GBP,10.50,1,2,0,7.50\n"
		self.b = "Demo,002,EUR,21.25,1,2,0,18\n"

	def test_currency_totals(self):
		t = totals(parse(self.header + self.a + self.b))
		self.assertEqual(t["GBP"]["expected"], "7.50")
		self.assertEqual(t["EUR"]["difference"], "-0.25")

	def test_duplicate_scope(self):
		first = parse(self.header + self.a + self.b)
		reordered = parse(self.header + self.b + self.a.replace("10.50", "10.5"))
		key = fingerprint("Company", "Customer", first)
		self.assertEqual(key, fingerprint("Company", "Customer", reordered))
		self.assertNotEqual(key, fingerprint("Company", "Other", first))
		self.assertNotEqual(key, fingerprint("Other", "Customer", first))
