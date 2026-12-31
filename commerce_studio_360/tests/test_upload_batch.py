from unittest import TestCase
from unittest.mock import patch

import frappe

from commerce_studio_360 import submissions, upload_batch


class UploadTraceTests(TestCase):
	@patch("frappe.db.exists")
	def test_only_empty_pending_batch_can_be_reused(self, exists):
		batch = frappe._dict(status="Pending", total_orders=0, name="B")
		exists.return_value = False
		self.assertTrue(upload_batch.pending(batch))
		exists.return_value = True
		self.assertFalse(upload_batch.pending(batch))
		exists.return_value = False
		batch.status = "Needs Review"
		self.assertFalse(upload_batch.pending(batch))

	@patch("frappe.db.get_value")
	def test_duplicate_never_exposes_another_customers_batch(self, lookup):
		lookup.return_value = frappe._dict(name="B", customer="A")
		self.assertEqual(upload_batch.reserve(None, "A", "digest", True), ("B", False))
		with self.assertRaises(frappe.PermissionError):
			upload_batch.reserve(None, "Other", "digest", True)

	@patch.object(submissions, "record")
	@patch.object(submissions, "reserve", return_value=("B", True))
	@patch.object(submissions, "_digest", return_value="hash")
	@patch("frappe.db.get_value", return_value=None)
	@patch("frappe.get_doc", side_effect=lambda fields: frappe._dict(fields))
	def test_receipt_has_reference_from_first_save(self, get_doc, existing, digest, reserve, record):
		file = frappe._dict(name="F", owner="user", file_name="list.xlsx", get_full_path=lambda: "file")
		doc = submissions.register(file, "A")
		self.assertEqual(doc.batch, "B")
		self.assertEqual(record.call_args.args[1], "Uploaded")

	@patch.object(submissions, "record")
	@patch.object(submissions, "pending", return_value=True)
	@patch.object(submissions, "lookup", return_value=frappe._dict(name="B", source_file="file"))
	@patch.object(submissions, "private_file", return_value=(frappe._dict(file_url="file"), None))
	@patch.object(submissions, "get", return_value=frappe._dict(status="Uploaded", batch="B"))
	def test_pending_can_still_request_manual_review(self, get, file, lookup, pending, record):
		submissions.process("UP", "manual")
		self.assertEqual(record.call_args.args[1], "Manual review")

	@patch("commerce_studio_360.numbering.make_autoname", side_effect=["used", "free"])
	@patch("frappe.db.get_value", side_effect=["used", None])
	def test_preserve_existing_voucher(self, lookup, allocate):
		from commerce_studio_360.numbering import next_voucher

		self.assertEqual(next_voucher("Commerce Order", "C360-ORD-.#####"), "free")

	def test_tog_quote(self):
		from commerce_studio_360.matching import candidates

		self.assertIn("Quilt 13.5 Tog", candidates({"product_name": 'Quilt 13.5 Tog"'}))
		self.assertNotIn("Topper 4", candidates({"product_name": 'Topper 4"'}))
