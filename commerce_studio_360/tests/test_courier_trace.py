import unittest
from commerce_studio_360.importers import courier, layouts


class TraceTests(unittest.TestCase):
	def parse(self, text, carrier=None, codes=None):
		row = dict(text=text, carrier=carrier, barcodes=codes or [], kind="shipping_label")
		courier.extract(None, row)
		return row

	def test_temu_fields(self):
		row = layouts.temu("Ordered\nDuvet\nGoods SKU ID:A 1\nContribution SKU:Soft\nAttributes:Large", None)[
			0
		]
		self.assertEqual((row["contribution_sku"], row["attributes"]), ("Soft", "Large"))

	def test_royal(self):
		row = self.parse("Tracked 48\nNo Signature\nA12 B34 Parcel\n900 g", "Royal Mail")
		self.assertEqual(row["weight_kg"], 0.9)
		self.assertEqual(row["routing_details"], "A12 B34 Parcel")

	def test_generic(self):
		row = self.parse("DHL Paket\nSendungsnummer: 123456789012")
		self.assertEqual(row["carrier"], "DHL")
		self.assertTrue(row["errors"])
		self.assertNotIn(
			"tracking_number", self.parse("GLS\nParcel Number: 12345678\nParcel Number: 98765432")
		)

	def test_qr(self):
		row = self.parse("", codes=[dict(format="QR Code", value='{"destination":"Example Road"}')])
		self.assertEqual(row["decoded_address"], "Example Road")

	def test_dpd(self):
		row = self.parse(
			"1 of 1\n4 kg\nConsignment 1234567890\nRef 012345678901234567\n123456789012345678\n811-GB - XX1 2AA 0056",
			"DPD",
		)
		self.assertEqual(
			(row["service_code"], row["weight_kg"], row["reference_2"]), ("0056", 4, "123456789012345678")
		)
