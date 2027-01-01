from unittest import TestCase
from unittest.mock import patch

import frappe

from commerce_studio_360 import submissions


class TestSubmissions(TestCase):
	@patch.object(submissions, "record")
	def test_missing_items_need_attention(self, record):
		submissions.findings(None, {"pages": [{}, {}], "orders": [{"items": []}, {"items": [{}]}]})
		self.assertEqual(record.call_args.args[1], "Needs attention")
		self.assertIn("1 without items", record.call_args.args[2])

	@patch.object(submissions, "get")
	@patch.object(submissions, "portal_stage")
	def test_retry_does_not_submit_twice(self, stage, get):
		get.return_value = frappe._dict(name="UP1", status="Submitted", reason="OK", batch="Batch1")
		result = submissions.process("UP1", "submit")
		self.assertTrue(result["closed"])
		stage.assert_not_called()

	@patch.object(submissions, "_portal_customer", return_value="A")
	@patch("frappe.get_doc")
	def test_other_account_denied(self, get_doc, customer):
		get_doc.return_value = frappe._dict(customer="B", uploader=frappe.session.user)
		with self.assertRaises(frappe.PermissionError):
			submissions.get("UP1")

	@patch.object(submissions, "get")
	@patch("frappe.has_permission", return_value=True)
	def test_manual_decision_requires_reason(self, permission, get):
		get.return_value = frappe._dict(status="Manual review")
		with self.assertRaises(frappe.ValidationError):
			submissions.decide("UP1", "Rejected", "")


class TestInlineReview(TestCase):
	def test_closed_receipt_blocks_detail_and_actions(self):
		from commerce_studio_360 import submission_review as review

		for status in ("Duplicate", "Rejected", "Manual review"):
			with patch.object(review, "get", return_value=frappe._dict(status=status, batch="B")):
				with self.assertRaises(frappe.PermissionError):
					review.detail("R", "O")
				with self.assertRaises(frappe.PermissionError):
					review.advance("R", "O", "v1", "Draft")

	def test_order_guards(self):
		from commerce_studio_360 import submission_review as review

		doc = frappe._dict(status="Needs Identity Review", modified="v1")
		with patch.object(review, "_review_order", return_value=(None, doc)):
			for version, action in (("old", "Verify"), ("v1", "Draft"), ("v1", "Verify")):
				with self.assertRaises(frappe.ValidationError):
					review.advance("R", "O", version, action)

	def test_bulk_requires_explicit_confirmation_and_unique_selection(self):
		from commerce_studio_360 import submission_review as review

		with (
			patch.object(
				review, "detail", return_value={"status": "Needs Identity Review", "sales_order": None}
			),
			patch.object(review, "advance") as advance,
		):
			for selection in ([], [{"name": "A"}], [{"name": "A"}, {"name": "A"}]):
				with self.assertRaises(frappe.ValidationError):
					review.batch_review("R", frappe.as_json(selection), 1)
			advance.assert_not_called()

	def test_bulk_finalization_is_explicit(self):
		from commerce_studio_360 import submission_review as review

		selection = frappe.as_json([dict(name="ORD", modified="v1", confirmed=1, reference="PDF-1")])
		data = dict(
			status="Needs Identity Review",
			sales_order=None,
			warehouse="W",
			company="Co",
			marketplace="Direct",
			lines=[dict(item_code="I", wholesale_rate=2)],
		)
		with (
			patch.object(review, "detail", return_value=data),
			patch.object(frappe.db, "exists", return_value=True),
			patch.object(review, "advance") as advance,
		):
			for approve, action, status in [(0, "Verify", "Reviewed"), (1, "Finalize", "Ready for Draft")]:
				advance.return_value = {"status": status}
				self.assertEqual(review.batch_review("R", selection, 1, approve), ["ORD"])
				self.assertEqual(advance.call_args.args[3], action)
