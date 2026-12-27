"""Native label and slip layouts, identified by printed content, never filenames."""

import re
from itertools import groupby


def runs(page):
	# Preserve drawing order. Overprinted references and product annotations
	# are interleaved if the entire page is first flattened to plain text.
	for (top, font, size), chars in groupby(
		page.chars, key=lambda c: (round(c["top"]), c["fontname"], round(c["size"], 1))
	):
		chars = list(chars)
		value = "".join(c["text"] for c in chars).replace("(cid:9)", " ")
		if value.strip():
			yield top / page.height, font, size, chars[0]["x0"] / page.width, value


def royal(page):
	data = list(runs(page))
	items = []
	ref = None
	errors = []
	for y, font, _size, _x, s in data:
		if not 0.79 < y < 0.95:
			continue
		if re.fullmatch(r"\d{16,22}-\d{5,8}", s.strip()):
			ref = s.strip()
		# The compact Arial product table repeats the printed line. Its
		# quantity column may count bundles rather than individual pieces.
		if "Helvetica" in font or ("Arial" in font and re.match(r"^\d+\s+\*\s+", s.strip())):
			m = re.match(r"^\s*(\d+)\s*\*\s*(.+)", s)
			if m:
				items.append(dict(qty=int(m[1]), product_name=m[2]))
			elif items and "Helvetica" in font:
				items[-1]["product_name"] += s
	for item in items:
		item["product_name"] = " ".join(item["product_name"].split())
		item["variant"] = item["product_name"]
	if any(i["qty"] > 1 for i in items):
		errors.append("Check the printed multiplier against the label quantity before approval.")
	if len(items) > 1:
		errors.append("Confirm all product annotations against the original label.")
	if any(
		"Arial" in font
		and s.strip().startswith("1*")
		and not any(s[2:10].lower() in i["product_name"].lower() for i in items)
		for y, font, size, x, s in data
		if y > 0.8
	):
		errors.append("Overlapping product text. Check description and variant on the original.")
	lines = [s.strip() for y, font, size, x, s in data if 0.49 < y < 0.67 and x < 0.12 and size >= 8]
	address = {}
	if len(lines) >= 3:
		address = dict(recipient_name=lines[0], shipping_address=", ".join(lines[1:-1]), city=lines[-1])
	return dict(items=items, fulfillment_reference=ref, errors=errors, **address)


def dpd(page, text):
	if "Consignment" not in text or "Track" not in text or "Sender" not in text:
		return {}
	ref = re.search(r"\bRef\s+(\d{15,25})\s*\n\s*(\d{16,22})\b", text)
	track = re.search(r"\b(\d{4} \d{4} \d{4} \d{2})[A-Z0-9]\s+([^\n]+)", text)
	rows = [
		s.strip()
		for y, font, size, x, s in runs(page)
		if 0.025 < y < 0.16 and 0.02 < x < 0.1 and 7 <= size <= 10
	]
	result = dict(
		kind="shipping_label",
		carrier="DPD",
		package_id=ref[1] if ref else None,
		external_order_id=ref[2] if ref else None,
		tracking_number=track[1].replace(" ", "") if track else None,
		shipping_service=track[2] if track else None,
	)
	if rows:
		code = re.search(r"([A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2})\s*United Kingdom", rows[-1], re.I)
		if code:
			result.update(
				recipient_name=rows[0],
				shipping_address=", ".join(rows[1:-1]),
				postcode=code[1],
				country="United Kingdom",
			)
	return result


def cross_border(text):
	if "Cross Border" not in text or "Destination COU-PNET" not in text:
		return {}
	items = []
	for line in text.split("Destination COU-PNET")[0].splitlines():
		match = re.fullmatch(r"(.+?),\s*(\d+)\s*", line)
		if match:
			items.append(dict(product_name=match[1], variant=match[1], qty=int(match[2])))
	ref = re.search(r"Reference 1\s+([^\s]+)", text)
	return dict(items=items, carrier="Evri", fulfillment_reference=ref[1] if ref else None)


def temu(text, page):
	body = re.split(r"\bOrdered\b", text, maxsplit=1)[-1]
	markers = list(re.finditer(r"Goods\s+SKU\s+ID\s*:\s*(\S+)(?:[ \t]+(\d+))?", body, re.I))
	amounts = []
	if page:
		amounts = [
			int(w["text"])
			for w in page.extract_words()
			if w["x0"] > page.width * 0.91 and w["top"] > page.height * 0.15 and w["text"].isdigit()
		]
	items = []
	start = 0
	for i, m in enumerate(markers):
		before = body[start : m.start()].strip()
		tail = body[m.end() : markers[i + 1].start() if i + 1 < len(markers) else len(body)]

		def label(s):
			match = re.search(s + r"\s*:[ \t]*([^\n]*)", tail, re.I)
			return match[1].strip() if match else None

		q = re.search(r"(?:^|\n)(\d+)$", before)
		qty = m[2] or (q[1] if q else None)
		if len(amounts) == len(markers):
			qty = amounts[i]
		name = before[: q.start()] if q else before
		items.append(
			dict(
				product_name=" ".join(name.split()),
				external_sku=m[1],
				seller_sku=label("Product SKU ID"),
				contribution_sku=label("Contribution SKU"),
				attributes=label("Attributes"),
				variant=label("Contribution SKU") or label("Attributes"),
				qty=int(qty) if qty else None,
			)
		)
		meta = list(re.finditer(r"(?im)^(?:Attributes|Product SKU ID|Contribution SKU)\s*:.*$", tail))
		start = m.end() + (meta[-1].end() if meta else 0)
	return items
