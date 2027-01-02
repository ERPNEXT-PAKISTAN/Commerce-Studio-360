"""Read-only app checks for bench --site SITE execute commerce_studio_360.release_check.run."""

from importlib import import_module
from pathlib import Path
from shutil import which
from subprocess import SubprocessError, check_output

import frappe
from frappe.utils.scheduler import is_scheduler_inactive

from commerce_studio_360.install import LOOKUP_INDEXES


def run():
	"""Return setup gaps without exposing credentials or customer records."""
	frappe.only_for("System Manager")
	gaps = []
	for dt, fields in LOOKUP_INDEXES:
		index = frappe.db.get_index_name(list(fields))
		if not frappe.db.has_index("tab" + dt, index):
			gaps.append(f"Missing {dt} index {index}")
	for dt, fields in {
		"Item": ["ecommerce_skus"],
		"Sales Order Item": ["custom_marketplace_retail_price"],
		"Commerce Store": ["hourly_import"],
		"Commerce Claim": ["exchange_item", "recovery_status"],
		"Commerce Settings": ["hold_credit_limit", "hold_overdue"],
		"Commerce Sync Log": ["retry_of"],
		"Commerce Customer Alert": ["last_queue"],
	}.items():
		if not frappe.db.exists("DocType", dt):
			gaps.append(f"Missing DocType {dt}")
			continue
		meta = frappe.get_meta(dt)
		for field in fields:
			if not meta.has_field(field) or (
				not meta.issingle
				and meta.get_field(field).fieldtype != "Table"
				and not frappe.db.has_column(dt, field)
			):
				gaps.append(f"Missing field {dt}.{field}")
	sections = (
		"commerce-dashboard",
		"commerce-register",
		"commerce-dispatch",
		"commerce-settlements",
		"commerce-claims",
		"commerce-trends",
		"commerce-setup",
	)
	for page in sections:
		if not frappe.db.exists("Page", page):
			gaps.append(f"Missing Desk page {page}")
	for dt, key, kind in [("Workspace", "shortcuts", "type"), ("Sidebar", "items", "link_type")]:
		if not frappe.db.exists(dt, "Commerce Studio 360"):
			gaps.append(f"Missing {dt}")
			continue
		rows = frappe.get_doc(dt, "Commerce Studio 360").get(key)
		links = {row.link_to for row in rows if row.get(kind) == "Page"}
		for page in sections:
			if page not in links:
				gaps.append(f"Missing {dt} link to {page}")
	for method, freq in [
		("alerts.daily", "Daily"),
		("sync.hourly", "Hourly"),
		("shipments.hourly", "Hourly"),
	]:
		if not frappe.db.exists(
			"Scheduled Job Type", {"method": "commerce_studio_360." + method, "stopped": 0, "frequency": freq}
		):
			gaps.append(f"Missing or stopped job {method}")
	if is_scheduler_inactive(verbose=False):
		gaps.append("Scheduler inactive")
	for dt in frappe.get_all(
		"DocType", filters={"module": "Commerce Studio 360", "istable": 0}, pluck="name"
	):
		if any(
			frappe.has_permission(dt, perm, user="Guest")
			for perm in ("read", "write", "create", "delete", "export")
		):
			gaps.append(f"Review Guest access to {dt}")
	for command in ("tesseract", "pdftoppm", "pdfinfo"):
		if not which(command):
			gaps.append(f"Missing command {command}")
	if which("tesseract"):
		try:
			languages = check_output(["tesseract", "--list-langs"], text=True, timeout=10)
			if "eng" not in languages.splitlines():
				gaps.append("Missing Tesseract English language data")
		except OSError, SubprocessError:
			gaps.append("Tesseract language check failed")
	for font in ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf"):
		if not Path("/usr/share/fonts/truetype/dejavu", font).is_file():
			gaps.append(f"Missing PDF font {font}")
	for module in (
		"pdfplumber",
		"pypdf",
		"pdf2image",
		"pytesseract",
		"PIL.Image",
		"openpyxl",
		"reportlab",
		"zxingcpp",
	):
		try:
			import_module(module)
		except ImportError, OSError:
			gaps.append(f"Cannot import {module} in the bench environment")
	for asset in ("operations.js", "register.js", "performance.js", "customer_upload.js", "mail_intake.js"):
		if not Path("assets", "commerce_studio_360", "js", asset).is_file():
			gaps.append(f"Missing public asset {asset}")
	return {"checks_passed": not gaps, "findings": gaps}


def store_setup(store, connections):
	"""Report setup only. Do not call remote APIs or return private settings."""
	platform = (store.marketplace or "").strip().lower()
	keys = {
		"woocommerce": ("url", "key", "secret"),
		"tiktok shop": ("app_key", "app_secret", "shop_cipher", "access_token"),
		"temu": ("app_key", "app_secret", "access_token", "region", "unshipped_status"),
	}
	if platform not in keys:
		return {
			"tiktok": "Confirm marketplace name: TikTok Shop",
			"temo": "Confirm marketplace name: Temu",
		}.get(platform, "No direct connector. Use file import or authenticated order intake.")
	if not all([store.external_account_id, store.reseller, store.company, store.currency]):
		return "Check external account ID, reseller, company and currency."
	config = connections.get(store.name)
	if not isinstance(config, dict):
		return "Missing private store connection."
	if any(config.get(k) != store.get(k) for k in ("company", "reseller", "external_account_id")):
		return "Check private account binding."
	if platform != "woocommerce" and config.get("platform") != platform:
		return "Check private platform binding."
	if any(not str(config.get(k, "")).strip() or config.get(k) is None for k in keys[platform]):
		return "Incomplete private connection."
	if platform == "temu" and config["region"] not in ("eu", "us", "global"):
		return "Check Temu region."
	return "Settings present. Verify with an authorized shop preview."


def integrations():
	"""Optional setup inventory for the bench owner. No email or network calls."""
	import json

	frappe.only_for("System Manager")
	path = Path(frappe.get_site_path("private", "marketplaces.json"))
	config = {}
	state = "Missing"
	if path.is_file():
		state = "Restrict permissions to 0600"
		if not path.stat().st_mode & 0o077:
			try:
				data = json.loads(path.read_text())
				if isinstance(data, dict):
					config = data
					state = "Present"
				else:
					state = "Expected a JSON object"
			except ValueError, OSError:
				state = "Unreadable or invalid JSON"
	stores = frappe.get_list(
		"Commerce Store",
		filters={"enabled": 1},
		fields=["name", "marketplace", "external_account_id", "reseller", "company", "currency"],
		limit_page_length=0,
	)
	return {
		"incoming_mailboxes": frappe.db.count("Email Account", {"enable_incoming": 1}),
		"default_outgoing_mailboxes": frappe.db.count(
			"Email Account", {"enable_outgoing": 1, "default_outgoing": 1}
		),
		"enabled_customer_alerts": frappe.db.count("Commerce Customer Alert", {"enabled": 1}),
		"private_connections_file": state,
		"store_checks": {row.name: store_setup(row, config) for row in stores},
	}
