import unittest
from unittest.mock import patch

import frappe

from commerce_studio_360.importers.tabular import suggest_mapping
from commerce_studio_360.matching import candidates, resolve
from commerce_studio_360.www import commerce_batch_report as report


class BatchReportTests(unittest.TestCase):
	def test_headers(self):
		self.assertEqual(
			suggest_mapping(["Item Name", "Item Code", "EAN", "Product SKU ID"]),
			{
				"product_name": "Item Name",
				"external_sku": "Item Code",
				"barcode": "EAN",
				"seller_sku": "Product SKU ID",
			},
		)

	def test_printer_dots_do_not_change_numeric_identifiers(self):
		self.assertIn("Quilt", candidates({"product_name": "..Quilt"}))
		self.assertNotIn("345", candidates({"product_name": "..345"}))

	@patch("frappe.get_all")
	def test_conflicting_names_are_not_automatic(self, get):
		get.side_effect = lambda dt, **kwargs: ["A", "B"] if dt == "Item" else []
		self.assertIsNone(resolve(None, {"product_name": "..Quilt"}))

	@patch.object(report, "_portal_customer", return_value="A")
	@patch.object(report, "frappe")
	def test_customer_scope_and_child_rows(self, site, customer):
		site.form_dict = {"customer": "B", "batch": "BATCH"}
		site.get_all.side_effect = [
			[frappe._dict(name="O", customer="A", import_batch="BATCH")],
			[frappe._dict(parent="O", qty=2, item_code="ITEM"), frappe._dict(parent="O", qty=3)],
			[frappe._dict(name="BATCH", customer="A", source_file="/private/files/sample.csv")],
			[frappe._dict(name="ITEM", item_name="Quilt", stock_uom="Nos")],
		]
		ctx = frappe._dict()
		report.get_context(ctx)
		self.assertEqual(
			site.get_all.call_args_list[0].kwargs["filters"], {"customer": "A", "import_batch": "BATCH"}
		)
		self.assertEqual(site.get_all.call_args_list[1].kwargs["filters"]["parent"], ["in", ["O"]])
		self.assertEqual((ctx.line_count, ctx.units, ctx.unmatched), (2, 5, 1))
		self.assertEqual(ctx.orders[0].lines[0].erp_name, "Quilt")

	@patch.object(report, "allowed", side_effect=frappe.PermissionError)
	@patch.object(report, "frappe")
	def test_staff_requires_permission(self, site, allowed):
		site.form_dict = {"staff": "1"}
		with self.assertRaises(frappe.PermissionError):
			report.get_context(frappe._dict())
		site.get_list.assert_not_called()
