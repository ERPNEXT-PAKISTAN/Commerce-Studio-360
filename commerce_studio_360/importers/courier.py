"""Keep label evidence separate from order identity and product barcodes."""

import json
import re

FIELDS = """destination_address decoded_address return_address label_date weight_kg
reference_1 reference_2 consignment_number package_count service_code routing_details
delivery_options transit_by buyer_id buyer_nickname created_time label_details""".split()


def extract(page, result):
	text = result["text"]

	def find(pattern):
		m = re.search(pattern, text, re.I | re.M)
		return m[1].strip() if m else None

	generic_label(text, result)
	values = dict(
		label_date=find(r"^Date[ :]+([^\n]+)") or find(r"^(\d\d/\d\d/\d\d \d\d:\d\d) Web"),
		reference_1=find(r"^(?:Reference 1|Ref)[ :]+(\S+)"),
		reference_2=find(r"^Reference 2[ :]+(\S+)") or find(r"^Ref +\S+\s+(\d{16,22})$"),
		consignment_number=find(r"Consignment[ :]+(\S+)"),
		package_count=find(r"^(\d+ of \d+)$"),
		service_code=find(r"^\d+-GB .*? (\d{4})$"),
		transit_by=find(r"In transit by:\s*([\d/.-]+ \d\d:\d\d)"),
		created_time=find(r"Created Time:\s*([\d/.-]+ [\d:]+)"),
		buyer_id=find(r"Buyer ID:[ \t]*([^\n]+)"),
		buyer_nickname=find(r"NickName:[ \t]*([^\n]+)"),
	)
	weight = find(r"Weight in kg[ :]+([\d.]+)") or find(r"^(\d+(?:\.\d+)?) *kg\b")
	grams = find(r"^(\d+) *g$")
	if weight and re.fullmatch(r"\d+(?:\.\d+)?", weight):
		values["weight_kg"] = float(weight)
	elif grams:
		values["weight_kg"] = int(grams) / 1000
	if result["carrier"] == "Royal Mail":
		service = find(r"Tracked\s+(24|48)") or find(r"^(24|48)\s+Tracked")
		if service:
			result["shipping_service"] = "Tracked " + service
		if page is not None:
			rotated = page.filter(lambda c: c.get("upright") is False or c.get("upright") == 0)
			raw = rotated.extract_text(line_dir_rotated="ltr", char_dir_rotated="btt")
			if "Return Address" in " ".join(raw.split()):
				values["return_address"] = " ".join(raw.split()).split("Return Address", 1)[1].strip()
	values["routing_details"] = "\n".join(
		re.findall(
			r"(?m)^(?:COU-PNET|(?:VAN|DROP|C-ROUND) +\d+|[A-Z]\d\d [A-Z]\d\d(?: Parcel)?|\d+-GB .*|GB-.*)$",
			text,
		)
	)
	if "Destination COU-PNET" in text:
		values["routing_details"] = "COU-PNET\n" + values["routing_details"]
	values["delivery_options"] = ", ".join(
		re.findall(
			r"(?im)^(?:No Signature|Signature Required|Postage (?:on Account|Paid) GB|Photo Only|Delivered by)$",
			text,
		)
	)
	if result["kind"] == "shipping_label":
		# Evri PDF417 contains a delimited destination block. Skip phone and account fields.
		for code in result["barcodes"]:
			raw = code["value"]
			if code["format"] == "PDF417" and raw.startswith("[)1.") and "++++" in raw:
				block = raw.split("++++", 1)[1].split("++", 1)[0].split("||")
				if len(block) >= 9 and block[8].strip() == "GB":
					values["decoded_address"] = "\n".join(" ".join(s.split()) for s in block[:9] if s.strip())
			elif code["format"] in ("QR Code", "QRCode") and raw.lstrip().startswith("{"):
				try:
					payload = json.loads(raw)
				except ValueError, RecursionError:
					continue
				if isinstance(payload, dict):
					address = payload.get("shipping_address") or payload.get("destination")
					if isinstance(address, str):
						values["decoded_address"] = address[:1500]
		parts = [result.get(k) for k in ("shipping_address", "city", "postcode", "country")]
		destination = "\n".join(p.strip() for p in parts if p and p.strip())
		values["destination_address"] = destination
		decoded = values.get("decoded_address")
		if (
			decoded
			and result.get("postcode")
			and result["carrier"] == "Evri"
			and any(c["format"] == "PDF417" for c in result["barcodes"])
		):
			lines = decoded.splitlines()
			if (
				len(lines) >= 4
				and lines[-2].replace(" ", "").upper() == result["postcode"].replace(" ", "").upper()
			):
				destination = "\n".join([*lines[1:-1], "United Kingdom"])
			else:
				result.setdefault("errors", []).append("Check encoded destination against printed postcode.")
		if decoded and not result.get("shipping_address") and not destination:
			result["shipping_address"] = decoded
			result.setdefault("errors", []).append("Verify the encoded destination against the label.")
		if destination and result.get("shipping_address"):
			result["shipping_address"] = destination
	result.update({k: v for k, v in values.items() if v})


def combine(group):
	data = {}
	for field in FIELDS[:-1]:
		distinct = list(dict.fromkeys(p[field] for p in group if p.get(field)))
		if len(distinct) == 1:
			data[field] = distinct[0]
	data["label_details"] = "\n\n".join(f"Page {p['page']}\n{p['text']}" for p in group if p.get("text"))
	return data


# Explicit, labelled values only. No inference from arbitrary barcode lengths.
CARRIER_LABELS = {
	"DHL": ("DHL Express", "DHL Parcel", "DHL Paket"),
	"GLS": ("GLS",),
	"UPS": ("UPS",),
	"FedEx": ("FedEx",),
	"PostNL": ("PostNL",),
	"Colissimo": ("Colissimo",),
	"Parcelforce": ("Parcelforce",),
	"Yodel": ("Yodel",),
}


def parse_rules(raw):
	rules = []
	for n, line in enumerate((raw or "").splitlines(), 1):
		if not line.strip():
			continue
		parts = tuple(x.strip() for x in line.split("|"))
		if len(parts) != 3 or not all(1 <= len(x) <= 80 for x in parts) or len(rules) >= 40:
			raise ValueError(
				f"Invalid courier rule at line {n}. Use carrier | heading | tracking label, up to 40 rules."
			)
		rules.append(parts)
	return rules


def configured_rules():
	import frappe

	if not getattr(frappe.local, "site", None) or not getattr(frappe.local, "db", None):
		return []
	return parse_rules(frappe.db.get_single_value("Commerce Settings", "courier_rules"))


def generic_label(text, result):
	if result.get("carrier") or result["kind"] == "packing_slip":
		return
	names = [
		name
		for name, brands in CARRIER_LABELS.items()
		if any(re.search(r"(?im)^" + re.escape(b) + r"\b", text) for b in brands)
	]
	ids = set(
		re.findall(
			r"(?im)^(?:Tracking (?:Number|No\.?)|Waybill|Parcel Number|Sendungsnummer|N° de colis|Pakketnummer)[ :#]+([a-z0-9-]{8,32})[ \t]*$",
			text,
		)
	)
	for carrier, heading, label in configured_rules():
		if re.search(r"(?im)^" + re.escape(heading) + r"(?=\s|$)", text):
			if carrier not in names:
				names.append(carrier)
			ids.update(re.findall(r"(?im)^" + re.escape(label) + r"[ :#]+([a-z0-9-]{8,32})[ \t]*$", text))
	if len(names) != 1 or len(ids) != 1:
		return
	result.update(carrier=names[0], kind="shipping_label", tracking_number=ids.pop())
	result.setdefault("errors", []).append(
		"Generic courier label. Verify the tracking number and destination against the PDF."
	)
