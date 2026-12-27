"""Operator-controlled picking, packing and courier handover."""
from collections import Counter
import frappe
from frappe.utils import flt, now_datetime
from erpnext.stock.get_item_details import get_conversion_factor


def account_defaults(customer):
    fields = ['custom_commerce_company','custom_commerce_warehouse','custom_commerce_carrier','default_price_list']
    if not customer or not frappe.db.has_column('Customer', fields[0]):
        return {}
    row = frappe.db.get_value('Customer',customer,fields,as_dict=True) or {}
    return {k:v for k,v in zip(('company','warehouse','carrier','selling_price_list'),
                              (row.get(f) for f in fields)) if v}


def demand(doc):
    required = Counter()
    for line in doc.items:
        if not line.item_code:
            frappe.throw('Map every item before picking')
        unit, stock = frappe.db.get_value('Item',line.item_code,['stock_uom','is_stock_item'])
        if not stock:
            continue
        factor = 1 if not line.uom or line.uom == unit else get_conversion_factor(
            line.item_code,line.uom,throw_if_missing=True)['conversion_factor']
        warehouse = line.get('warehouse') or doc.get('warehouse')
        if not warehouse or not line.qty or line.qty <= 0:
            frappe.throw('Check the warehouse and quantity on each line')
        required[(line.item_code,warehouse,unit)] += flt(line.qty * factor,6)
    return required


def stock_rows(doc):
    rows = []
    for (item,warehouse,unit),qty in demand(doc).items():
        actual,reserved = frappe.db.get_value('Bin',{'item_code':item,'warehouse':warehouse},
            ['actual_qty','reserved_stock']) or (0,0)
        own = 0
        if doc.doctype == 'Sales Order' and doc.docstatus == 1:
            reservations = frappe.get_all('Stock Reservation Entry',filters={'voucher_type':'Sales Order',
                'voucher_no':doc.name,'item_code':item,'warehouse':warehouse,'docstatus':1},
                fields=['reserved_qty','delivered_qty'])
            own = sum(max(0,flt(x.reserved_qty)-flt(x.delivered_qty)) for x in reservations)
        free = max(0,flt(actual)-max(0,flt(reserved)-own))
        rows.append(dict(item=item,warehouse=warehouse,unit=unit,qty=qty,available=free,actual=flt(actual),reserved=flt(reserved),own=own,
                         shortage=max(0,flt(qty-free,6))))
    return rows


def check_stock(doc):
    if frappe.db.get_single_value('Commerce Settings','block_stock_shortage'):
        if any(r['shortage'] for r in stock_rows(doc)):
            frappe.throw('Insufficient stock. Check the picking list in Dispatch Center.')


def allowed():
    if not frappe.has_permission('Bin','read'):
        frappe.throw('Stock read permission required',frappe.PermissionError)


@frappe.whitelist()
def picking(names: str):
    allowed()
    names = frappe.parse_json(names)
    if not isinstance(names,list) or not names:
        frappe.throw('Select orders to pick')
    totals = Counter()
    available = {}
    own = Counter()
    for name in set(names):
        order = frappe.get_doc('Commerce Order',name)
        order.check_permission('read')
        if order.handed_over_on or order.status == 'Rejected':
            frappe.throw('Remove rejected or dispatched orders from the picking list')
        doc = frappe.get_doc('Sales Order',order.sales_order) if order.sales_order else order
        doc.check_permission('read')
        if doc.docstatus == 2 or doc.get('per_delivered') or doc.status in ('Closed','On Hold'):
            frappe.throw('Pick only active orders with no previous deliveries')
        for row in stock_rows(doc):
            key = (row['item'],row['warehouse'],row['unit'])
            totals[key] += row['qty']
            available[key] = row
            own[key] += row["own"]
    result = []
    for (item,warehouse,unit),qty in sorted(totals.items()):
        row = available[(item,warehouse,unit)]
        actual,reserved = row['actual'],row['reserved']
        free = max(0, actual - max(0, reserved - own[(item,warehouse,unit)]))
        result.append(dict(item=item,warehouse=warehouse,unit=unit,qty=qty,actual=actual,
                           reserved=reserved,available=free,shortage=max(0,flt(qty-free,6))))
    return result


def active(name):
    order = frappe.get_doc('Commerce Order',name,for_update=True)
    order.check_permission('write')
    if not order.sales_order or not order.printed_on or order.handed_over_on:
        frappe.throw('Confirm printing first. An order can only be handed over once.')
    so = frappe.get_doc('Sales Order',order.sales_order,for_update=True)
    so.check_permission('read')
    if so.docstatus != 1 or so.status in ('Closed','On Hold') or so.customer != order.customer:
        frappe.throw('An active submitted Sales Order for this customer is required')
    return order,so


@frappe.whitelist(methods=['POST'])
def pack(name: str, scans: str):
    order,so = active(name)
    if order.packed_on or so.per_delivered:
        frappe.throw('Already packed or delivered')
    check_stock(so)
    needed = Counter()
    for (item,warehouse,unit),qty in demand(so).items():
        needed[item] += qty
    scanned = Counter()
    for value in scans.splitlines():
        code = value.strip()
        if not code:
            continue
        matches = frappe.get_all('Item Barcode',filters={'barcode':code},fields=['parent','uom'])
        if len(matches)!=1 or matches[0].parent not in needed:
            frappe.throw('Unrecognized or unexpected product barcode')
        item = matches[0].parent
        uom = matches[0].uom
        scanned[item] += get_conversion_factor(item,uom,throw_if_missing=True)['conversion_factor'] if uom else 1
    if not needed or scanned != needed:
        frappe.throw('The scanned products and quantities must match the full Sales Order')
    order.db_set(dict(packed_by=frappe.session.user,packed_on=now_datetime()))
    order.add_comment('Comment','Packing verified against Sales Order barcodes')


@frappe.whitelist(methods=['POST'])
def handover(name: str, tracking: str):
    order,so = active(name)
    from commerce_studio_360.readiness import guard
    guard(order)
    if not order.packed_on or so.per_delivered < 100 or not frappe.db.exists('Delivery Note Item',
            {'against_sales_order':so.name,'docstatus':1}):
        frappe.throw('Verify packing and submit the full Delivery Note first')
    if not tracking.strip() or tracking.strip()!=(order.tracking_number or '').strip():
        frappe.throw('Tracking number does not match the courier label')
    if frappe.db.exists('Commerce Order',{'dispatch_reference':tracking.strip().upper()}):
        frappe.throw('This tracking number has already been handed over')
    order.db_set(dict(handed_over_on=now_datetime(),handed_over_by=frappe.session.user,
                      dispatch_reference=tracking.strip().upper()))
    order.add_comment('Comment','Courier handover confirmed')


@frappe.whitelist(methods=['POST'])
def remember(name: str, row: str):
    order = frappe.get_doc('Commerce Order',name)
    order.check_permission('write')
    line = next((x for x in order.items if x.name==row),None)
    if not line or not line.item_code or not order.customer:
        frappe.throw('Save the selected ERPNext Item and Customer first')
    field = 'seller_sku' if line.seller_sku else 'external_sku'
    value = (line.get(field) or '').strip()
    if not value:
        frappe.throw('A seller or external SKU is required')
    item = frappe.get_doc('Item',line.item_code,for_update=True)
    item.check_permission('write')
    frappe.db.get_value('Customer',order.customer,'name',for_update=True)
    existing = frappe.get_all('Item Ecommerce SKU',filters={'customer':order.customer,'enabled':1},
        or_filters=[[k,'=',value] for k in ('seller_sku','external_sku','barcode','marketplace_product_id','platform_variant_id')],
        fields=['parent','marketplace'])
    for alias in existing:
        if not alias.marketplace or alias.marketplace==order.marketplace:
            frappe.throw('This customer SKU is already mapped. Review the Ecommerce tab on Item.')
    item.append('ecommerce_skus',dict(customer=order.customer,marketplace=order.marketplace,enabled=1,
        contribution_sku=line.get('contribution_sku'),attributes=line.get('attributes'),**{field:value}))
    item.save()
    return item.name


@frappe.whitelist(methods=['POST'])
def labels(names: str):
    import base64
    import io
    from pypdf import PdfWriter
    from commerce_studio_360.dispatch import source
    names = frappe.parse_json(names)
    if not isinstance(names,list) or not 1 <= len(names) <= 30 or len(set(names)) != len(names):
        frappe.throw('Select between 1 and 30 different orders')
    writer = PdfWriter()
    events, seen, shipments = {}, set(), set()
    for name in names:
        doc = frappe.get_doc('Commerce Order',name)
        doc.check_permission('write')
        from commerce_studio_360.readiness import guard
        guard(doc)
        if doc.printed_on or not doc.sales_order or doc.handed_over_on:
            frappe.throw('Bulk printing is for unprinted confirmed orders only')
        so = frappe.get_doc('Sales Order',doc.sales_order)
        so.check_permission('read')
        reference = (doc.tracking_number or '').strip().upper()
        if reference and (reference in shipments or frappe.db.exists('Commerce Order',{'dispatch_reference':reference})):
            frappe.throw('Duplicate tracking number. Review the shipment before printing.')
        shipments.add(reference)
        if so.customer != doc.customer or so.docstatus!=1 or so.status in ('Closed','On Hold') or so.per_delivered:
            frappe.throw('Only active submitted orders awaiting dispatch can be printed together')
        reader,pages,digest = source(doc)
        for page in pages:
            key = (digest or doc.courier_pdf or doc.source_file,page)
            if key in seen:
                frappe.throw('Two orders reference the same PDF page. Review separately.')
            seen.add(key)
            writer.add_page(reader.pages[page-1])
        events[name]=(frappe.session.user,name,digest,pages,doc.modified)
    output=io.BytesIO()
    writer.write(output)
    token=frappe.generate_hash(length=32)
    frappe.cache.set_value('commerce-run:'+token,(frappe.session.user,events),expires_in_sec=900)
    return dict(token=token,pdf=base64.b64encode(output.getvalue()).decode(),count=len(events))


@frappe.whitelist(methods=['POST'])
def confirm_labels(token: str):
    from commerce_studio_360.dispatch import confirm_print
    run=frappe.cache.get_value('commerce-run:'+token)
    if not run or run[0]!=frappe.session.user:
        frappe.throw('Reopen the print preview')
    for name,event in sorted(run[1].items()):
        key=frappe.generate_hash(length=32)
        frappe.cache.set_value('commerce-print:'+key,event,expires_in_sec=60)
        confirm_print(name,key)
    frappe.cache.delete_value('commerce-run:'+token)
