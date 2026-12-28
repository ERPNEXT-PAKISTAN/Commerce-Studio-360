"""Explicit per-record WooCommerce changes. No scheduler or automatic write retries."""

import hashlib
import json
import re
from decimal import Decimal
from urllib.parse import urlsplit

import frappe
import requests
from frappe.utils import today

from commerce_studio_360.connectors import connection


def check(ok, message):
	if not ok:
		frappe.throw(message)


def remote(cfg, path, changes=None):
	url = cfg["url"].rstrip("/")
	host = urlsplit(url)
	check(
		host.scheme == "https" and host.hostname and not (host.username or host.query or host.fragment),
		"Check the HTTPS shop URL.",
	)
	write = changes is not None
	try:
		r = requests.request(
			"PUT" if write else "GET",
			url + "/wp-json/wc/v3/" + path,
			auth=(cfg["write_key"], cfg["write_secret"]) if write else (cfg["key"], cfg["secret"]),
			json=changes,
			timeout=(5, 20),
			allow_redirects=False,
		)
		if r.status_code == 200 and isinstance(data := r.json(), dict):
			return data
	except requests.RequestException, ValueError:
		pass
	frappe.throw(
		"Check the shop directly before retrying. The update could not be verified."
		if write
		else "WooCommerce read failed. Check the connection and permissions."
	)


def product(store, cfg, sku, action):
	aliases = frappe.get_all(
		"Item Ecommerce SKU",
		filters=dict(
			store=store.name, customer=store.reseller, external_sku=sku, enabled=1, parenttype="Item"
		),
		fields=["parent", "external_sku", "marketplace_product_id", "platform_variant_id", "marketplace"],
	)
	check(len(aliases) == 1, "Choose one unique store-specific external SKU under Item → Ecommerce.")
	link = aliases[0]
	check(
		link.external_sku == sku
		and (link.marketplace or "woocommerce").lower() == "woocommerce"
		and not link.platform_variant_id,
		"Check the SKU and marketplace. Variants require manual review.",
	)
	check(
		re.fullmatch("[1-9][0-9]*", link.marketplace_product_id or ""),
		"Enter a numeric marketplace product ID on Item.",
	)
	item = frappe.get_doc("Item", link.parent)
	item.check_permission("read")
	check(not item.disabled and item.is_sales_item and not item.has_variants, "Check the active sales item.")
	path = "products/" + link.marketplace_product_id
	data = remote(cfg, path)
	check(
		str(data.get("id")) == link.marketplace_product_id
		and data.get("sku") == sku
		and data.get("type") == "simple",
		"Shop product ID, SKU or type differs.",
	)
	if action == "stock":
		check(
			item.is_stock_item and store.warehouse and data.get("manage_stock") is True,
			"Choose a stock item, warehouse and stock-managed product.",
		)
		wh = frappe.get_doc("Warehouse", store.warehouse)
		wh.check_permission("read")
		check(
			wh.company == store.company and not wh.disabled and not wh.is_group, "Check the store warehouse."
		)
		frappe.has_permission("Bin", "read", throw=True)
		row = frappe.db.get_value(
			"Bin",
			dict(warehouse=wh.name, item_code=item.name),
			["actual_qty", "reserved_qty", "reserved_stock"],
			as_dict=True,
		)
		check(row, "Review missing warehouse balance.")
		available = max(0, row.actual_qty - max(0, row.reserved_qty or 0, row.reserved_stock or 0))
		check(int(available) == available, "Review fractional stock manually.")
		changes = {"stock_quantity": int(available)}
	else:
		price_list = cfg.get("retail_price_list")
		check(
			price_list and price_list != store.price_list,
			"Configure a dedicated retail price list separate from the reseller price list.",
		)
		pl = frappe.get_doc("Price List", price_list)
		pl.check_permission("read")
		check(
			pl.enabled and pl.selling and pl.currency == store.currency == cfg.get("currency"),
			"Check the retail currency and selling price list.",
		)
		prices = frappe.get_list(
			"Item Price",
			filters=dict(item_code=item.name, price_list=price_list, selling=1),
			fields=[
				"customer",
				"uom",
				"valid_from",
				"valid_upto",
				"price_list_rate",
				"batch_no",
				"packing_unit",
				"currency",
			],
			limit_page_length=0,
		)
		rates = [
			Decimal(str(r.price_list_rate))
			for r in prices
			if not r.customer
			and not r.batch_no
			and r.uom == item.stock_uom
			and r.currency == store.currency
			and (r.packing_unit or 1) == 1
			and (not r.valid_from or str(r.valid_from) <= today())
			and (not r.valid_upto or str(r.valid_upto) >= today())
		]
		check(
			len(rates) == 1 and rates[0] > 0 and not data.get("sale_price"),
			"Check for one valid positive retail price and no active or scheduled sale.",
		)
		changes = {"regular_price": format(rates[0], "f")}
	return path, data, changes, item.name


def fulfillment(store, cfg, name):
	order = frappe.get_doc("Commerce Order", name)
	order.check_permission("read")
	check(
		order.store == store.name
		and order.customer == store.reseller
		and order.company == store.company
		and order.identity_verified
		and order.status != "Rejected"
		and order.handed_over_on
		and order.shipment_status == "Delivered"
		and order.sales_order,
		"Select a verified, handed-over and delivered order for this shop.",
	)
	so = frappe.get_doc("Sales Order", order.sales_order)
	so.check_permission("read")
	check(
		so.docstatus == 1
		and so.per_delivered >= 100
		and so.customer == order.customer
		and so.company == order.company,
		"Check the submitted Sales Order and delivery.",
	)
	check(
		not frappe.db.exists("Commerce Claim", {"commerce_order": name, "status": ["!=", "Rejected"]}),
		"Review the claim before completing this order manually.",
	)
	meta = json.loads(order.extraction_json or "{}")
	remote_id = str(meta.get("remote_id", ""))
	check(
		str(meta.get("source", "")).lower() == "woocommerce" and re.fullmatch("[1-9][0-9]*", remote_id),
		"Use an order imported from WooCommerce.",
	)
	path = "orders/" + remote_id
	data = remote(cfg, path)
	check(
		str(data.get("id")) == remote_id
		and str(data.get("number")) == order.external_order_id
		and data.get("status") == "processing"
		and not data.get("refunds")
		and data.get("currency") == store.currency,
		"Check the remote order reference, currency, status and refunds.",
	)
	return path, data, {"status": "completed"}, name


@frappe.whitelist(methods=["POST"])
def publish(store: str, action: str, reference: str, confirm: str = ""):
	frappe.only_for("System Manager")
	doc = frappe.get_doc("Commerce Store", store)
	doc.check_permission("write")
	check(
		doc.enabled
		and doc.marketplace.strip().lower() == "woocommerce"
		and doc.external_account_id
		and doc.currency
		and doc.reseller
		and doc.company,
		"Check the enabled WooCommerce store.",
	)
	cfg = connection(doc)
	check(
		action in ("stock", "price", "fulfillment") and cfg.get("platform") == "woocommerce",
		"Check platform and action.",
	)
	path, data, changes, source = (fulfillment if action == "fulfillment" else product)(
		doc, cfg, reference.strip(), action
	)
	field, value = next(iter(changes.items()))
	current = data.get(field)
	token = hashlib.sha256(
		json.dumps(
			[
				doc.name,
				str(doc.modified),
				cfg["url"],
				source,
				reference,
				path,
				data.get("date_modified_gmt"),
				current,
				changes,
			]
		).encode()
	).hexdigest()
	allowed = cfg.get("allow_" + action) is True and bool(cfg.get("write_key") and cfg.get("write_secret"))
	if confirm:
		check(allowed and confirm == token, "Publishing disabled or values changed. Preview again.")
		check(str(current) != str(value), "Shop value already matches.")
		result = remote(cfg, path, changes)
		check(
			result.get("id") == data["id"] and str(result.get(field)) == str(value),
			"Verify the result in WooCommerce before retrying.",
		)
		doc.add_comment(
			"Comment",
			frappe.utils.escape_html(f"WooCommerce {path} · {source} · {field} {current} → {value}"),
		)
	return dict(
		source=source, path=path, field=field, current=current, value=value, token=token, allowed=allowed
	)
