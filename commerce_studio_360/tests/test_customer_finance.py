import unittest
from unittest.mock import patch

import frappe

from commerce_studio_360.www import commerce_finance as portal


class CustomerFinance(unittest.TestCase):
	def test_open_amounts(self):
		def invoice(value, currency="GBP", company="A", due="2026-01-01"):
			return frappe._dict(
				company=company, party_account_currency=currency, outstanding_amount=value, due_date=due
			)

		a, b, c = portal.balances(
			[
				invoice(30),
				invoice(-7),
				invoice(10, due=None),
				invoice(0),
				invoice(15, "EUR"),
				invoice(5, company="B"),
			],
			"2026-03-15",
		)
		self.assertEqual((a["due"], a["overdue"], a["credit"], a["unknown"]), (40, 30, 7, 10))
		self.assertEqual((b["due"], c["due"]), (15, 5))

	@patch.object(portal, "getdate", lambda: "2026-12-31")
	def test_session_scope(self):
		ctx = frappe._dict()
		with (
			patch.object(portal, "frappe") as f,
			patch.object(portal, "_portal_customer", return_value="A"),
			patch.object(portal, "listed") as listed,
		):
			f.session.user = "buyer"
			f.form_dict = {"customer": "B", "end": "2026-12-31"}
			listed.side_effect = [
				[frappe._dict(name="I", company="X", outstanding_amount=0)],
				[
					frappe._dict(
						name="P",
						company="X",
						payment_type="Receive",
						paid_amount=5,
						paid_from_account_currency="GBP",
					)
				],
				[frappe._dict(parent="P", reference_name=n) for n in ("I", "foreign")],
			]
			portal.get_context(ctx)
			self.assertEqual(listed.call_args_list[0].args[1]["customer"], "A")
			self.assertEqual(listed.call_args_list[1].args[1]["party"], "A")
			self.assertEqual([r.reference_name for r in ctx.receipts[0].allocations], ["I"])
