frappe.pages['commerce-item-review'].on_page_load = wrapper => {
    const page = frappe.ui.make_app_page({parent:wrapper,title:__('Item comparison'),single_column:true});
    const root = $('<div class="ir">').appendTo(page.main);
    const esc = v=>frappe.utils.escape_html(String(v??''));
    const api = async (name,args={})=>(await frappe.call({method:'commerce_studio_360.'+(name==='details'?'item_review':'item_verification')+'.'+name,args})).message;
    const link = (type,name)=>name?frappe.utils.get_form_link(type,name,true):'—';
    const batch = page.add_field({label:'Import batch',fieldname:'batch',fieldtype:'Link',options:'Commerce Import Batch'});
    const order = page.add_field({label:'Commerce Order',fieldname:'order',fieldtype:'Link',options:'Commerce Order'});
    root.html(`<div class="ir-banner"><div><b>Source → ERPNext</b><small>Compare the product and variant. Correcting a selection resets order review and recalculates the wholesale rate.</small></div>
        <a href="/desk/commerce-items">Item performance</a><a href="/desk/commerce-register">Orders</a></div>
        <div class="ir-stats"></div><div class="ir-filter">
        <input class="form-control" type="search" placeholder="Find tracking, order, SKU, variant or ERP item" aria-label="Find product">
        <select class="form-control" aria-label="Matching status"><option value="">All matches</option><option>Missing</option><option>Suggested</option><option>Check match</option><option>Selected</option><option>Verified</option></select>
        <select class="form-control" aria-label="Customer"></select>
        <button class="btn btn-default">Export CSV</button></div>
        <div class="ir-grid"></div><div class="ir-footer"></div>`);
    const search=root.find('input'),state=root.find('select').first(),customer=root.find('select').last();
    let rows=[],visible=[],offset=0,request=0,loading=false;
    const match=l=>!l.item_code?(l.suggested?'Suggested':'Missing'):
        (!l.erp||l.erp.disabled||l.erp.has_variants||!l.erp.is_sales_item||(l.suggested&&l.suggested!==l.item_code)?'Check match':l.checked_on?'Verified':'Selected');
    const source=l=>`<strong>${esc(l.product_name||'No product name')}</strong><small>${esc(l.variant||'')}</small>`;
    const sku=l=>[['External',l.external_sku],['Seller',l.seller_sku],['Contribution SKU',l.contribution_sku],['Attributes',l.attributes],['Barcode',l.barcode]].filter(a=>a[1]).map(([title,val])=>`<small>${title}</small>${esc(val)}`).join('')||'—';
    const matched=(i,l)=>(i?.barcodes||[]).filter(b=>[l.barcode,l.external_sku,l.seller_sku,l.contribution_sku,l.attributes,l.variant,l.product_name].includes(b));
    const erp=(i,l)=>i?`<b>${link('Item',i.name)}</b><div>${esc(i.item_name)}</div><small>${esc(i.item_group)} · ${esc(i.stock_uom)}</small>${(i.barcodes||[]).map(b=>matched(i,l).includes(b)?'<strong>Matched barcode · '+esc(b)+'</strong>':'<small>ERP barcode · '+esc(b)+'</small>').join('')}`:'—';
    function draw(){
        const q=search.val().toLowerCase().trim();
        visible=rows.filter(({doc,line})=>(!q||JSON.stringify([doc,line]).toLowerCase().includes(q))&&
            (!state.val()||match(line)===state.val())&&(!customer.val()||customer.val()===doc.customer));
        const count=fn=>visible.filter(({line})=>fn(line)).length;
        const stats=[['Orders',new Set(visible.map(r=>r.doc.name)).size],['Item rows',visible.length],
            ['Units',visible.reduce((t,r)=>t+Number(r.line.qty||0),0)],['Missing ERP item',count(l=>!l.item_code)],
            ['Verified',count(l=>match(l)==='Verified')],['Missing rate',count(l=>l.item_code&&!Number(l.wholesale_rate))]];
        root.find('.ir-stats').html(stats.map(([k,v])=>`<div><small>${k}</small><b>${v.toLocaleString()}</b></div>`).join(''));
        const grid=root.find('.ir-grid').empty();
        if(offset>=visible.length)offset=0;
        const table=$('<table><thead><tr><th>Order / PDF pages</th><th>Imported product & variant</th><th>Source identifiers</th><th>Qty</th><th>ERPNext item · group / UOM</th><th>Wholesale rate</th><th>Match / action</th></tr></thead><tbody></tbody></table>').appendTo(grid);
        for(const entry of visible.slice(offset,offset+50)){
            const {doc:d,line:l}=entry;
            const status=match(l);
            const tr=$('<tr>').appendTo(table.find('tbody'));
            tr.html(`<td>${link('Commerce Order',d.name)}<small>${esc(d.customer)} · ${esc(d.marketplace)}</small>${esc(d.external_order_id||'ID pending')}<small>Tracking · ${esc(d.tracking_number||'—')}</small><small>${link('Commerce Import Batch',d.import_batch)} · pp. ${esc(d.source_pages||'—')}</small><small>${esc(d.status)}</small></td>
                <td>${source(l)}</td><td>${sku(l)}</td><td><b>${esc(l.qty)}</b></td>
                <td>${erp(l.erp,l)}${l.suggested&&l.item_code!==l.suggested?'<small>Exact suggestion</small>'+erp(l.suggestion,l):''}</td>
                <td>${l.item_code?esc(l.wholesale_rate||'No rate'):'—'}<small>${esc(d.selling_price_list)}</small></td>
                <td><span class="ir-tag ${['Selected','Verified'].includes(status)?'ok':''}">${status}</span></td>`);
            if(d.warning)$('<small class="ir-tag">').text(d.warning).appendTo(tr.find('td').first());
            if(l.checked_on)$('<small>').text(l.checked_by+' · '+l.checked_on.slice(0,16)).appendTo(tr.find('td').last());
            if(d.source_pages&&d.import_batch)$('<button class="btn btn-xs btn-default">View PDF</button>').appendTo(tr.find('td').first()).click(async()=>{
                const url=(await frappe.call('commerce_studio_360.batch_summary.source',{order:d.name})).message;
                const pdf=new frappe.ui.Dialog({title:'Source pages '+d.source_pages,size:'extra-large',fields:[{fieldtype:'HTML',fieldname:'viewer'}]});
                $('<iframe title="Source PDF">').attr('src',url+'#page='+parseInt(d.source_pages,10)).css({width:'100%',height:'70vh',border:0}).appendTo(pdf.fields_dict.viewer.$wrapper);
                pdf.show();
            });
            const last=tr.find('td').last();
            if(l.locked)last.append($('<small>').text('Locked · '+(d.sales_order||d.status)));
            else $('<button class="btn btn-sm btn-default">').text(l.item_code?'Correct':'Select item').click(()=>edit(entry)).appendTo(last);
        }
        const footer=root.find('.ir-footer').empty();
        $('<span>').text(visible.length?`${offset+1}–${Math.min(offset+50,visible.length)} of ${visible.length} rows`:'No matching item rows').appendTo(footer);
        for(const n of [-50,50])$('<button class="btn btn-default btn-sm">').text(n<0?'Previous':'Next').prop('disabled',offset+n<0||offset+n>=visible.length).click(()=>{offset+=n;draw()}).appendTo(footer);
    }
    async function load(){
        if(loading)return;
        const version=++request;
        const data=await api('report',{batch:batch.get_value()||'',order:order.get_value()||''});
        if(version!==request)return;
        rows=data;
        const previous=customer.val();
        customer.empty().append(new Option('All customers',''));
        for(const c of [...new Set(rows.map(r=>r.doc.customer).filter(Boolean))].sort())customer.append(new Option(c,c));
        customer.val(previous||'');draw();
    }
    function edit({doc:d,line:l}){
        const dialog=new frappe.ui.Dialog({title:'Compare item · '+d.name,size:'large',fields:[
            {fieldtype:'HTML',fieldname:'original'},
            {fieldtype:'Column Break'},
            {fieldtype:'Link',options:'Item',fieldname:'code',label:'ERPNext Item',reqd:1,default:l.item_code||l.suggested||'',
             get_query:()=>({filters:{disabled:0,has_variants:0,is_sales_item:1}}),onchange:()=>preview()},
            {fieldtype:'HTML',fieldname:'chosen'},
            {fieldtype:'Section Break'},
            {fieldtype:'Select',fieldname:'mode',label:'Save choice',options:['This row only',...(l.seller_sku||l.external_sku?['Remember SKU for customer']:[]),...(l.product_name?['Remember name and variant for customer']:[])].join('\n')},
            {fieldtype:'HTML',fieldname:'help'}
        ],primary_action_label:'Save & verify item',primary_action:async v=>{
            const alias=v.mode.includes('SKU')?'sku':v.mode.includes('name')?'title':'';
            dialog.disable_primary_action();
            try{
                const res=await api('verify',{order:d.name,row:l.name,modified:d.modified,code:v.code,alias});
                dialog.hide();frappe.show_alert({message:res.rate?'Saved and repriced':'Saved · add a selling price before approval',indicator:res.rate?'green':'orange'});
                await load();
            }finally{dialog.enable_primary_action()}
        }});
        async function preview(){
            const code=dialog.get_value('code'),target=dialog.fields_dict.chosen.$wrapper.empty();
            if(!code)return;
            const values=await api('details',{codes:JSON.stringify([code])});
            if(dialog.get_value('code')===code)target.html(erp(values[code],l));
        }
        dialog.fields_dict.original.$wrapper.html(`<div class="ir-source"><small>Tracking ${esc(d.tracking_number||'—')} · PAGES ${esc(d.source_pages||'—')}</small>${source(l)}<p>${sku(l)}</p><div>Qty ${esc(l.qty)} · ${esc(d.customer)} · ${esc(d.marketplace)}</div></div>`);
        dialog.fields_dict.help.$wrapper.html('<p class="text-muted">Remember adds a mapping on Item → Ecommerce. It applies to future matches for this customer and marketplace. Existing rows stay unchanged. '+(l.seller_sku?'Seller SKU takes priority.':'')+'</p>');
        dialog.show();preview();
    }
    root.find('.ir-filter').on('input',()=>{offset=0;draw()});
    root.find('.ir-filter button').click(()=>{
        const data=[['Batch','Order','Customer','Reference','Tracking number','Pages','Marketplace','Source product','Variant','External SKU','Seller SKU','Contribution SKU','Attributes','ERP barcodes','Matched barcode','Barcode','Qty','ERP item','Item name','Wholesale','Match','Order status'],
        ...visible.map(({doc:d,line:l})=>[d.import_batch,d.name,d.customer,d.external_order_id,d.tracking_number,d.source_pages,d.marketplace,l.product_name,l.variant,l.external_sku,l.seller_sku,l.contribution_sku,l.attributes,l.erp?.barcodes?.join(' | '),matched(l.erp,l).join(' | '),l.barcode,l.qty,l.item_code,l.erp?.item_name,l.wholesale_rate,match(l),d.status])];
        const cell=v=>{let s=String(v??'');if(/^\s*[=+@-]/.test(s))s="'"+s;return '"'+s.replaceAll('"','""')+'"'};
        const url=URL.createObjectURL(new Blob(['\ufeff'+data.map(row=>row.map(cell).join(',')).join('\r\n')],{type:'text/csv'}));
        const a=document.createElement('a');a.href=url;a.download='commerce-item-comparison.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
    });
    batch.df.onchange=order.df.onchange=()=>{offset=0;load()};
    page.set_secondary_action('Refresh',load,'refresh');
    wrapper.showComparison=async()=>{
        const query=new URLSearchParams(location.search);
        const opts=frappe.route_options||{};
        const b=opts.batch||query.get('batch'),o=opts.order||query.get('order');
        frappe.route_options=null;
        if(b||o){
            loading=true;
            try{await batch.set_value(b||'');await order.set_value(o||'');search.val('');state.val('');customer.val('');offset=0}
            finally{loading=false}
        }
        await load();
    };
};
frappe.pages['commerce-item-review'].on_page_show=wrapper=>wrapper.showComparison();
