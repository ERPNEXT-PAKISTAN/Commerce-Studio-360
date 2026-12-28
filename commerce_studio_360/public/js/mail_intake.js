frappe.commerceMailbox=center=>{
    const today=frappe.datetime.get_today();
    let offset=0,generation=0;
    const dlg=new frappe.ui.Dialog({title:'Orders from email',size:'extra-large',fields:[
        {fieldname:'search',fieldtype:'Data',label:'Sender or subject'},
        {fieldname:'customer',fieldtype:'Link',options:'Customer',label:'ERPNext Customer',reqd:1,default:center.defaults.customer,get_query:()=>({filters:{disabled:0}})},
        {fieldtype:'Column Break'},
        {fieldname:'start',fieldtype:'Date',label:'Received from',default:frappe.datetime.add_days(today,-30),reqd:1},
        {fieldname:'end',fieldtype:'Date',label:'Through',default:today,reqd:1},
        {fieldtype:'Section Break'},
        {fieldname:'images',fieldtype:'Check',label:'Include images (may include signatures and logos)'},
        {fieldname:'results',fieldtype:'HTML'}
    ],primary_action_label:'Open selected for review',primary_action:async values=>{
        const files=box.find('tbody input:checked').map((_,el)=>el.value).get();
        if(!files.length||files.length>20)return frappe.msgprint('Select 1 to 20 attachments.');
        if(center.files.length&&!window.confirm('Replace current sources and discard any unsaved corrections?'))return;
        const customer=values.customer;
        if(!window.confirm('Confirm that all selected attachments belong to '+customer+' before opening them.'))return;
        dlg.disable_primary_action();
        try{
            const defaults=await center.call('customer_order_defaults',{customer});
            const {message}=await frappe.call({method:'commerce_studio_360.mail_intake.select',args:{customer,files},freeze:true});
            center.defaults={...defaults,customer};center.setContextValues(center.defaults);
            center.files=message;dlg.hide();
            await center.selectFile(0);
        }finally{dlg.enable_primary_action()}
    }});
    const box=dlg.fields_dict.results.$wrapper;
    async function load(page){
        const id=++generation;
        offset=page;
        const args={offset};
        for(const key of ['start','end','search','images'])args[key]=dlg.get_value(key)|| (key==='images'?0:'');
        box.empty().text('Loading attachments…');
        const {message:data}=await frappe.call({method:'commerce_studio_360.mail_intake.inbox',args});
        if(generation!==id)return;
        box.empty();
        $('<p>').text('Private PDF, CSV, XLSX and ZIP attachments. Check the sender before selecting a customer. Each file opens separately.').appendTo(box);
        const nav=$('<div class="mb-2">').appendTo(box);
        for(const [label,dest,disabled] of [['Previous',offset-50,!offset],['Next',offset+50,!data.more]])
            $('<button type="button" class="btn btn-default btn-sm mr-2">').text(label).prop('disabled',disabled).click(()=>load(dest)).appendTo(nav);
        if(!data.rows.length)return $('<p>').text('No supported attachments on this page. Check the dates, try the next page or include images.').appendTo(box);
        const table=$('<table class="table table-bordered"><thead style="background:#ece7fa"><tr><th><input type="checkbox" aria-label="Select all on page"></th><th>Received</th><th>Sender</th><th>Original email</th><th>Attachment</th><th>Size</th><th>Linked batch</th></tr></thead><tbody></tbody></table>').appendTo($('<div style="overflow:auto;max-height:45vh">').appendTo(box));
        table.find('thead input').on('change',e=>table.find('tbody input').prop('checked',e.target.checked));
        for(const r of data.rows){
            const tr=$('<tr>').appendTo(table.find('tbody'));
            const cell=()=>$('<td>').appendTo(tr);
            $('<input type="checkbox">').attr('aria-label',r.filename).val(r.key).appendTo(cell());
            cell().text(r.date);cell().text(r.sender);
            $('<a target="_blank" rel="noopener noreferrer">').attr('href',frappe.utils.get_form_link('Communication',r.message)).text(r.subject||'View message').appendTo(cell());
            cell().text(r.filename);cell().text(Math.ceil(r.size/1024)+' KB');
            if(r.batch)$('<a target="_blank" rel="noopener noreferrer">').attr('href',frappe.utils.get_form_link('Commerce Import Batch',r.batch)).text(r.batch).appendTo(cell());
            else cell().text('—');
        }
    }
    dlg.set_secondary_action(()=>load(0));
    dlg.set_secondary_action_label('Search');
    dlg.show();
    dlg.fields_dict.images.$input.on('change',()=>load(0));
    dlg.set_values({start:frappe.datetime.add_days(today,-30),end:today,customer:center.defaults.customer||''}).then(()=>load(0));
};
