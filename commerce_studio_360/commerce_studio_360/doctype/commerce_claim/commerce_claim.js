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
        const decision=(label,action)=>frm.add_custom_button(__(label),()=>frappe.prompt(
            [{fieldname:'response',fieldtype:'Small Text',label:'Response visible to customer',reqd:1}],
            async({response})=>{await call('decide',{action,response});await frm.reload_doc()},label,label));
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
            if(['Return only','Credit only','Return and credit'].includes(frm.doc.request_type)){
                frm.add_custom_button(__('Link existing return'),async()=>{
                    const option=await call('options');
                    if(!option.field)return frappe.msgprint(__('No return document is due'));
                    frappe.prompt([{fieldname:'document',label:option.doctype,fieldtype:'Link',options:option.doctype,
                        reqd:1,get_query:()=>({filters:{docstatus:1,is_return:1,customer:frm.doc.customer}})}],
                        async values=>{await call('link_return',values);await frm.reload_doc()},'Link submitted return','Link');
                });
            }
            decision('Resolve','Resolved');
        }
    }
});
