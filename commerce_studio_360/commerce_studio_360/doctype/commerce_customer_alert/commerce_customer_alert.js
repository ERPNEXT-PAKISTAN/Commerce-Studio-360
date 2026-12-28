frappe.ui.form.on('Commerce Customer Alert', {
    setup(frm) {
        frm.set_query('portal_user',()=>({filters:{enabled:1,user_type:'Website User'}}));
    },
    refresh(frm) {
        if(frm.is_new())return;
        frm.add_custom_button(__('Preview email'),async()=>{
            if(frm.is_dirty())return frappe.msgprint(__('Save the settings first.'));
            const data=await frappe.xcall('commerce_studio_360.alerts.preview',{name:frm.doc.name});
            const dlg=new frappe.ui.Dialog({title:'Preview only',fields:[{fieldname:'content',fieldtype:'HTML'}]});
            const root=dlg.fields_dict.content.$wrapper;
            $('<strong>').text(data.address).appendTo(root);
            $('<p>').text('Preview includes eligible reminders even during the seven-day wait.').appendTo(root);
            $('<div>').css('white-space','pre-wrap').text(data.body||'No eligible updates.').appendTo(root);
            dlg.show();
        });
    }
});
