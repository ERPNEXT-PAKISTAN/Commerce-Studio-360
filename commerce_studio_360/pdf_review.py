"""Finish PDF review asynchronously, with results scoped to the requesting user."""

import re

import frappe

from commerce_studio_360.pdf_queue import checked, load, store
from commerce_studio_360.submissions import get, private_file


@frappe.whitelist(methods=["POST"])
def start(action: str, receipt: str = "", file_url: str = "", defaults: str = "{}", corrections: str = "{}"):
	if action not in ("extract", "submit"):
		frappe.throw("Invalid PDF action")
	if receipt:
		d = get(receipt)
		f, _ = private_file(d)
		file_url = f.file_url
	checked(file_url, bool(receipt))
	token = frappe.generate_hash(length=32)
	store("pdf-review-" + token, dict(state="Queued"))
	frappe.enqueue(
		"commerce_studio_360.pdf_review.finish",
		queue="long",
		timeout=3600,
		enqueue_after_commit=True,
		token=token,
		action=action,
		receipt=receipt,
		file_url=file_url,
		defaults=defaults,
		corrections=corrections,
	)
	return token


def finish(token, action, receipt, file_url, defaults, corrections):
	from commerce_studio_360.api import analyze_file, stage_file
	from commerce_studio_360.submissions import process

	key = "pdf-review-" + token
	try:
		if receipt:
			result = process(receipt, action, corrections)
		elif action == "extract":
			result = analyze_file(file_url, defaults=defaults)
		else:
			result = stage_file(file_url, defaults=defaults, corrections=corrections)
		frappe.db.after_commit.add(lambda: store(key, dict(state="Ready", result=result)))
	except Exception:
		store(key, dict(state="Failed"))
		raise


@frappe.whitelist()
def poll(token: str):
	if not re.fullmatch(r"[A-Za-z0-9]{32}", token):
		frappe.throw("Invalid job")
	return load("pdf-review-" + token) or dict(state="Expired")
