"""Idempotent Desk launcher setup for Commerce Studio 360."""

import frappe


def setup_item_ecommerce_fields():
	"""Add the Item master tab and child table used for customer aliases."""
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
	create_custom_fields({"Item": [
		{"fieldname": "ecommerce_tab", "label": "Ecommerce", "fieldtype": "Tab Break", "insert_after": "barcodes"},
		{"fieldname": "ecommerce_skus", "label": "Reseller and Marketplace SKUs", "fieldtype": "Table",
		 "options": "Item Ecommerce SKU", "insert_after": "ecommerce_tab"},
	]}, update=True)


def setup_sales_price_field():
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
	create_custom_fields({"Sales Order Item": [
		{"fieldname": "custom_marketplace_retail_price", "label": "Marketplace Retail Price",
		 "fieldtype": "Float", "precision": "2", "insert_after": "rate", "read_only": 1,
		 "description": "Original marketplace amount for reference. Excluded from invoice totals."}
	]}, update=True, ignore_validate=True)


def setup_customer_fields():
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
	create_custom_fields({"Customer": [
		{"fieldname":"custom_commerce_tab","label":"Ecommerce","fieldtype":"Tab Break","insert_after":"portal_users"},
		{"fieldname":"custom_commerce_company","label":"Default Company","fieldtype":"Link","options":"Company","insert_after":"custom_commerce_tab"},
		{"fieldname":"custom_commerce_warehouse","label":"Default Warehouse","fieldtype":"Link","options":"Warehouse","insert_after":"custom_commerce_company"},
		{"fieldname":"custom_commerce_column","fieldtype":"Column Break","insert_after":"custom_commerce_warehouse"},
		{"fieldname":"custom_commerce_carrier","label":"Default Courier","fieldtype":"Data","insert_after":"custom_commerce_column",
		 "description":"Selling prices use the Customer's Default Price List. A courier from the document takes priority."}
	]}, update=True, ignore_validate=True)


# Composite indexes used by customer history, review and reporting queries.
LOOKUP_INDEXES = (
	("Commerce Order", ("customer", "creation")),
	("Commerce Order", ("import_batch", "customer")),
	("Commerce Order", ("company", "creation")),
	("Commerce Order", ("company", "customer", "modified")),
	("Commerce Claim", ("commerce_order", "item_code")),
	("Commerce Claim", ("customer", "creation")),
	("Commerce Submission", ("customer", "uploader", "uploaded_on")),
	("Commerce Import Batch", ("customer", "file_sha256")),
	("Item Ecommerce SKU", ("customer", "enabled")),
)


def setup_indexes():
	for doctype, fields in LOOKUP_INDEXES:
		frappe.db.add_index(doctype, list(fields))


def setup():
	setup_indexes()
	setup_customer_fields()
	setup_sales_price_field()
	setup_item_ecommerce_fields()
	if not frappe.db.exists("DocType", "Desktop Icon"):
		return

	name = "Commerce Studio 360"
	if frappe.db.exists("Desktop Icon", name):
		icon = frappe.get_doc("Desktop Icon", name)
	else:
		icon = frappe.new_doc("Desktop Icon")

	icon.update({
		"label": name,
		"app": "commerce_studio_360",
		"icon_type": "Link",
		"link_type": "Workspace Sidebar",
		"link_to": name,
		"icon": "shopping-cart",
		"logo_url": "/assets/commerce_studio_360/images/commerce-studio-360.svg",
		"bg_color": "gray",
		"hidden": 0,
	})
	if icon.is_new():
		icon.insert(ignore_permissions=True, ignore_links=True)
	else:
		frappe.db.set_value("Desktop Icon", icon.name, {
			"label": name,
			"app": "commerce_studio_360",
			"icon_type": "Link",
			"link_type": "Workspace Sidebar",
			"link_to": name,
			"icon": "shopping-cart",
			"logo_url": "/assets/commerce_studio_360/images/commerce-studio-360.svg",
			"bg_color": "gray",
			"hidden": 0,
		}, update_modified=True)

	from frappe.desk.doctype.desktop_icon.desktop_icon import clear_every_users_desktop_icons

	clear_every_users_desktop_icons()
