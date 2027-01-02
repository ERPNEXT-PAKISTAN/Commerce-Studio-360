from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

import frappe

from commerce_studio_360 import api, pricing, readiness


class TestApprovalPrices(TestCase):
	def test_approval_preserves_reviewed_price_when_catalog_price_differs(self):
		row = frappe._dict(name="line", item_code="Test", qty=2, uom="Nos", wholesale_rate=100)
		old = SimpleNamespace(customer="Buyer", selling_price_list="Selling", items=[row.copy()])
		order = Mock(
			items=[row],
			customer=old.customer,
			selling_price_list=old.selling_price_list,
			external_order_id="TEST",
			identity_verified=1,
			identity_key="test",
			company="Company",
			store=None,
			marketplace="Direct",
			warehouse="Stores",
			flags=frappe._dict(),
		)
		order.get_doc_before_save.return_value = None

		def load_snapshot(**kwargs):
			order.get_doc_before_save.return_value = old

		order.load_doc_before_save.side_effect = load_snapshot
		order.validate.side_effect = lambda: pricing.apply_rates(order)
		with (
			patch.object(frappe, "get_doc", return_value=order),
			patch.object(frappe, "has_permission", return_value=True),
			patch.object(readiness, "guard"),
			patch.object(pricing, "currency", return_value="GBP"),
			patch.object(pricing, "lookup", return_value=600),
			patch("commerce_studio_360.credit.check_order"),
			patch("commerce_studio_360.fulfilment.check_stock"),
		):
			api.mark_order_ready_for_draft("TEST")
			self.assertEqual(row.wholesale_rate, 100)
			order.save.assert_called_once()
			order.save.reset_mock()
			order.validate.side_effect = lambda: row.update(wholesale_rate=600)
			with self.assertRaisesRegex(frappe.ValidationError, "Prices changed"):
				api.mark_order_ready_for_draft("TEST")
			order.save.assert_not_called()
