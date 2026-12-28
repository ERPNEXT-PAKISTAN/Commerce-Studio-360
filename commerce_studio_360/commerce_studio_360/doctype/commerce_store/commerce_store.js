frappe.ui.form.on('Commerce Store', {
    refresh(frm) {
        if (frm.is_new() || !frappe.user.has_role('System Manager')) return;
        const platform=frm.doc.marketplace?.trim().toLowerCase();
        if(['temu','tiktok shop'].includes(platform)){
            frm.add_custom_button(__('Preview marketplace order'),()=>commerceRemotePreview(frm,false));
        }
        if(platform!=='woocommerce')return;
        frm.add_custom_button(__('Preview shop update'),()=>commerceRemotePreview(frm,true));
        frm.add_custom_button(__('Sync history'),()=>frappe.set_route('List','Commerce Sync Log',{store:frm.doc.name}));
        if(frm.doc.enabled && frm.doc.hourly_import){
            frm.add_custom_button(__('Stage now'),()=>{
                if(frm.is_dirty())return frappe.msgprint(__('Save the store first.'));
                frappe.confirm(__('Check yesterday and today for processing orders and stage new ones for review?'),async()=>{
                    await frappe.xcall('commerce_studio_360.sync.request',{store:frm.doc.name});
                    frappe.msgprint(__('Import requested. Check Sync history after the worker finishes.'));
                });
            });
        }
        frm.add_custom_button(__('Preview WooCommerce orders'), () => {
            if (frm.is_dirty()) return frappe.msgprint(__('Save the store first.'));
            const d = new frappe.ui.Dialog({
                title: __('WooCommerce · Processing orders'),
                fields: [
                    {fieldname:'start',label:'From',fieldtype:'Date',reqd:1,default:frappe.datetime.get_today()},
                    {fieldname:'end',label:'Through',fieldtype:'Date',reqd:1,default:frappe.datetime.get_today()},
                    {fieldname:'page',label:'Page (25 orders)',fieldtype:'Int',reqd:1,default:1},
                    {fieldname:'results',fieldtype:'HTML'}
                ],
                primary_action_label:__('Preview'),
                primary_action: values => run(values,'')
            });
            async function run(values,confirm) {
                const box=d.fields_dict.results.$wrapper.empty();
                const data=await frappe.xcall('commerce_studio_360.connectors.pull',
                    {...values,store:frm.doc.name,confirm});
                $('<p>').text('Page '+values.page+' · '+data.pages+' pages available').appendTo(box);
                const table=$('<table class="table table-striped"><thead><tr><th>Reference</th><th>Units</th><th>Status</th></tr></thead></table>').appendTo(box);
                for (const row of data.rows) {
                    const tr=$('<tr>').appendTo(table);
                    for(const val of [row.reference,row.units,row.status]) $('<td>').text(val).appendTo(tr);
                }
                if(!confirm && data.rows.some(r=>r.status==='New')){
                    $('<button class="btn btn-primary" type="button">Stage new orders for review</button>').appendTo(box).click(()=>{
                        if (JSON.stringify(values)!==JSON.stringify(d.get_values())) return frappe.msgprint(__('Preview the new filters first.'));
                        frappe.confirm(__('Stage the displayed page for manual review?'),()=>run(values,data.token));
                    });
                }
                if(confirm) $('<a href="/desk/commerce-register">Open order register</a>').appendTo(box);
            }
            d.show();
        });
    }
});

function commerceRemotePreview(frm,write){
    if(frm.is_dirty())return frappe.msgprint(__('Save the store first.'));
    const method=write?'commerce_studio_360.woo_publish.publish':'commerce_studio_360.marketplace_orders.fetch';
    const fields=write?[{fieldname:'action',fieldtype:'Select',options:['stock','price','fulfillment'],reqd:1,label:'Shop field'}]:[];
    fields.push({fieldname:'reference',label:write?'External SKU for stock or price · Commerce Order number for fulfillment':'Marketplace order ID',fieldtype:'Data',reqd:1},
        {fieldname:'preview',fieldtype:'HTML'});
    const dlg=new frappe.ui.Dialog({title:write?'Review WooCommerce change':'Review marketplace order',fields,
        primary_action_label:'Preview',primary_action:async values=>{
            const box=dlg.fields_dict.preview.$wrapper.empty();
            const args={store:frm.doc.name,...values};
            const data=await frappe.xcall(method,args);
            const line=t=>$('<p>').text(t).appendTo(box);
            if(write){
                line(data.source+' · '+data.path+' · '+data.field);
                line('Current: '+data.current+' → Proposed: '+data.value);
                if(!data.allowed)return line('Publishing is disabled in the private shop configuration.');
                if(String(data.current)===String(data.value))return line('Already matches.');
            }else{
                line(data.rows[0].reference+' · '+data.rows[0].status);
                for(const item of data.items)line([item.product_name,item.variant,item.seller_sku||item.external_sku,'× '+item.qty].filter(Boolean).join(' · '));
                line('Verify the address, prices and item mapping before approval. Temu detail imports require shipping information separately.');
                if(data.rows[0].status!=='New')return;
            }
            const button=$('<button type="button" class="btn btn-primary">').text(write?'Publish to shop':'Stage for review').appendTo(box);
            button.on('click',()=>{
                if(frm.is_dirty()||JSON.stringify(values)!==JSON.stringify(dlg.get_values()))return frappe.msgprint('Preview the latest values first.');
                frappe.confirm(write?'Change the live shop? WooCommerce may notify customers or trigger other integrations.':'Stage this order for manual review?',async()=>{
                    button.prop('disabled',true);
                    const result=await frappe.xcall(method,{...args,confirm:data.token});
                    dlg.hide();
                    if(write){frappe.show_alert({message:'Shop update verified',indicator:'green'});await frm.reload_doc()}
                    else if(result.rows[0].status!=='Existing reference')frappe.set_route('Form','Commerce Order',result.rows[0].status);
                    else frappe.msgprint('Order already staged.');
                });
            });
        }});
    dlg.show();
}
