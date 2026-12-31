frappe.ui.form.on('Commerce Order', {
	setup(frm) {
		frm.set_query('selling_price_list', () => ({filters:{selling:1, enabled:1}}));
	},
	async selling_price_list(frm) {
		for (const row of frm.doc.items || []) await commerceWholesaleRate(frm,row);
	},
	async customer(frm) {
		if (!frm.doc.customer) return;
		const result = await frappe.call({
			method: 'commerce_studio_360.api.customer_order_defaults',
			args: { customer: frm.doc.customer },
		});
		const defaults = result.message || {};
		for (const field of ['carrier','selling_price_list']) {
			if (!frm.doc[field] && defaults[field]) await frm.set_value(field,defaults[field]);
		}
		if (!frm.doc.company && defaults.company) await frm.set_value('company', defaults.company);
		if (!frm.doc.warehouse && defaults.warehouse) await frm.set_value('warehouse', defaults.warehouse);
	},
	refresh(frm) {
        if (!frm.is_new()) frm.add_custom_button(__('Compare items'),()=>frappe.set_route('commerce-item-review',{order:frm.doc.name}));
		frm.set_df_property('status', 'read_only', 1);
		frm.set_df_property('import_batch', 'read_only', 1);
		if (!frm.is_new()) {
			frm.add_custom_button(__('New claim'),()=>frappe.new_doc('Commerce Claim',{commerce_order:frm.doc.name}));
			frm.add_custom_button(__('View claims'),()=>frappe.set_route('List','Commerce Claim',{commerce_order:frm.doc.name}));
			frm.add_custom_button(__('Dispatch Center'),()=>{
				frappe.commerce_filter=frm.doc.name;
				frappe.set_route('commerce-dispatch');
			});
			const choices=(frm.doc.items||[]).filter(r=>r.item_code&&(r.seller_sku||r.external_sku));
			if (choices.length && frappe.model.can_write('Item')) {
				frm.add_custom_button(__('Save customer SKU'),()=>{
					if(frm.is_dirty())return frappe.msgprint(__('Save changes first.'));
					frappe.prompt([{fieldname:'row',fieldtype:'Select',label:'Customer SKU → ERPNext Item',reqd:1,
						options:choices.map(r=>({value:r.name,label:(r.seller_sku||r.external_sku)+' → '+r.item_code}))}],
						async ({row})=>{
							await frappe.call('commerce_studio_360.fulfilment.remember',{name:frm.doc.name,row});
							frappe.show_alert(__('Saved on Item → Ecommerce'));
						},__('Save mapping for this customer'),__('Save mapping'));
				});
			}
		}
		const linked = Boolean(frm.doc.sales_order);
		for (const key of ['customer','company','warehouse','selling_price_list','marketplace',
			'external_order_id','identity_verified','items','source_file','source_pages']) {
			frm.set_df_property(key, 'read_only', linked ? 1 : 0);
		}
		frm.set_df_property('order_date','description',linked
			? __('Updates the Commerce Order date only. ERPNext transaction dates and printed PDFs stay unchanged.')
			: '');
		if (linked) {
			frm.add_custom_button(__('Open Sales Order'),()=>frappe.set_route('Form','Sales Order',frm.doc.sales_order));
			return;
		}
		if (frm.doc.customer && (!frm.doc.company || !frm.doc.warehouse)) {
			frm.trigger('customer');
		}
		if (frm.is_new()) return;
		const verified = !!frm.doc.identity_verified;
		frm.set_df_property('identity_verified', 'description', verified
			? __('Reference checked. Review the ERPNext Item and quantity before approval.')
			: __('Compare External Order ID with Order ID on the packing slip. Check this box and save only if they match.'));
		if (!verified) {
			frm.add_custom_button(__('Verify Order ID'), () => {
				frm.scroll_to_field('identity_verified');
				frm.fields_dict.identity_verified.$wrapper.find('input').focus();
			});
			return;
		}
		if (frm.doc.status === 'Needs Review') {
			frm.add_custom_button(__('Save review'), async () => {
				if (frm.is_dirty()) await frm.save();
				await frappe.call('commerce_studio_360.order_review.save_review', {
					name: frm.doc.name, modified: frm.doc.modified, values: '{}'
				});
				await frm.reload_doc();
			});
			return;
		}
		if (frm.doc.status === 'Reviewed') {
			frm.add_custom_button(__('Approve for Draft'), async () => {
				try {
					if (frm.is_dirty()) await frm.save();
					await frappe.call({
						method: 'commerce_studio_360.api.mark_order_ready_for_draft',
						args: { order_name: frm.doc.name },
					});
					await frm.reload_doc();
				} catch (error) {
					frappe.msgprint({ title: __('Review incomplete'), message: error.message, indicator: 'orange' });
				}
			});
			return;
		}
		if (frm.doc.status !== 'Ready for Draft') return;
		frm.add_custom_button(__('Create Sales Order Draft'), () => {
			if (frm.is_dirty()) return frappe.msgprint(__('Save and approve your changes first.'));
			frappe.confirm(
				__('Create an ERPNext draft for Customer {0}? It will not be submitted.',
					[frm.doc.customer || frm.doc.store]),
				async () => {
					try {
						const result = await frappe.call({
							method: 'commerce_studio_360.api.create_sales_order_draft',
							args: { order_name: frm.doc.name },
						});
						frappe.set_route('Form', 'Sales Order', result.message.sales_order);
					} catch (error) {
						frappe.msgprint({ title: __('Draft not created'), message: error.message, indicator: 'red' });
					}
				},
			);
		});
	},
});

frappe.ui.form.on('Commerce Order', {
    async refresh(frm) {
        if (!frm.is_new() && frappe.user_roles.some(role=>['System Manager','Sales Manager'].includes(role))) {
            frm.add_custom_button(__('Batch report'),()=>window.open('/commerce-batch-report?staff=1&order='+encodeURIComponent(frm.doc.name),'_blank','noopener'));
        }
        const areaTracking = frm.fields_dict.tracking_number.$wrapper;
        areaTracking.find('.c360-courier-links').remove();
        if (!frm.is_new() && frm.doc.tracking_number) {
            const container=$('<div class="c360-courier-links">').appendTo(areaTracking);
            frappe.require('/assets/commerce_studio_360/js/parcel_links.js').then(()=>
                CommerceParcel.mount(container[0],frm.doc.carrier,frm.doc.tracking_number));
        }
        frm.add_custom_button(__('Import Center'), () => frappe.set_route('commerce-import-center'));
        if (frm.is_new()) {
            const area = frm.fields_dict.customer.$wrapper;
            area.find('.c360-upload-order').remove();
            $('<button type="button" class="btn btn-primary c360-upload-order my-2">Upload and Process</button>')
                .appendTo(area).on('click', () => {
                    if (!frm.doc.customer) return frappe.msgprint(__('Select Customer first.'));
                    if (frm.doc.items?.length || frm.doc.external_order_id) return frappe.msgprint(__('Use an empty order for file import.'));
                    const open = file => {
                        frappe.c360_pending_upload = {customer:frm.doc.customer, source_file:file.file_url};
                        frappe.set_route('commerce-import-center');
                    };
                    if (frm.doc.source_file) return open({file_url:frm.doc.source_file});
                    new frappe.ui.FileUploader({
                        allow_multiple:false, make_attachments_public:false,
                        restrictions:{allowed_file_types:['.pdf','.csv','.xlsx','.zip']},
                        on_success:open
                    });
                });
            return;
        }
        const {message} = await frappe.call('commerce_studio_360.workflow.trace',
            {doctype: frm.doctype, name: frm.doc.name});
        const links = message.map(([dt, key, status]) =>
            frappe.utils.get_form_link(dt, key, true) + ' · ' + frappe.utils.escape_html(status || '')
        );
        const filters = {order:frm.doc.name};
        if (filters.batch || filters.order) {
            const {message:rows} = await frappe.call('commerce_studio_360.ledger.report', filters);
            const counts = new Map();
            for (const row of rows) counts.set(row.action,(counts.get(row.action)||0)+1);
            const text = [...counts].map(([label,n])=>n+' × '+label).join(' · ');
            const printed = rows.filter(row=>row.printed_on).length;
            if (rows.length) {
                const summary = filters.order ? [rows[0].sales_status || rows[0].status,rows[0].print_status,rows[0].payment,'Next action — '+rows[0].action].join(' · ')
                    : printed+' of '+rows.length+' printed · '+text;
                links.unshift('<strong>'+frappe.utils.escape_html(summary)+'</strong>');
            }
            frm.add_custom_button(__('Order processing'),()=>{
                frappe.commerce_filter = filters.order || filters.batch;
                frappe.set_route('commerce-orders');
            });
        }
        if (links.length) frm.set_intro(links.join(' &nbsp; | &nbsp; '),'blue');
    }
});

async function commerceWholesaleRate(frm,row) {
	const {customer,selling_price_list:price_list,sales_order} = frm.doc;
	const {item_code:item,qty,uom} = row;
	if (sales_order || !customer || !price_list || !item) return;
	const {message} = await frappe.call('commerce_studio_360.pricing.quote',
		{customer,price_list,item,qty:qty || 1,uom});
	if (frm.doc.selling_price_list === price_list && row.item_code === item && row.qty === qty) {
		await frappe.model.set_value(row.doctype,row.name,'wholesale_rate',message.rate);
	}
}
frappe.ui.form.on('Commerce Order Item', {
	item_code:(frm,dt,dn)=>commerceWholesaleRate(frm,locals[dt][dn]),
	qty:(frm,dt,dn)=>commerceWholesaleRate(frm,locals[dt][dn]),
	uom:(frm,dt,dn)=>commerceWholesaleRate(frm,locals[dt][dn])
});

async function commerceMatchRow(frm,dt,dn) {
    const row=locals[dt][dn];
    if(!frm.doc.customer || frm.doc.sales_order)return;
    const version=JSON.stringify([frm.doc.customer,frm.doc.marketplace,row.barcode,row.external_sku,row.seller_sku,row.product_name,row.variant]);
    const original=row.item_code;
    const {message}=await frappe.call('commerce_studio_360.matching.match',{
        customer:frm.doc.customer,marketplace:frm.doc.marketplace,item:JSON.stringify(row)
    });
    if(version!==JSON.stringify([frm.doc.customer,frm.doc.marketplace,row.barcode,row.external_sku,row.seller_sku,row.product_name,row.variant]) || row.item_code!==original)return;
    if(!original || ['barcode','external_sku','seller_sku'].some(k=>row[k])) {
        await frappe.model.set_value(dt,dn,'item_code',message||'');
        if(!message)frappe.show_alert({indicator:'orange',message:__('Check the product identifiers and select an Item.')});
    }
}
frappe.ui.form.on('Commerce Order Item',{
    barcode:commerceMatchRow,external_sku:commerceMatchRow,seller_sku:commerceMatchRow,
    product_name:commerceMatchRow,variant:commerceMatchRow
});
