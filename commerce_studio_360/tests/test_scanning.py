import unittest
from unittest.mock import patch

import frappe

from commerce_studio_360 import scanning


class ScanTests(unittest.TestCase):
	def setUp(self):
		self.needs = {("A", "One", "Each"): 1, ("A", "Two", "Each"): 2, ("B", "Two", "Each"): 1}
		self.rows = [
			frappe._dict(parent=item, barcode=code, uom=unit)
			for item, code, unit in [
				("A", "001", "Each"),
				("A", "002", "Pair"),
				("B", "b", None),
				("C", "x", None),
				("A", "amb", None),
				("B", "amb", None),
			]
		]

	@patch.object(scanning, "get_conversion_factor", return_value={"conversion_factor": 2})
	@patch.object(scanning, "frappe")
	def test_multiple_barcodes(self, f, convert):
		f.get_all.return_value = self.rows
		result = scanning.reconcile(self.needs, "001\n002\nb\n")
		self.assertTrue(result["complete"])
		convert.assert_called_once_with("A", "Pair", throw_if_missing=True)

	@patch.object(scanning, "frappe")
	def test_exceptions(self, f):
		f.get_all.return_value = self.rows
		result = scanning.reconcile(self.needs, "001\nb\nb\namb\nx\n1")
		self.assertFalse(result["complete"])
		self.assertEqual(result["rows"][0]["missing"], 2)
		self.assertEqual(result["rows"][1]["extra"], 1)
		self.assertEqual([e["reason"] for e in result["errors"]], ["Ambiguous", "Unexpected", "Unknown"])
		self.assertFalse(scanning.reconcile({}, "")["complete"])
		self.assertFalse(scanning.reconcile(self.needs, "001\n001\n001\nb\nx")["complete"])
