"""Customer copies, generated in memory after checking party and print access."""

from hashlib import sha256
from io import BytesIO
from xml.sax.saxutils import escape

import frappe
from frappe.www.printview import validate_print_permission
from reportlab.graphics.barcode import createBarcodeDrawing
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from commerce_studio_360.account import date_range, statement
from commerce_studio_360.api import _portal_customer

INK = "#27253E"
PLUM = "#492D50"
TEAL = "#00796F"
LIGHT = "#EEF6F5"
W, H = A4
WIDTH = W - 80


def fonts():
	for name, suffix in [("CS", ""), ("CSB", "-Bold")]:
		if name not in pdfmetrics.getRegisteredFontNames():
			pdfmetrics.registerFont(TTFont(name, f"/usr/share/fonts/truetype/dejavu/DejaVuSans{suffix}.ttf"))


def text(value, bold=False, size=9, color=INK, right=False):
	return Paragraph(
		escape(str(value if value is not None else "")).replace("\n", "<br/>"),
		ParagraphStyle(
			"cell",
			fontName="CSB" if bold else "CS",
			fontSize=size,
			leading=size * 1.45,
			textColor=HexColor(color),
			alignment=2 if right else 0,
		),
	)


def grid(labels, rows, widths, numbers=()):
	data = [[text(v, True, 8, "#FFFFFF", i in numbers) for i, v in enumerate(labels)]]
	for row in rows:
		data.append([text(v, False, 8.5, INK, i in numbers) for i, v in enumerate(row)])
	t = Table(data, colWidths=[WIDTH * x / 100 for x in widths], repeatRows=1, splitInRow=1)
	t.setStyle(
		TableStyle(
			[
				("BACKGROUND", (0, 0), (-1, 0), HexColor(PLUM)),
				("ROWBACKGROUNDS", (0, 1), (-1, -1), [HexColor("#F6F5F8"), HexColor("#FFFFFF")]),
				("VALIGN", (0, 0), (-1, -1), "TOP"),
				("TOPPADDING", (0, 0), (-1, -1), 8),
				("BOTTOMPADDING", (0, 0), (-1, -1), 8),
			]
		)
	)
	return t


def summary(rows):
	table = Table(
		[
			[text(k, True, 9, TEAL if i == len(rows) - 1 else INK), text(v, True, 10, INK, True)]
			for i, (k, v) in enumerate(rows)
		],
		colWidths=[152, 145],
		hAlign="RIGHT",
	)
	table.setStyle(
		TableStyle(
			[
				("BACKGROUND", (0, -1), (-1, -1), HexColor(LIGHT)),
				("TOPPADDING", (0, 0), (-1, -1), 6),
				("BOTTOMPADDING", (0, 0), (-1, -1), 6),
			]
		)
	)
	return table


def build(title, ref, customer, story):
	buf = BytesIO()
	doc = SimpleDocTemplate(
		buf,
		pagesize=A4,
		leftMargin=34,
		rightMargin=34,
		topMargin=119,
		bottomMargin=99,
		title=title + " " + ref,
		author="Commerce Studio 360",
	)
	code = (
		ref
		if ref.isascii() and ref.isprintable() and len(ref) <= 32
		else "CS-" + sha256(ref.encode()).hexdigest()[:16]
	)
	qr = createBarcodeDrawing("QR", value=ref, width=74, height=74, barBorder=4)
	bar = createBarcodeDrawing("Code128", value=code, barHeight=29, barWidth=1.25, quiet=True)

	def frame(c, d):
		c.saveState()
		c.setFillColor(HexColor(PLUM))
		c.rect(0, H - 104, W, 104, fill=1, stroke=0)
		c.setFillColor(HexColor(TEAL))
		c.rect(0, H - 108, W, 4, fill=1, stroke=0)
		c.setFillColor(HexColor("#A8E9DC"))
		c.setFont("CSB", 8)
		c.drawString(40, H - 25, "C O M M E R C E   /   3 6 0     •     CUSTOMER COPY")
		c.setFillColorRGB(1, 1, 1)
		c.setFont("CSB", 23)
		c.drawString(39, H - 57, title)
		c.setFont("CS", min(11, 420 / max(1, pdfmetrics.stringWidth(ref, "CS", 1))))
		c.drawString(40, H - 83, ref)
		c.roundRect(W - 115, H - 90, 76, 76, 5, fill=1, stroke=0)
		qr.drawOn(c, W - 114, H - 89)
		c.setStrokeColor(HexColor("#DFDDE6"))
		c.line(40, 83, W - 40, 83)
		c.saveState()
		c.setFillColorRGB(0, 0, 0)
		c.translate(35, 39)
		c.scale(min(1, 360 / bar.width), 1)
		bar.drawOn(c, 0, 0)
		c.restoreState()
		c.setFillColor(HexColor(INK))
		c.setFont("CS", 8)
		c.drawString(40, 26, code)
		c.setFont("CSB", 9)
		c.drawRightString(W - 40, 53, "Page " + str(d.page))
		c.setFont("CS", 8)
		c.drawRightString(W - 40, 35, "Scan for document reference")
		c.restoreState()

	doc.build(story, onFirstPage=frame, onLaterPages=frame)
	return buf.getvalue()


def money(n):
	return f"{n or 0:,.2f}"


def invoice_story(d):
	delivery = d.doctype == "Delivery Note"
	address = frappe.utils.strip_html(d.address_display or "") if d.get("address_display") else ""
	story = [text(d.company, True, 16, PLUM), Spacer(1, 10)]
	date = d.get("posting_date") or d.get("transaction_date")
	due = d.get("due_date") or d.get("delivery_date")
	meta = [("Date", date), ("Status", d.status), ("Currency", d.currency)]
	if due:
		meta.append(("Due date" if d.get("due_date") else "Delivery date", due))
	story.extend(
		[
			grid([k for k, v in meta], [[v for k, v in meta]], [100 / len(meta)] * len(meta)),
			Spacer(1, 14),
			text("CUSTOMER", True, 8, TEAL),
			text(d.customer_name or d.customer, True, 12),
			text(address),
		]
	)
	if d.get("shipping_address"):
		story.extend(
			[Spacer(1, 8), text("SHIP TO", True, 8, TEAL), text(frappe.utils.strip_html(d.shipping_address))]
		)
	for field, label in [
		("po_no", "Customer reference"),
		("return_against", "Return against"),
		("tax_id", "Customer tax ID"),
		("company_tax_id", "Company tax ID"),
	]:
		if d.get(field):
			story.append(text(label + "  ·  " + d.get(field)))
	story.append(Spacer(1, 15))
	rows = []
	for i in d.items:
		product = i.item_name or i.item_code
		if i.item_code != product:
			product += "\n" + i.item_code
		link = i.get("sales_order") or i.get("against_sales_order")
		if link:
			product += "\n" + link
		line = [i.idx, product, f"{i.qty:g} {i.uom}"]
		if not delivery:
			line.extend([money(i.rate), money(i.amount)])
		rows.append(line)
	story.append(
		grid(["#", "Item / reference", "Quantity"], rows, [7, 69, 24], [2])
		if delivery
		else grid(
			["#", "Item / reference", "Quantity", "Rate", "Amount"], rows, [6, 40, 17, 17, 20], [2, 3, 4]
		)
	)
	story.append(Spacer(1, 12))
	totals = [("Total quantity", f"{d.total_qty:g}")]
	if not delivery:
		totals.append(("Net total", money(d.net_total)))
		if d.total_taxes_and_charges:
			totals.append(("Taxes and charges", money(d.total_taxes_and_charges)))
		totals.append(("Grand total", d.currency + " " + money(d.grand_total)))
		if d.rounded_total and d.rounded_total != d.grand_total:
			totals.append(("Rounded total", money(d.rounded_total)))
		if d.get("outstanding_amount") is not None:
			totals.append(
				("Outstanding", (d.party_account_currency or d.currency) + " " + money(d.outstanding_amount))
			)
	story.append(summary(totals))
	return story


def send(ref, content):
	frappe.local.response.update(
		type="download",
		filename=frappe.scrub(ref) + ".pdf",
		filecontent=content,
		content_type="application/pdf",
	)


@frappe.whitelist()
def download(kind: str, name: str):
	customer = _portal_customer()
	dt = {"order": "Sales Order", "invoice": "Sales Invoice", "delivery": "Delivery Note"}.get(kind)
	if not dt or not frappe.db.exists(dt, dict(name=name, customer=customer, docstatus=1)):
		frappe.throw("Document unavailable", frappe.PermissionError)
	d = frappe.get_doc(dt, name)
	validate_print_permission(d)
	fonts()
	title = ("Credit note" if kind == "invoice" else "Delivery return") if d.get("is_return") else dt
	send(d.name, build(title, d.name, customer, invoice_story(d)))


@frappe.whitelist()
def account_statement(start: str = "", end: str = ""):
	customer = _portal_customer()
	start, end = date_range(start, end)
	ledgers = statement(customer, start, end)
	fonts()
	ref = "ST-" + str(end) + "-" + sha256(f"{customer}|{start}|{end}".encode()).hexdigest()[:8].upper()
	story = [
		text(customer, True, 16, PLUM),
		text(f"{start or 'Beginning of account'} through {end}"),
		text("Negative balances indicate credit. Amounts are in the account currency.", False, 8, TEAL),
	]
	if not ledgers:
		story.append(text("No posted entries."))
	for ledger in ledgers:
		story.extend(
			[
				Spacer(1, 15),
				text(ledger["company"] + "  /  " + ledger["currency"], True, 12),
				text("Opening balance   " + money(ledger["opening"])),
				Spacer(1, 8),
			]
		)
		rows = [
			[
				r["date"],
				r["kind"] + "\n" + r["reference"],
				money(r["debit"]),
				money(r["credit"]),
				money(r["balance"]),
			]
			for r in ledger["rows"]
		]
		if rows:
			story.append(
				grid(
					["Date", "Document", "Debit", "Credit", "Balance"], rows, [14, 25, 19, 19, 23], [2, 3, 4]
				)
			)
		story.append(summary([("Closing balance", money(ledger["balance"]))]))
	send(ref, build("Account statement", ref, customer, story))
