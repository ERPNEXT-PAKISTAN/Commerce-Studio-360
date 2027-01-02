from unittest import TestCase

import frappe

from commerce_studio_360.release_check import store_setup


class IntegrationSetup(TestCase):
	def setUp(self):
		self.store = frappe._dict(
			name="QA",
			marketplace="TikTok Shop",
			company="Company",
			reseller="Reseller",
			external_account_id="shop",
			currency="GBP",
		)

	def test_labels_and_unsupported_store(self):
		for label, expected in [
			("Tiktok", "TikTok Shop"),
			("Temo", "Temu"),
			("Amazon", "No direct connector"),
		]:
			self.store.marketplace = label
			self.assertIn(expected, store_setup(self.store, {}))

	def test_binding_and_private_values(self):
		config = dict(
			self.store,
			platform="tiktok shop",
			app_key="key",
			app_secret="hidden",
			access_token="token",
			shop_cipher="cipher",
		)
		for changes, expected in [
			({}, "Settings present"),
			({"company": "Other"}, "account binding"),
			({"platform": "temu"}, "platform binding"),
			({"access_token": ""}, "Incomplete"),
		]:
			status = store_setup(self.store, {"QA": config | changes})
			self.assertIn(expected, status)
			self.assertNotIn("hidden", status)
