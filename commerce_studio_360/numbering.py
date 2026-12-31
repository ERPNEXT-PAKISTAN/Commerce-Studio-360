"""Keep imported historical vouchers intact when a naming series trails existing IDs."""

import frappe
from frappe.model.naming import make_autoname


def next_voucher(doctype, pattern):
	# The naming series lock serializes allocation until transaction completion.
	while True:
		name = make_autoname(pattern)
		if not frappe.db.get_value(doctype, name, "name", for_update=True):
			return name
