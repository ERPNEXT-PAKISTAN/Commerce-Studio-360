frappe.pages['commerce-dashboard'].on_page_load = wrapper => {
    wrapper.ready = frappe.require(['/assets/commerce_studio_360/js/parcel_links.js','/assets/commerce_studio_360/js/theme.js','/assets/commerce_studio_360/js/operations.js','/assets/commerce_studio_360/css/operations.css'])
        .then(() => new frappe.CommerceOperations(wrapper,'commerce-dashboard','Commerce Dashboard'));
};
frappe.pages['commerce-dashboard'].on_page_show = async wrapper => (await wrapper.ready).load();
