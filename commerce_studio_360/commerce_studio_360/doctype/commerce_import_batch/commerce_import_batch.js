
frappe.ui.form.on('Commerce Import Batch', {
    async refresh(frm) {
        if (!frm.is_new() && frappe.user_roles.some(role=>['System Manager','Sales Manager'].includes(role))) {
            frm.add_custom_button(__('Batch report'),()=>window.open('/commerce-batch-report?staff=1&batch='+encodeURIComponent(frm.doc.name),'_blank','noopener'));
        }
        if (!frm.is_new()) frm.add_custom_button(__('Compare items'),()=>frappe.set_route('commerce-item-review',{batch:frm.doc.name}));
        frm.add_custom_button(__('Import Center'), () => frappe.set_route('commerce-import-center'));
        if (frm.is_new()) return;
        if (frappe.user_roles.some(role=>['System Manager','Sales Manager'].includes(role))) {
            frm.add_custom_button(__('Review batch & history'),()=>window.open('/commerce-submissions?staff=1&batch='+encodeURIComponent(frm.doc.name),'_blank','noopener'));
        }
        if (frm.doc.status==='Pending') {
            frm.set_intro(__('Uploaded → Check upload history for customer submission → Process accepted file in Import Center → Verify orders'),'orange');
        }
        const {message} = await frappe.call('commerce_studio_360.workflow.trace',
            {doctype: frm.doctype, name: frm.doc.name});
        const links = message.map(([dt, key, status]) =>
            frappe.utils.get_form_link(dt, key, true) + ' · ' + frappe.utils.escape_html(status || '')
        );
        const filters = {batch:frm.doc.name};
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
