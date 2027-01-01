frappe.CommerceOperations = class {
    verifyPacking(name){
        const dlg=new frappe.ui.Dialog({title:'Verify packing · '+this.esc(name),size:'large',fields:[
            {fieldtype:'Small Text',fieldname:'scans',label:'Scan product barcodes, one per line. Delete a line to undo.'},
            {fieldtype:'HTML',fieldname:'result'}
        ]});
        const input=dlg.fields_dict.scans.$input;
        const result=dlg.fields_dict.result.$wrapper.attr('aria-live','polite');
        let revision=0,timer,verified=null,saving=false;
        dlg.set_primary_action('Confirm packing',async()=>{
            if(saving||!verified||verified!==input.val())return;
            saving=true;dlg.disable_primary_action();input.prop('disabled',true);
            try{
                await frappe.call({method:'commerce_studio_360.fulfilment.pack',args:{name,scans:verified},freeze:true});
                dlg.hide();await this.load();
            }finally{
                saving=false;input.prop('disabled',false);
                if(dlg.$wrapper.is(':visible'))refresh();
            }
        });
        function refresh(){
            const id=++revision,scans=input.val();
            clearTimeout(timer);verified=null;dlg.disable_primary_action();
            result.text('Checking scans…');
            timer=setTimeout(async()=>{
                try{
                    const {message:data}=await frappe.call({method:'commerce_studio_360.fulfilment.preview_packing',args:{name,scans}});
                    if(id!==revision||input.val()!==scans)return;
                    result.empty();
                    const ok=data.complete;
                    $('<strong>').addClass(ok?'text-success':'text-danger').text(ok?'All quantities match':data.rows.length?'Check missing, extra or invalid scans':'No stock items to pack').appendTo(result);
                    for(const e of data.errors)$('<div class="text-danger">').text(e.reason+' barcode · '+e.code+' × '+e.count).appendTo(result);
                    const t=$('<table class="table table-bordered"><thead style="background:#eeeaf9"><tr><th>Item</th><th>Unit</th><th>Required</th><th>Scanned</th><th>Missing</th><th>Extra</th></tr></thead><tbody></tbody></table>').appendTo(result);
                    for(const row of data.rows){
                        const tr=$('<tr>').css('background',row.extra?'#ffe6e6':row.missing?'#fff4da':'#e4f7ed').css('color','#25334b').appendTo(t.find('tbody'));
                        for(const v of [row.item,row.unit,row.required,row.scanned,row.missing,row.extra])$('<td>').text(v).appendTo(tr);
                    }
                    if(ok){verified=scans;dlg.enable_primary_action()}
                }catch{if(id===revision)result.text('Unable to verify. Correct the order or edit the scans to retry.')}
            },220);
        }
        input.on('input',refresh).on('keydown',e=>{if(e.key==='Enter')e.stopPropagation()});
        dlg.onhide=()=>{clearTimeout(timer);revision++};
        dlg.show();refresh();
    }
    async review(name) {
        const doc = await frappe.db.get_doc('Commerce Order', name);
        for(const row of doc.items) {
            if(row.item_code)continue;
            const result=await frappe.call('commerce_studio_360.matching.match',{
                customer:doc.customer,marketplace:doc.marketplace,item:JSON.stringify(row)
            });
            if(result.message)row.item_code=result.message;
        }
        const customerRef=!doc.external_order_id && doc.carrier==='Royal Mail' && /^\d{16,22}-\d{5,8}$/.test(doc.fulfillment_reference||'') ? doc.fulfillment_reference : '';
        const field = (key, label, options, type='Data') => ({
            fieldname:key,label,fieldtype:options ? 'Link' : type,options,default:doc[key]
        });
        const refreshRates = async () => {
            const price_list = dialog.get_value('selling_price_list');
            const grid = dialog.fields_dict.items.grid;
            if (!price_list || !grid) return;
            for (const row of grid.get_data()) {
                if (!row.item_code) continue;
                const item = row.item_code;
                const {message} = await frappe.call('commerce_studio_360.pricing.quote',
                    {customer:doc.customer,price_list,item,qty:row.qty || 1,uom:row.uom});
                if (price_list !== dialog.get_value('selling_price_list') || row.item_code !== item) return;
                row.wholesale_rate = message.rate;
            }
            grid.refresh();
        };
        const dialog = new frappe.ui.Dialog({
            title: this.esc(name) + ' · ' + this.esc(doc.customer), size:'extra-large',
            fields:[
                {fieldtype:'HTML',fieldname:'source'},
                {...field('external_order_id',customerRef?'PDF customer reference':'Customer or marketplace order reference'),default:doc.external_order_id||customerRef},
                field('marketplace','Marketplace'),
                {...field('identity_verified','Reference checked against the customer order',null,'Check'),default:customerRef?0:doc.identity_verified},
                {fieldtype:'Column Break'},
                field('company','Company','Company'),field('warehouse','Warehouse','Warehouse'),
                {...field('selling_price_list','Selling Price List','Price List'),
                    get_query:()=>({filters:{selling:1,enabled:1}}),onchange:()=>refreshRates()},
                field('recipient_name','Recipient'),
                {fieldtype:'Column Break'},
                field('shipping_address','Shipping address',null,'Small Text'),
                field('city','City'),field('postcode','Postcode'),field('country','Country'),
                {fieldtype:'Section Break',label:'Items'},
                {fieldtype:'Table',fieldname:'items',data:doc.items.map(i=>({...i})),
                    fields:[
                        {fieldname:'external_sku',label:'SKU',fieldtype:'Data',in_list_view:1},
                        {fieldname:'seller_sku',label:'Seller SKU',fieldtype:'Data'},
                        {fieldname:'variant',label:'Variant',fieldtype:'Data'},
                        {fieldname:'item_code',label:'Item',fieldtype:'Link',options:'Item',in_list_view:1},
                        {fieldname:'qty',label:'Qty',fieldtype:'Float',in_list_view:1},
                        {fieldname:'wholesale_rate',label:'Wholesale Rate',fieldtype:'Float',in_list_view:1},
                        {fieldname:'marketplace_retail_price',label:'Marketplace Retail Price',fieldtype:'Float',in_list_view:1}
                    ]}
            ],
            secondary_action_label:'Fetch wholesale rates',
            secondary_action:refreshRates,
            primary_action_label:'Save review',
            primary_action:async values=>{
                if (values.identity_verified && !values.external_order_id?.trim()) return frappe.msgprint('Enter the source reference first.');
                const {message:status} = await frappe.call({
                    method:'commerce_studio_360.order_review.save_review',
                    args:{name:doc.name, modified:doc.modified, values:JSON.stringify(values)}
                });
                const next = status === 'Reviewed' ? 'Reviewed. Next step is Approve for Draft.'
                    : status === 'Missing Wholesale Rate' ? 'Saved. Enter a wholesale rate or set a selling Item Price.'
                    : status === 'Needs SKU Mapping' ? 'Saved. Choose an ERPNext Item for each product.'
                    : 'Saved. Check the company and order reference, then tick External Order ID Verified.';
                frappe.show_alert({message:next,indicator:status === 'Reviewed' ? 'green' : 'orange'}, 8);
                dialog.hide();
                await this.showOrders();
            }
        });
        if (doc.source_file?.startsWith('/private/files/')) {
            $('<a target="_blank" rel="noopener">').attr('href',doc.source_file)
                .text('Open original · pages ' + (doc.source_pages || 'all')).appendTo(dialog.fields_dict.source.$wrapper);
        } else dialog.fields_dict.source.$wrapper.text('Review the order against its source data.');
        dialog.show();
    }
    constructor(wrapper,route,title) {
        this.route=route;
        this.page=frappe.ui.make_app_page({parent:wrapper,title,single_column:true});
        this.page.set_secondary_action('Refresh',()=>this.load(),'refresh');
        this.root=$('<div class="co-ops">').appendTo(this.page.main);
        this.nav=$('<nav aria-label="Order views">').appendTo(this.root);
        if(route==='commerce-dashboard'){
            this.nav.append('<a class="current">Overview</a><a href="/desk/commerce-daily">Daily calendar</a><a href="/desk/commerce-register">Work on orders →</a>');
            if(frappe.user.has_role('Accounts Manager')||frappe.user.has_role('System Manager'))
                this.nav.append('<a href="/desk/commerce-settlements">Finance overview</a>');
        }else if(route==='commerce-status'||route==='commerce-orders'){
            this.nav.append('<a href="/desk/commerce-register">← Order Center</a><a href="/desk/commerce-trends">Reports</a>');
        }
        this.cards=$('<div class="co-cards">').appendTo(this.root);
        this.chart=$('<div class="co-chart">').appendTo(this.root);
        this.filters=$('<div class="co-filters">').appendTo(this.root);
        this.search=$('<input class="form-control" placeholder="Order, customer, tracking or voucher" aria-label="Find orders">').appendTo(this.filters);
        this.selects={};
        for (const key of ['customer','action','print_status','payment','import_batch']) {
            this.selects[key]=$('<select class="form-control">').attr('aria-label',key).appendTo(this.filters);
        }
        if(this.route==='commerce-dashboard'){
            this.issue=$('<select class="form-control" aria-label="Order issues"><option value="">All checks</option><option value="missing">Missing item</option><option value="unpriced">Missing price</option><option value="duplicate">Duplicate tracking</option></select>').appendTo(this.filters);
            this.from=$('<input type="date" class="form-control" aria-label="Created from">');
            this.to=$('<input type="date" class="form-control" aria-label="Created through">');
            this.filters.append($('<label>').text('Created from').append(this.from),
                $('<label>').text('Created through').append(this.to));
            for(const key of ['marketplace','carrier']){
                this.selects[key]=$('<select class="form-control">').attr('aria-label',key).appendTo(this.filters);
            }
            $('<button class="btn btn-default">Reset filters</button>').click(()=>{
                this.stage=null;this.filters.find('select,input').val('');
                this.filters.trigger('change');
            }).appendTo(this.filters);
        }
        this.filters.on('input change',()=>{this.offset=0;this.render()});
        this.body=$('<div>').appendTo(this.root);
    }
    stageRows(rows){
        if(!this.stages)this.stages=$('<div class="co-stages" aria-label="Filter by stage">').insertBefore(this.cards);
        const dispatch=this.route==='commerce-dispatch';
        const groups=dispatch ? {
            'Ready to print':r=>r.action==='Print PDF',
            'Printed':r=>!!r.printed_on,
            'Picking & packing':r=>['Verify packing','Check delivery'].includes(r.action),
            'Delivery notes':r=>r.action.includes('Delivery Note'),
            'Courier handover':r=>r.action==='Courier handover',
            'Tracking':r=>!!r.handed_over_on&&r.shipment_status!=='Delivered',
            'Delivered':r=>r.shipment_status==='Delivered'
        } : {
            'Review':r=>r.action==='Review',
            'Approve':r=>r.action==='Approve for Draft',
            'Sales order':r=>r.action.includes('Sales Order'),
            'Dispatch':r=>/PDF|packing|delivery|Delivery|handover/.test(r.action),
            'Invoice':r=>/invoice/i.test(r.action),
            'Payment':r=>/payment/i.test(r.action),
            'Complete':r=>r.action==='Complete',
            'Rejected':r=>r.action==='Rejected'
        };
        this.stages.empty();
        for(const [label,test] of Object.entries({'All':()=>true,...groups})){
            $('<button>').attr('aria-pressed',(this.stage||'All')===label)
                .append($('<strong>').text(rows.filter(test).length),$('<span>').text(label))
                .click(()=>{this.stage=label;this.offset=0;this.selected?.clear();this.render()}).appendTo(this.stages);
        }
        return groups[this.stage]?rows.filter(groups[this.stage]):rows;
    }
    esc(v){return frappe.utils.escape_html(String(v??''))}
    async api(method,args={}){return (await frappe.call({method:method==='orders'?'commerce_studio_360.ledger.report':'commerce_studio_360.dispatch.'+method,args})).message}
    async showOrders(){await this.load()}
    async load(){
        this.rows=await this.api('orders');
        if(this.route==='commerce-dashboard'){
            const totals=(await frappe.call('commerce_studio_360.batch_summary.counts')).message;
            this.lineCounts=new Map(Object.entries(totals));
        }
        this.offset=0;
        this.searchText=new Map(this.rows.map(r=>[r,JSON.stringify(Object.values(r)).toLowerCase()]));
        const titles={shipment_status:'All shipment statuses',import_batch:'All batches',marketplace:'All marketplaces',carrier:'All couriers',customer:'All customers',action:'All actions',print_status:'All print states',payment:'All payment states'};
        for(const [key,select] of Object.entries(this.selects)){
            const previous=select.val();
            select.empty().append(new Option(titles[key],''));
            for(const v of [...new Set(this.rows.map(r=>r[key]).filter(Boolean))].sort()) select.append(new Option(v,v));
            select.val(previous || '');
        }
        if(frappe.commerce_filter){
            Object.values(this.selects).forEach(select=>select.val(''));
            this.stage=null;
            this.search.val(frappe.commerce_filter);
            frappe.commerce_filter=null;
        }
        this.render();
    }
    render(){
        const q=this.search.val().toLowerCase().trim();
        const start=this.from?.val(),end=this.to?.val();
        let rows=this.rows.filter(r=>(!q||this.searchText.get(r).includes(q)) &&
            (!this.issue?.val()||this.lineCounts?.get(r.name)?.[this.issue.val()])&&
            (!start||r.creation.slice(0,10)>=start)&&(!end||r.creation.slice(0,10)<=end)&&
            Object.entries(this.selects).every(([k,v])=>!v.val()||v.val()===r[k]));
        if(this.route==='commerce-dashboard')rows=this.stageRows(rows);
        this.cards.empty();
        const stages=['Review','Approve for Draft','Create Sales Order Draft'];
        for(const [title,count] of [['Orders',rows.length],['Review & approval',rows.filter(r=>stages.includes(r.action)).length],
            ['Not printed',rows.filter(r=>!r.printed_on).length],['Payment due',rows.filter(r=>r.action==='Record payment').length],
            ['Complete',rows.filter(r=>r.action==='Complete').length]]){
            $('<div>').append($('<span>').text(title),$('<strong>').text(count)).appendTo(this.cards);
        }
        this.chart.empty();
        if(this.route==='commerce-dashboard'){
            const totals={units:0,lines:0,missing:0,unpriced:0,duplicate:0};
            for(const r of rows){
                const row=this.lineCounts?.get(r.name);
                if(row)for(const key of Object.keys(totals))totals[key]+=row[key]||0;
            }
            for(const [k,v] of [['Item rows',totals.lines],['Units',totals.units],['Missing ERP item',totals.missing],['Missing wholesale price · lines',totals.unpriced],['Duplicate tracking · orders',totals.duplicate]]){
                const box=$('<div>').append($('<span>').text(k),$('<strong>').text(v)).appendTo(this.cards);
                if(k==='Missing ERP item')$('<button class="btn btn-xs btn-default">Compare items</button>').click(()=>frappe.set_route('commerce-item-review',{batch:this.selects.import_batch.val()||''})).appendTo(box);
            }
            const hours=rows.filter(r=>r.handed_over_on).map(r=>
                (Date.parse(r.handed_over_on.replace(' ','T'))-Date.parse(r.creation.replace(' ','T')))/3600000
            ).filter(h=>Number.isFinite(h)&&h>=0).sort((a,b)=>a-b);
            const n=hours.length;
            const median=n?(hours[Math.floor(n/2)]+hours[Math.floor((n-1)/2)])/2:0;
            const today=frappe.datetime.get_today();
            for(const [title,count] of [
                ['Packed, awaiting handover',rows.filter(r=>r.packed_on&&!r.handed_over_on).length],
                ['Handed to courier',n],
                ['Median hours to handover',n?median.toFixed(1):'—'],
                ['Handover within 24h',n?Math.round(100*hours.filter(h=>h<=24).length/n)+'%':'—'],
                ['Open since before today',rows.filter(r=>!r.handed_over_on&&r.creation.slice(0,10)<today&&!['Complete','Rejected'].includes(r.action)&&r.status!=='Rejected').length]
            ]) $('<div>').append($('<span>').text(title),$('<strong>').text(count)).appendTo(this.cards);
            for(const [key,title] of [['action','Next actions'],['customer','Orders by customer']]){
                const panel=$('<section>').append($('<h4>').text(title)).appendTo(this.chart);
                const counts=new Map();
                rows.forEach(r=>counts.set(r[key],(counts.get(r[key])||0)+1));
                for(const [label,n] of [...counts].sort((a,b)=>b[1]-a[1]).slice(0,8)){
                    $('<button>').append($('<span>').text(label),$('<progress max="100">').val(100*n/rows.length),$('<b>').text(n))
                        .click(()=>{this.selects[key].val(label).trigger('change')}).appendTo(panel);
                }
                if(!rows.length)panel.append('No matching orders');
            }
        }
        const report=this.route==='commerce-status';
        this.body.empty();
        const container=$('<div class="co-table">').appendTo(this.body);
        const table=$('<table>').appendTo(container);
        const head=$('<tr>').appendTo($('<thead>').appendTo(table));
        const columns=['Order / customer','Reference','Order status','Courier PDF','Next action'];
        if(report)columns.push('Batch','Sales Order','Delivery Note','Sales Invoice','Payment');
        columns.forEach(h=>$('<th>').text(h).appendTo(head));
        const tbody=$('<tbody>').appendTo(table);
        for(const r of rows.slice(this.offset,this.offset+30)){
            const tr=$('<tr>').appendTo(tbody);
            const cell=()=>$('<td>').appendTo(tr);
            const small=(el,t)=>$('<small>').text(t||'—').appendTo(el);
            const link=(el,dt,n)=>n && $(frappe.utils.get_form_link(dt,n,true)).appendTo(el);
            const btn=(el,t,fn)=>$('<button class="btn btn-sm btn-default">').text(t).click(fn).appendTo(el);
            const order=cell();link(order,'Commerce Order',r.name);small(order,r.customer);
            const ref=cell().text(r.external_order_id||'Check reference');small(ref,r.tracking_number||r.marketplace);
            CommerceParcel.mount(ref[0],r.carrier,r.tracking_number);
            const state=cell();frappe.commerceBadge(r.sales_status||r.status).appendTo(state);
            state.append('<br>',frappe.commerceBadge(r.payment));
            const print=cell();
            $('<span>').addClass(r.printed_on?'co-ok':'co-wait').text(r.print_status).appendTo(print).attr('title',r.printed_on?[r.printed_by,r.printed_on,r.printed_pages].join(' · '):'');
            if(r.pdf) btn(print,r.printed_on?'Reprint':'Preview PDF',()=>this.print(r));
            const next=cell();
            if(['Complete','Rejected'].includes(r.action))next.append(frappe.commerceBadge(r.action));
            else btn(next,r.action,()=>this.act(r)).addClass('co-action').attr('data-tone',frappe.commerceTone(r.action));
            if(r.status==='Reviewed'||r.status==='Ready for Draft')btn(next,'Edit',()=>this.review(r.name));
            if(report){
                link(cell(),'Commerce Import Batch',r.import_batch);
                link(cell(),'Sales Order',r.sales_order);
                for(const [dt,docs] of [['Delivery Note',r.deliveries],['Sales Invoice',r.invoices]]){
                    const el=cell();
                    for(const doc of docs){link(el,dt,doc.name);el.append('<br>',frappe.commerceBadge(doc.status))}
                }
                const el=cell().text(r.payment);
                for(const payment of r.payments){el.append('<br>');link(el,'Payment Entry',payment.name);small(el,payment.status)}
                for(const inv of r.invoices)if(inv.docstatus===1)small(el,format_currency(inv.outstanding_amount,inv.currency)+' due');
            }
        }
        const footer=$('<div class="co-footer">').appendTo(this.body);
        footer.text(rows.length ? (this.offset+1)+'–'+Math.min(this.offset+30,rows.length)+' of '+rows.length:'No orders match these filters');
        for(const [t,d] of [['Previous',-30],['Next',30]])$('<button class="btn btn-default btn-sm">').text(t)
            .prop('disabled',this.offset+d<0||this.offset+d>=rows.length).click(()=>{this.offset+=d;this.render()}).appendTo(footer);
    }
    async act(r){
        const name=r.name;
        const fresh=(await this.api('orders',{order:name}))[0];
        if(!fresh || (!r.manual && fresh.action!==r.action)){await this.load();return frappe.msgprint('The next action changed. Please review the updated row.')}
        const open=(dt,key)=>frappe.set_route('Form',dt,key);
        switch(r.action){
            case 'Review':return this.review(name);
            case 'Check delivery':
                return frappe.msgprint('Delivery exists without a packing record. Review the linked Delivery Note before continuing.');
            case 'Verify packing':return this.verifyPacking(name);
            case 'Courier handover':
                return frappe.prompt([{fieldname:'tracking',fieldtype:'Data',reqd:1,label:'Scan the tracking number on the label'}],
                    async values=>{
                        await frappe.call('commerce_studio_360.fulfilment.handover',{name,...values});
                        await this.load();
                    },r.action+' · '+name,'Confirm');
            case 'Print PDF':return this.print(r);
            case 'Attach courier PDF':
                return new frappe.ui.FileUploader({doctype:'Commerce Order',docname:name,allow_multiple:false,
                    make_attachments_public:false,restrictions:{allowed_file_types:['.pdf']},
                    on_success:async f=>{await this.api('attach',{name,file_url:f.file_url});await this.load()}});
            case 'Approve for Draft':
            case 'Create Sales Order Draft':
                return frappe.confirm(r.action+' · '+this.esc(name)+'?',async()=>{
                    const method=r.action==='Approve for Draft'?'mark_order_ready_for_draft':'create_sales_order_draft';
                    await frappe.call('commerce_studio_360.api.'+method,{order_name:name});
                    await this.load();
                });
            case 'Open Payment Entry':return open('Payment Entry',fresh.payments.find(p=>!p.docstatus).name);
            case 'Open Delivery Note':return open('Delivery Note',fresh.deliveries.find(d=>!d.docstatus).name);
            case 'Open Sales Invoice':return open('Sales Invoice',fresh.invoices.find(d=>!d.docstatus).name);
            case 'Create Delivery Note':
            case 'Create Sales Invoice':
            case 'Record payment':{
                const invoice=fresh.invoices.find(i=>i.outstanding_amount>0);
                const payment=r.action==='Record payment';
                const method=payment?'erpnext.accounts.doctype.payment_entry.payment_entry.get_payment_entry':
                    'erpnext.selling.doctype.sales_order.sales_order.'+(r.action==='Create Delivery Note'?'make_delivery_note':'make_sales_invoice');
                const args=payment?{dt:'Sales Invoice',dn:invoice.name}:{source_name:r.sales_order};
                const {message}=await frappe.call({method,args,freeze:true});
                const doc=frappe.model.sync(message)[0];
                return open(doc.doctype,doc.name);
            }
            default:return open('Sales Order',r.sales_order);
        }
    }
    async print(r){
        const dlg=new frappe.ui.Dialog({title:'Courier PDF · '+this.esc(r.name),size:'extra-large',
            fields:[{fieldname:'preview',fieldtype:'HTML'}]});
        const body=dlg.fields_dict.preview.$wrapper;
        const toolbar=$('<div class="co-footer">').appendTo(body);
        const frame=$('<iframe title="Courier document" style="width:100%;height:60vh;border:0">').appendTo(body);
        const reason=r.printed_on?$('<input class="form-control" placeholder="Required reason for reprint">').insertBefore(toolbar):null;
        let url,current;
        const load=async(selection='')=>{
            current=null;
            dlg.get_primary_btn().prop('disabled',true);
            const result=await this.api('preview',{name:r.name,selection});
            if(url)URL.revokeObjectURL(url);
            url=URL.createObjectURL(new Blob([Uint8Array.from(atob(result.pdf),c=>c.charCodeAt(0))],{type:'application/pdf'}));
            frame.attr('src',url);
            current=result;
            if(!selection){
                toolbar.text('Original pages');
                for(const n of result.pages)$('<label>').append($('<input type="checkbox" checked>').val(n),' '+n).appendTo(toolbar);
                toolbar.on('change',async()=>{
                    const pages=toolbar.find(':checked').map((_,el)=>el.value).get();
                    if(!pages.length){current=null;frame.attr('src','about:blank');dlg.get_primary_btn().prop('disabled',true);return}
                    toolbar.find('input').prop('disabled',true);
                    try{await load(pages.join(','))}finally{toolbar.find('input').prop('disabled',false)}
                });
            }
        };
        dlg.set_primary_action('Confirm printed',async()=>{
            if(!current)return;
            const event=current;
            frappe.confirm('Did the courier pages '+event.pages.join(', ')+' print successfully for '+this.esc(r.name)+'?',async()=>{
                await this.api('confirm_print',{name:r.name,token:event.token,reason:reason?.val()||''});
                dlg.hide();await this.load();
            });
        });
        dlg.set_secondary_action_label(r.printed_on?'Reprint PDF':'Print PDF');
        dlg.set_secondary_action(()=>{
            if(!current)return;
            if(r.sales_status==='Draft')return frappe.msgprint('Submit the Sales Order before printing for dispatch.');
            if(reason&&!reason.val().trim())return frappe.msgprint('Enter a reprint reason.');
            try{frame[0].contentWindow.print()}catch(e){window.open(url,'_blank')}
            if(r.sales_order && !['Draft','Cancelled','Closed','On Hold'].includes(r.sales_status))dlg.get_primary_btn().prop('disabled',false);
        });
        dlg.onhide=()=>{if(url)URL.revokeObjectURL(url)};
        dlg.show();
        if(r.sales_status==='Draft')$('<p>').text('Preview only until the Sales Order is submitted.').insertBefore(toolbar);
        await load();
    }
};
