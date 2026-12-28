"""Run only from a disposable Frappe sites directory prepared per docs/ISOLATED_TEST.md."""

import io
import os
from pathlib import Path

import frappe
from frappe.utils import today


def run():
	root = Path(os.environ["COMMERCE_TEST_ROOT"]).resolve()
	if (
		root / "sites" != Path.cwd().resolve()
		or not (root / "m.sock").is_socket()
		or not (root / "r.sock").is_socket()
	):
		raise RuntimeError("Private test database and cache sockets required")
	frappe.init(site="test-c360.local")
	if (
		not frappe.conf.allow_tests
		or frappe.conf.db_name != "c360test"
		or frappe.conf.db_socket != str(root / "m.sock")
		or not frappe.conf.pause_scheduler
		or not frappe.conf.mute_emails
		or any(
			frappe.conf[k] != "unix://" + str(root / "r.sock")
			for k in ("redis_cache", "redis_queue", "redis_socketio")
		)
	):
		raise RuntimeError("Disposable test configuration required")
	frappe.connect()
	try:
		if (
			frappe.db.sql("select database()")[0][0] != "c360test"
			or frappe.get_all("Company", pluck="name") != ["Example Trading"]
			or frappe.db.count("Commerce Order")
		):
			raise RuntimeError("Empty synthetic company required")
		lifecycle()
	finally:
		frappe.db.rollback()
		frappe.destroy()


def payment_trial(co, customer, new):
	from commerce_studio_360 import payout_accounting as accounting
	from commerce_studio_360 import statements

	frappe.db.savepoint("payout_trial")
	bank = new("Bank", bank_name="Synthetic Bank")
	account = frappe.db.get_value("Company", co, "default_bank_account")
	bank_account = new(
		"Bank Account",
		account_name="Synthetic Deposit",
		bank=bank.name,
		company=co,
		is_company_account=1,
		account=account,
	)
	tx = new(
		"Bank Transaction",
		company=co,
		bank_account=bank_account.name,
		date=today(),
		reference_number="DEMO001",
		currency="GBP",
		deposit=36,
		withdrawal=0,
		description="Synthetic receipt",
	)
	tx.submit()
	csv = "marketplace,external_order_id,currency,gross,fees,shipping,refunds,net_paid\nDemo,TEST-100,GBP,40,3,1,0,36"
	saved = statements.save(co, customer, csv, "DEMO-TEST", today())
	plan = accounting.inspect_statement(saved)
	assert plan.get("can_prepare") and len(plan["deposits"]) == 1, plan
	assert float(plan["contribution"]) == 16, plan
	expense = frappe.db.get_value(
		"Account",
		dict(company=co, root_type="Expense", is_group=0, account_type=["in", ["Expense Account", ""]]),
		"name",
	)
	cc = frappe.db.get_value("Company", co, "cost_center")
	receipt = accounting.prepare(saved, tx.name, expense, expense, cc)
	assert (
		receipt.is_new()
		and receipt.paid_amount == 36
		and receipt.total_allocated_amount == 40
		and receipt.difference_amount == 0
	)
	receipt.insert()
	assert not accounting.inspect_statement(saved).get("can_prepare")
	receipt.submit()
	assert accounting.inspect_statement(saved)["receipt"] == receipt.name
	assert accounting.reconcile(saved, tx.name, receipt.name) == "Reconciled"
	assert not frappe.db.get_value("Bank Transaction", tx.name, "unallocated_amount")
	balances = {}
	for row in frappe.get_all(
		"GL Entry",
		filters=dict(voucher_type="Payment Entry", voucher_no=receipt.name, is_cancelled=0),
		fields=["account", "debit", "credit"],
	):
		balances[row.account] = balances.get(row.account, 0) + row.debit - row.credit
	assert balances[account] == 36 and balances[expense] == 4 and balances[receipt.paid_from] == -40, balances
	assert accounting.inspect_statement(saved)["linked_deposits"][0].name == tx.name
	try:
		accounting.reconcile(saved, tx.name, receipt.name)
	except frappe.ValidationError:
		pass
	else:
		raise AssertionError("Duplicate reconciliation accepted")
	print("payout: 40 invoice, 36 receipt, 4 expenses, 16 contribution, reconciled")
	frappe.db.rollback(save_point="payout_trial")


def lifecycle():
	from erpnext.accounts.doctype.payment_entry.payment_entry import get_payment_entry
	from erpnext.selling.doctype.sales_order.sales_order import make_delivery_note, make_sales_invoice
	from frappe.utils.file_manager import save_file
	from reportlab.pdfgen import canvas

	from commerce_studio_360 import api, dispatch, fulfilment, ledger, order_review, workflow

	co = "Example Trading"
	warehouse = "Stores - EXT"

	def new(dt, **kw):
		return frappe.get_doc(dict(doctype=dt, **kw)).insert()

	c = new(
		"Customer",
		customer_name="Example Buyer",
		customer_type="Company",
		customer_group="Commercial",
		territory="United Kingdom",
		default_price_list="Standard Selling",
	)
	item = new(
		"Item",
		item_code="TEST-C360",
		item_name="Example Duvet",
		item_group="Consumable",
		stock_uom="Nos",
		is_stock_item=1,
		barcodes=[dict(barcode="123450001")],
	)
	new("Item Price", price_list="Standard Selling", item_code=item.name, price_list_rate=20)
	new(
		"Stock Entry",
		company=co,
		stock_entry_type="Material Receipt",
		items=[dict(item_code=item.name, t_warehouse=warehouse, qty=5, basic_rate=10)],
	).submit()
	frappe.db.set_single_value("Commerce Settings", "require_packing", 1)
	name = workflow.receive(
		c.name,
		"TEST-100",
		[dict(product_name="Example Duvet", barcode="123450001", qty=2)],
		"Demo",
		dict(
			company=co,
			warehouse=warehouse,
			carrier="Test Courier",
			tracking_number="TEST-001122",
			shipping_address="Example Street",
		),
	)["order"]
	print("order", name)

	def get():
		return frappe.get_doc("Commerce Order", name)

	def step(expected):
		r = ledger.report(order=name)[0]
		print("step", r.action)
		assert r.action == expected

	buf = io.BytesIO()
	pdf = canvas.Canvas(buf)
	pdf.drawString(50, 500, "DEMO TEST-001122")
	pdf.save()
	url = save_file("test-shipment.pdf", buf.getvalue(), "Commerce Order", name, is_private=1).file_url
	doc = get()
	doc.courier_pdf = url
	doc.save()
	assert get().items[0].wholesale_rate == 20
	order_review.save_review(name, str(get().modified), dict(identity_verified=1))
	step("Approve for Draft")
	api.mark_order_ready_for_draft(name)
	step("Create Sales Order Draft")
	so = api.create_sales_order_draft(name)["sales_order"]
	assert api.create_sales_order_draft(name)["already_created"]
	doc = frappe.get_doc("Sales Order", so)
	assert doc.grand_total == 40
	doc.submit()
	step("Print PDF")
	dispatch.confirm_print(name, dispatch.preview(name)["token"])
	step("Verify packing")
	fulfilment.pack(name, "123450001\n123450001")
	step("Create Delivery Note")
	dn = make_delivery_note(so)
	dn.insert()
	dn.submit()
	step("Courier handover")
	fulfilment.handover(name, "TEST-001122")
	step("Create Sales Invoice")
	si = make_sales_invoice(so)
	si.insert()
	si.submit()
	step("Record payment")
	payment_trial(co, c.name, new)
	pe = get_payment_entry("Sales Invoice", si.name)
	pe.reference_no = "TESTPAY"
	pe.reference_date = today()
	pe.insert()
	pe.submit()
	step("Complete")
	assert frappe.db.get_value("Sales Invoice", si.name, "outstanding_amount") == 0
	assert frappe.db.get_value("Bin", {"item_code": item.name, "warehouse": warehouse}, "actual_qty") == 3
	print("paid", si.name, pe.name)
	from commerce_studio_360 import claims, settlements, statements

	csv = "marketplace,external_order_id,currency,gross,fees,shipping,refunds,net_paid\nDemo,TEST-100,GBP,50,7,3,0,40"
	saved = statements.save(co, c.name, csv, "DEMO1", today())
	result = statements.review(saved)
	line = result["rows"][0]
	assert not line["issues"] and line["sales_order"] == so and line["invoices"][0]["payments"] == [pe.name]
	print("matched", saved)
	claim = new(
		"Commerce Claim",
		commerce_order=name,
		item_code=item.name,
		qty=1,
		reason="Damaged",
		request_type="Return and credit",
		details="Synthetic test",
	)
	claims.decide(claim.name, "Approved", "Test approved")
	for field, source in [("return_note", dn.name), ("credit_note", si.name)]:
		v = claims.make_draft(claim.name, field, source)
		print("draft", v)
		returned = frappe.get_doc(v["doctype"], v["name"])
		returned.submit()
	assert frappe.db.get_value("Bin", {"item_code": item.name, "warehouse": warehouse}, "actual_qty") == 4
	print("credit outstanding", frappe.db.get_value("Sales Invoice", returned.name, "outstanding_amount"))
	refund = settlements.refund(claim.name)
	refund.reference_no = "REFUND"
	refund.reference_date = today()
	refund.insert()
	refund.submit()
	assert frappe.db.get_value("Sales Invoice", returned.name, "outstanding_amount") == 0
	claims.decide(claim.name, "Resolved", "Test complete")
	print("refund complete")
	current = statements.review(saved)["rows"][0]
	assert any(i["name"] == returned.name and refund.name in i["payments"] for i in current["invoices"])
	assert pe.paid_amount == 40 and refund.paid_amount == 20
	print("credit and refund linked")


if __name__ == "__main__":
	run()
