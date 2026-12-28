import frappe
from frappe.model.document import Document


class CommercePayoutStatement(Document):
	def validate(self):
		if not self.is_new() or not self.flags.from_payout_preview:
			frappe.throw("Save a new statement from Margins and settlements.")
