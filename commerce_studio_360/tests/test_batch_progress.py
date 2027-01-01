from unittest import TestCase

import frappe

from commerce_studio_360.batch_progress import stage, summarize


class TestBatchProgress(TestCase):
	def test_handover_and_settlement_are_distinct(self):
		row = frappe._dict(status="Draft Created", sales_order="SO", handed_over_on="today")
		invoice = frappe._dict(is_return=0, outstanding_amount=20)
		self.assertEqual(stage(row, "Completed", [], []), "Awaiting invoice")
		self.assertEqual(stage(row, "Completed", [invoice], []), "Awaiting payment")
		invoice.outstanding_amount = 0
		self.assertEqual(stage(row, "To Bill", [invoice], []), "Check fulfilment")
		self.assertEqual(stage(row, "Completed", [invoice], []), "Complete")
		self.assertEqual(stage(row, "Completed", [invoice], [frappe._dict(status="Open")]), "Claim open")
		row.handed_over_on = None
		self.assertEqual(stage(row, "Completed", [invoice], []), "Sales submitted")

	def test_mixed_batch(self):
		rows = [
			frappe._dict(import_batch="B", stage=s, handed_over_on=s == "Complete")
			for s in ["Approved", "Verified", "Complete", "Rejected", "Verified"]
		]
		batch = summarize(rows)[0]
		self.assertEqual(batch["stages"]["Verified"], 2)
		self.assertEqual(batch["total"], 5)
		self.assertEqual(batch["complete"], 1)
		self.assertEqual(batch["dispatched"], 1)
		self.assertEqual(batch["rejected"], 1)
