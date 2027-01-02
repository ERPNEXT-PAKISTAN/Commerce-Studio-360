frappe.CommerceRegister = class extends frappe.CommerceOperations {
    constructor(...args){
        super(...args);
        if(this.route==='commerce-dispatch'){
            this.selects.shipment_status=$('<select class="form-control" aria-label="Shipment status">').appendTo(this.filters);
            this.selects.carrier=$('<select class="form-control" aria-label="Courier">').appendTo(this.filters);
        }
        this.boardMode=this.route!=='commerce-register';
        if(this.route==='commerce-dispatch'){
            this.nav.append('<a class="current">Dispatch</a><a href="/desk/commerce-register">Order Center</a>');
        }else{
            this.nav.append('<a href="/desk/commerce-import-center">＋ Import orders</a>');
            const panel=$('<div hidden>').insertAfter(this.nav);
            const views={
                'Submission Inbox':'/commerce-submissions?staff=1',
                'Batch Details':'/commerce-batch-report?staff=1',
                'Review & approve':'',
                'By item':'/commerce-order-reports?staff=1&group=item',
                'By customer':'/commerce-order-reports?staff=1&group=customer',
                'Documents':'/desk/commerce-order'
            };
            for(const [title,url] of Object.entries(views)){
                if(url.startsWith('/desk/')){
                    this.nav.append($('<a>').attr('href',url).text(title));
                    continue;
                }
                const tab=$('<button>').text(title).attr('aria-pressed',!url).appendTo(this.nav);
                tab.click(()=>{
                    this.nav.find('button').attr('aria-pressed',false);
                    tab.attr('aria-pressed',true);
                    this.root.children().not(this.nav).not(panel).toggle(!url);
                    panel.empty().prop('hidden',!url);
                    if(url){
                        const frame=$('<iframe class="co-staff-panel">').attr({title,src:url});
                        frame.on('load',()=>{
                            const doc=frame[0].contentDocument;
                            if(!doc?.querySelector('.br360,.ca.co-list,#receipts'))return;
                            const style=doc.createElement('style');
                            style.textContent=`
                                .navbar,.web-footer,#receipts>.hero,.br360>.bar,.br360>.bar+.paging,
                                .ca.co-list>header,.ca.co-list .group-switch{display:none!important}
                                .page_content,.page-content-wrapper{padding-top:0!important}
                            `;
                            doc.head.append(style);
                            doc.addEventListener('click',event=>{
                                const link=event.target.closest('a[href^="/desk/"]');
                                if(link&&!link.target)link.target='_top';
                            },true);
                        });
                        panel.append(frame);
                    }else this.load();
                });
            }
            this.nav.append('<a href="/desk/commerce-item-review">Compare items</a>');
        }
        this.selected=new Set();
        this.messages=new Map();
        this.toolbar=$('<div class="co-footer">').insertBefore(this.body);
        this.addStyle();
    }
    addStyle(){
        if(document.querySelector('#co-register-css'))return;
        $('<style id="co-register-css">').text(`
        .co-sheet{max-height:92vh;overflow:auto}
        .co-sheet thead{position:sticky;top:0;z-index:3;background:var(--card-bg)}
        .co-sheet td,.co-sheet th{padding:9px 12px}
        .co-sheet .co-steps td{padding-top:3px;border-bottom:1px solid var(--border-color)}
        .co-sheet .co-steps div{display:flex;gap:6px;align-items:center;position:sticky;left:0;flex-wrap:wrap;max-width:85vw}
        .co-sheet .co-steps span{font-size:11px;color:var(--text-muted);padding:4px}
        .co-sheet .co-steps .done{color:#16805c}
        .co-sheet .picked{background:var(--control-bg)}
        .co-sheet input{accent-color:#6844bc;width:16px;height:16px}
        .co-sheet .co-steps button{margin:1px}
        `).appendTo('head');
    }
    async load(){
        if(this.boardMode){
            const {message}=await frappe.call('commerce_studio_360.analysis.facts');
            this.facts=new Map(message.map(r=>[r.order,r]));
        }
        await super.load();
    }
    progress(r){
        const stages=['Upload','Review','Approve','Sales Order','Print courier PDF','Delivery Note','Sales Invoice','Payment','Complete'];
        const step=r.action==='Rejected'?-1:/Review/.test(r.action)?1:/Approve/.test(r.action)?2:/Sales Order/.test(r.action)?3:/PDF/.test(r.action)?4:/packing|Delivery/.test(r.action)?5:/handover/.test(r.action)?6:/Invoice|invoices/.test(r.action)?6:/payment/i.test(r.action)?7:8;
        return {stages,step};
    }
    board(rows,button){
        const grid=$('<div class="co-board">').appendTo(this.body.empty());
        if(!rows.length)grid.append('<p class="co-empty">No matching orders.</p>');
        for(const r of rows){
            const info=this.facts?.get(r.name);
            const card=$('<article>').toggleClass('picked',this.selected.has(r.name)).appendTo(grid);
            const header=$('<header>').appendTo(card);
            const link=(el,dt,key)=>{if(key)el.append(frappe.utils.get_form_link(dt,key,true))};
            $('<input type="checkbox">').attr('aria-label','Select '+r.name).prop('checked',this.selected.has(r.name))
                .change(()=>{if(this.selected.has(r.name))this.selected.delete(r.name);else this.selected.add(r.name);this.render()}).appendTo(header);
            link(header,'Commerce Order',r.name);
            header.append(frappe.commerceBadge(r.status));
            $('<h4>').text(r.customer).appendTo(card);
            $('<p>').text([info?.date,r.marketplace,r.external_order_id].filter(Boolean).join(' · ')).appendTo(card);
            const items=$('<div class="co-lines">').appendTo(card);
            for(const row of info?.lines||[]){
                const line=$('<div>').appendTo(items);
                if(row.mapped)link(line,'Item',row.item);
                else $('<span>').text(row.item+' · Check item').appendTo(line);
                $('<strong>').text('× '+row.qty).appendTo(line);
            }
            if(!info?.lines.length)items.text('No items mapped');
            $('<p>').text([r.carrier,r.tracking_number].filter(Boolean).join(' · ')||'No tracking number').appendTo(card);
            CommerceParcel.mount(card[0],r.carrier,r.tracking_number);
            if(r.shipment_status){
                card.append(frappe.commerceBadge(r.shipment_status));
                $('<p>').text([r.shipment_updated,r.shipment_note].filter(Boolean).join(' · ')).appendTo(card);
            }
            const badges=$('<div class="co-links">').appendTo(card);
            for(const text of [r.sales_status,r.print_status,r.payment].filter(Boolean))badges.append(frappe.commerceBadge(text));
            const docs=$('<div class="co-links">').appendTo(card);
            link(docs,'Commerce Import Batch',r.import_batch);
            link(docs,'Sales Order',r.sales_order);
            for(const [dt,list] of [['Delivery Note',r.deliveries],['Sales Invoice',r.invoices],['Payment Entry',r.payments]]){
                for(const doc of list||[])link(docs,dt,doc.name);
            }
            const {stages,step}=this.progress(r);
            const trail=$('<div class="co-trail">').appendTo(card);
            stages.forEach((label,i)=>{
                const done=i<step||r.action==='Complete';
                $('<span>').text((done?'✓ ':'')+label).toggleClass('done',done)
                    .toggleClass('active',!done&&i===step).appendTo(trail);
            });
            const actions=$('<footer>').appendTo(card);
            if(['Complete','Rejected'].includes(r.action))actions.append(frappe.commerceBadge(r.action));
            else button(actions,r.action,()=>this.act(r)).addClass('co-action').attr('data-tone',frappe.commerceTone(r.action));
            if(!r.sales_order && ['Reviewed','Ready for Draft'].includes(r.status))button(actions,'Edit review',()=>this.review(r.name));
            if(r.pdf && r.action!=='Print PDF')button(actions,r.printed_on?'Reprint':'Preview PDF',()=>this.print(r));
            if(this.route==='commerce-dispatch'){
                if(r.printed_on&&r.tracking_number&&r.sales_order)button(actions,'Shipment update',()=>this.shipment(r));
                button(actions,'Check stock',()=>this.pick([r]));
                if(r.handed_over_on)actions.append(frappe.commerceBadge('Handed over'));
                else if(r.packed_on)actions.append(frappe.commerceBadge('Packed'));
                if(r.printed_on&&!r.handed_over_on && r.action!=='Check delivery' && (!r.packed_on || r.action==='Courier handover' || r.deliveries.some(d=>d.docstatus===1))){
                    const action=r.packed_on?'Courier handover':'Verify packing';
                    if(r.action!==action)button(actions,action,()=>this.act({...r,action,manual:true}));
                }
            }
            if(this.messages.has(r.name))$('<small>').text(this.messages.get(r.name)).appendTo(card);
        }
    }
    async pick(rows){
        const {message}=await frappe.call('commerce_studio_360.fulfilment.picking',{names:JSON.stringify(rows.map(r=>r.name))});
        this.sheet('Picking list',['Warehouse','Item','Unit','Required','On hand','Reserved','Available','Shortage','Order allocation','Picked'],
            message.map(r=>[r.warehouse,r.item,r.unit,r.qty,r.actual,r.reserved,r.available,r.shortage,r.orders.map(o=>o.order+" × "+o.qty).join(", "),"☐"]));
    }
    async manifest(rows){
        const {message:groups}=await frappe.call({method:'commerce_studio_360.shipments.manifest',args:{names:rows.map(r=>r.name)},freeze:true});
        const dlg=new frappe.ui.Dialog({title:'Courier manifests',size:'extra-large',fields:[{fieldtype:'HTML',fieldname:'preview'}]});
        const preview=dlg.fields_dict.preview.$wrapper;
        const audit=$('<div>').insertBefore(preview);
        const scan=$('<input class="form-control" placeholder="Scan tracking number and press Enter" aria-label="Manifest tracking check">').appendTo(audit);
        const progress=$('<p aria-live="polite">').appendTo(audit);
        const parcels=new Map(),seen=new Set();
        const show=msg=>progress.text(seen.size+' / '+parcels.size+' labels checked · '+msg);
        scan.on('keydown',e=>{
            if(e.key!=='Enter')return;
            e.preventDefault();e.stopPropagation();
            const code=scan.val().trim();scan.val('');
            if(!parcels.has(code))return show('Tracking number outside this manifest');
            if(seen.has(code))return show('Already checked · '+code);
            seen.add(code);parcels.get(code).css({background:'#dcf7e7',color:'#164435'});
            show(seen.size===parcels.size?'All labels checked. Confirm handover separately.':'Checked · '+code);
        });
        for(const g of groups){
            const block=$('<section>').css('break-after','page').appendTo(preview);
            $('<h3>').text(g.carrier+' · '+g.company).appendTo(block);
            const kg=g.rows.reduce((n,r)=>n+Number(r.weight||0),0);
            const missing=g.rows.filter(r=>!r.weight).length;
            $('<p>').text(frappe.datetime.now_datetime()+' · '+g.rows.length+' shipments · '+kg.toFixed(2)+' kg recorded · '+missing+' missing weights').appendTo(block);
            const table=$('<table class="table table-bordered"><thead><tr><th>Tracking</th><th>Service</th><th>Customer</th><th>Order</th><th>Sales Order</th><th>kg</th><th>Handover</th></tr></thead></table>').appendTo(block);
            for(const r of g.rows){
                const tr=$('<tr>').appendTo(table);
                parcels.set(String(r.tracking).trim(),tr);
                [r.tracking,r.service,r.customer,r.order,r.sales,r.weight||'—',r.handed||'Pending'].forEach(v=>$('<td>').text(v||'—').appendTo(tr));
            }
            $('<p>').text('Driver ____________________     Signature ____________________     Time __________').appendTo(block);
        }
        show('Optional check only. Confirm handover separately.');
        dlg.set_primary_action('Print manifests',()=>{
            const win=window.open('','_blank');
            if(!win)return frappe.msgprint('Allow the print window first');
            win.document.title='Courier manifests';
            win.document.body.innerHTML='<style>body{font:13px sans-serif}table{width:100%;border-collapse:collapse}td,th{border:1px solid #aaa;padding:6px}tr{break-inside:avoid}section:last-child{break-after:auto!important}</style>';
            win.document.body.append(preview[0].cloneNode(true));win.print();
        });
        dlg.show();
    }
    shipment(r){
        frappe.prompt([
            {fieldname:'status',fieldtype:'Select',label:'Courier status',reqd:1,options:['','Label received','In transit','Out for delivery','Awaiting collection','Delivered','Delayed','Failed delivery','Returning','Returned','Exception'].join('\n')},
            {fieldname:'note',fieldtype:'Small Text',label:'Evidence or reason',reqd:1}
        ],async v=>{
            await frappe.call({method:'commerce_studio_360.shipments.update',args:{name:r.name,modified:r.modified,...v},freeze:true});
            await this.load();
        },'Shipment · '+r.name,'Save update');
    }
    scanShipment(){
        frappe.prompt([{fieldname:'tracking',label:'Scan parcel tracking barcode',fieldtype:'Data',reqd:1}],v=>{
            const normalize=s=>String(s||'').toUpperCase().replace(/[ -]/g,'');
            const matches=this.rows.filter(r=>r.status!=='Rejected'&&normalize(r.tracking_number)===normalize(v.tracking));
            if(matches.length!==1||!normalize(v.tracking))return frappe.msgprint('A unique active shipment is required.');
            const r=matches[0];
            this.stage=null;
            for(const select of Object.values(this.selects))select.val('');
            this.search.val(r.name);this.render();
            if(r.printed_on&&!r.packed_on&&r.action!=='Check delivery')this.act({...r,action:'Verify packing',manual:true});
            else if(r.packed_on&&!r.handed_over_on&&r.deliveries.some(d=>d.docstatus===1))this.act({...r,action:'Courier handover',manual:true});
        },'Find shipment','Open');
    }
    sheet(title,columns,rows){
        const dlg=new frappe.ui.Dialog({title,size:'extra-large',fields:[{fieldtype:'HTML',fieldname:'sheet'}]});
        const table=$('<table class="table table-bordered">').appendTo(dlg.fields_dict.sheet.$wrapper);
        const head=$('<tr>').appendTo(table);
        columns.forEach(c=>$('<th>').text(c).appendTo(head));
        for(const row of rows){
            const tr=$('<tr>').appendTo(table);
            row.forEach((v,i)=>$('<td>').text(v??'—').toggleClass('text-danger',columns[i]==='Shortage'&&v>0).appendTo(tr));
        }
        dlg.set_primary_action('Print',()=>{
            const w=window.open('','_blank');
            if(!w)return frappe.msgprint('Allow the print window first');
            w.document.title=title;
            w.document.body.innerHTML='<style>body{font:14px sans-serif}table{border-collapse:collapse}th,td{border:1px solid #ccc;padding:8px}</style>';
            w.document.body.append($('<h2>').text(title)[0],table[0].cloneNode(true));w.print();
        });
        dlg.show();
    }
    async labels(rows){
        const {message}=await frappe.call('commerce_studio_360.fulfilment.labels',{names:JSON.stringify(rows.map(r=>r.name)),freeze:true});
        const dlg=new frappe.ui.Dialog({title:'Original courier documents · '+message.count+' orders',size:'extra-large',
            fields:[{fieldtype:'HTML',fieldname:'preview'}]});
        const url=URL.createObjectURL(new Blob([Uint8Array.from(atob(message.pdf),c=>c.charCodeAt(0))],{type:'application/pdf'}));
        const frame=$('<iframe title="Selected orders" style="width:100%;height:78vh;border:0">').attr('src',url).appendTo(dlg.fields_dict.preview.$wrapper);
        dlg.set_primary_action('Confirm all printed',()=>frappe.confirm('Did every selected document print successfully?',async()=>{
            await frappe.call('commerce_studio_360.fulfilment.confirm_labels',{token:message.token});
            dlg.hide();this.selected.clear();await this.load();
        }));
        dlg.set_secondary_action_label('Print PDF');
        dlg.set_secondary_action(()=>{try{frame[0].contentWindow.print()}catch(e){window.open(url,'_blank')}dlg.get_primary_btn().prop('disabled',false)});
        dlg.onhide=()=>URL.revokeObjectURL(url);
        dlg.show();dlg.get_primary_btn().prop('disabled',true);
    }
    async preflight(selected,action=''){
        if(selected.length>100)return frappe.msgprint('Choose at most 100 orders at a time.');
        const call=async(method,args)=>(await frappe.call({method:'commerce_studio_360.readiness.'+method,args,freeze:true})).message;
        const rows=await call('check',{names:selected.map(r=>r.name)});
        const approve=action==='Approve for Draft';
        const button=action?(approve?'Approve checked':'Create checked drafts'):'Fill missing prices';
        const dlg=new frappe.ui.Dialog({title:action||'Order checks and wholesale prices',size:'extra-large',
            fields:[{fieldname:'report',fieldtype:'HTML'}],
            primary_action_label:button,primary_action:()=>{
                const picked=rows.filter((r,i)=>panel.find('tbody input').eq(i).prop('checked'));
                if(!picked.length)return frappe.msgprint('Check at least one eligible order.');
                frappe.confirm(this.esc(button)+' · '+picked.length+' order(s)?',async()=>{
                    dlg.disable_primary_action();
                    this.messages.clear();
                    this.toolbar.find('button').prop('disabled',true);
                    let saved=0;
                    try{
                        for(const r of picked){
                            try{
                                if(action){
                                    const method=approve?'mark_order_ready_for_draft':'create_sales_order_draft';
                                    await frappe.call('commerce_studio_360.api.'+method,{order_name:r.name,modified:r.modified});
                                }else await call('fill',{name:r.name,modified:r.modified,rates:r.rates});
                                this.messages.set(r.name,action?'Saved':'Prices filled · review again');
                                saved++;
                            }catch(e){this.messages.set(r.name,'Skipped · refresh and check order')}
                        }
                    }finally{
                        dlg.hide();await this.load();
                        frappe.msgprint(saved+' saved · '+(picked.length-saved)+' skipped. Check individual order messages.');
                    }
                });
            }});
        const panel=dlg.fields_dict.report.$wrapper;
        panel.html('<p></p><div style="max-height:75vh;overflow:auto"><table class="table"><thead style="background:var(--control-bg);position:sticky;top:0"><tr><th><input type="checkbox" aria-label="Select eligible orders"></th><th>Order / customer</th><th>Tracking</th><th>Checks</th><th>Available wholesale prices</th></tr></thead><tbody></tbody></table></div>');
        panel.find('p').text(action?'Review warnings before selecting. ERPNext validates each order separately.':'Only zero or empty wholesale rates with a selling price will be filled. Review each updated order again.');
        for(const r of rows){
            const eligible=action?!r.reasons.length&&r.status===(approve?'Reviewed':'Ready for Draft'):r.rates.length>0;
            const tr=$('<tr>').appendTo(panel.find('tbody'));
            $('<input type="checkbox">').attr('aria-label',r.name).prop('disabled',!eligible).appendTo($('<td>').appendTo(tr));
            const link=$('<td>').appendTo(tr);
            $('<a>').text(r.name).attr('href',frappe.utils.get_form_link('Commerce Order',r.name)).appendTo(link);
            $('<div>').text(r.customer+' · '+r.status).appendTo(link);
            $('<td>').text(r.tracking||'No tracking number').appendTo(tr);
            const details=$('<td>').appendTo(tr);
            $('<b>').addClass(r.reasons.length?'text-danger':'text-success').text(r.reasons.join(' · ')||'Checks passed').appendTo(details);
            if(r.warning)$('<div class="text-warning">').text(r.warning).appendTo(details);
            $('<td>').css('white-space','pre-line').text(r.rates.map(x=>'#'+x.idx+' '+x.code+' · '+x.price_list+' · '+x.rate).join('\n')||'—').appendTo(tr);
        }
        const available=panel.find('tbody input:enabled');
        panel.find('thead input').change(function(){available.prop('checked',this.checked)}).prop('disabled',!available.length);
        available.change(()=>panel.find('thead input').prop('checked',available.filter(':checked').length===available.length));
        dlg.show();
        if(!available.length)dlg.disable_primary_action();
    }
    render(){
        const query=this.search.val().trim().toLowerCase();
        let rows=this.rows.filter(r=>JSON.stringify([r,this.facts?.get(r.name)]).toLowerCase().includes(query)&&
            Object.entries(this.selects).every(([k,el])=>!el.val()||r[k]===el.val()));
        rows=this.stageRows(rows);
        const chosen=rows.filter(r=>this.selected.has(r.name));
        const button=(el,text,fn)=>$('<button class="btn btn-default btn-sm">').text(text).click(fn).appendTo(el);
        this.toolbar.empty();
        button(this.toolbar,this.boardMode?'List view':'Board view',async()=>{this.boardMode=!this.boardMode;await this.load()});
        button(this.toolbar,'Select all filtered',()=>{this.selected=new Set(rows.map(r=>r.name));this.render()});
        button(this.toolbar,'Clear',()=>{this.selected.clear();this.render()});
        $('<b>').text(chosen.length+' of '+rows.length+' selected').appendTo(this.toolbar);
        button(this.toolbar,'Check selected',()=>this.preflight(chosen)).prop('disabled',!chosen.length);
        for(const [title,action] of [['Review next','Review'],['Approve selected','Approve for Draft'],['Create drafts','Create Sales Order Draft'],['Print next','Print PDF']]){
            const eligible=chosen.filter(r=>r.action===action);
            button(this.toolbar,title+' ('+eligible.length+')',()=>{
                if(['Review','Print PDF'].includes(action))return this.act(eligible[0]);
                return this.preflight(eligible,action);
            }).prop('disabled',!eligible.length);
        }
        const other=chosen.filter(r=>!['Review','Approve for Draft','Create Sales Order Draft','Print PDF','Rejected','Complete'].includes(r.action));
        if(other.length){
            const actions=$('<select class="form-control" aria-label="Process selected orders" style="width:auto">').appendTo(this.toolbar);
            for(const label of new Set(other.map(r=>r.action))){
                actions.append(new Option(label+' ('+other.filter(r=>r.action===label).length+')',label));
            }
            button(this.toolbar,'Open next',()=>this.act(other.find(r=>r.action===actions.val())));
        }
        if(this.route==='commerce-dispatch'){
            button(this.toolbar,'Scan parcel',()=>this.scanShipment());
            button(this.toolbar,'Returns',()=>frappe.set_route('commerce-claims'));
            if(frappe.user.has_role('System Manager')||frappe.user.has_role('Accounts Manager'))button(this.toolbar,'Margins and settlements',()=>frappe.set_route('commerce-settlements'));
            button(this.toolbar,'Picking list',()=>this.pick(chosen)).prop('disabled',!chosen.length);
            const printable=chosen.filter(r=>r.action==='Print PDF');
            button(this.toolbar,'Bulk PDF ('+printable.length+')',()=>this.labels(printable)).prop('disabled',!printable.length);
            button(this.toolbar,'Manifest',()=>this.manifest(chosen)).prop('disabled',!chosen.length);
        }
        if(this.boardMode)return this.board(rows,button);
        const box=$('<div class="co-table co-sheet">').appendTo(this.body.empty());
        const table=$('<table>').appendTo(box);
        const header=$('<tr>').appendTo($('<thead>').appendTo(table));
        const toggle=$('<input type="checkbox" aria-label="Select all filtered orders">').appendTo($('<th>').appendTo(header));
        toggle.prop('checked',!!rows.length && chosen.length===rows.length).prop('indeterminate',chosen.length>0&&chosen.length<rows.length)
            .on('change',()=>{this.selected=new Set(toggle.prop('checked')?rows.map(r=>r.name):[]);this.render()});
        for(const label of ['Order','Customer','Marketplace / reference','Status','Courier / tracking','Print','Sales Order','Delivery Note','Invoice','Payment']){
            $('<th>').text(label).appendTo(header);
        }
        const tbody=$('<tbody>').appendTo(table);
        for(const r of rows){
            const tr=$('<tr>').toggleClass('picked',this.selected.has(r.name)).appendTo(tbody);
            const cell=()=>$('<td>').appendTo(tr);
            const link=(el,dt,key)=>{if(key)$(frappe.utils.get_form_link(dt,key,true)).appendTo(el)};
            $('<input type="checkbox">').attr('aria-label',r.name).prop('checked',this.selected.has(r.name)).change(()=>{
                const top=box.scrollTop(),left=box.scrollLeft();
                if(this.selected.has(r.name))this.selected.delete(r.name);else this.selected.add(r.name);
                this.render();this.body.find('.co-sheet').scrollTop(top).scrollLeft(left);
            }).appendTo(cell());
            link(cell(),'Commerce Order',r.name);cell().text(r.customer);
            const dual=(a,b)=>$('<small>').text(b||'—').appendTo(cell().text(a||'—'));
            dual(r.marketplace,r.external_order_id);cell().append(frappe.commerceBadge(r.sales_status||r.status));dual(r.carrier,r.tracking_number);
            CommerceParcel.mount(tr.children().last()[0],r.carrier,r.tracking_number);
            cell().append(frappe.commerceBadge(r.print_status));link(cell(),'Sales Order',r.sales_order);
            for(const [dt,list] of [['Delivery Note',r.deliveries],['Sales Invoice',r.invoices],['Payment Entry',r.payments]]){
                const el=cell();if(dt==='Payment Entry')el.append(frappe.commerceBadge(r.payment));
                for(const doc of list||[]){link(el,dt,doc.name);el.append('<br>')}
            }
            const strip=$('<div>').appendTo($('<td colspan="11">').appendTo($('<tr class="co-steps">').appendTo(tbody)));
            const {stages,step}=this.progress(r);
            stages.forEach((label,i)=>{
                if(i===step && !['Complete','Rejected'].includes(r.action))button(strip,r.action,()=>this.act(r)).addClass('co-action').attr('data-tone',frappe.commerceTone(r.action));
                else $('<span>').toggleClass('done',i<step||r.action==='Complete').text((i<step?'✓ ':'')+label).appendTo(strip);
            });
            if(r.pdf && step!==4)button(strip,r.printed_on?'Reprint':'Preview PDF',()=>this.print(r));
            if(['Reviewed','Ready for Draft'].includes(r.status))button(strip,'Edit review',()=>this.review(r.name));
            if(this.messages.has(r.name))$('<b>').text(this.messages.get(r.name)).appendTo(strip);
        }
        if(!rows.length)box.append('No orders match these filters.');
    }
};
