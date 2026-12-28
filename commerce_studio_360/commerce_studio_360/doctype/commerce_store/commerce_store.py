import frappe
from frappe.model.document import Document


class CommerceStore(Document):
	def validate(self):
		if self.hourly_import or (self.get_doc_before_save() or {}).get("hourly_import"):
			frappe.only_for("System Manager")
		if self.hourly_import and (
			(self.marketplace or "").strip().lower() != "woocommerce"
			or not self.external_account_id
			or not self.currency
			or not self.reseller
			or not self.company
		):
			frappe.throw("Choose WooCommerce, account ID, currency, customer and company for hourly staging.")
