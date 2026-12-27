frappe.listview_settings['Commerce Order'] = {
    onload(list) {
        list.page.add_inner_button(__('Order processing'), () => frappe.set_route('commerce-orders'));
        list.page.add_inner_button(__('Upload orders'), () => frappe.set_route('commerce-import-center'));
    }
};
