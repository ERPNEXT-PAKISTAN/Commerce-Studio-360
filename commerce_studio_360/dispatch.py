"""Live ERPNext fulfilment and operator-confirmed courier printing."""
import io
import frappe
from frappe.utils import now_datetime


def linked(dt, names, fields):
    if not names or not frappe.has_permission(dt, 'read'):
        return {}
    return {r.name: r for r in frappe.get_list(dt, filters={'name': ['in', list(names)]},
        fields=['name', 'status', 'docstatus', *fields], limit_page_length=0)}


def children(dt, field, sales):
    if not sales or not frappe.has_permission(dt, 'read'):
        return {}
    pairs = frappe.get_all(dt+' Item', filters={field: ['in', list(sales)], 'docstatus': ['<', 2]},
                           fields=['parent', field])
    docs = linked(dt, {r.parent for r in pairs}, ['outstanding_amount','currency','is_return'] if dt=='Sales Invoice' else ['is_return'])
    grouped = {}
    for row in pairs:
        doc = docs.get(row.parent)
        if doc and not doc.is_return:
            grouped.setdefault(row[field], {})[doc.name] = doc
    return grouped


def step(r, so):
    if not r.sales_order:
        return {'Reviewed':'Approve for Draft','Ready for Draft':'Create Sales Order Draft',
                'Rejected':'Rejected'}.get(r.status, 'Review')
    if not so or so.docstatus != 1 or so.status in ('Closed', 'On Hold'):
        return 'Open Sales Order'
    if not r.printed_on:
        return 'Print PDF' if r.pdf else 'Attach courier PDF'
    if r.get('packing_required') and not r.get('packed_on'):
        return 'Check delivery' if so.per_delivered else 'Verify packing'
    if any(not d.docstatus for d in r.deliveries):
        return 'Open Delivery Note'
    if so.per_delivered < 100:
        return 'Create Delivery Note'
    if r.get('packing_required') and r.get('packed_on') and not r.get('handed_over_on'):
        return 'Courier handover'
    if any(not d.docstatus for d in r.invoices):
        return 'Open Sales Invoice'
    if so.per_billed < 100:
        return 'Create Sales Invoice'
    if not r.invoices:
        return 'Check invoices'
    if any(d.outstanding_amount > 0 for d in r.invoices):
        return 'Record payment'
    return 'Complete'


@frappe.whitelist()
def orders(batch: str | None = None, order: str | None = None):
    filters = {}
    if batch:
        filters['import_batch'] = batch
    if order:
        filters['name'] = order
    rows = frappe.get_list('Commerce Order', filters=filters, fields=['name','customer','status',
        'marketplace','external_order_id','import_batch','sales_order','tracking_number','carrier',
        'shipment_status','shipment_note','shipment_updated','shipment_checked','weight_kg','modified','packed_on','handed_over_on','source_file','source_pages','courier_pdf','printed_on','printed_by','printed_pages','creation'],
        order_by='creation desc', limit_page_length=0)
    sales = linked('Sales Order',{r.sales_order for r in rows if r.sales_order},['per_delivered','per_billed'])
    dn = children('Delivery Note','against_sales_order',sales)
    si = children('Sales Invoice','sales_order',sales)
    required = frappe.db.get_single_value('Commerce Settings','require_packing')
    for r in rows:
        r.packing_required = required
        so = sales.get(r.sales_order)
        r.pdf = bool((r.courier_pdf or r.source_file or '').lower().endswith('.pdf') and (r.courier_pdf or r.source_pages))
        r.deliveries = list(dn.get(r.sales_order,{}).values())
        r.invoices = list(si.get(r.sales_order,{}).values())
        r.sales_status = so.status if so else None
        r.action = step(r,so)
        r.payment = ', '.join(sorted({d.status for d in r.invoices})) or 'Not invoiced'
        r.print_status = 'Printed' if r.printed_on else 'Not printed'
        r.pop('source_file')
        r.pop('courier_pdf')
    return rows


def source(doc):
    from pypdf import PdfReader
    url = doc.courier_pdf or doc.source_file
    if not url or not url.startswith('/private/files/') or not url.lower().endswith('.pdf'):
        frappe.throw('Attach a private courier PDF first')
    file = frappe.get_doc('File', {'file_url': url, 'is_private': 1})
    file.check_permission('read')
    reader = PdfReader(io.BytesIO(file.get_content()))
    pages = list(range(1,len(reader.pages)+1)) if doc.courier_pdf else [
        int(n) for n in (doc.source_pages or '').split(',') if n.strip().isdigit()]
    if not pages or min(pages)<1 or max(pages)>len(reader.pages):
        frappe.throw('Check the source page numbers before printing')
    return reader, pages, file.content_hash


@frappe.whitelist()
def preview(name: str, selection: str = ''):
    import base64
    from pypdf import PdfWriter
    doc = frappe.get_doc('Commerce Order', name)
    doc.check_permission('read')
    from commerce_studio_360.readiness import guard
    guard(doc)
    reader, allowed, digest = source(doc)
    pages = list(dict.fromkeys(int(n) for n in selection.split(','))) if selection else allowed
    if not set(pages).issubset(allowed):
        frappe.throw('These pages do not belong to this order')
    writer = PdfWriter()
    for n in pages:
        writer.add_page(reader.pages[n-1])
    output = io.BytesIO()
    writer.write(output)
    token = frappe.generate_hash(length=32)
    frappe.cache.set_value('commerce-print:'+token, (frappe.session.user, name, digest, pages, doc.modified),
                           expires_in_sec=900)
    return dict(pdf=base64.b64encode(output.getvalue()).decode(), pages=pages, token=token)


@frappe.whitelist(methods=['POST'])
def confirm_print(name: str, token: str, reason: str = ''):
    doc = frappe.get_doc('Commerce Order', name, for_update=True)
    doc.check_permission('write')
    from commerce_studio_360.readiness import guard
    guard(doc)
    if doc.printed_on and not reason.strip():
        frappe.throw('Enter the reason for this reprint')
    event = frappe.cache.get_value('commerce-print:'+token)
    if not event or event[:2] != (frappe.session.user,name) or event[4] != doc.modified or event[2] != source(doc)[2]:
        frappe.throw('Reopen the current courier PDF before confirming')
    if not doc.sales_order:
        frappe.throw('Create the Sales Order first')
    so = frappe.get_doc('Sales Order',doc.sales_order,for_update=True)
    so.check_permission('read')
    if so.docstatus != 1 or so.status in ('Closed','On Hold') or so.customer != doc.customer:
        frappe.throw('Submit an active Sales Order for this customer before confirming printing')
    if not doc.printed_on and so.per_delivered:
        frappe.throw('Check the existing delivery before printing a new dispatch')
    pages = ','.join(map(str,event[3]))
    doc.db_set(dict(printed_on=now_datetime(),printed_by=frappe.session.user,printed_pages=pages))
    doc.add_comment('Comment', 'Courier PDF print confirmed for pages '+pages+(' · '+frappe.utils.escape_html(reason) if reason else ''))
    frappe.cache.delete_value('commerce-print:'+token)


@frappe.whitelist(methods=['POST'])
def attach(name: str, file_url: str):
    doc = frappe.get_doc('Commerce Order', name, for_update=True)
    doc.check_permission('write')
    if doc.printed_on or doc.courier_pdf:
        frappe.throw('A courier document is already recorded')
    file = frappe.get_doc('File', {'file_url':file_url, 'attached_to_doctype':doc.doctype,
                                  'attached_to_name':name,'is_private':1})
    file.check_permission('read')
    doc.courier_pdf = file.file_url
    source(doc)
    doc.db_set('courier_pdf',file.file_url)
