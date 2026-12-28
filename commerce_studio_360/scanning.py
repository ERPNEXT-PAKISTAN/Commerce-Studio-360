"""Reconcile exact product barcodes with a submitted order in stock units."""

from collections import Counter, defaultdict
from decimal import Decimal

import frappe
from erpnext.stock.get_item_details import get_conversion_factor


def reconcile(required, scans):
	needs = Counter()
	units = {}
	for (item, _warehouse, unit), qty in required.items():
		needs[item] += Decimal(str(qty))
		units[item] = unit
	codes = Counter(code.strip() for code in scans.splitlines() if code.strip())
	matches = defaultdict(list)
	if codes:
		for row in frappe.get_all(
			"Item Barcode",
			filters={"barcode": ["in", list(codes)], "parenttype": "Item"},
			fields=["barcode", "parent", "uom"],
		):
			matches[row.barcode].append(row)
	scanned = Counter()
	errors = []
	for code, count in codes.items():
		rows = matches[code]
		if len(rows) != 1 or rows[0].parent not in needs:
			errors.append(
				dict(
					code=code,
					count=count,
					reason="Ambiguous" if len(rows) > 1 else "Unexpected" if rows else "Unknown",
				)
			)
			continue
		item, uom = rows[0].parent, rows[0].uom
		factor = Decimal(1)
		if uom and uom != units[item]:
			factor = Decimal(
				str(get_conversion_factor(item, uom, throw_if_missing=True)["conversion_factor"])
			)
			if not factor.is_finite() or factor <= 0:
				frappe.throw("Check the barcode unit conversion.")
		scanned[item] += factor * count
	rows = []
	for item, qty in needs.items():
		actual = round(scanned[item], 6)
		rows.append(
			dict(
				item=item,
				unit=units[item],
				required=float(qty),
				scanned=float(actual),
				missing=float(max(0, qty - actual)),
				extra=float(max(0, actual - qty)),
			)
		)
	return dict(
		rows=rows,
		errors=errors,
		complete=bool(rows) and not errors and all(not r["missing"] and not r["extra"] for r in rows),
	)
