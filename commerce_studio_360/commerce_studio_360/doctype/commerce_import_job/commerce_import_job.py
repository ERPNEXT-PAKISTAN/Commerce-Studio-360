from frappe.model.document import Document


class CommerceImportJob(Document):
	def autoname(self):
		from commerce_studio_360.numbering import next_voucher
		self.name = next_voucher(self.doctype, "C360-JOB-.#####")
