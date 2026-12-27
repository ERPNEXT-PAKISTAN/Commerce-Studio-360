"""Operator updates and opt-in, read-only AfterShip polling."""

from collections import defaultdict

import frappe
import httpx
from frappe.utils import now_datetime

from commerce_studio_360.readiness import guard, tracking_key

TAGS = {
	"Pending": "Pending",
	"InfoReceived": "Label received",
	"InTransit": "In transit",
	"OutForDelivery": "Out for delivery",
	"AttemptFail": "Failed delivery",
	"AvailableForPickup": "Awaiting collection",
	"Delivered": "Delivered",
	"Exception": "Exception",
	"Expired": "Expired",
}
STATES = set(TAGS.values()) | {"Delayed", "Returned", "Returning"}


def state(item):
	message = (item.get("subtag_message") or "").lower()
	if "returned to sender" in message:
		return "Returned"
	if "returning to sender" in message:
		return "Returning"
	if "delay" in message and item.get("tag") != "Delivered":
		return "Delayed"
	return TAGS.get(item.get("tag"))


def save(doc, status, note, source):
	if status not in STATES:
		frappe.throw("Unknown shipment status")
	now = now_datetime()
	values = dict(shipment_status=status, shipment_updated=now, shipment_source=source, shipment_note=note)
	if source == "AfterShip":
		values["shipment_checked"] = now
	doc.db_set(values)
	doc.add_comment("Comment", frappe.utils.escape_html(f"{source} · {status} · {note}"))


@frappe.whitelist(methods=["POST"])
def update(name: str, modified: str, status: str, note: str):
	doc = frappe.get_doc("Commerce Order", name, for_update=True)
	doc.check_permission("write")
	guard(doc, modified)
	if not doc.tracking_number or not doc.sales_order or not note.strip() or len(note) > 500:
		frappe.throw("A tracking number, linked Sales Order and a note of up to 500 characters are required.")
	so = frappe.get_doc("Sales Order", doc.sales_order)
	so.check_permission("read")
	if so.docstatus != 1 or so.customer != doc.customer or not doc.printed_on:
		frappe.throw("Check the submitted Sales Order and confirm courier printing first.")
	save(doc, status, note.strip(), "Manual")


def fetch(numbers, key):
	try:
		response = httpx.get(
			"https://api.aftership.com/tracking/2026-07/trackings",
			params=dict(tracking_numbers=",".join(numbers), limit=50),
			headers={"as-api-key": key},
			timeout=15,
			follow_redirects=False,
		)
		response.raise_for_status()
		data = response.json()["data"]
		if data.get("pagination", {}).get("next_cursor"):
			raise ValueError
		if not isinstance(data["trackings"], list):
			raise ValueError
		return data["trackings"]
	except httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError:
		raise RuntimeError("AfterShip lookup failed. Check account access and API limits.") from None


def hourly():
	if not frappe.db.get_single_value("Commerce Settings", "tracking_enabled"):
		return
	key = frappe.conf.get("commerce_aftership_key")
	slugs = frappe.conf.get("commerce_aftership_carriers")
	if not key or not isinstance(slugs, dict) or not slugs:
		frappe.throw("Configure AfterShip credentials and courier slugs first.")
	import re

	rows = frappe.get_all(
		"Commerce Order",
		filters={
			"handed_over_on": ["is", "set"],
			"carrier": ["in", list(slugs)],
			"status": ["!=", "Rejected"],
		},
		fields=["name", "carrier", "tracking_number", "shipment_status", "modified"],
		order_by="shipment_checked asc, name asc",
	)
	pending = [
		r
		for r in rows
		if r.shipment_status not in ("Delivered", "Returned", "Expired")
		and re.fullmatch(r"[A-Za-z0-9 -]{6,48}", r.tracking_number or "")
	][:50]
	if not pending:
		return
	matches = defaultdict(list)
	for record in fetch([r.tracking_number for r in pending], key):
		matches[(record.get("slug"), tracking_key(record.get("tracking_number")))].append(record)
	for row in sorted(pending, key=lambda x: x.name):
		doc = frappe.get_doc("Commerce Order", row.name, for_update=True)
		if doc.modified != row.modified:
			continue
		found = matches[(slugs[row.carrier], tracking_key(row.tracking_number))]
		status = state(found[0]) if len(found) == 1 else None
		if status and status != row.shipment_status:
			save(doc, status, str(found[0].get("subtag_message") or status)[:500], "AfterShip")
		else:
			frappe.db.set_value(
				doc.doctype, doc.name, "shipment_checked", now_datetime(), update_modified=False
			)


@frappe.whitelist()
def manifest(names: str | list):
	from commerce_studio_360.readiness import collisions

	names = frappe.parse_json(names)
	if (
		not isinstance(names, list)
		or not 1 <= len(names) <= 200
		or not all(isinstance(n, str) and n for n in names)
	):
		frappe.throw("Choose 1 to 200 shipments")
	docs = []
	for name in dict.fromkeys(names):
		doc = frappe.get_doc("Commerce Order", name)
		doc.check_permission("read")
		docs.append(doc)
	duplicates = collisions(docs)
	grouped = defaultdict(list)
	for doc in docs:
		if doc.name in duplicates or not doc.carrier or not tracking_key(doc.tracking_number):
			frappe.throw(f"Check the courier and unique tracking number on {doc.name}")
		if not doc.sales_order or not doc.printed_on or not doc.packed_on or doc.status == "Rejected":
			frappe.throw(f"Submit the Sales Order, confirm printing and verify packing for {doc.name}")
		so = frappe.get_doc("Sales Order", doc.sales_order)
		so.check_permission("read")
		if (
			so.docstatus != 1
			or so.customer != doc.customer
			or so.company != doc.company
			or so.status in ("Closed", "On Hold")
			or so.per_delivered < 100
		):
			frappe.throw(f"Check the submitted Sales Order and complete delivery for {doc.name}")
		grouped[(doc.company, doc.carrier)].append(
			dict(
				order=doc.name,
				tracking=doc.tracking_number,
				service=doc.shipping_service,
				customer=doc.customer,
				sales=doc.sales_order,
				weight=doc.weight_kg,
				handed=doc.handed_over_on,
			)
		)
	return [dict(company=k[0], carrier=k[1], rows=v) for k, v in sorted(grouped.items())]
