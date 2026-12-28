frappe.pages['commerce-register'].on_page_load = wrapper => {
    wrapper.ready = frappe.require(['/assets/commerce_studio_360/js/parcel_links.js','/assets/commerce_studio_360/js/theme.js','/assets/commerce_studio_360/js/operations.js','/assets/commerce_studio_360/css/operations.css'])
        .then(()=>frappe.require('/assets/commerce_studio_360/js/register.js'))
        .then(()=>new frappe.CommerceRegister(wrapper,'commerce-register','Order Register'));
};
frappe.pages['commerce-register'].on_page_show=async wrapper=>(await wrapper.ready).load();
