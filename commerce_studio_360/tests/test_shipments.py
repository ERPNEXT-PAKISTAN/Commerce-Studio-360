import unittest
from unittest.mock import MagicMock, patch

import frappe

from commerce_studio_360 import settlements, shipments


class ShipmentTests(unittest.TestCase):
	def test_states(self):
		for tag, description, expected in [
			("Exception", "Returned to sender", "Returned"),
			("Exception", "Delayed at hub", "Delayed"),
			("InTransit", "Returning to sender", "Returning"),
			("AttemptFail", "", "Failed delivery"),
			("Delivered", "", "Delivered"),
			("unknown", "", None),
		]:
			self.assertEqual(shipments.state(dict(tag=tag, subtag_message=description)), expected)

	@patch("commerce_studio_360.shipments.httpx.get")
	def test_read_only(self, get):
		get.return_value.json.return_value = {"data": {"trackings": [{"tag": "Delivered"}]}}
		self.assertEqual(shipments.fetch(["TEST0001"], "example")[0]["tag"], "Delivered")
		self.assertEqual(get.call_args.kwargs["params"]["tracking_numbers"], "TEST0001")
		get.return_value.json.return_value = {
			"data": {"trackings": [], "pagination": {"next_cursor": "more"}}
		}
		with self.assertRaises(RuntimeError):
			shipments.fetch(["TEST0001"], "example")

	@patch("commerce_studio_360.shipments.fetch")
	@patch("frappe.db.get_single_value", return_value=0)
	def test_disabled(self, setting, fetch):
		shipments.hourly()
		fetch.assert_not_called()

	@patch("commerce_studio_360.readiness.collisions", return_value=set())
	@patch("frappe.get_doc")
	def test_group_manifests(self, get, duplicates):
		so = MagicMock(
			docstatus=1, per_delivered=100, company="Demo", customer="Customer", status="Completed"
		)

		def example(doctype, name):
			if doctype == "Sales Order":
				return so
			r = MagicMock(
				company="Demo",
				customer="Customer",
				carrier=name[0],
				tracking_number=name,
				status="Draft Created",
			)
			r.name = name
			return r

		get.side_effect = example
		groups = shipments.manifest(["B001", "A001", "B002", "B002"])
		self.assertEqual([len(g["rows"]) for g in groups], [1, 2])
		so.per_delivered = 50
		with self.assertRaises(frappe.ValidationError):
			shipments.manifest(["A001"])

	@patch("frappe.get_doc")
	def test_no_double_refund(self, get):
		get.side_effect = [
			MagicMock(credit_note="CN", customer="Demo", status="Approved"),
			MagicMock(docstatus=1, customer="Demo", is_return=1, outstanding_amount=0),
		]
		with self.assertRaises(frappe.ValidationError):
			settlements.refund("Claim")

	@patch("frappe.db.set_value")
	@patch("commerce_studio_360.shipments.save")
	@patch("commerce_studio_360.shipments.fetch")
	@patch("frappe.get_doc")
	@patch("frappe.get_all")
	@patch("frappe.db.get_single_value", return_value=1)
	def test_hourly_matches_only_unique_carrier_and_reference(self, setting, rows, get, fetch, save, checked):
		row = frappe._dict(name="Example", carrier="Demo", tracking_number="DEMO-001", modified="1")
		rows.return_value = [row]
		get.return_value = row
		event = dict(slug="demo", tracking_number="DEMO001", tag="Delivered")
		with patch.dict(
			frappe.conf, commerce_aftership_key="example", commerce_aftership_carriers={"Demo": "demo"}
		):
			for records in [
				[event, event],
				[dict(event, slug="other")],
				[dict(event, tracking_number="OTHER")],
			]:
				fetch.return_value = records
				shipments.hourly()
				save.assert_not_called()
			fetch.return_value = [event]
			shipments.hourly()
			save.assert_called_once_with(row, "Delivered", "Delivered", "AfterShip")
