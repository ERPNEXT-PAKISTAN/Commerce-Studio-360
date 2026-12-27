frappe.pages['commerce-items'].on_page_load = wrapper => {
    wrapper.ready = frappe.require(['/assets/commerce_studio_360/js/theme.js','/assets/commerce_studio_360/js/analysis.js','/assets/commerce_studio_360/css/operations.css'])
        .then(() => new frappe.CommerceAnalysis(wrapper,'Item performance','item'));
};
frappe.pages['commerce-items'].on_page_show = async wrapper => (await wrapper.ready).load();
