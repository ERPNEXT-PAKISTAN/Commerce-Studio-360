import frappe
from frappe.model.document import Document


class CommerceImportBatch(Document):
	def autoname(self):
		from frappe.model.naming import make_autoname
		self.name = make_autoname("C360-BAT-.#####")


	def validate(self):
		if not self.source_file:
			return
		is_private = frappe.db.get_value("File", {"file_url": self.source_file}, "is_private")
		if not is_private:
			frappe.throw("Source documents must be uploaded as private files")
