import frappe

from commerce_studio_360.account import account_data
from commerce_studio_360.www.commerce_finance import get_context as finance_context

no_cache = 1


def get_context(context):
	finance_context(context)
	context.title = "Accounts"
	if context.guest or not context.customer:
		context.account = None
		return
	data = account_data(frappe.form_dict.get("start"), frappe.form_dict.get("end"))
	traces = {p.name: p.trace for p in data["payments"]}
	for payment in context.receipts:
		payment.trace = traces.get(payment.name, [])
	data["payments"] = context.receipts
	context.account = data
	context.views = [
		(
			"invoices",
			"Invoices & credits",
			"invoice",
			"posting_date name trace status due_date grand_total outstanding_amount",
			"Date|Invoice|Batch / Order|Status|Due date|Total|Outstanding",
		),
		(
			"payments",
			"Payments",
			"",
			"posting_date name trace payment_type value allocations",
			"Date|Payment Entry|Batch / Order|Type|Amount|Invoice allocations",
		),
	]
