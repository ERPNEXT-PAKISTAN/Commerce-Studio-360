frappe.pages['commerce-daily'].on_page_load = wrapper => {
    wrapper.ready = frappe.require(['/assets/commerce_studio_360/js/theme.js','/assets/commerce_studio_360/js/daily.js','/assets/commerce_studio_360/css/operations.css'])
        .then(() => new frappe.CommerceDay(wrapper,'commerce-daily','Daily Status'));
};
frappe.pages['commerce-daily'].on_page_show = async wrapper => (await wrapper.ready).load();
