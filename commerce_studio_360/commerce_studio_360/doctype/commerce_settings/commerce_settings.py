import frappe
from frappe.model.document import Document


class CommerceSettings(Document):
    def validate(self):
        from commerce_studio_360.importers.courier import parse_rules
        try:
            parse_rules(self.courier_rules)
        except ValueError as error:
            frappe.throw(str(error))
        limits = {'max_interactive_pages': 200, 'max_file_mb': 500,
                  'max_archive_entries': 1000, 'max_uncompressed_mb': 2000,
                  'max_concurrent_jobs': 8, 'retention_days': 3650}
        for field, maximum in limits.items():
            value = self.get(field)
            if not isinstance(value, int) or not 1 <= value <= maximum:
                frappe.throw(f'{self.meta.get_label(field)} must be between 1 and {maximum}')
