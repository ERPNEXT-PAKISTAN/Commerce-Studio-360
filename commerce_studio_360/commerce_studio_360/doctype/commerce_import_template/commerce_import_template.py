import json

import frappe
from frappe.model.document import Document

from commerce_studio_360.importers.tabular import FIELDS


class CommerceImportTemplate(Document):
    def validate(self):
        try:
            mapping = json.loads(self.header_mapping_json or '{}')
        except (ValueError, TypeError):
            frappe.throw('Header mapping must be valid JSON')
        if not isinstance(mapping, dict) or not set(mapping).issubset(FIELDS):
            frappe.throw('Header mapping has unsupported Commerce fields')
        if any(not isinstance(value, str) or not value.strip() for value in mapping.values()):
            frappe.throw('Every mapped source column must be a non-empty header name')
        self.header_mapping_json = json.dumps(mapping, sort_keys=True)
