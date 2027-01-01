frappe.pages['commerce-settlements'].on_page_load=wrapper=>{
    const page=frappe.ui.make_app_page({parent:wrapper,title:'Finance dashboard',single_column:true});
    const field=(label,fieldname,fieldtype,options,value)=>page.add_field({label,fieldname,fieldtype,options,default:value});
    const today=frappe.datetime.get_today();
    const company=field('Company','company','Link','Company',frappe.defaults.get_user_default('Company'));
    const customer=field('Customer','customer','Link','Customer');
    const start=field('From','start','Date',null,today.slice(0,8)+'01');
    const end=field('Through','end','Date',null,today);
    const links=$('<div class="co-hub-nav">').appendTo(page.main);
    frappe.require('/assets/commerce_studio_360/css/operations.css');
    $('<strong>').text('Finance overview').appendTo(links);
    for(const dt of ['Sales Invoice','Payment Entry','Commerce Payout Statement']){
        if(frappe.model.can_read(dt))$('<a>').text(dt).attr('href','/desk/'+frappe.router.slug(dt)).appendTo(links);
    }
    if(frappe.model.can_read('Sales Invoice')){
        $('<button>').text('Outstanding').click(()=>frappe.set_route('List','Sales Invoice',{docstatus:1,outstanding_amount:['>',0]})).appendTo(links);
        $('<button>').text('Credit notes').click(()=>frappe.set_route('List','Sales Invoice',{is_return:1})).appendTo(links);
    }
    const body=$('<div style="padding:20px;overflow:auto">').appendTo(page.main);
    if(frappe.user.has_role('System Manager')){
        page.add_inner_button('Customer alerts',()=>frappe.set_route('List','Commerce Customer Alert'));
        page.add_inner_button('Courier & returns',async()=>{await frappe.require('/assets/commerce_studio_360/js/performance.js');frappe.commercePerformance(company.get_value(),customer.get_value(),start.get_value(),end.get_value())});
    }
    page.add_inner_button('Item margins',async()=>{
        const args={company:company.get_value(),customer:customer.get_value()||'',start:start.get_value(),end:end.get_value()};
        if(!args.company||!args.start||!args.end)return frappe.msgprint('Choose a company and date range.');
        const data=await frappe.xcall('commerce_studio_360.product_profit.report',args);
        const dlg=new frappe.ui.Dialog({title:'Item margins · '+frappe.utils.escape_html(data.currency),size:'extra-large',fields:[{fieldname:'results',fieldtype:'HTML'}]});
        const root=dlg.fields_dict.results.$wrapper.css('overflow','auto');
        $('<p>').text('Invoice posting dates · Only invoice lines linked to Commerce Sales Orders. Gross profit excludes marketplace deductions and overhead.').appendTo(root);
        const grid=$('<table class="table table-bordered"><thead style="background:#eeeafa"><tr><th>Customer</th><th>Marketplace</th><th>Item</th><th>Net sales</th><th>Cost</th><th>Gross profit</th><th>Margin</th></tr></thead><tbody></tbody></table>').appendTo(root);
        for(const row of data.rows){
            const tr=$('<tr>').appendTo(grid.find('tbody'));
            for(const v of [row.customer,row.marketplace,row.item,...[row.sales,row.cost,row.profit].map(x=>format_currency(x,data.currency)),row.margin==null?'—':row.margin+'%'])
                $('<td>').text(v).appendTo(tr);
            tr.toggleClass('text-danger',row.profit<0);
        }
        if(!data.rows.length)$('<p>').text('No linked invoice lines in this period.').appendTo(root);
        dlg.show();
    });
    page.add_inner_button('Credit review',async()=>{
        const args={company:company.get_value(),customer:customer.get_value()};
        if(!args.company||!args.customer)return frappe.msgprint('Select a company and customer first.');
        const {message:r}=await frappe.call({method:'commerce_studio_360.credit.review',args,freeze:true});
        const dlg=new frappe.ui.Dialog({title:'Credit review',fields:[
            {fieldname:'summary',fieldtype:'HTML'},
            {fieldname:'reminder',label:'Payment reminder preview',fieldtype:'Long Text',hidden:!r.message}
        ]});
        const root=dlg.fields_dict.summary.$wrapper;
        const line=t=>$('<p>').text(t).appendTo(root);
        line(args.customer+' · '+args.company+' · All dates').css('font-weight',600);
        const money=n=>format_currency(n,r.currency);
        line('ERPNext exposure: '+money(r.exposure)+' · Limit: '+(r.limit>0?money(r.limit):'No limit'));
        if(r.limit>0)line('Remaining credit: '+money(r.limit-r.exposure)).toggleClass('text-danger',r.exposure>r.limit);
        line('Credit hold: '+(!r.hold_credit?'Off':r.bypass?'Bypassed by ERPNext':r.limit>0?'On':'No limit'));
        line(r.count+' overdue invoices · '+r.past_grace+' beyond '+r.grace+' grace days · Overdue hold: '+(r.hold_overdue?'On':'Off')).toggleClass('text-danger',r.past_grace>0);
        if(r.message){
            line('Review all overdue invoices, including those within grace. Copying does not send a message.');
            dlg.set_value('reminder',r.message);
            dlg.set_primary_action('Copy reminder',async()=>{
                const text=dlg.get_value('reminder');
                if(!text)return;
                try{
                    await navigator.clipboard.writeText(text);
                    frappe.show_alert({message:'Reminder copied',indicator:'green'});
                }catch{
                    dlg.fields_dict.reminder.$input.trigger('select');
                    frappe.msgprint('Select the reminder and copy it manually.');
                }
            });
        }
        dlg.show();
    });
    page.add_inner_button('Saved statements',()=>frappe.set_route('List','Commerce Payout Statement',Object.fromEntries(['company','customer'].map((key,i)=>[key,[company,customer][i].get_value()]).filter(pair=>pair[1]))));
    page.add_inner_button('Check payout CSV',()=>{
        const org=company.get_value(),buyer=customer.get_value();
        if(!org||!buyer)return frappe.msgprint('Select a company and customer first.');
        const dlg=new frappe.ui.Dialog({title:'Marketplace payout check',size:'extra-large',fields:[{fieldtype:'HTML',fieldname:'preview'}]});
        const panel=dlg.fields_dict.preview.$wrapper;
        $('<h5>').text(org+' · '+buyer).appendTo(panel);
        $('<p>').text('One row per order. Use positive fees, shipping deductions and refunds. The CSV sets the period. This checks statement arithmetic and order references only. No payments are posted.').appendTo(panel);
        $('<a download="commerce-payout.csv">').attr('href','data:text/csv;charset=utf-8,'+encodeURIComponent('marketplace,external_order_id,currency,gross,fees,shipping,refunds,net_paid\r\n')).text('Download CSV template').appendTo(panel);
        const input=$('<input type="file" accept=".csv" class="form-control my-3" aria-label="Payout CSV">').appendTo(panel);
        const output=$('<div style="overflow:auto;max-height:52vh">').appendTo(panel);
        input.on('change',async()=>{
            output.empty();
            const file=input[0].files[0];
            if(!file)return;
            if(file.size>500000||!file.name.toLowerCase().endsWith('.csv'))return output.text('Choose a CSV up to 500 KB.');
            input.prop('disabled',true);
            try{
                const statement=await file.text();
                const {message:rows}=await frappe.call({method:'commerce_studio_360.payouts.preview',args:{company:org,customer:buyer,statement},freeze:true});
                const issues=rows.filter(r=>r.issues.length);
                $('<h5>').text(rows.length+' rows · '+issues.length+' to review').appendTo(output);
                $('<button class="btn btn-primary btn-sm mr-3">Save statement</button>').appendTo(output).click(()=>{
                    frappe.prompt([
                        {label:'Statement reference',fieldname:'reference',fieldtype:'Data',reqd:1},
                        {label:'Statement date',fieldname:'statement_date',fieldtype:'Date',reqd:1}
                    ],async values=>{
                        const {message:name}=await frappe.call({method:'commerce_studio_360.statements.save',args:{company:org,customer:buyer,statement,...values},freeze:true});
                        dlg.hide();
                        frappe.set_route('Form','Commerce Payout Statement',name);
                    },'Save original statement and flagged rows','Save');
                });
                const filter=$('<input type="checkbox">').appendTo($('<label>').text('Show issues only ').appendTo(output));
                const grid=$('<table class="table table-bordered"><thead style="background:#403574;color:white"><tr></tr></thead><tbody></tbody></table>').appendTo(output);
                for(const label of ['Row','Marketplace','Reference','Order','Currency','Gross','Fees','Shipping','Refunds','Expected net','Paid','Paid − expected','Result'])
                    $('<th style="color:white;white-space:nowrap">').text(label).appendTo(grid.find('thead tr'));
                for(const r of rows){
                    const tr=$('<tr>').toggleClass('passed',!r.issues.length).appendTo(grid.find('tbody'));
                    const cell=v=>$('<td>').text(v).appendTo(tr);
                    [r.row,r.marketplace,r.external_order_id].forEach(cell);
                    if(r.order)$('<a>').text(r.order).attr('href',frappe.utils.get_form_link('Commerce Order',r.order)).appendTo(cell(''));
                    else cell('—');
                    [r.currency,r.gross,r.fees,r.shipping,r.refunds,r.expected,r.net_paid,r.difference].forEach(cell);
                    cell(r.issues.join(' · ')||'Matched').addClass(r.issues.length?'text-danger':'text-success');
                }
                filter.change(()=>grid.find('.passed').toggle(!filter.prop('checked')));
            }finally{input.prop('disabled',false)}
        });
        dlg.show();
    });
    function table(title,columns){
        $('<h4 style="margin-top:22px">').text(title).appendTo(body);
        const t=$('<table class="table table-bordered" style="min-width:760px"><thead style="background:#403574;color:white"><tr></tr></thead><tbody></tbody></table>').appendTo(body);
        columns.forEach(v=>$('<th style="color:white">').text(v).appendTo(t.find('tr')));
        return t.find('tbody');
    }
    let generation=0;
    async function run(){
        const current=++generation;
        body.empty();
        if(!company.get_value())return body.text('Select a company and click Refresh.');
        const {message:data}=await frappe.call({method:'commerce_studio_360.finance.dashboard',args:{company:company.get_value(),customer:customer.get_value()||'',start:start.get_value(),end:end.get_value()},freeze:true});
        if(current!==generation)return;
        const money=(n,c)=>format_currency(n||0,c);
        const cards=$('<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(155px,1fr));gap:12px;margin-bottom:18px">').appendTo(body);
        const total=k=>data.margins.reduce((sum,r)=>sum+Number(r[k]),0);
        for(const [label,value,color] of [
            ['Net sales',money(total('sales'),data.currency),'#31518c'],
            ['Gross profit',money(total('profit'),data.currency),total('profit')<0?'#ac3041':'#147361'],
            ['Overdue invoices',data.accounts.flatMap(a=>a.documents).filter(i=>i.outstanding_amount>0&&['early','late','old'].includes(i.age_group)).length,'#954d11'],
            ['Payout rows to review',data.statement_limit?'—':data.statements.reduce((n,s)=>n+s.exceptions,0),'#593e93']
        ]){
            const card=$('<div style="padding:16px;border-radius:12px;color:white">').css('background',color).appendTo(cards);
            $('<div>').text(label).appendTo(card);
            $('<strong style="font-size:20px">').text(value).appendTo(card);
        }
        $('<p>').text('All ERPNext invoices for Commerce customers in the posting period, including other sales channels. Gross profit excludes overhead. Balances reflect current outstanding amounts.').appendTo(body);
        if(data.accounts.length){
            const ages=table('Payment aging · '+data.as_of,['Customer','Currency','Not overdue','1–30 days','31–60 days','61+ days','No due date']);
            for(const a of data.accounts){
                const tr=$('<tr>').appendTo(ages);
                [a.customer,a.currency].forEach(v=>$('<td>').text(v).appendTo(tr));
                for(const k of ['current','early','late','old','unknown']){
                    $('<td>').text(money(a.aging[k],a.currency)).toggleClass('text-danger',k!=='current'&&a.aging[k]>0).appendTo(tr);
                }
            }
        }
        $('<h4>').text('Marketplace settlements').appendTo(body);
        if(data.statement_limit||!data.statements.length){
            $('<p>').text(data.statement_limit?'More than 50 statements. Narrow the dates or select a customer.':'No saved statements for this period.').appendTo(body);
        }else{
            $('<p>').text('By statement date. Reported deductions may belong to the reseller. Open invoice balances exclude review rows and can overlap receivables below.').appendTo(body);
            const payouts=table('Statement detail',['Statement','Customer','Marketplace','Currency','Fees','Shipping','Net paid','Open invoices','Review rows']);
            for(const s of data.statements){
                const tr=$('<tr>').appendTo(payouts);
                $('<a>').text(s.statement).attr('href',frappe.utils.get_form_link('Commerce Payout Statement',s.statement)).appendTo($('<td>').appendTo(tr));
                [s.customer,s.marketplace,s.currency,...[s.fees,s.shipping,s.net_paid,s.open_amount].map(n=>money(n,s.currency))].forEach(v=>$('<td>').text(v).appendTo(tr));
                $('<td>').text(s.exceptions).addClass(s.exceptions?'text-danger':'text-success').appendTo(tr);
            }
        }
        const margins=table('Gross profit · '+data.currency,['Customer','Net sales','Cost','Gross profit','Margin']);
        for(const r of data.margins){
            const tr=$('<tr>').appendTo(margins);
            $('<td>').text(r.customer).appendTo(tr);
            for(const n of [r.sales,r.cost,r.profit])$('<td>').text(money(n,data.currency)).appendTo(tr);
            $('<td>').text(Number(r.percent||0).toFixed(2)+'%').addClass(r.profit<0?'text-danger':'text-success').appendTo(tr);
        }
        const accounts=table('Receivables and credits',['Customer','Account currency','Due','Unused credit','Net balance','Invoice detail']);
        if(!data.accounts.length)$('<p>').text('No submitted invoices for these customers and dates.').appendTo(body);
        for(const r of data.accounts){
            const tr=$('<tr>').appendTo(accounts);
            [r.customer,r.currency,...[r.due,r.credit,r.due-r.credit].map(n=>money(n,r.currency))].forEach(v=>$('<td>').text(v).appendTo(tr));
            const list=$('<details>').appendTo($('<td>').appendTo(tr));
            $('<summary>').text(r.documents.length+' documents').appendTo(list);
            for(const i of r.documents){
                const p=$('<p>').appendTo(list);
                $('<a>').text(i.name).attr('href',frappe.utils.get_form_link('Sales Invoice',i.name)).appendTo(p);
                $('<small>').text(' · '+i.posting_date+' · Due '+(i.due_date||'—')+' · '+i.status+' · '+money(i.outstanding_amount,r.currency)).appendTo(p);
            }
        }
    }
    page.set_primary_action('Refresh',run,'refresh');wrapper.refreshMargins=run;
};
frappe.pages['commerce-settlements'].on_page_show=wrapper=>wrapper.refreshMargins();
