import unittest
from unittest.mock import patch

from commerce_studio_360 import sync


def page(ref, status="New", count=2):
	return dict(pages=count, token="preview", rows=[dict(reference=ref, status=status)])


class SyncTests(unittest.TestCase):
	@patch.object(sync, "pull")
	def test_preview_and_confirm(self, pull):
		pull.side_effect = [page("01"), page("01", "ORD-1"), page("02", "Existing reference")]
		self.assertEqual(sync.stage("shop", "start", "end"), (["ORD-1"], 1))
		self.assertEqual(pull.call_args_list[1].args[-1], "preview")
		self.assertEqual(pull.call_count, 3)

	@patch.object(sync, "pull")
	def test_hold_unstable_orders(self, pull):
		for sequence in (
			[page("1", count=6)],
			[page("1", "Existing reference"), page("1")],
			[page("1"), page("1", "ORD-1", 3)],
		):
			pull.side_effect = sequence
			with self.assertRaises(sync.ReviewRequired):
				sync.stage("shop", "start", "end")

	@patch.object(sync, "frappe")
	@patch.object(sync, "stage", side_effect=RuntimeError("private"))
	def test_rollback(self, stage, f):
		f.get_doc.return_value.marketplace = "WooCommerce"
		sync.run("shop", "start", "end")
		f.db.rollback.assert_called_once_with(save_point="woo_import")
		log = f.get_doc.call_args.args[0]
		self.assertEqual(log["status"], "Failed")
		self.assertNotIn("private", log["summary"])

	@patch.object(sync, "frappe")
	@patch.object(sync, "stage")
	def test_disable_before_execution(self, stage, f):
		f.get_doc.return_value.hourly_import = 0
		sync.run("shop", "start", "end")
		stage.assert_not_called()
		self.assertEqual(f.get_doc.call_args.args[0]["status"], "Skipped")
