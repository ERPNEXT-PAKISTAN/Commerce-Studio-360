"""Read one merchant-authorized order. Never accept a remote URL or credentials from Desk."""

import hashlib
import hmac
import re
import time
from decimal import Decimal, InvalidOperation

import frappe
import requests

from commerce_studio_360.connectors import connection, stage_rows


def require(value):
	if not value:
		raise ValueError("Review the marketplace response")


def signed(values, secret, path=""):
	body = path + "".join(k + str(values[k]) for k in sorted(values))
	data = (secret + body + secret).encode()
	if path:
		return hmac.digest(secret.encode(), data, "sha256").hex()
	return hashlib.md5(data, usedforsecurity=False).hexdigest().upper()


def tiktok(cfg, ref, currency):
	path = "/order/202309/orders"
	query = dict(app_key=cfg["app_key"], timestamp=int(time.time()), shop_cipher=cfg["shop_cipher"], ids=ref)
	query["sign"] = signed(query, cfg["app_secret"], path)
	resp = requests.get(
		"https://open-api.tiktokglobalshop.com" + path,
		params=query,
		headers={"x-tts-access-token": cfg["access_token"], "Content-Type": "application/json"},
		timeout=(5, 20),
		allow_redirects=False,
	)
	require(resp.status_code == 200)
	data = resp.json()
	require(data["code"] == 0)
	(order,) = data["data"]["orders"]
	require(
		str(order["id"]) == ref
		and order["status"] == "AWAITING_SHIPMENT"
		and order["payment"]["currency"] == currency
	)
	address = order.get("recipient_address") or {}
	items = []
	seen = set()
	for line in order["line_items"]:
		require(
			line["id"]
			and line["id"] not in seen
			and not line.get("combined_listing_skus")
			and not line.get("cancel_reason")
		)
		seen.add(line["id"])
		price = Decimal(str(line["sale_price"]))
		require(price.is_finite() and 0 <= price <= 10**12)
		require(line.get("currency", currency) == currency and line.get("seller_sku"))
		items.append(
			dict(
				product_name=line["product_name"],
				seller_sku=line["seller_sku"],
				variant=line.get("sku_name"),
				qty=1,
				marketplace_retail_price=str(price),
			)
		)
	return dict(
		remote_id=ref,
		external_order_id=ref,
		items=items,
		recipient_name=address.get("name"),
		shipping_address=address.get("full_address"),
		postcode=address.get("postal_code"),
		country_code=address.get("region_code") or "",
	)


def temu(cfg, ref, currency):
	region = cfg["region"]
	require(region in ("eu", "us", "global"))
	payload = dict(
		type="bg.order.detail.v2.get",
		app_key=cfg["app_key"],
		access_token=cfg["access_token"],
		timestamp=str(int(time.time())),
		data_type="JSON",
		parentOrderSn=ref,
	)
	payload["sign"] = signed(payload, cfg["app_secret"])
	resp = requests.post(
		f"https://openapi-b-{region}.temu.com/openapi/router",
		json=payload,
		timeout=(5, 20),
		allow_redirects=False,
	)
	require(resp.status_code == 200)
	data = resp.json()
	require(data["success"] is True)
	result = data["result"]
	parent = result["parentOrderMap"]
	require(
		parent["parentOrderSn"] == ref and str(parent["parentOrderStatus"]) == str(cfg["unshipped_status"])
	)
	items = []
	seen = set()
	for line in result["orderList"]:
		require(
			line["orderSn"]
			and line["orderSn"] not in seen
			and str(line["orderStatus"]) == str(cfg["unshipped_status"])
		)
		seen.add(line["orderSn"])
		qty = int(str(line["quantity"]))
		require(0 < qty <= 1000000 and line["skuId"] and len(line.get("productList") or []) <= 1)
		items.append(
			dict(
				product_name=line["goodsName"],
				variant=line.get("spec"),
				external_sku=str(line["skuId"]),
				qty=qty,
			)
		)
	return dict(external_order_id=ref, remote_id=ref, items=items, country_code="")


@frappe.whitelist(methods=["POST"])
def fetch(store: str, reference: str, confirm: str = ""):
	frappe.only_for("System Manager")
	doc = frappe.get_doc("Commerce Store", store)
	doc.check_permission("write")
	ref = reference.strip()
	platform = doc.marketplace.strip().lower()
	adapter = {"tiktok shop": tiktok, "temu": temu}.get(platform)
	if not (
		doc.enabled
		and doc.external_account_id
		and doc.currency
		and doc.company
		and doc.reseller
		and adapter
		and re.fullmatch(r"[A-Za-z0-9_-]{1,80}", ref)
	):
		frappe.throw("Check the reference and enabled TikTok Shop or Temu store settings.")
	cfg = connection(doc)
	if cfg.get("platform") != platform:
		frappe.throw("Check the platform binding in the private connection file.")
	try:
		row = adapter(cfg, ref, doc.currency)
		require(1 <= len(row["items"]) <= 200)
	except ValueError, KeyError, TypeError, AttributeError, InvalidOperation, requests.RequestException:
		frappe.throw(
			"Order held. Check authorization, region, unshipped status, currency and product identifiers."
		)
	result = stage_rows(doc, [row], 1, confirm)
	result["items"] = row["items"]
	return result
