"""Read-only marketplace pulls. Nothing here submits an ERPNext transaction."""

import hashlib
import json
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import urlsplit

import frappe
import requests

from commerce_studio_360.identity import order_identity


def normalize_woo(raw, currency):
	reference = str(raw.get("number") or "").strip()
	if not reference or raw.get("currency") != currency or raw.get("status") != "processing":
		raise ValueError("Check reference, currency and processing status")
	shipping = raw.get("shipping") or {}
	lines = []
	for line in raw.get("line_items") or []:
		try:
			qty = int(str(line["quantity"]))
			price = Decimal(str(line["price"]))
			if not 0 < qty <= 1000000 or not price.is_finite() or not 0 <= price <= 10**12:
				raise ValueError
		except KeyError, ValueError, InvalidOperation:
			raise ValueError("Invalid quantity or price") from None
		lines.append(
			dict(
				product_name=line.get("name"),
				external_sku=line.get("sku"),
				qty=qty,
				marketplace_retail_price=str(price),
			)
		)
	if not 1 <= len(lines) <= 200:
		raise ValueError("Expected 1 to 200 lines")

	def join(*keys):
		return " ".join(str(shipping[k]) for k in keys if shipping.get(k))

	return dict(
		external_order_id=reference,
		items=lines,
		recipient_name=join("first_name", "last_name"),
		shipping_address=join("address_1", "address_2"),
		city=shipping.get("city"),
		postcode=shipping.get("postcode"),
		country_code=shipping.get("country"),
		order_date=date.fromisoformat(raw["date_created"][:10]).isoformat(),
		remote_id=raw["id"],
	)


def woo(config, start, end, page, currency):
	url = config["url"].rstrip("/")
	parsed = urlsplit(url)
	if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.query or parsed.fragment:
		frappe.throw("Configure an HTTPS store URL")
	params = dict(
		after=start + "T00:00:00",
		before=end + "T00:00:00",
		page=page,
		per_page=25,
		status="processing",
		orderby="id",
		order="asc",
	)
	try:
		with requests.get(
			url + "/wp-json/wc/v3/orders",
			params=params,
			auth=(config["key"], config["secret"]),
			allow_redirects=False,
			timeout=(5, 20),
		) as response:
			if response.status_code == 429:
				frappe.throw("WooCommerce rate limit reached. Wait before retrying.")
			if response.status_code != 200:
				frappe.throw(f"WooCommerce returned HTTP {response.status_code}")
			payload = response.json()
			pages = int(response.headers.get("X-WP-TotalPages", 1))
	except requests.RequestException, ValueError:
		frappe.throw("Could not read WooCommerce orders. Check the connection and credentials.")
	if not isinstance(payload, list) or len(payload) > 25:
		frappe.throw("Unexpected order response")
	try:
		return [normalize_woo(row, currency) for row in payload], pages
	except KeyError, TypeError, ValueError, AttributeError:
		frappe.throw("Page held. Check shipping data, currency, date, status, quantities and prices.")


REGISTRY = {"woocommerce": woo}


@frappe.whitelist(methods=["POST"])
def pull(store: str, start: str, end: str, page: int = 1, confirm: str = ""):
	frappe.only_for("System Manager")
	doc = frappe.get_doc("Commerce Store", store)
	doc.check_permission("write")
	adapter = REGISTRY.get(doc.marketplace.strip().lower())
	if (
		not adapter
		or not doc.external_account_id
		or not doc.enabled
		or not doc.currency
		or not doc.reseller
		or not doc.company
	):
		frappe.throw(
			"Choose an enabled WooCommerce store with External Store Account ID, Customer, Company and Currency"
		)
	config = connection(doc)
	first, last = date.fromisoformat(start), date.fromisoformat(end)
	if not 0 <= (last - first).days < 31 or page < 1:
		frappe.throw("Choose 1 to 31 days and a positive page number")
	rows, pages = adapter(
		config, first.isoformat(), (last + timedelta(days=1)).isoformat(), page, doc.currency
	)
	return stage_rows(doc, rows, pages, confirm)


def connection(doc):
	store = doc.name
	path = Path(frappe.get_site_path("private", "marketplaces.json"))
	if not path.is_file() or path.stat().st_mode & 0o077:
		frappe.throw("Configure private/marketplaces.json with owner-only access first")
	config = json.loads(path.read_text()).get(store)
	if not config or any(config.get(k) != doc.get(k) for k in ("company", "reseller", "external_account_id")):
		frappe.throw("Connection missing or account binding changed")
	return config


def stage_rows(doc, rows, pages, confirm):
	store = doc.name
	fingerprint = hashlib.sha256(frappe.as_json([store, doc.modified, rows]).encode()).hexdigest()
	if confirm and fingerprint != confirm:
		frappe.throw("Orders changed. Preview again before staging.")
	results = []
	seen = set()
	for row in rows:
		ref = row["external_order_id"]
		if ref in seen:
			frappe.throw("Repeated reference on this page. Check the source.")
		seen.add(ref)
		key = order_identity(doc.company, doc.reseller, doc.marketplace, ref)
		existing = frappe.db.get_value("Commerce Order", {"identity_key": key}, "name")
		status = "Existing reference" if existing else "New"
		if confirm and not existing:
			code = row.pop("country_code")
			country = frappe.db.get_value("Country", {"code": code}, "name") if code else None
			if code and not country:
				frappe.throw("Country code missing from ERPNext. Check Country setup.")
			remote = row.pop("remote_id")
			order = frappe.get_doc(
				dict(
					row,
					doctype="Commerce Order",
					customer=doc.reseller,
					company=doc.company,
					store=doc.name,
					marketplace=doc.marketplace,
					warehouse=doc.warehouse,
					country=country,
					extraction_json=frappe.as_json(
						dict(source=doc.marketplace, remote_id=remote, currency=doc.currency)
					),
				)
			)
			order.insert()
			status = order.name
		results.append(dict(reference=ref, units=sum(i["qty"] for i in row["items"]), status=status))
	return dict(rows=results, pages=pages, token=fingerprint)
