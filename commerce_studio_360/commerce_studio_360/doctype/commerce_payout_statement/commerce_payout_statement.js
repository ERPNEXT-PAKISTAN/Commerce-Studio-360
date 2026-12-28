frappe.ui.form.on('Commerce Payout Statement',{
    async refresh(frm){
        if(frm.is_new()){
            frm.disable_save();
            frm.add_custom_button('Import from CSV',()=>frappe.set_route('commerce-settlements'));
            return;
        }
        frm.add_custom_button("Bank matching",()=>reviewPayoutBank(frm));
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
async function reviewPayoutBank(frm) {
    const call=async (action,args={})=>(await frappe.call({
        method:'commerce_studio_360.payout_accounting.'+action,
        args:{name:frm.doc.name,...args},freeze:true
    })).message;
    const data=await call('inspect_statement');
    const money=n=>data.currency+' '+n;
    const fields=[{fieldname:'summary',fieldtype:'HTML'}];
    const active=data.deposits?.length && (data.can_prepare||data.receipt);
    if(active)fields.push({fieldname:'bank',fieldtype:'Select',label:'Bank deposit to review',reqd:1,
        options:['',...data.deposits.map(d=>d.name)].join('\n')});
    if(active&&data.can_prepare){
        for(const [key,label] of [['fees','Commission expense'],['shipping','Shipping expense']]){
            if(Number(data[key])>0)fields.push({fieldname:key==='fees'?'fee_account':'shipping_account',fieldtype:'Link',options:'Account',reqd:1,
                label:label+' · '+money(data[key]),get_query:()=>({filters:{company:data.company,root_type:'Expense',is_group:0,disabled:0,account_currency:data.currency}})});
        }
        if(Number(data.fees)+Number(data.shipping)>0)fields.push({fieldname:'cost_center',fieldtype:'Link',label:'Cost center',options:'Cost Center',reqd:1,
            get_query:()=>({filters:{company:data.company,is_group:0,disabled:0}})});
    }
    const dlg=new frappe.ui.Dialog({title:'Bank matching · '+frm.doc.name,size:'extra-large',fields});
    const panel=dlg.fields_dict.summary.$wrapper;
    const text=(value,cls='')=>$('<p>').text(value).addClass(cls).appendTo(panel);
    text(data.company+' · '+data.customer+' · Reported payout '+money(data.net));
    if(data.reasons.length){
        for(const reason of data.reasons)text(reason,'text-danger');
    }
    if(data.sales!==undefined){
        text('Net sales '+money(data.sales)+' · Cost '+money(data.cost)+' · Fees '+money(data.fees)+' · Shipping '+money(data.shipping));
        text('Estimated contribution after company deductions '+money(data.contribution),'font-weight-bold');
        text('Uses ERPNext gross profit costs and proposed deductions. Excludes overhead. Confirm who bears each charge.','text-muted');
    }
    const table=$('<table class="table"><thead><tr><th>Invoice</th><th>Invoice amount</th><th>Outstanding</th><th>Deduction treatment</th></tr></thead><tbody></tbody></table>').appendTo(panel);
    for(const r of data.lines){
        const tr=$('<tr>').appendTo(table.find('tbody'));
        for(const value of [r.invoice,r.billed,r.outstanding,r.basis==='net'?'No further charges':'Company pays fees and shipping'])$('<td>').text(value).appendTo(tr);
    }
    for(const bank of data.linked_deposits||[]){
        const p=text('Linked bank transaction · ');
        $('<a>').text(bank.name+' · '+bank.status).attr('href',frappe.utils.get_form_link('Bank Transaction',bank.name)).appendTo(p);
    }
    if(data.receipt)text('Submitted Payment Entry · '+data.receipt);
    if(data.deposits?.length===0)text('No fully unallocated deposit for this amount and currency from 7 days before to 30 days after the statement.');
    if(active){
        text('Check the original bank record and reference. Equal amounts alone do not identify a receipt.');
        for(const d of data.deposits){
            const p=text('');
            $('<a>').text(d.name).attr({href:frappe.utils.get_form_link('Bank Transaction',d.name),target:'_blank',rel:'noopener noreferrer'}).appendTo(p);
            $('<span>').text(' · '+[d.date,d.bank_account,d.reference_number||'No bank reference'].join(' · ')).appendTo(p);
        }
        dlg.set_primary_action(data.receipt?'Reconcile submitted payment':'Review unsaved Payment Entry',()=>{
            const values=dlg.get_values();
            if(!values)return;
            const message=data.receipt?'Reconcile '+data.receipt+' with '+values.bank+' for '+money(data.net)+'? This updates ERPNext bank clearance.':
                'Prepare an unsaved receipt for '+money(data.net)+'? Confirm the invoices and any company expenses before submitting it in ERPNext.';
            frappe.confirm(frappe.utils.escape_html(message),async()=>{
                dlg.disable_primary_action();
                try{
                    if(data.receipt){
                        await call('reconcile',{bank:values.bank,payment:data.receipt});
                        dlg.hide();await frm.reload_doc();frappe.show_alert({message:'Bank transaction reconciled',indicator:'green'});
                    }else{
                        const payment=await call('prepare',values);
                        dlg.hide();
                        const entry=frappe.model.sync(payment)[0];
                        frappe.set_route('Form',entry.doctype,entry.name);
                    }
                }finally{dlg.enable_primary_action()}
            });
        });
    }
    dlg.show();
}
