"""Staff decisions and reseller-scoped after-sales requests."""
import frappe
from frappe.utils import flt, today
from commerce_studio_360.api import _portal_customer

TARGETS = {'return_note':'Delivery Note','credit_note':'Sales Invoice','replacement':'Sales Order'}
STEPS = {'Exchange':['return_note','replacement'],'Return and credit':['return_note','credit_note'],'Return only':['return_note'],
         'Credit only':['credit_note'],'Replacement':['replacement'],'Other issue':[]}


@frappe.whitelist()
def portal():
    customer = _portal_customer()
    orders = frappe.get_all('Commerce Order',filters={'customer':customer,'status':['!=','Rejected']},
        fields=['name','external_order_id'],order_by='creation desc')
    items = {}
    if orders:
        for row in frappe.get_all('Commerce Order Item',filters={'parenttype':'Commerce Order',
                'parent':['in',[o.name for o in orders]]},fields=['parent','item_code','qty','product_name']):
            if row.item_code:
                items.setdefault(row.parent,[]).append(row)
    claims = frappe.get_all('Commerce Claim',filters={'customer':customer},
        fields=['name','customer','commerce_order','item_code','qty','request_type','status','response','credit_note','exchange_item'],order_by='creation desc')
    from commerce_studio_360.recovery import refunds
    refunds(claims)
    for c in claims:
        c.pop("customer",None)
        c.pop("credit_note",None)
    return dict(orders=orders,items=items,claims=claims)


@frappe.whitelist(methods=['POST'])
def request_claim(order: str, item: str, qty: str | float, request_type: str, reason: str, details: str):
    customer = _portal_customer()
    if not frappe.db.exists('Commerce Order',{'name':order,'customer':customer}):
        frappe.throw('Order access denied',frappe.PermissionError)
    if not details.strip() or len(details)>2000:
        frappe.throw('Describe the issue in 1 to 2000 characters')
    claim = frappe.get_doc(dict(doctype='Commerce Claim',commerce_order=order,item_code=item,
        qty=flt(qty),request_type=request_type,reason=reason,details=details.strip()))
    claim.flags.portal_customer = customer
    claim.insert(ignore_permissions=True)
    return claim.name


def locked(name):
    claim = frappe.get_doc('Commerce Claim',name,for_update=True)
    claim.check_permission('write')
    order = frappe.get_doc('Commerce Order',claim.commerce_order)
    order.check_permission('read')
    if order.customer!=claim.customer or order.status=='Rejected':
        frappe.throw('Check the original order and customer')
    return claim,order


def remaining(claim):
    for field in STEPS[claim.request_type]:
        key = claim.get(field)
        if not key:
            return field
        doc = frappe.get_doc(TARGETS[field],key)
        doc.check_permission('read')
        if doc.docstatus==2:
            return field
        if doc.docstatus!=1:
            frappe.throw('Submit the linked draft in ERPNext first')
        if doc.customer!=claim.customer or len(doc.items)!=1:
            frappe.throw('Check the linked document customer and rows')
        row = doc.items[0]
        expected = claim.qty if field=='replacement' else -claim.qty
        code = claim.exchange_item if field=="replacement" and claim.request_type=="Exchange" else claim.item_code
        if row.item_code!=code or row.qty!=expected or row.uom!=claim.uom:
            frappe.throw('The linked product or quantity has changed')
        if field=='replacement':
            if doc.grand_total or not row.is_free_item:
                frappe.throw('Check the no-charge replacement')
        else:
            reference = row.against_sales_order if field=='return_note' else row.sales_order
            if not doc.is_return or reference!=claim.sales_order or not doc.return_against:
                frappe.throw('The return must refer to the original Sales Order')
            if field=='credit_note' and doc.update_stock:
                frappe.throw('A financial credit must not return stock a second time')
    return None


@frappe.whitelist(methods=['POST'])
def decide(name: str, action: str, response: str, exchange_item: str = ''):
    claim,order = locked(name)
    if not response.strip():
        frappe.throw('Enter a response for the customer')
    if action in ('Approved','Rejected') and claim.status=='Open':
        values = dict(status=action,reviewer=frappe.session.user,sales_order=order.sales_order)
        if action=='Approved' and claim.request_type=='Exchange':
            if not exchange_item:
                frappe.throw('Choose an exchange item')
            product = frappe.get_doc('Item',exchange_item)
            product.check_permission('read')
            if product.disabled or not product.is_sales_item or product.has_variants or product.stock_uom!=claim.uom:
                frappe.throw('Select an active sales item with the original unit of measure')
            values['exchange_item']=product.name
    elif action=='Resolved' and claim.status=='Approved':
        if remaining(claim):
            frappe.throw('Complete the required resolution documents first')
        values = dict(status=action)
    else:
        frappe.throw('This claim has changed. Reload the claim.')
    values['response']=response.strip()
    claim.db_set(values)
    claim.add_comment('Comment',action+' · '+frappe.utils.escape_html(response))
    return action


def sources_for(claim, order, field):
    dt = TARGETS[field]
    reference = 'against_sales_order' if field=='return_note' else 'sales_order'
    names = frappe.get_all(dt+' Item',filters={reference:order.sales_order,'docstatus':1,
        'item_code':claim.item_code,'uom':claim.uom},pluck='parent')
    if not names:
        return []
    return frappe.get_list(dt,filters={'name':['in',names],'customer':claim.customer,
        'company':order.company,'docstatus':1,'is_return':0},pluck='name',limit_page_length=0)


@frappe.whitelist()
def options(name: str):
    claim,order = locked(name)
    if claim.status!='Approved':
        frappe.throw('Approve the claim first')
    field = remaining(claim)
    if not field:
        return {}
    if not order.sales_order:
        frappe.throw('A linked Sales Order is required')
    return dict(field=field,doctype=TARGETS[field],sources=[] if field=='replacement' else sources_for(claim,order,field))


@frappe.whitelist(methods=['POST'])
def make_draft(name: str, field: str, source: str = ''):
    claim,order = locked(name)
    if claim.status!='Approved' or field not in TARGETS or field!=remaining(claim) or not order.sales_order:
        frappe.throw('Reload the approved claim and check the next action')
    so=frappe.get_doc('Sales Order',order.sales_order,for_update=True)
    so.check_permission('read')
    if so.docstatus!=1 or so.customer!=claim.customer or so.company!=order.company:
        frappe.throw('A submitted Sales Order for this customer is required')
    if not frappe.has_permission(TARGETS[field], 'create'):
        frappe.throw('Document creation permission required',frappe.PermissionError)
    if field=='replacement':
        lines=[r for r in so.items if r.item_code==claim.item_code and r.uom==claim.uom]
        if not lines or claim.qty>sum(r.qty for r in lines):
            frappe.throw('Check the original Sales Order item and quantity')
        doc=frappe.get_doc(dict(doctype='Sales Order',customer=so.customer,company=so.company,
            currency=so.currency,selling_price_list=so.selling_price_list,delivery_date=today(),
            ignore_pricing_rule=1,remarks='No-charge replacement for '+so.name+' · '+claim.name,
            items=[dict(item_code=claim.exchange_item if claim.request_type=="Exchange" else claim.item_code,qty=claim.qty,uom=claim.uom,warehouse=lines[0].warehouse,
                        is_free_item=1,rate=0,price_list_rate=0)]))
    else:
        from erpnext.controllers.sales_and_purchase_return import make_return_doc
        dt=TARGETS[field]
        if source not in sources_for(claim,order,field):
            frappe.throw('Select a submitted source document belonging to this Sales Order')
        ref='against_sales_order' if field=='return_note' else 'sales_order'
        original=frappe.get_doc(dt,source,for_update=True)
        original.check_permission('read')
        if original.get('packed_items') or any(t.charge_type=='Actual' for t in original.taxes) or original.discount_amount:
            frappe.throw('This document has bundles or fixed adjustments. Review it manually in ERPNext.')
        doc=make_return_doc(dt,source)
        rows=[r for r in doc.items if r.get(ref)==so.name and r.item_code==claim.item_code and r.uom==claim.uom]
        if len(rows)!=1 or abs(rows[0].qty)<claim.qty:
            frappe.throw('Choose a source with one matching line and sufficient returnable quantity')
        row=rows[0]
        if row.get('serial_no') or row.get('serial_and_batch_bundle') or row.get('batch_no'):
            frappe.throw('Serial or batch allocation needs manual review in ERPNext')
        key='dn_detail' if field=='return_note' else 'sales_invoice_item'
        if frappe.db.exists(dt+' Item',{key:row.get(key),'docstatus':0,'qty':['<',0]}):
            frappe.throw('There is already an unsubmitted return for this line')
        doc.set('items',[])
        row.idx=1
        row.qty=-claim.qty
        row.stock_qty=row.qty*row.conversion_factor
        doc.append('items',row)
        if field=='credit_note':
            doc.update_stock=0
        doc.remarks='Commerce claim '+claim.name+' · '+order.name
        doc.run_method('calculate_taxes_and_totals')
    doc.insert()
    if doc.docstatus or (field=='replacement' and (doc.grand_total or not doc.items[0].is_free_item)):
        frappe.throw('Expected a draft and a zero total for replacements')
    claim.db_set({field:doc.name,'sales_order':so.name})
    claim.add_comment('Comment','Draft created: '+doc.name)
    return dict(doctype=doc.doctype,name=doc.name)


@frappe.whitelist(methods=['POST'])
def link_return(name: str, document: str):
    """Allow native handling of serialized or adjusted returns without a second credit."""
    claim, order = locked(name)
    if claim.status!='Approved' or not order.sales_order:
        frappe.throw('Select an approved claim linked to a Sales Order')
    field = remaining(claim)
    if field not in ('return_note','credit_note'):
        frappe.throw('No return document is due')
    doc = frappe.get_doc(TARGETS[field],document,for_update=True)
    doc.check_permission('read')
    if doc.docstatus!=1 or not doc.is_return or doc.return_against not in sources_for(claim,order,field):
        frappe.throw('Choose a submitted return against the original document')
    if frappe.db.exists('Commerce Claim',{field:document}):
        frappe.throw('This return is already linked to a claim')
    claim.sales_order=order.sales_order
    claim.set(field,document)
    remaining(claim)
    claim.db_set({field:document,'sales_order':order.sales_order})
    claim.add_comment('Comment','Linked submitted return '+frappe.utils.escape_html(document))
