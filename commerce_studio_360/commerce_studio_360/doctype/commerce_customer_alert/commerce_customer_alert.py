import hashlib

import frappe
from frappe.model.document import Document

from commerce_studio_360.alerts import recipient


class CommerceCustomerAlert(Document):
	def validate(self):
		previous = self.get_doc_before_save()
		self.binding = hashlib.sha256(f"{self.company}\n{self.portal_user}".encode()).hexdigest()
		if previous and any(self.has_value_changed(f) for f in ("company", "customer", "portal_user")):
			frappe.throw("Disable the old subscription and create a new one for a different recipient.")
		if self.enabled or not previous:
			recipient(self)
		if self.enabled and not (self.order_updates or self.payment_reminders):
			frappe.throw("Choose at least one email type.")
		if not 0 <= int(self.grace_days or 0) <= 365:
			frappe.throw("Choose 0 to 365 grace days.")
		for field in ("last_check", "last_reminder", "last_result", "last_queue"):
			self.set(field, previous.get(field) if previous else None)
		if self.enabled and (not previous or not previous.enabled):
			self.last_check = frappe.utils.now_datetime()
