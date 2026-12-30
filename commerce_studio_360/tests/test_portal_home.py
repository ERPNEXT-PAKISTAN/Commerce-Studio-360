from unittest import TestCase
from unittest.mock import patch

from commerce_studio_360.portal_home import CustomerHome


class TestCustomerHome(TestCase):
	@patch("commerce_studio_360.portal_home.frappe")
	def test_preserves_other_routes_and_standard_portal(self, site):
		site.form_dict = {}
		site.session.user = "Guest"
		self.assertFalse(CustomerHome("portal").can_render())
		site.session.user = "customer@example.invalid"
		self.assertFalse(CustomerHome("login").can_render())
		for key in ("doctype", "web_form_name", "standard"):
			site.form_dict = {key: "1"}
			self.assertFalse(CustomerHome("portal").can_render())
		site.get_all.assert_not_called()

	@patch("commerce_studio_360.portal_home.frappe")
	def test_requires_one_active_customer(self, site):
		site.form_dict = {}
		site.session.user = "customer@example.invalid"
		for links, enabled, expected in [
			([], True, False),
			(["a", "b"], True, False),
			(["a"], False, False),
			(["a"], True, True),
		]:
			site.get_all.return_value = links
			site.db.exists.return_value = enabled
			self.assertEqual(CustomerHome("portal").can_render(), expected)
