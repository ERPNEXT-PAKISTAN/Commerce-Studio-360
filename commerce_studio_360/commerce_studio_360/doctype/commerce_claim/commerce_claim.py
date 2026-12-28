import math

import frappe
from frappe.model.document import Document
from frappe.utils import flt


class CommerceClaim(Document):
    def validate(self):
        previous = self.get_doc_before_save()
        if previous:
            for field in self.meta.fields:
                if field.fieldtype in ('Section Break','Column Break') or field.fieldname=='evidence':
                    continue
                if self.has_value_changed(field.fieldname):
                    frappe.throw('Use the claim actions to change a saved request')
        else:
            self.status = 'Open'
            for field in ('return_note','credit_note','replacement','reviewer','response','exchange_item','courier_case',
                          'recovery_status','recovery_updated','recovery_currency','recovery_requested','recovery_awarded'):
                self.set(field,None)
        if self.evidence:
            file = frappe.get_doc('File',{'file_url':self.evidence,'is_private':1})
            file.check_permission('read')
        if previous:
            return
        order = frappe.get_doc('Commerce Order',self.commerce_order,for_update=True)
        if self.flags.portal_customer:
            if order.customer != self.flags.portal_customer:
                frappe.throw('Order access denied',frappe.PermissionError)
        else:
            order.check_permission('read')
        if order.status == 'Rejected':
            frappe.throw('Rejected orders cannot be claimed')
        self.customer, self.sales_order = order.customer, order.sales_order
        lines = [r for r in order.items if r.item_code and r.item_code==self.item_code]
        units = {r.uom or frappe.db.get_value('Item',self.item_code,'stock_uom') for r in lines}
        if len(units)!=1:
            frappe.throw('Choose an ordered product with one unit of measure')
        self.uom = units.pop()
        qty = flt(self.qty)
        if not math.isfinite(qty) or qty<=0:
            frappe.throw('Enter a positive quantity')
        if frappe.db.get_value('UOM',self.uom,'must_be_whole_number') and not qty.is_integer():
            frappe.throw('This item requires a whole number')
        claims = frappe.qb.DocType('Commerce Claim')
        prior = (frappe.qb.from_(claims).select(claims.qty,claims.request_type)
            .where((claims.commerce_order==order.name) & (claims.item_code==self.item_code)
                   & (claims.status!='Rejected')).for_update().run(as_dict=True))
        used = sum(r.qty for r in prior if r.request_type!='Other issue')
        if qty>sum(r.qty for r in lines) or (self.request_type!='Other issue' and qty+used>sum(r.qty for r in lines)):
            frappe.throw('Claim exceeds the remaining order quantity. Check existing claims first.')
