frappe.ui.form.on('Commerce Claim',{
    async commerce_order(frm){
        if(!frm.is_new()||!frm.doc.commerce_order)return;
        const order=await frappe.db.get_doc('Commerce Order',frm.doc.commerce_order);
        const codes=[...new Set(order.items.map(i=>i.item_code).filter(Boolean))];
        frm.set_query('item_code',()=>({filters:{name:['in',codes]}}));
        await frm.set_value({customer:order.customer,sales_order:order.sales_order,item_code:codes.length===1?codes[0]:''});
    },
    refresh(frm){
        frm.add_custom_button(__('Returns & Claims'),()=>frappe.set_route('commerce-claims'));
        if(frm.is_new())return;
        if(frm.doc.credit_note&&["Approved","Resolved"].includes(frm.doc.status)&&frappe.model.can_create("Payment Entry")){
            frm.add_custom_button(__("Review refund"),async()=>{
                const {message}=await frappe.call({method:"commerce_studio_360.settlements.refund",args:{claim:frm.doc.name},freeze:true});
                const payment=frappe.model.sync(message)[0];
                frappe.set_route("Form",payment.doctype,payment.name);
            });
        }
        for(const k of ['commerce_order','item_code','qty','reason','request_type','details'])frm.set_df_property(k,'read_only',1);
        const call=async(method,args={})=>{
            if(frm.is_dirty())await frm.save();
            return (await frappe.call({method:'commerce_studio_360.claims.'+method,args:{name:frm.doc.name,...args},freeze:true})).message;
        };
        const next={'':['Filed'],Filed:['Approved','Declined'],Approved:['Received']}[frm.doc.recovery_status||''];
        if(next&&['Approved','Resolved'].includes(frm.doc.status)){
            for(const status of next)frm.add_custom_button(__('Courier: '+status),async()=>{
                if(frm.is_dirty())await frm.save();
                const fields=[{fieldname:'reference',label:'Courier claim reference',fieldtype:'Data',reqd:1,default:frm.doc.courier_case,read_only:status!=='Filed'}];
                if(status==='Filed')fields.push({fieldname:'requested',label:'Requested in company currency',fieldtype:'Currency',reqd:1});
                if(status==='Approved')fields.push({fieldname:'awarded',label:'Award in '+frm.doc.recovery_currency,fieldtype:'Currency',reqd:1});
                fields.push({fieldname:'note',label:'Internal note or receipt reference',fieldtype:'Small Text',reqd:1});
                frappe.prompt(fields,async values=>{
                    await frappe.call({method:'commerce_studio_360.recovery.record',args:{name:frm.doc.name,status,...values,reference:frm.doc.courier_case||values.reference},freeze:true});
                    await frm.reload_doc();
                },'Record courier update · '+status,'Record only');
            });
        }
        const decision=(label,action)=>frm.add_custom_button(__(label),()=>frappe.prompt(
            [...(action==='Approved'&&frm.doc.request_type==='Exchange'?[{fieldname:'exchange_item',label:'No-charge exchange item',fieldtype:'Link',options:'Item',reqd:1,get_query:()=>({filters:{disabled:0,is_sales_item:1,stock_uom:frm.doc.uom,has_variants:0}})}]:[]),{fieldname:'response',fieldtype:'Small Text',label:'Response visible to customer',reqd:1}],
            async values=>{await call('decide',{action,...values});await frm.reload_doc()},label,label));
        if(frm.doc.status==='Open'){
            decision('Approve','Approved');decision('Reject','Rejected');
        }
        if(frm.doc.status==='Approved'){
            if(frm.doc.request_type!=='Other issue')frm.add_custom_button(__('Next document'),async()=>{
                const option=await call('options');
                if(!option.field)return frappe.msgprint(__('Documents complete. Resolve the claim.'));
                const create=async source=>{
                    const doc=await call('make_draft',{field:option.field,source});
                    await frm.reload_doc();
                    frappe.set_route('Form',doc.doctype,doc.name);
                };
                if(option.field==='replacement')return frappe.confirm('Create a no-charge replacement Sales Order draft?',()=>create(''));
                if(!option.sources.length)return frappe.msgprint(__('No submitted {0} with this product and UOM is available.',[option.doctype]));
                frappe.prompt([{fieldname:'source',fieldtype:'Select',options:option.sources,reqd:1,label:option.doctype}],
                    ({source})=>create(source),option.field==='credit_note'?'Credit note without stock movement':'Return Delivery Note','Create draft');
            });
            if(['Exchange','Return only','Credit only','Return and credit'].includes(frm.doc.request_type)){
                frm.add_custom_button(__('Link existing return'),async()=>{
                    const option=await call('options');
                    if(!option.field||option.field==='replacement')return frappe.msgprint(__('No return document is due'));
                    frappe.prompt([{fieldname:'document',label:option.doctype,fieldtype:'Link',options:option.doctype,
                        reqd:1,get_query:()=>({filters:{docstatus:1,is_return:1,customer:frm.doc.customer}})}],
                        async values=>{await call('link_return',values);await frm.reload_doc()},'Link submitted return','Link');
                });
            }
            decision('Resolve','Resolved');
        }
    }
});
