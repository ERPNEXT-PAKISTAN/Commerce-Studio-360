import unittest

from commerce_studio_360.payouts import COLUMNS, compare, parse

HEADER = ",".join(COLUMNS) + "\n"
ROW = "Demo,0001,GBP,25.50,1.10,2.30,0,22.10\n"
ORDER = dict(
	name="Test", external_order_id="0001", marketplace="Demo", identity_verified=1, status="Reviewed"
)


class PayoutTests(unittest.TestCase):
	def test_amounts(self):
		r = compare(parse(HEADER + ROW), [ORDER])[0]
		self.assertEqual(r["expected"], "22.10")
		self.assertEqual(r["issues"], [])
		self.assertIn(
			"Net difference", compare(parse(HEADER + ROW.replace("22.10", "21.90")), [ORDER])[0]["issues"]
		)

	def test_repeats(self):
		for row in compare(parse(HEADER + ROW + ROW), [ORDER, ORDER]):
			self.assertEqual(row["issues"], ["Repeated statement reference", "Ambiguous order"])

	def test_review(self):
		for orders, reason in [
			([], "Order not found"),
			([dict(ORDER, marketplace="Other")], "Order not found"),
			([dict(ORDER, identity_verified=0)], "Unverified order ID"),
			([dict(ORDER, status="Rejected")], "Rejected order"),
		]:
			self.assertIn(reason, compare(parse(HEADER + ROW), orders)[0]["issues"])

	def test_invalid(self):
		for csv in [
			HEADER,
			HEADER + ROW * 501,
			HEADER + ROW.replace("1.10", "-1.10"),
			HEADER + ROW.replace("22.10", "NaN"),
			HEADER + ROW.strip() + ",extra",
		]:
			with self.assertRaises(ValueError):
				parse(csv)
