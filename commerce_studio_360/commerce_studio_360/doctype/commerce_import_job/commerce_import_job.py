from frappe.model.document import Document


class CommerceImportJob(Document):
	def autoname(self):
		from frappe.model.naming import make_autoname
		self.name = make_autoname("C360-JOB-.#####")
