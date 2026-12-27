import unittest
from unittest.mock import patch

import frappe
from commerce_studio_360.api import _customer_order_defaults, _portal_customer, keep_customer_portal_user_on_website


class TestCommerceCustomerPortal(unittest.TestCase):
    @patch('commerce_studio_360.api.frappe.db.get_value', return_value=0)
    @patch('commerce_studio_360.api.frappe.get_all', return_value=[{'parent': 'CUSTOMER-A'}])
    def test_portal_user_resolves_to_one_linked_customer(self, get_all, get_value):
        self.assertEqual(_portal_customer('buyer@example.test'), 'CUSTOMER-A')
        self.assertEqual(get_all.call_args.kwargs['filters']['user'], 'buyer@example.test')

    @patch('commerce_studio_360.api.frappe.get_all', return_value=[])
    def test_unlinked_portal_user_is_denied(self, get_all):
        with self.assertRaises(frappe.PermissionError):
            _portal_customer('buyer@example.test')

    @patch('commerce_studio_360.api.frappe.db.get_value', return_value=0)
    @patch('commerce_studio_360.api.frappe.get_all', return_value=[{'parent': 'CUSTOMER-A'}, {'parent': 'CUSTOMER-B'}])
    def test_user_linked_to_multiple_customers_is_denied(self, get_all, get_value):
        with self.assertRaises(frappe.PermissionError):
            _portal_customer('buyer@example.test')

    @patch('commerce_studio_360.api.frappe.get_all', return_value=[
        frappe._dict(name='AMAZON', company='COMPANY', warehouse='WAREHOUSE', marketplace='Amazon')
    ])
    def test_customer_defaults_do_not_force_wrong_marketplace_store(self, get_all):
        defaults = _customer_order_defaults('CUSTOMER-A', 'Temu')
        self.assertEqual(defaults, {'customer': 'CUSTOMER-A', 'company': 'COMPANY', 'warehouse': 'WAREHOUSE'})
        self.assertEqual(get_all.call_args.kwargs['filters'], {'reseller': 'CUSTOMER-A', 'enabled': 1})

    @patch('commerce_studio_360.api.frappe.get_all', return_value=[
        frappe._dict(name='TEMU', company='COMPANY', warehouse='WAREHOUSE', marketplace='Temu'),
        frappe._dict(name='AMAZON', company='COMPANY', warehouse='WAREHOUSE', marketplace='Amazon'),
    ])
    def test_customer_matching_store_is_derived_from_marketplace(self, get_all):
        defaults = _customer_order_defaults('CUSTOMER-A', 'Temu')
        self.assertEqual(defaults['store'], 'TEMU')
        self.assertEqual(defaults['customer'], 'CUSTOMER-A')

    @patch('commerce_studio_360.api.frappe.clear_cache')
    @patch('commerce_studio_360.api.frappe.db.set_value')
    @patch('commerce_studio_360.api.frappe.db.exists', return_value=True)
    def test_portal_only_customer_user_is_kept_off_desk(self, exists, set_value, clear_cache):
        user = frappe._dict(name='buyer@example.test', user_type='System User', roles=[frappe._dict(role='Customer')])
        keep_customer_portal_user_on_website(user)
        set_value.assert_called_once_with('User', user.name, 'user_type', 'Website User', update_modified=False)
        clear_cache.assert_called_once_with(user=user.name)

    @patch('commerce_studio_360.api.frappe.db.set_value')
    @patch('commerce_studio_360.api.frappe.db.exists', return_value=True)
    def test_internal_customer_user_with_other_roles_is_unchanged(self, exists, set_value):
        user = frappe._dict(name='staff@example.test', user_type='System User',
                            roles=[frappe._dict(role='Customer'), frappe._dict(role='Sales Manager')])
        keep_customer_portal_user_on_website(user)
        set_value.assert_not_called()
