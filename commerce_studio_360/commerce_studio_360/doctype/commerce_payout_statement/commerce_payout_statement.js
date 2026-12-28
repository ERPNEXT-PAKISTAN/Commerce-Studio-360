frappe.ui.form.on('Commerce Payout Statement',{
    async refresh(frm){
        if(frm.is_new()){
            frm.disable_save();
            frm.add_custom_button('Import from CSV',()=>frappe.set_route('commerce-settlements'));
            return;
        }
        frm.add_custom_button('Margins and settlements',()=>frappe.set_route('commerce-settlements'));
        const panel=frm.fields_dict.reconciliation.$wrapper.empty();
        const {message:data}=await frappe.call('commerce_studio_360.statements.review',{name:frm.doc.name});
        function table(columns){
            const wrap=$('<div style="max-height:54vh;overflow:auto;margin:10px 0 20px">').appendTo(panel);
            const t=$('<table class="table table-bordered"><thead style="position:sticky;top:0;background:#403574;color:white"><tr></tr></thead><tbody></tbody></table>').appendTo(wrap);
            columns.forEach(c=>$('<th style="white-space:nowrap;color:white">').text(c).appendTo(t.find('thead tr')));
            return t.find('tbody');
        }
        const amounts=['gross','fees','shipping','refunds','expected','net_paid','difference'];
        const columns=['Gross','Fees','Shipping','Refunds','Expected net','Reported paid','Difference'];
        const totals=table(['Currency',...columns]);
        function figures(tr,r){
            amounts.forEach(k=>$('<td>').text(r[k]).toggleClass('text-danger',k==='difference'&&Number(r[k])!==0).appendTo(tr));
        }
        for(const [currency,summary] of Object.entries(data.totals)){
            const tr=$('<tr>').appendTo(totals);
            $('<th>').text(currency).appendTo(tr);
            figures(tr,summary);
        }
        $('<p>').text('Totals include all source rows, including repeated references. Linked documents reflect current ERPNext records. Invoice balances are for the entire invoice. Links do not confirm bank receipt.').appendTo(panel);
        const filter=$('<input type="checkbox">').appendTo($('<label>').text('Show flagged or uninvoiced rows only ').appendTo(panel));
        const rows=table(['Reference','Order','Invoice / balance','Payment entries','Currency',...columns,'Checks']);
        function link(cell,dt,name){
            if(name)$('<a style="display:block;white-space:nowrap">').text(name).attr('href',frappe.utils.get_form_link(dt,name)).appendTo(cell);
        }
        for(const r of data.rows){
            const tr=$('<tr>').appendTo(rows);
            const cell=(v='')=>$('<td>').text(v).appendTo(tr);
            cell(r.marketplace+' · '+r.external_order_id);
            const order=cell();
            link(order,'Commerce Order',r.order);
            link(order,'Sales Order',r.sales_order);
            const invoices=cell(),payments=cell();
            for(const i of r.invoices){
                link(invoices,'Sales Invoice',i.name);
                $('<small>').text(i.status+' · '+(i.party_account_currency||i.currency)+' '+i.outstanding_amount).appendTo(invoices);
                i.payments.forEach(n=>link(payments,'Payment Entry',n));
            }
            cell(r.currency);figures(tr,r);
            const issues=[...r.issues];
            if(!r.invoices.length)issues.push('No visible submitted invoice');
            tr.toggleClass('clean',!issues.length);
            cell(issues.join(' · ')||'Reference and arithmetic OK').addClass(issues.length?'text-danger':'text-success');
        }
        filter.change(()=>rows.find('.clean').toggle(!filter.prop('checked')));
    }
});
