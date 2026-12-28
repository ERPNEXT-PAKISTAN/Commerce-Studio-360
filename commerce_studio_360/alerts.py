"""Opt-in daily summaries. Queue one private message per subscription."""

from html import escape

import frappe
from frappe.utils import add_days, getdate, now_datetime

from commerce_studio_360.api import _portal_customer
from commerce_studio_360.credit import overdue_filters, reminder

DT = "Commerce Customer Alert"


def recipient(doc):
	user = frappe.db.get_value("User", doc.portal_user, ["email", "enabled", "user_type"], as_dict=True)
	if (
		not user
		or not user.enabled
		or user.user_type != "Website User"
		or not user.email
		or user.email != doc.portal_user
		or _portal_customer(doc.portal_user) != doc.customer
	):
		frappe.throw("Choose an enabled website login linked only to this customer.", frappe.PermissionError)
	return user.email


def compose(doc, until, preview=False):
	sections = []
	due = False
	if doc.order_updates:
		since = doc.last_check or add_days(until, -1)
		rows = frappe.get_all(
			"Commerce Order",
			filters={
				"company": doc.company,
				"customer": doc.customer,
				"modified": ["between", [since, until]],
			},
			fields=["name", "status", "sales_order", "shipment_status", "handed_over_on", "packed_on"],
			order_by="modified desc",
			limit_page_length=51,
		)
		if rows:
			lines = ["Order updates"]
			for row in rows[:50]:
				status = (
					"Rejected"
					if row.status == "Rejected"
					else row.shipment_status
					or (
						"Handed to courier"
						if row.handed_over_on
						else "Packed"
						if row.packed_on
						else "Under review"
						if not row.sales_order
						else "Sales order linked"
					)
				)
				lines.append(f"{row.name} · {status}")
			if len(rows) > 50:
				lines.append("More orders are available in My account.")
			sections.append("\n".join(lines))
	if doc.payment_reminders and (
		preview or not doc.last_reminder or (getdate(until) - getdate(doc.last_reminder)).days >= 7
	):
		rows = frappe.get_all(
			"Sales Invoice",
			filters=overdue_filters(doc.company, doc.customer, doc.grace_days or 0),
			fields=["name", "due_date", "party_account_currency", "currency", "outstanding_amount"],
			order_by="due_date asc",
		)
		if rows:
			due = True
			sections.append(reminder(rows))
	if not sections:
		return "", False
	return "\n\n".join(
		[f"{doc.company} · {doc.customer}", *sections, "Sign in to your customer portal for details."]
	), due


@frappe.whitelist()
def preview(name: str):
	frappe.only_for("System Manager")
	doc = frappe.get_doc(DT, name)
	doc.check_permission("read")
	address = recipient(doc)
	body, _ = compose(doc, now_datetime(), True)
	return dict(address=address, body=body)


def process(name):
	doc = frappe.get_doc(DT, name, for_update=True)
	if not doc.enabled:
		return
	address = recipient(doc)
	until = now_datetime()
	body, due = compose(doc, until)
	values = dict(last_check=until, last_result="No updates")
	if body:
		queue = frappe.sendmail(
			recipients=[address],
			subject="Your commerce account update",
			message="<p>" + escape(body).replace("\n", "<br>") + "</p>",
			delayed=True,
			reference_doctype=DT,
			reference_name=name,
		)
		if not queue:
			frappe.throw("Email was not queued.")
		values.update(last_queue=queue.name, last_result="Queued")
		if due:
			values["last_reminder"] = getdate(until)
	doc.db_set(values)


def daily():
	for name in frappe.get_all(DT, filters={"enabled": 1}, pluck="name"):
		frappe.db.savepoint("customer_alert")
		try:
			process(name)
		except Exception:
			frappe.db.rollback(save_point="customer_alert")
			frappe.db.set_value(DT, name, "last_result", "Failed. Check portal access and outgoing email.")
