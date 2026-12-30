import frappe
from frappe.website.page_renderers.base_renderer import BaseRenderer
from frappe.website.page_renderers.template_page import TemplatePage


class CustomerHome(BaseRenderer):
	def can_render(self):
		if self.path != "portal" or self.http_status_code != 200 or frappe.session.user == "Guest":
			return False
		if any(frappe.form_dict.get(key) for key in ("doctype", "web_form_name", "standard")):
			return False
		links = frappe.get_all(
			"Portal User",
			filters={
				"parenttype": "Customer",
				"parentfield": "portal_users",
				"user": frappe.session.user,
			},
			pluck="parent",
			distinct=True,
			limit_page_length=2,
		)
		return len(links) == 1 and bool(frappe.db.exists("Customer", {"name": links[0], "disabled": 0}))

	def render(self):
		return TemplatePage("commerce-portal", self.http_status_code).render()
