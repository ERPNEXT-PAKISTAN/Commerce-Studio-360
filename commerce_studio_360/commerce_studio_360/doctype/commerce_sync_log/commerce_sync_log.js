frappe.ui.form.on('Commerce Sync Log', {
    refresh(frm) {
        if (frm.is_new()) return;
        frm.add_custom_button(__('Store orders'), () =>
            frappe.set_route('List','Commerce Order',{store:frm.doc.store}));
        if (frm.doc.status !== 'Failed') return;
        frm.add_custom_button(__('Retry import'), () =>
            frappe.confirm(__('Retry this date range using the current shop data?'), async () => {
                await frappe.xcall('commerce_studio_360.sync.request',{store:frm.doc.store,retry_of:frm.doc.name});
                frappe.set_route('List','Commerce Sync Log',{store:frm.doc.store});
                frappe.show_alert({message:__('Retry requested. Refresh after processing.'),indicator:'blue'});
            }));
    }
});
