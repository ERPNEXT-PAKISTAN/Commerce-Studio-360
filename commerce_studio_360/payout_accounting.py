"""Review payout receipts against submitted ERP documents. No automatic posting."""

from decimal import Decimal

import frappe
from frappe.utils import add_days

from commerce_studio_360.statements import review


def amount(value):
	return Decimal(str(value or 0))


def classify(row, billed):
	"""A reseller's retail deductions cannot be inferred to be our expenses."""
	if row["issues"] or amount(row["refunds"]) or amount(row["net_paid"]) <= 0:
		return None
	if billed == amount(row["net_paid"]):
		return "net"
	if billed == amount(row["gross"]):
		return "gross"
	return None


def analyse(name):
	doc = frappe.get_doc("Commerce Payout Statement", name)
	doc.check_permission("read")
	data = review(name)
	currency = frappe.get_cached_value("Company", doc.company, "default_currency")
	if list(data["totals"]) != [currency]:
		frappe.throw("Review foreign or mixed currencies manually. This tool uses the company currency.")
	if len(data["rows"]) > 100:
		frappe.throw("Review statements over 100 rows in ERPNext.")
	net = amount(data["totals"][currency]["net_paid"])
	invoices = {}
	reasons = []
	fees = shipping = Decimal(0)
	lines = []
	for row in data["rows"]:
		n = row["row"]
		if row["issues"] or not row["sales_order"] or len(row["invoices"]) != 1:
			reasons.append(f"Row {n}: check order identity, deductions and submitted invoice links.")
			continue
		inv = frappe.get_doc("Sales Invoice", row["invoices"][0]["name"])
		inv.check_permission("read")
		if (
			inv.name in invoices
			or inv.is_return
			or inv.currency != currency
			or inv.party_account_currency != currency
			or inv.docstatus != 1
			or inv.customer != doc.customer
			or inv.company != doc.company
			or any(i.sales_order != row["sales_order"] for i in inv.items)
			or frappe.db.exists("Sales Invoice", dict(return_against=inv.name, docstatus=1))
		):
			reasons.append(f"Row {n}: check shared, returned or foreign-currency invoices.")
			continue
		invoices[inv.name] = inv
		billed = amount(inv.rounded_total or inv.grand_total)
		basis = classify(row, billed)
		if not basis:
			reasons.append(f"Row {n}: review refunds, non-positive payout or invoice amount mismatch.")
			continue
		if basis == "gross":
			fees += amount(row["fees"])
			shipping += amount(row["shipping"])
		lines.append(
			dict(invoice=inv.name, basis=basis, billed=str(billed), outstanding=str(inv.outstanding_amount))
		)
	if len({i.debit_to for i in invoices.values()}) > 1:
		reasons.append("The invoices use different receivable accounts.")
	result = dict(
		company=doc.company,
		customer=doc.customer,
		currency=currency,
		net=str(net),
		fees=str(fees),
		shipping=str(shipping),
		lines=lines,
		reasons=reasons,
	)
	return doc, result, invoices


def profits(summary, invoices):
	if not frappe.get_doc("Report", "Gross Profit").is_permitted():
		return
	from erpnext.accounts.report.gross_profit.gross_profit import GrossProfitGenerator

	dates = [i.posting_date for i in invoices.values()]
	if (max(dates) - min(dates)).days > 365:
		return
	engine = GrossProfitGenerator(
		frappe._dict(
			company=summary["company"],
			from_date=min(dates),
			to_date=max(dates),
			currency=summary["currency"],
			group_by="Invoice",
		)
	)
	parts = [r for r in engine.si_list if r.indent == 1 and r.parent_invoice in invoices]
	if {r.parent_invoice for r in parts} != set(invoices):
		return
	sales = sum(amount(r.base_amount) for r in parts)
	cost = sum(amount(r.buying_amount) for r in parts)
	if sales != sum(amount(i.base_net_total) for i in invoices.values()):
		return
	summary.update(
		sales=str(sales),
		cost=str(cost),
		contribution=str(sales - cost - amount(summary["fees"]) - amount(summary["shipping"])),
	)


def deposits(doc, summary):
	return frappe.get_list(
		"Bank Transaction",
		filters=dict(
			company=doc.company,
			currency=summary["currency"],
			docstatus=1,
			date=["between", [add_days(doc.statement_date, -7), add_days(doc.statement_date, 30)]],
			deposit=summary["net"],
			unallocated_amount=summary["net"],
			withdrawal=0,
		),
		fields=["name", "bank_account", "date", "reference_number", "party", "party_type"],
		order_by="date desc",
		limit_page_length=0,
	)


def allocations(invoices):
	return frappe.get_all(
		"Payment Entry Reference",
		filters=dict(
			parenttype="Payment Entry",
			reference_doctype="Sales Invoice",
			reference_name=["in", list(invoices)],
			docstatus=["<", 2],
		),
		pluck="parent",
	)


def matching_receipt(doc, summary, invoices):
	names = set(allocations(invoices))
	if len(names) != 1 or any(amount(i.outstanding_amount) != 0 for i in invoices.values()):
		return
	pe = frappe.get_doc("Payment Entry", names.pop())
	pe.check_permission("read")
	if (
		pe.docstatus != 1
		or pe.payment_type != "Receive"
		or pe.party_type != "Customer"
		or pe.party != doc.customer
		or pe.company != doc.company
		or pe.paid_to_account_currency != summary["currency"]
		or amount(pe.received_amount) != amount(summary["net"])
		or pe.unallocated_amount
		or pe.clearance_date
		or len(pe.references) != len(invoices)
		or {r.reference_name for r in pe.references} != set(invoices)
		or any(
			r.reference_doctype != "Sales Invoice"
			or amount(r.allocated_amount)
			!= amount(invoices[r.reference_name].rounded_total or invoices[r.reference_name].grand_total)
			for r in pe.references
		)
	):
		return
	return pe


@frappe.whitelist()
def inspect_statement(name: str):
	doc, summary, invoices = analyse(name)
	if summary["reasons"]:
		return summary
	profits(summary, invoices)
	if frappe.has_permission("Bank Transaction", "read"):
		entries = set(allocations(invoices))
		if entries:
			entries = frappe.get_list(
				"Payment Entry",
				filters={
					"name": ["in", list(entries)],
					"docstatus": 1,
					"company": doc.company,
					"party_type": "Customer",
					"party": doc.customer,
				},
				pluck="name",
				limit_page_length=0,
			)
		if entries:
			banks = frappe.get_all(
				"Bank Transaction Payments",
				filters={
					"payment_document": "Payment Entry",
					"payment_entry": ["in", list(entries)],
					"parenttype": "Bank Transaction",
				},
				pluck="parent",
			)
			if banks:
				summary["linked_deposits"] = frappe.get_list(
					"Bank Transaction",
					filters={"company": doc.company, "docstatus": 1, "name": ["in", banks]},
					fields=["name", "status"],
					limit_page_length=0,
				)
	summary["deposits"] = [
		b
		for b in deposits(doc, summary)
		if not b.party or (b.party_type == "Customer" and b.party == doc.customer)
	]
	if not allocations(invoices) and all(
		amount(i.outstanding_amount) == amount(i.rounded_total or i.grand_total) for i in invoices.values()
	):
		summary["can_prepare"] = frappe.has_permission("Payment Entry", "create")
	else:
		receipt = matching_receipt(doc, summary, invoices)
		if receipt:
			summary["receipt"] = receipt.name
		else:
			summary["reasons"].append(
				"Review existing payments, clearance, partial balances or draft allocations in ERPNext."
			)
	return summary


def checked_bank(doc, summary, bank):
	transaction = frappe.get_doc("Bank Transaction", bank, for_update=True)
	transaction.check_permission("write")
	if (
		bank not in {b.name for b in deposits(doc, summary)}
		or transaction.payment_entries
		or (transaction.party and (transaction.party_type != "Customer" or transaction.party != doc.customer))
	):
		frappe.throw("Bank transaction changed or is not an eligible deposit. Refresh the review.")
	account = frappe.get_doc("Bank Account", transaction.bank_account)
	account.check_permission("read")
	if account.company != doc.company or not account.account or not account.is_company_account:
		frappe.throw("Choose the company's bank account.")
	return transaction, account.account


@frappe.whitelist(methods=["POST"])
def prepare(name: str, bank: str, fee_account: str = "", shipping_account: str = "", cost_center: str = ""):
	from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry

	doc, summary, invoices = analyse(name)
	if summary["reasons"] or allocations(invoices):
		frappe.throw("Check statement exceptions and existing payment allocations.")
	tx, account = checked_bank(doc, summary, bank)
	pe = None
	for inv in invoices.values():
		if amount(inv.outstanding_amount) != amount(inv.rounded_total or inv.grand_total):
			frappe.throw("A full unpaid invoice is required.")
		part = get_payment_entry("Sales Invoice", inv.name, bank_account=account, reference_date=tx.date)
		if (
			part.paid_to != account
			or part.deductions
			or part.taxes
			or len(part.references) != 1
			or part.references[0].payment_term
			or amount(part.references[0].allocated_amount) != amount(inv.outstanding_amount)
		):
			frappe.throw("Review the invoice, payment terms, taxes or discounts manually.")
		if pe is None:
			pe = part
		else:
			pe.append("references", part.references[0].as_dict())
	pe.posting_date = pe.reference_date = tx.date
	pe.reference_no = tx.reference_number or tx.name
	pe.paid_amount = pe.received_amount = float(summary["net"])
	for field, ledger in (("fees", fee_account), ("shipping", shipping_account)):
		if not amount(summary[field]):
			continue
		if not ledger or not cost_center:
			frappe.throw("Choose an expense account and cost center.")
		expense = frappe.get_doc("Account", ledger)
		expense.check_permission("read")
		cc = frappe.get_doc("Cost Center", cost_center)
		cc.check_permission("read")
		if (
			expense.root_type != "Expense"
			or expense.company != doc.company
			or expense.disabled
			or expense.is_group
			or expense.account_currency != summary["currency"]
			or cc.company != doc.company
			or cc.is_group
			or cc.disabled
		):
			frappe.throw("Select active expense and cost center ledgers for this company.")
		pe.append(
			"deductions",
			dict(
				account=ledger,
				cost_center=cost_center,
				amount=float(summary[field]),
				description=f"{doc.name} · {field}",
			),
		)
	pe.set_amounts()
	if pe.difference_amount or pe.unallocated_amount:
		frappe.throw("Payment does not balance. Review in ERPNext.")
	return pe


@frappe.whitelist(methods=["POST"])
def reconcile(name: str, bank: str, payment: str):
	from erpnext.accounts.doctype.bank_reconciliation_tool.bank_reconciliation_tool import reconcile_vouchers

	doc, summary, invoices = analyse(name)
	if summary["reasons"]:
		frappe.throw("Refresh the statement review.")
	tx, account = checked_bank(doc, summary, bank)
	pe = frappe.get_doc("Payment Entry", payment, for_update=True)
	pe.check_permission("write")
	match = matching_receipt(doc, summary, invoices)
	if (
		not match
		or match.name != pe.name
		or pe.paid_to != account
		or (tx.reference_number or tx.name) != pe.reference_no
	):
		frappe.throw("Check the bank account, payment reference and invoice allocation.")
	result = reconcile_vouchers(
		bank, frappe.as_json([dict(payment_doctype="Payment Entry", payment_name=payment)])
	)
	if result.unallocated_amount or result.status != "Reconciled":
		frappe.throw("ERPNext could not fully allocate this receipt.")
	return result.status
