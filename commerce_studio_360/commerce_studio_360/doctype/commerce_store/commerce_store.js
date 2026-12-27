frappe.ui.form.on('Commerce Store', {
    refresh(frm) {
        if (frm.is_new() || !frappe.user.has_role('System Manager') ||
            frm.doc.marketplace?.trim().toLowerCase() !== 'woocommerce') return;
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
