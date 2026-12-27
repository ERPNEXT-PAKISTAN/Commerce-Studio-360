frappe.pages['commerce-settlements'].on_page_load=wrapper=>{
    const page=frappe.ui.make_app_page({parent:wrapper,title:'Margins and settlements',single_column:true});
    const field=(label,fieldname,fieldtype,options,value)=>page.add_field({label,fieldname,fieldtype,options,default:value});
    const today=frappe.datetime.get_today();
    const company=field('Company','company','Link','Company',frappe.defaults.get_user_default('Company'));
    const customer=field('Customer','customer','Link','Customer');
    const start=field('From','start','Date',null,today.slice(0,8)+'01');
    const end=field('Through','end','Date',null,today);
    const body=$('<div style="padding:20px;overflow:auto">').appendTo(page.main);
    function table(title,columns){
        $('<h4 style="margin-top:22px">').text(title).appendTo(body);
        const t=$('<table class="table table-bordered" style="min-width:760px"><thead style="background:#403574;color:white"><tr></tr></thead><tbody></tbody></table>').appendTo(body);
        columns.forEach(v=>$('<th style="color:white">').text(v).appendTo(t.find('tr')));
        return t.find('tbody');
    }
    async function run(){
        body.empty();
        if(!company.get_value())return body.text('Select a company and click Refresh.');
        const {message:data}=await frappe.call({method:'commerce_studio_360.settlements.report',args:{company:company.get_value(),customer:customer.get_value()||'',start:start.get_value(),end:end.get_value()},freeze:true});
        $('<p>').text('All ERPNext invoices for Commerce customers in the posting period, including other sales channels. Gross profit excludes overhead. Balances reflect current outstanding amounts.').appendTo(body);
        const money=(n,c)=>format_currency(n||0,c);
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
                $('<small>').text(' · '+i.posting_date+' · '+i.status+' · '+money(i.outstanding_amount,r.currency)).appendTo(p);
            }
        }
    }
    page.set_primary_action('Refresh',run,'refresh');wrapper.refreshMargins=run;
};
frappe.pages['commerce-settlements'].on_page_show=wrapper=>wrapper.refreshMargins();
