import frappe
from frappe.model.document import Document

from commerce_studio_360.identity import order_identity


# Local fulfilment details do not alter ERPNext commercial terms.
POST_PROCESS_FIELDS = {
	"order_date", "recipient_name", "shipping_address", "city", "postcode", "country",
	"tracking_number", "carrier", "shipping_service", "package_id", "fulfillment_reference",
	"review_notes",
}


class CommerceOrder(Document):
	def validate_processed_edit(self, old):
		if not old or not old.sales_order or old.sales_order != self.sales_order:
			frappe.throw("The Sales Order link is managed by the draft creation action")
		for field in self.meta.get_valid_columns():
			if field in POST_PROCESS_FIELDS or field in ("modified", "modified_by", "idx"):
				continue
			before, after = old.get(field), self.get(field)
			if before == after or (before in (None, "") and after in (None, "")):
				continue
			if str(before) != str(after):
				df = self.meta.get_field(field)
				frappe.throw(f"{df.label if df else field} is locked after Sales Order creation")
		if len(old.items) != len(self.items):
			frappe.throw("Change product rows on the linked Sales Order")
		for previous, current in zip(old.items, self.items, strict=True):
			values = current.get_valid_dict()
			saved = previous.get_valid_dict()
			if previous.name != current.name or any(
				values.get(key) != saved.get(key) for key in current.meta.get_valid_columns()
				if key not in ("modified", "modified_by", "creation")
			):
				frappe.throw("Change products, quantities or prices on the linked Sales Order")

	def autoname(self):
		from commerce_studio_360.numbering import next_voucher
		self.name = next_voucher(self.doctype, "C360-ORD-.#####")


	def on_update(self):
		from commerce_studio_360.workflow import sync_batch
		sync_batch(self.import_batch)

	def validate(self):
		old = self.get_doc_before_save()
		for field in ("shipment_status","shipment_updated","shipment_checked","shipment_source","shipment_note"):
			if (self.get(field) or None) != (old.get(field) or None if old else None):
				frappe.throw("Use Dispatch Center to update shipment status")
		if not old and any(self.get(k) for k in ("packed_on","packed_by","handed_over_on","handed_over_by","dispatch_reference","printed_on","printed_by","printed_pages")):
			frappe.throw("Use Dispatch Center to confirm fulfilment")
		if old and old.handed_over_on and (old.tracking_number != self.tracking_number or old.carrier != self.carrier):
			frappe.throw("Courier and tracking are locked after handover")
		if old and old.import_batch != self.import_batch:
			frappe.throw("The source batch cannot be changed")
		if self.import_batch and frappe.db.get_value("Commerce Import Batch", self.import_batch, "customer") != self.customer:
			frappe.throw("Customer must match the original upload")
		if self.sales_order or (old and old.sales_order):
			self.validate_processed_edit(old)
			return
		if not self.flags.approve_review and self.status in ("Ready for Draft", "Draft Created"):
			self.status = "Needs Review"
		if old and old.identity_verified and not self.flags.confirmed_in_review and any(old.get(k) != self.get(k) for k in ("company", "customer", "marketplace", "external_order_id")):
			self.identity_verified = 0
		if self.external_order_id and not self.marketplace:
			self.marketplace = "Direct"
		if self.identity_verified and not self.identity_verified_by:
			self.identity_verified_by = frappe.session.user
		if self.identity_verified and not self.identity_verified_on:
			self.identity_verified_on = frappe.utils.now_datetime()
		if not self.identity_verified:
			self.identity_verified_by = None
			self.identity_verified_on = None
			self.status = 'Needs Identity Review'
		if self.warehouse and self.company:
			warehouse_company = frappe.db.get_value('Warehouse', self.warehouse, 'company')
			if warehouse_company != self.company:
				frappe.throw('Warehouse must belong to the selected company')
		if self.store:
			store = frappe.get_doc('Commerce Store', self.store)
			if ((self.customer and store.reseller != self.customer)
					or (self.marketplace and store.marketplace.casefold() != self.marketplace.strip().casefold())
					or (self.company and store.company != self.company)):
				self.store = None
			else:
				self.customer = self.customer or store.reseller
				self.company = self.company or store.company
				self.warehouse = self.warehouse or store.warehouse
				self.marketplace = self.marketplace or store.marketplace
		if self.customer and (not self.company or not self.warehouse or not self.carrier):
			from commerce_studio_360.fulfilment import account_defaults
			for key,value in account_defaults(self.customer).items():
				if value and not self.get(key):
					self.set(key,value)
		if self.items:
			from commerce_studio_360.matching import resolve
			for row in self.items:
				if not row.item_code and not self.flags.bulk_item_rows:
					row.item_code = resolve(self.customer, row, self.store, self.marketplace)
			from commerce_studio_360.pricing import apply_rates
			apply_rates(self)
		for row in self.items or []:
			if row.qty is not None and row.qty <= 0:
				frappe.throw("Order item quantities must be positive")
			if self.status in ("Ready for Draft", "Draft Created") and (not row.qty or not row.item_code):
				frappe.throw("Every item needs a positive quantity and an Item before draft creation")

		if not all((self.company, self.customer, self.marketplace, self.external_order_id)):
			self.identity_key = None
			self.status = "Needs Identity Review"
			return

		self.external_order_id = self.external_order_id.strip()
		if not self.external_order_id:
			self.identity_key = None
			self.status = "Needs Identity Review"
			return
		self.identity_key = order_identity(self.company, self.customer, self.marketplace, self.external_order_id)
		if frappe.db.exists("Commerce Order", {"identity_key": self.identity_key, "name": ["!=", self.name]}):
			frappe.throw("This customer already has a staged order with the same marketplace order ID")
		if not self.identity_verified:
			self.status = 'Needs Identity Review'
		elif self.status not in ('Ready for Draft', 'Draft Created', 'Rejected'):
			self.status = ('Needs SKU Mapping' if not self.items or any(not row.item_code for row in self.items)
						   else 'Needs Review')
