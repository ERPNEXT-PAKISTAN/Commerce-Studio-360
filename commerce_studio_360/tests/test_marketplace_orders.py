import unittest
from unittest.mock import MagicMock, patch

import frappe

from commerce_studio_360 import marketplace_orders as channel
from commerce_studio_360 import woo_publish as woo


class TestChannels(unittest.TestCase):
	def setUp(self):
		self.cfg = dict(
			app_key="test",
			app_secret="sample",
			shop_cipher="shop",
			region="eu",
			access_token="dummy",
			unshipped_status=2,
		)

	@patch.object(channel.requests, "get")
	def test_tiktok(self, get):
		order = dict(
			id="001",
			payment={"currency": "GBP"},
			status="AWAITING_SHIPMENT",
			line_items=[
				dict(id=n, product_name="Test", seller_sku="01", sale_price="3.00") for n in ["l1", "l2"]
			],
		)
		get.return_value.status_code = 200
		get.return_value.json.return_value = dict(code=0, data=dict(orders=[order]))
		row = channel.tiktok(self.cfg, "001", "GBP")
		self.assertEqual(sum(i["qty"] for i in row["items"]), 2)
		self.assertNotIn("access_token", get.call_args.kwargs["params"])
		self.assertFalse(get.call_args.kwargs["allow_redirects"])
		order["status"] = "CANCELLED"
		with self.assertRaises(ValueError):
			channel.tiktok(self.cfg, "001", "GBP")

	@patch.object(channel.requests, "post")
	def test_temu(self, post):
		post.return_value.status_code = 200
		line = dict(orderSn="sub", orderStatus=2, skuId=765, goodsName="Sample", quantity=3)
		post.return_value.json.return_value = dict(
			success=True,
			result=dict(parentOrderMap=dict(parentOrderSn="PO-100", parentOrderStatus=2), orderList=[line]),
		)
		row = channel.temu(self.cfg, "PO-100", "GBP")
		self.assertEqual(row["items"][0]["qty"], 3)
		self.assertEqual(post.call_args.kwargs["json"]["type"], "bg.order.detail.v2.get")
		with self.assertRaises(ValueError):
			channel.temu(self.cfg, "PO-101", "GBP")
		line["quantity"] = -1
		with self.assertRaises(ValueError):
			channel.temu(self.cfg, "PO-100", "GBP")

	@patch.object(woo, "remote")
	@patch.object(woo, "product")
	@patch.object(woo, "connection")
	@patch.object(woo, "frappe")
	def test_guarded_publish(self, f, connection, product, remote):
		doc = f.get_doc.return_value
		doc.marketplace = "WooCommerce"
		doc.name = "STORE"
		f.throw.side_effect = ValueError
		data = dict(id=3, stock_quantity=2)
		product.return_value = ("products/3", data, {"stock_quantity": 4}, "ITEM")
		cfg = dict(
			platform="woocommerce", url="https://example.invalid", write_key="sample", write_secret="sample"
		)
		connection.return_value = cfg

		def run(token=""):
			return woo.publish("STORE", "stock", "001", token)

		token = run()["token"]
		with self.assertRaises(ValueError):
			run(token)
		cfg["allow_stock"] = True
		data["stock_quantity"] = 1
		with self.assertRaises(ValueError):
			run(token)
		remote.assert_not_called()
		remote.return_value = dict(id=3, stock_quantity=4)
		run(run()["token"])
		remote.assert_called_once_with(cfg, "products/3", {"stock_quantity": 4})

	@patch.object(woo, "remote")
	@patch.object(woo, "frappe")
	def test_product(self, f, remote):
		store = frappe._dict(
			name="S", company="Company", currency="GBP", warehouse="W", price_list="Wholesale"
		)
		f.throw.side_effect = ValueError
		f.get_all.return_value = [frappe._dict(parent="SKU", external_sku="001", marketplace_product_id="4")]
		item = MagicMock(disabled=0, is_sales_item=1, is_stock_item=1, has_variants=0, stock_uom="Each")
		item.name = "SKU"
		wh = MagicMock(company="Company", disabled=0, is_group=0)
		f.get_doc.side_effect = [item, wh, item, MagicMock(currency="GBP")]
		f.db.get_value.return_value = frappe._dict(actual_qty=15, reserved_qty=5, reserved_stock=3)
		remote.return_value = dict(sku="001", id=4, type="simple", manage_stock=True)
		self.assertEqual(woo.product(store, {}, "001", "stock")[2], dict(stock_quantity=10))
		f.get_list.return_value = [frappe._dict(uom="Each", currency="GBP", price_list_rate=25)]
		self.assertEqual(
			woo.product(store, dict(retail_price_list="Retail", currency="GBP"), "001", "price")[2],
			dict(regular_price="25"),
		)

	@patch.object(woo, "remote")
	@patch.object(woo, "frappe")
	def test_fulfillment(self, f, remote):
		store = frappe._dict(name="S", company="C", reseller="R", currency="GBP")
		o = MagicMock(
			store="S",
			company="C",
			customer="R",
			identity_verified=1,
			status="Draft Created",
			handed_over_on="today",
			shipment_status="Delivered",
			sales_order="SO",
			extraction_json='{"remote_id":4,"source":"WooCommerce"}',
			external_order_id="123",
		)
		so = MagicMock(docstatus=1, per_delivered=100, customer="R", company="C")
		f.get_doc.side_effect = [o, so, o]
		f.db.exists.return_value = False
		f.throw.side_effect = ValueError
		remote.return_value = dict(id=4, number="123", status="processing", currency="GBP")
		self.assertEqual(woo.fulfillment(store, {}, "O")[2], {"status": "completed"})
		o.shipment_status = "In transit"
		with self.assertRaises(ValueError):
			woo.fulfillment(store, {}, "O")
