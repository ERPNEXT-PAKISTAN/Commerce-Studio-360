frappe.pages['commerce-setup'].on_page_load = async wrapper => {
    const page = frappe.ui.make_app_page({parent:wrapper,title:'Settings & Records',single_column:true});
    await frappe.require('/assets/commerce_studio_360/css/operations.css');
    const grid = $('<div class="co-directory">').appendTo(page.main);
    const sections = {
        'Configuration':['Commerce Settings','Commerce Import Template','Commerce Store','Email Account','Commerce Customer Alert'],
        'Customers & catalog':['Customer','Item','Item Price','Price List','Warehouse'],
        'Import history':['Commerce Submission','Commerce Import Batch','Commerce Import Job','Commerce Order','Commerce Sync Log'],
        'Sales & delivery':['Sales Order','Delivery Note','Sales Invoice','Payment Entry','Commerce Payout Statement','Commerce Claim'],
        'Access':['User','Role','User Permission']
    };
    const labels = {'Commerce Settings':'General & courier settings','Item':'Items, barcodes & reseller SKUs','Commerce Store':'Stores & marketplace APIs'};
    for(const [title,types] of Object.entries(sections)){
        const visible = types.filter(dt=>frappe.model.can_read(dt));
        if(!visible.length)continue;
        const card=$('<section>').append($('<h4>').text(title)).appendTo(grid);
        for(const dt of visible){
            $('<button>').text(labels[dt]||dt).click(()=>dt==='Commerce Settings'
                ? frappe.set_route('Form',dt,dt) : frappe.set_route('List',dt)).appendTo(card);
        }
    }
};
