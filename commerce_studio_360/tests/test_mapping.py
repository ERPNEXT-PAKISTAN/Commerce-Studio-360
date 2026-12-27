import unittest
from unittest.mock import patch

from commerce_studio_360.api import _approved_item


class TestItemEcommerceAliases(unittest.TestCase):
    @patch('commerce_studio_360.api.frappe.db.get_value', return_value=0)
    @patch('commerce_studio_360.api.frappe.get_all')
    def test_exact_customer_alias_resolves_owning_item(self, lookup, get_value):
        lookup.side_effect = lambda doctype, **kwargs: ([{
            'parent': 'ITEM-001', 'store': 'SHOP-A', 'marketplace': 'Temu',
            'external_sku': 'SELLER-123', 'seller_sku': None, 'barcode': None,
            'marketplace_product_id': 'P-1', 'platform_variant_id': 'V-1',
        }] if doctype == 'Item Ecommerce SKU' else [])
        self.assertEqual(_approved_item('CUSTOMER-A', {'external_sku': 'SELLER-123'}, 'SHOP-A', 'Temu'), 'ITEM-001')

    @patch('commerce_studio_360.api.frappe.db.get_value', return_value=0)
    @patch('commerce_studio_360.api.frappe.get_all')
    def test_duplicate_customer_alias_is_held(self, lookup, get_value):
        lookup.side_effect = lambda doctype, **kwargs: ([
            {'parent': 'ITEM-A', 'store': 'SHOP-A', 'marketplace': 'Temu', 'external_sku': 'DUP', 'seller_sku': None, 'barcode': None, 'marketplace_product_id': None, 'platform_variant_id': None},
            {'parent': 'ITEM-B', 'store': 'SHOP-A', 'marketplace': 'Temu', 'external_sku': 'DUP', 'seller_sku': None, 'barcode': None, 'marketplace_product_id': None, 'platform_variant_id': None},
        ] if doctype == 'Item Ecommerce SKU' else [])
        self.assertIsNone(_approved_item('CUSTOMER-A', {'external_sku': 'DUP'}, 'SHOP-A', 'Temu'))

    @patch('commerce_studio_360.api.frappe.db.get_value', return_value=0)
    @patch('commerce_studio_360.api.frappe.get_all')
    def test_native_item_barcode_still_resolves(self, lookup, get_value):
        lookup.side_effect = lambda doctype, **kwargs: ['ITEM-001'] if doctype == 'Item Barcode' else []
        self.assertEqual(_approved_item('CUSTOMER-A', {'barcode': 'BC-1'}), 'ITEM-001')
