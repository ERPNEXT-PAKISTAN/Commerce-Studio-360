frappe.commercePerformance=async (company,customer,start,end)=>{
    const today=frappe.datetime.get_today();
    const dlg=new frappe.ui.Dialog({title:'Courier & returns',size:'extra-large',fields:[
        {fieldtype:'Link',options:'Company',fieldname:'company',label:'Company',default:company,reqd:1},
        {fieldtype:'Link',options:'Customer',fieldname:'customer',label:'Customer',default:customer},
        {fieldtype:'Column Break'},
        {fieldtype:'Date',fieldname:'start',label:'Imported from',default:start||today.slice(0,8)+'01',reqd:1},
        {fieldtype:'Date',fieldname:'end',label:'Through',default:end||today,reqd:1},
        {fieldtype:'Section Break'},{fieldtype:'HTML',fieldname:'results'}
    ],primary_action_label:'Refresh',primary_action:run});
    async function run(args){
        const root=dlg.fields_dict.results.$wrapper.empty().css('overflow','auto');
        const data=await frappe.xcall('commerce_studio_360.performance.report',args);
        if(!data.length)return root.text('No eligible orders in this period.');
        $('<p>').text('Current outcomes for orders imported in this period. Rejected orders and claims are excluded. Multiple claims can refer to one order.').appendTo(root);
        const table=$('<table class="table table-bordered"><thead style="background:#eae6fa"><tr></tr></thead><tbody></tbody></table>').appendTo(root);
        for(const label of ['Courier','Marketplace','Orders','Handed over','Delivered','Exceptions','Returning or returned','Orders with claims','Claim rate','Open claims','Damage claims','Awards awaiting receipt'])
            $('<th>').text(label).appendTo(table.find('thead tr'));
        for(const r of data){
            const tr=$('<tr>').appendTo(table.find('tbody'));
            for(const key of ['carrier','marketplace','orders','handed','delivered','exceptions','returned','claimed','rate','open','damaged','unpaid']){
                const value=key==='rate'?((r.claimed||0)*100/r.orders).toFixed(1)+'%':r[key]||0;
                $('<td>').text(value).toggleClass('text-danger',value>0&&['exceptions','unpaid','open'].includes(key)).appendTo(tr);
            }
        }
    }
    dlg.show();
    await dlg.set_values({company:company||'',customer:customer||'',start:start||today.slice(0,8)+'01',end:end||today});
    if(company)await run({company,customer:customer||'',start:start||today.slice(0,8)+'01',end:end||today});
};
