frappe.pages['commerce-claims'].on_page_load=wrapper=>{
    const page=frappe.ui.make_app_page({parent:wrapper,title:'Returns & Claims',single_column:true});
    page.add_inner_button('Courier & returns',async()=>{
        await frappe.require('/assets/commerce_studio_360/js/performance.js');
        frappe.commercePerformance(frappe.defaults.get_user_default('Company'));
    });
    page.set_primary_action('New claim',()=>frappe.new_doc('Commerce Claim'),'add');
    page.set_secondary_action('Refresh',()=>wrapper.load(),'refresh');
    const root=$('<div class="co-ops">').appendTo(page.main);
    const ready=frappe.require(['/assets/commerce_studio_360/js/theme.js','/assets/commerce_studio_360/css/operations.css']);
    wrapper.load=async()=>{
        await ready;
        const {message:rows}=await frappe.call({method:'commerce_studio_360.recovery.register'});
        root.empty().append('<nav><a href="/desk/commerce-dashboard">Dashboard</a><a href="/desk/commerce-register">Order register</a><a href="/desk/commerce-dispatch">Dispatch</a><a class="current">Returns &amp; Claims</a></nav>');
        const cards=$('<div class="co-cards">').appendTo(root);
        const filters=$('<div class="co-footer">').appendTo(root);
        const input=$('<input type="search" placeholder="Customer, order, product or reference" class="form-control" style="max-width:360px">').appendTo(filters);
        const select=$('<select class="form-control" style="width:auto">').appendTo(filters);
        for(const status of ['All','Open','Approved','Rejected','Resolved']){
            select.append(new Option(status,status));
            const count=rows.filter(r=>status==='All'||r.status===status).length;
            $('<div>').append($('<span>').text(status),$('<strong>').text(count)).appendTo(cards);
        }
        const table=$('<table>').appendTo($('<div class="co-table">').appendTo(root));
        const head=$('<tr>').appendTo(table);
        for(const t of ['Claim','Order','Customer','Item / quantity','Request','Status','Courier compensation','Documents','Next action'])$('<th>').text(t).appendTo(head);
        const body=$('<tbody>').appendTo(table);
        function render(){
            body.empty();
            for(const r of rows){
                if(select.val()!=='All'&&r.status!==select.val())continue;
                if(!JSON.stringify(Object.values(r)).toLowerCase().includes(input.val().trim().toLowerCase()))continue;
                const tr=$('<tr>').appendTo(body);
                const cell=()=>$('<td>').appendTo(tr);
                cell().append(frappe.utils.get_form_link('Commerce Claim',r.name,true),$('<small>').text(r.creation.slice(0,10)));
                cell().append(frappe.utils.get_form_link('Commerce Order',r.commerce_order,true));
                cell().text(r.customer);cell().text(r.item_code+' × '+r.qty);
                cell().text(r.request_type).append($('<small>').text(r.reason));
                cell().append(frappe.commerceBadge(r.status));
                const recovery=cell().text(r.recovery_status||'—');
                if(r.courier_case)recovery.append($('<small>').text(r.courier_case));
                if(r.recovery_awarded)recovery.append($('<small>').text(format_currency(r.recovery_awarded,r.recovery_currency)));
                const docs=cell();
                if(r.refund_status)docs.append($('<small>').text(r.refund_status));
                if(r.exchange_item)docs.append($('<small>').text('Exchange: '+r.exchange_item));
                for(const [dt,id] of [['Delivery Note',r.return_note],['Sales Invoice',r.credit_note],['Sales Order',r.replacement]])if(id)docs.append(frappe.utils.get_form_link(dt,id,true),'<br>');
                $('<button class="btn btn-sm co-action">').text(r.status==='Open'?'Review':r.status==='Approved'?'Process':'View').click(()=>frappe.set_route('Form','Commerce Claim',r.name)).appendTo(cell());
            }
            if(!body.children().length)body.append('<tr><td colspan="9">No claims match this view.</td></tr>');
        }
        filters.on('change input',render);render();
    };
};
frappe.pages['commerce-claims'].on_page_show=wrapper=>wrapper.load();
