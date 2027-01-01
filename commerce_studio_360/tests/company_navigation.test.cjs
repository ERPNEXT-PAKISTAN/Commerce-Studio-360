const {test}=require('node:test');
const assert=require('node:assert/strict');
const root='../commerce_studio_360/';
const sidebar=require(root+'sidebar/commerce_studio_360/commerce_studio_360.json');
const workspace=require(root+'workspace/commerce_studio_360/commerce_studio_360.json');
test('The same seven working pages appear on Home and the sidebar',()=>{
    assert.equal(sidebar.items.length,7);
    const links=items=>items.map(({label,link_to})=>[label,link_to]);
    assert.deepEqual(links(workspace.shortcuts),links(sidebar.items));
    for(const link of sidebar.items){
        const slug=link.link_to.replaceAll('-','_');
        const page=require(root+'page/'+slug+'/'+slug+'.json');
        assert.equal(page.name,link.link_to);
        assert.ok(page.roles.length);
        assert.ok(!page.roles.some(r=>['Guest','Customer'].includes(r.role)));
    }
});
test('Each order has one current action bucket, including rejected and unpaid orders',()=>{
    global.frappe={};
    require('../public/js/operations.js');
    const counts=[];
    global.$=tag=>({
        attr(){return this},append(){return this},click(){return this},appendTo(){return this},
        text(value){if(tag==='<strong>')counts.push(value);return this}
    });
    const view=Object.create(frappe.CommerceOperations.prototype);
    view.stages={empty(){}};
    const rows=['Review','Approve for Draft','Create Sales Order Draft','Open Sales Order','Print PDF',
        'Attach courier PDF','Check delivery','Verify packing','Create Delivery Note','Open Delivery Note',
        'Courier handover','Create Sales Invoice','Open Sales Invoice','Check invoices','Record payment',
        'Open Payment Entry','Complete','Rejected'].map(action=>({action}));
    assert.equal(view.stageRows(rows).length,rows.length);
    assert.deepEqual(counts,[18,1,1,2,7,3,2,1,1]);
    view.stage='Payment';
    assert.deepEqual(view.stageRows(rows),rows.slice(14,16));
    view.route='commerce-dispatch';
    view.stage='Ready to print';
    assert.deepEqual(view.stageRows(rows),[rows[4]]);
});
