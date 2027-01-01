(()=>{
 const root=document.querySelector('#receipts'),$=s=>root.querySelector(s);
 const staff=Number(root.dataset.staff), filter=$('select'), search=$('input[type=search]'),modal=$('dialog');
 const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 const date=v=>v?esc(String(v).slice(0,19)):'—';
 const badge=s=>'<span class="pill" data-state="'+esc(s)+'">'+esc(s)+'</span>';
 let rows=[],url;
 async function api(method,args={}){
   const prefix=['detail','advance','choices','batch_review'].includes(method)?'submission_review':'submissions';
   const res=await fetch('/api/method/commerce_studio_360.'+prefix+'.'+method,{method:'POST',credentials:'same-origin',
    headers:{'X-Frappe-CSRF-Token':window.frappe?.csrf_token||window.csrf_token||''},body:new URLSearchParams(args)});
   if(!res.ok){
     let message;
     try{message=JSON.parse(JSON.parse((await res.json())._server_messages).pop()).message}catch{}
     throw Error(message||'Action unavailable. Refresh and check your permissions.');
   }
   return res.headers.get('content-type')?.includes('pdf')?res.blob():(await res.json()).message;
 }
 function link(dt,id){
   return staff?'<a href="/desk/'+dt+'/'+encodeURIComponent(id)+'">'+esc(id)+'</a>':esc(id);
 }
 function order(o){
   const steps=[['Staged',o.creation],['Identity verified',o.identity_verified_on],['Sales Order prepared',o.sale_date],['Printed',o.printed_on],['Packed',o.packed_on],['Handed to courier',o.handed_over_on]];
   return '<div class="orderline"><div><b>'+link('commerce-order',o.name)+' · '+esc(o.external_order_id||'Reference pending')+'</b><small>'+esc(o.tracking_number||'Tracking pending')+'</small></div><div>'+badge(o.stage||o.status)+
    '<p>'+esc(o.reason)+'</p></div><div>'+steps.filter(s=>s[1]).map(s=>'<div class="event">'+date(s[1])+' · '+s[0]+'</div>').join('')+

    (o.sale_status?'<p>Sales Order · '+(o.sales_order?link('sales-order',o.sales_order):'')+' '+badge(o.sale_status)+'</p>':'')+
    (o.claims||[]).map(c=>'<div>'+esc(c.name)+' · '+esc(c.request_type)+' '+badge(c.status)+' '+esc(c.refund_status)+'</div>').join('')+
    (o.documents||[]).map(d=>'<div>'+date(d.posting_date)+' · '+link(d.kind.toLowerCase().replace(' ','-'),d.name)+' '+badge(d.status)+'</div>').join('')+'</div><div class="order-action"></div></div>';
 }
 async function view(r){
   const data=await api('attachment',{receipt:r.receipt,staff});
   $('dialog b').textContent=(r.batch||r.receipt)+' · '+r.file;
   const box=$('.viewer');
   if(data instanceof Blob){
     url=URL.createObjectURL(data);
     box.innerHTML='<a href="'+url+'" download="'+esc(r.file)+'">Download PDF ↓</a><iframe title="Private attachment" src="'+url+'"></iframe>';
   }else{
     const headings=data.columns.map(c=>'<th scope="col">'+esc(c)+'</th>').join('');
     const body=data.rows.map(row=>'<tr>'+row.map(c=>'<td>'+esc(c)+'</td>').join('')+'</tr>').join('');
     box.innerHTML=(data.limited?'First 100 rows and 40 columns':'')+
       '<table><thead><tr>'+headings+'</tr></thead><tbody>'+body+'</tbody></table>';
   }
   modal.showModal();
 }
 $('dialog button').onclick=()=>modal.close();
 modal.onclose=()=>{if(url)URL.revokeObjectURL(url);$('.viewer').replaceChildren()};
 function progress(r){
   const orders=r.orders.filter(o=>o.status!=='Rejected');
   if(r.status==='Duplicate')return {step:-1,next:'Duplicate · Follow the original batch. Do not resubmit.'};
   if(r.status==='Rejected')return {step:-1,next:'Rejected · See the decision in history.'};
   if(!orders.length){
     if(r.manual)return {step:1,next:staff?'Customer · Review the extracted items and submit.':'Your turn · Review the file, then submit or request manual review.'};
     if(r.status==='Accepted')return {step:2,next:staff?'Your turn · Open Import Center, check the preview and stage the orders.':'Company · Accepted for processing. Orders have not been created yet.'};
     if(r.status==='Manual review')return {step:2,next:staff?'Your turn · Inspect the attachment and record your decision.':'Company · Waiting for a decision on your file.'};
     return {step:1,next:'Check the receipt history.'};
   }
   const pending=orders.filter(o=>!o.sale_status&&!['Reviewed','Ready for Draft','Draft Created'].includes(o.status));
   const verify=pending.find(o=>o.status==='Needs Identity Review');
   if(pending.length)return {step:3,order:verify||pending[0],next:'Company · '+pending.length+(verify?' awaiting review. Verify order references against the source.':' awaiting item, quantity and price review.')};
   const approval=orders.find(o=>o.status==='Reviewed');
   if(approval)return {step:4,order:approval,next:'Company · Review checks are complete. Approval is pending.'};
   const draft=orders.find(o=>o.status==='Ready for Draft');
   if(draft)return {step:5,order:draft,next:'Company · Prepare the approved Sales Order draft.'};
   const outstanding=orders.find(o=>!o.handed_over_on);
   if(!outstanding){
     if(orders.some(o=>o.stage==='Check fulfilment'))return {step:7,order:orders.find(o=>o.stage==='Check fulfilment'),next:'Check sales order fulfilment and remaining billing.'};
     const unpaid=orders.find(o=>!(o.documents||[]).some(d=>d.kind==='Sales Invoice'&&!d.is_return&&d.outstanding_amount<=0)||
       o.documents.some(d=>d.kind==='Sales Invoice'&&d.outstanding_amount>0));
     if(unpaid)return {step:7,order:unpaid,next:'Courier handover recorded · Check invoicing and outstanding payment.'};
     if(orders.some(o=>o.claims?.some(c=>['Open','Approved'].includes(c.status))))return {step:7,next:'Payment recorded · Claim under review. See order history.'};
     return {step:8,next:'Handover and billing complete. See history for credits and returns.'};
   }
   return {step:6,order:outstanding,next:'Company · Check Sales Order and dispatch status.'};
 }
 function journey({step,next}){
   if(step<0)return '<div class="next-step">'+esc(next)+' · Closed for processing</div>';
   const labels=['Upload','Submit','Process','Verify','Approve','Sales order','Dispatch','Settlement'];
   const owner=step<2?'Customer action required':step===8?'Customer and company complete':'Customer complete → Company action';
   return '<section class="track"><div class="rowbar"><strong class="grow">'+owner+'</strong><small>'+
    (step===8?'Complete':'Stage '+(step+1)+' of 8')+'</small></div><ol>'+
    labels.map((label,i)=>'<li '+(i===step?'aria-current="step"':i<step?'class="done"':'')+'><b>'+
    (i<step?'✓':i+1)+'</b>'+label+'<small>'+(i<step?'Done':i===step?'Current':'Pending')+'</small></li>').join('')+
    '</ol><div class="next-step">'+esc(next)+'</div></section>';
 }
 const panel=document.createElement('dialog');
 panel.id='review-panel';root.append(panel);
 function input(k,v,label){
   const list=['item_code','warehouse','selling_price_list','company'].includes(k);
   const num=['qty','wholesale_rate'].includes(k);
   return '<label>'+esc(label)+'<input name="'+k+'" value="'+esc(v)+'" '+(list?'list="suggestions" autocomplete="off"':'')+
    (num?' type="number" min="0" step="any"':'')+'></label>';
 }
 function customerRef(d){
   return d.carrier==='Royal Mail' && /^\d{16,22}-\d{5,8}$/.test(d.fulfillment_reference||'') ? d.fulfillment_reference : '';
 }
 async function bulk(r,orders,page=0){
   const request={receipt:r.receipt,selection:JSON.stringify(orders.slice(page,page+100).map(o=>({name:o.name})))};
   const data=await api('batch_review',request);
   const allWarehouses=new Map();
   for(const company of new Set(data.map(d=>d.company).filter(Boolean))){
     allWarehouses.set(company,await api('choices',{field:'warehouse',company}));
   }
   panel.onfocusin=panel.oninput=null;
   panel.innerHTML='<header class="rowbar"><div class="grow"><small>'+esc(r.batch)+' · '+esc(r.customer)+'</small><h2>Quick verification</h2></div><button id="source">View attachment</button><button class="light" id="close">Close</button></header>'+
    '<p>Check each reference against the source. Missing item matches or prices need individual review. Choose Verify &amp; approve to finish company review in one step.</p>'+
    '<div class="rowbar"><label><input type="checkbox" id="all"> Select all eligible</label><label class="grow">Fill empty warehouses <select id="fill"><option value="">Choose warehouse</option>'+
    [...allWarehouses.values()].flat().map(x=>'<option>'+esc(x.name)+'</option>').join('')+'</select></label></div>'+
    data.map((d,i)=>{
      const blocked=!d.company||!d.marketplace||!d.lines.length||d.lines.some(l=>!l.item_code||!(l.qty>0)||!(l.wholesale_rate>0));
      return '<div class="quick"><label><input type="checkbox" class="pickrow" '+(blocked?'disabled':'')+'> '+esc(d.name)+'<small>Tracking · '+esc(d.tracking_number||'—')+' · Pages '+esc(d.source_pages||'—')+'</small></label><div>'+
       d.lines.map(l=>'<strong>'+esc(l.qty)+' × '+esc(l.item_code||'Unmatched')+'</strong><small>'+esc(l.product_name)+' · Rate '+esc(l.wholesale_rate||'missing')+'</small>').join('')+
       '</div>'+input('reference',d.external_order_id||customerRef(d),!d.external_order_id&&customerRef(d)?'PDF customer reference':'Order ID')+'<label>Warehouse<select class="wh"><option value="">Select…</option>'+
       (allWarehouses.get(d.company)||[]).map(x=>'<option '+(x.name===d.warehouse?'selected':'')+'>'+esc(x.name)+'</option>').join('')+'</select></label>'+
       '<button data-index="'+i+'" class="light">'+(blocked?'Fix details':'Details')+'</button></div>';
    }).join('')+
    '<footer id="moves"><label class="confirm"><input type="checkbox" id="verified"> I checked the selected references, items, quantities and prices. A PDF customer reference can differ from the marketplace ID.</label><div role="alert"></div><div class="rowbar"><button id="finalize">Verify &amp; approve selected</button><button class="light" id="save">Verify only</button><span id="total"></span></div></footer>';
   const q=s=>panel.querySelector(s), lines=[...panel.querySelectorAll('.quick')];
   const selected=()=>lines.filter(row=>row.querySelector('.pickrow').checked);
   q('#close').onclick=()=>panel.close();
   const error=e=>q('[role=alert]').textContent=e.message;
   q('#source').onclick=()=>view(r).catch(error);
   q('#all').onchange=e=>lines.forEach(row=>{const c=row.querySelector('.pickrow');c.checked=!c.disabled&&e.target.checked});
   q('#fill').onchange=e=>lines.forEach(row=>{
     const wh=row.querySelector('.wh');
     if(!wh.value&&[...wh.options].some(o=>o.value===e.target.value))wh.value=e.target.value;
   });
   panel.oninput=e=>{
     if(e.target.id!=='verified')q('#verified').checked=false;
   };
   panel.onchange=()=>{
     q('#total').textContent=selected().length+' of '+lines.length+' selected';
     q('#all').checked=!!selected().length&&selected().length===lines.filter(row=>!row.querySelector('.pickrow').disabled).length;
   };
   panel.onchange();
   for(const b of panel.querySelectorAll('[data-index]'))b.onclick=()=>{
     if(confirm('Leave quick verification? Unsaved changes will be discarded.'))review(r,orders[page+Number(b.dataset.index)]).catch(error);
   };
   for(const offset of [page-100,page+100])if(offset>=0&&offset<orders.length){
     const b=document.createElement('button');b.textContent=offset>page?'Next 100':'Previous 100';
     b.onclick=()=>{if(confirm('Switch page and discard unsaved changes?'))bulk(r,orders,offset).catch(error)};
     q('#moves .rowbar').append(b);
   }
   q('#finalize').onclick=q('#save').onclick=async e=>{
     const button=e.currentTarget;
     try{
       const selection=selected().map(row=>{
         const d=data[lines.indexOf(row)],reference=row.querySelector('[name=reference]').value.trim(),warehouse=row.querySelector('.wh').value;
         if(!reference||!warehouse)throw Error(d.name+' needs an order ID and warehouse.');
         return {name:d.name,modified:d.modified,reference,warehouse,confirmed:1};
       });
       if(!selection.length||!q('#verified').checked)throw Error('Select eligible orders and tick the confirmation before verifying.');
       const approve=button.id==='finalize'?1:0;
       if(approve&&!confirm('Approve '+selection.length+' orders for Sales Order drafts? No Sales Orders will be created.'))return;
       q('#save').disabled=q('#finalize').disabled=true;
       const done=await api('batch_review',{receipt:r.receipt,selection:JSON.stringify(selection),verify:1,approve});
       panel.close();await load();alert(done.length+(approve?' approved. Ready for Sales Order drafts.':' verified. Review approval next.'));
     }catch(e){error(e)}finally{q('#save').disabled=q('#finalize').disabled=false}
   };
   if(!panel.open)panel.showModal();
   panel.scrollTop=0;
 }
 async function review(r,o,edit=false){
   const ids={receipt:r.receipt,order:o.name};
   const d=await api('detail',ids);
   const index=r.orders.indexOf(o), approved=d.status==='Ready for Draft', reviewed=d.status==='Reviewed'&&!edit;
   const closed=d.sales_order||d.status==='Rejected', editable=!closed&&!approved&&!reviewed;
   const printed=customerRef(d),suggested=!d.external_order_id&&printed;
   const differs=printed&&d.external_order_id&&d.external_order_id.trim()!==printed;
   const fields={external_order_id:suggested?'PDF customer reference':'External order ID',company:'Company',warehouse:'Warehouse',selling_price_list:'Selling price list',marketplace:'Marketplace',recipient_name:'Recipient',shipping_address:'Shipping address',city:'City',postcode:'Postcode',country:'Country'};
   panel.onchange=null;
   panel.innerHTML='<div class="rowbar review-head"><div class="grow"><small>ORDER REVIEW</small><b>'+esc(r.batch)+' / '+esc(d.name)+' · '+(index+1)+' of '+r.orders.length+
    '</b></div><button class="light" id="source">View attachment</button><button id="close">Close</button></div>'+
    '<div class="mini">'+['Company review','Approved','Sales order'].map((s,i)=>'<span class="'+(i===(closed?2:approved?1:0)?'active':'')+'">'+(i+1)+' · '+s+'</span>').join('')+'</div>'+
    '<p>'+esc(d.customer)+' · '+badge(d.status)+' · Tracking '+esc(d.tracking_number||'—')+' · Source pages '+esc(d.source_pages||'—')+'</p>'+
    (differs?'<p class="note warn">The saved ID differs from Royal Mail Customer Reference <b>'+esc(printed)+'</b>. Check the source before approval. '+(editable?'<button type="button" id="use-ref" class="light">Use printed reference</button>':'')+'</p>':'')+
    (suggested?'<p class="note">Royal Mail Customer Reference prefilled from the label. Replace it if the customer supplied a different marketplace order ID.</p>':'')+
    '<fieldset '+(editable?'':'disabled')+'><h3>Order and fulfilment</h3><div class="fields">'+Object.entries(fields).slice(0,5).map(([k,label])=>input(k,k==='external_order_id'&&suggested?suggested:d[k],label)).join('')+'</div>'+
    '<h3>Delivery details</h3><div class="fields">'+Object.entries(fields).slice(5).map(([k,label])=>input(k,k==='external_order_id'&&suggested?suggested:d[k],label)).join('')+'</div><h3>Items and wholesale rates</h3>'+
    '<datalist id="suggestions"></datalist>'+
    d.lines.map(line=>'<div class="line"><div><strong>'+esc(line.product_name||'Source item')+'</strong><small>'+
     esc([line.variant,line.attributes,line.external_sku,line.seller_sku,line.contribution_sku,line.barcode].filter(Boolean).join(' · '))+'</small></div>'+
     input('item_code',line.item_code,'ERPNext item')+input('qty',line.qty,'Qty')+input('wholesale_rate',line.wholesale_rate,'Wholesale rate')+'</div>').join('')+
    (editable?'<label class="confirm" for="verified"><input type="checkbox" id="verified"><span>I checked the reference, items, quantities and prices against the customer order.<small>If missing, request it from the customer before proceeding.</small></span></label>':'')+'</fieldset>'+
    (!closed&&!approved&&!editable?'<label>Decision reason visible to customer '+(reviewed?'':'(for rejection)')+'<input id="decision" maxlength="500"></label>':'')+
    '<p role="alert"></p><div class="rowbar" id="moves"></div>';
   const find=s=>panel.querySelector(s), value=(k,box=panel)=>box.querySelector('[name="'+k+'"]').value.trim();
   const error=e=>{
     const notice=find('[role=alert]');
     notice.textContent=e.message||'Unable to complete this action. Refresh and try again.';
     notice.scrollIntoView({block:'center'});
   };
   find('#close').onclick=()=>panel.close();
   find('#source').onclick=()=>view(r).catch(error);
   let timer;
   function suggest({target:t}){
     clearTimeout(timer);
     if(!t.list)return;
     t.list.replaceChildren();
     timer=setTimeout(async()=>{
       const query=t.value;
       try{
         const options=await api('choices',{field:t.name,query,company:value('company')});
         if(t===document.activeElement&&query===t.value)t.list.replaceChildren(...options.map(x=>new Option(x.item_name||x.name,x.name)));
       }catch(e){error(e)}
     },200);
   }
   panel.onfocusin=suggest;
   panel.oninput=e=>{
     if(e.target.name==='external_order_id')find('#verified').checked=false;
     suggest(e);
   };
   if(find('#use-ref'))find('#use-ref').onclick=()=>{
     find('[name=external_order_id]').value=printed;
     find('#verified').checked=false;
     find('#use-ref').parentElement.hidden=true;
   };
   function add(label,fn,light=true){
     const b=document.createElement('button');b.textContent=label;if(light)b.className='light';
     b.onclick=async()=>{
       const buttons=panel.querySelectorAll('button');
       buttons.forEach(x=>x.disabled=true);
       try{await fn()}catch(e){error(e)}finally{buttons.forEach(x=>x.disabled=false)}
     };
     find('#moves').append(b);
   }
   async function act(action){
     const reason=find('#decision')?.value.trim()||'', changes={};
     if(action==='Verify'||action==='Finalize'){
       for(const k in fields)changes[k]=value(k);
       if(!changes.external_order_id)throw Error('Enter the original external order ID. The checkbox alone cannot supply it.');
       if(!find('#verified').checked)throw Error('Tick the order ID confirmation below the items.');
       if(!changes.warehouse)throw Error('Select a warehouse for this company.');
       changes.identity_verified=1;
       changes.items=Array.from(panel.querySelectorAll('.line'),(box,i)=>({name:d.lines[i].name,item_code:value('item_code',box),qty:Number(value('qty',box)),wholesale_rate:Number(value('wholesale_rate',box))}));
       if(!changes.items.length||changes.items.some(x=>!x.item_code||!(x.qty>0)||!(x.wholesale_rate>0)))throw Error('Check every ERPNext item, quantity and wholesale rate.');
     }else{
       if(action!=='Draft'&&reason.length<4)throw Error('Give a customer-visible reason of at least four characters.');
       if(!confirm((action==='Draft'?'Create a draft Sales Order for':action)+' '+o.name+'?'))return;
     }
     if(action==='Finalize'&&!confirm('Approve '+o.name+' for a Sales Order draft? No Sales Order will be created.'))return;
     const result=await api('advance',{...ids,modified:d.modified,action,reason,changes:JSON.stringify(changes)});
     await load();
     const fresh=rows.find(x=>x.receipt===r.receipt);
     await review(fresh,fresh.orders.find(x=>x.name===o.name));
     if(action==='Verify'&&result.status!=='Reviewed')error(Error('Still needs review · '+result.status));
   }
   if(!closed){
     if(editable)add('Verify & approve',()=>act('Finalize'),false);
     const move=approved?'Draft':reviewed?'Approve':'Verify';
     add(approved?'Create draft Sales Order':reviewed?'Approve':'Verify only',()=>act(move),editable);
     if(reviewed)add('Correct details',()=>review(r,o,true));
     if(!approved)add('Reject order',()=>{
       if(!editable)return act('Reject');
       const reason=prompt('Reason visible to the customer');
       if(reason===null)return;
       const hidden=document.createElement('input');hidden.type='hidden';hidden.id='decision';hidden.value=reason;
       panel.querySelector('#decision')?.remove();panel.append(hidden);
       return act('Reject');
     });
   }
   if(index>0)add('← Previous',()=>review(r,r.orders[index-1]));
   if(index+1<r.orders.length)add('Next order →',()=>review(r,r.orders[index+1]));
   if(!panel.open)panel.showModal();
   panel.scrollTop=0;
 }
 function card(r){
   const el=document.createElement('tbody');
   const report='/commerce-batch-report?'+(staff?'staff=1&':'')+'batch='+encodeURIComponent(r.batch||'');
   const primary=r.batch?(staff?link('commerce-import-batch',r.batch):esc(r.batch)):esc(r.receipt);
   const count=r.status==='Duplicate'?0:r.orders.length,state=progress(r);
   const next=r.manual?(staff?'Awaiting customer':'Review and submit'):
     r.status==='Manual review'?(staff?'Review submission':'Awaiting staff'):
     r.status==='Accepted'?(staff?'Process upload':'Accepted for processing'):
     r.status==='Duplicate'?'Check original batch':r.status==='Rejected'?'Read reason':
     count?(state.step<6?'Company review':state.step===8?'Complete':state.step===7?'Settlement':'Track dispatch'):'Check activity';
   el.innerHTML='<tr class="upload-main"><td data-label="Batch / receipt"><b>'+primary+'</b>'+
    (r.batch?'<small>'+esc(r.receipt)+'</small>':'')+'<small>'+date(r.uploaded)+'</small></td>'+
    (staff?'<td data-label="Customer"><b>'+esc(r.customer)+'</b><small>'+esc(r.uploader)+'</small></td>':'')+
    '<td data-label="Attachment">'+esc(r.file)+'<small>'+Math.ceil(r.size/1024)+' KB</small></td>'+
    '<td data-label="Status">'+badge(r.status)+'<small>'+next+'</small></td>'+
    '<td data-label="Orders">'+(r.status==='Duplicate'?'No new orders':count?'<a href="'+report+'">'+count+' orders →</a>':'No orders yet')+
    (count?'<small>'+r.orders.slice(0,2).map(o=>link('commerce-order',o.name)).join('<br>')+(count>2?'<br>+'+(count-2)+' more':'')+'</small>':'')+'</td>'+
    '<td data-label="Actions"><div class="rowbar buttons"></div></td></tr>'+
    '<tr><td colspan="'+(staff?6:5)+'">'+journey(state)+'<details class="detail"><summary>History and order details · '+esc(r.reason||r.status)+'</summary>'+
    '<small>Uploaded '+date(r.uploaded)+' · Submitted '+(r.submitted?date(r.submitted):'Not submitted')+'</small>'+
    '<div class="logrow heading"><b>Date and time</b><b>Status</b><b>Activity / decision</b></div>'+
    r.events.map(e=>'<div class="logrow"><span>'+date(e.time)+'</span><div>'+badge(e.status)+'</div><span>'+esc(e.reason)+'</span></div>').join('')+
    r.duplicates.map(d=>'<div class="event">Duplicate group '+(d.index+1)+' · '+link('commerce-order',d.order)+'</div>').join('')+
    (count?'<div class="orderline heading"><b>Order / tracking</b><b>Status</b><b>Milestones</b><b>'+(staff?'Action':'')+'</b></div>'+r.orders.map(order).join(''):'')+'</details></td></tr>';
   if(count){
     const summary=document.createElement('div');
     summary.className='batch-summary';
     const details=el.querySelector('details'),lines=details.querySelectorAll('.orderline:not(.heading)');
     const stages=r.orders.map(o=>o.stage||o.status);
     const complete=stages.filter(x=>x==='Complete').length;
     const dispatched=r.orders.filter(o=>o.handed_over_on).length;
     summary.innerHTML='<strong>'+complete+' / '+count+' complete</strong><progress max="'+count+'" value="'+complete+'"></progress>';
     function chip(label,n,matches){
       const b=document.createElement('button');
       b.className='light';b.dataset.state=label;b.textContent=label+' · '+n;b.disabled=!n;
       b.onclick=()=>{
         summary.querySelectorAll('button').forEach(x=>x.setAttribute('aria-pressed',String(x===b)));
         details.open=true;
         lines.forEach((line,i)=>line.hidden=!matches(r.orders[i],i));
         details.querySelector('.heading.orderline').scrollIntoView({block:'center'});
       };
       summary.append(b);
     }
     chip('All',count,()=>true);
     chip('Dispatched',dispatched,o=>!!o.handed_over_on);
     for(const stage of new Set(stages))chip(stage,stages.filter(s=>s===stage).length,(_,i)=>stages[i]===stage);
     details.before(summary);
   }
   const actions=el.querySelector('.buttons');
   if(r.status==='Duplicate'&&r.batch){
     const original=rows.find(x=>x.batch===r.batch&&x.status!=='Duplicate');
     if(original){
       const follow=document.createElement('a');
       follow.href='/commerce-submissions?'+(staff?'staff=1&':'')+'receipt='+encodeURIComponent(original.receipt);
       follow.textContent='Original · '+original.receipt;actions.append(follow);
     }
   }
   if(staff&&state.step===3&&r.orders.some(o=>o.status==='Reviewed')){
     button('Review approvals',()=>review(r,r.orders.find(o=>o.status==='Reviewed')));
   }
   if(staff&&state.step<5&&r.orders.some(o=>o.status==='Ready for Draft')){
     button('Prepare approved draft',()=>review(r,r.orders.find(o=>o.status==='Ready for Draft')));
   }
   if(staff&&state.step===3){
     const pending=r.orders.filter(o=>!o.sale_status&&!['Ready for Draft','Draft Created','Reviewed','Rejected'].includes(o.status));
     button('Quick verify · '+pending.length,()=>bulk(r,pending));
   }
   if(staff&&state.order){
     if(state.step>=6)button('Dispatch register',()=>location.href='/desk/commerce-register');
     else button(({3:'Verify order',4:'Review approval',5:'Prepare draft'})[state.step]+' · '+state.order.name,()=>review(r,state.order));
   }
   if(r.batch&&count){
     const items=document.createElement('a'); items.href=report; items.textContent='View items'; actions.append(items);
   }
   const copy=document.createElement('button');
   copy.className='light';copy.textContent=r.batch?'Copy batch':'Copy receipt';
   copy.onclick=async()=>{
     try{await navigator.clipboard.writeText(r.batch||r.receipt);copy.textContent='Copied';setTimeout(()=>copy.textContent=r.batch?'Copy batch':'Copy receipt',1500)}
     catch{window.prompt('Copy reference',r.batch||r.receipt)}
   };
   actions.append(copy);
   function button(label,fn,light=false){
     const b=document.createElement('button');b.textContent=label;if(light)b.className='light';
     b.onclick=async()=>{b.disabled=true;try{await fn()}catch{alert('Could not complete this action. Refresh the inbox and check your permissions.')}finally{b.disabled=false}};
     actions.append(b);
   }
   button('View attachment',()=>view(r),true);
   if(!staff&&r.manual)button('Review file',()=>{
     location.href='/commerce-order-upload?receipt='+encodeURIComponent(r.receipt);
   });
   if(!staff&&r.manual)button('Send for manual review',async()=>{
     if(!confirm('Send '+r.file+' to the company for manual review? No Sales Order will be created.'))return;
     await api('process',{receipt:r.receipt,action:'manual'});await load();
   });
   if(staff&&!count&&['Manual review','Accepted'].includes(r.status)){
     for(const status of ['Accepted','Rejected','Duplicate']){
       if(r.status===status)continue;
       button(status==='Accepted'?'Accept for processing':status==='Rejected'?'Reject':'Mark duplicate',async()=>{
         const reason=prompt('Reason visible to the customer (4–500 characters)');
         if(reason===null)return;
         if(reason.trim().length<4||reason.length>500)return alert('Please give a reason of 4–500 characters.');
         await api('decide',{receipt:r.receipt,status,reason});await load();
       },status!=='Accepted');
     }
     if(r.status==='Accepted')button('Process in Import Center',()=>{
       sessionStorage.setItem('commerce_receipt',r.receipt);
       location.href='/desk/commerce-import-center';
     });
   }
   if(staff&&count&&['Submitted','Partial','Approved'].includes(r.status)){
     el.querySelectorAll('.order-action').forEach((area,i)=>{
       const o=r.orders[i];
       if(o.status==='Rejected')return;
       if(o.sale_status){
         const a=document.createElement('a');
         a.href='/desk/commerce-register';a.textContent='Dispatch register';
         area.append(a);
       }
       const b=document.createElement('button');
       b.textContent=({'Ready for Draft':'Prepare draft',Reviewed:'Review approval','Draft Created':'Details'})[o.status]||'Verify';
       b.onclick=()=>review(r,o).catch(e=>alert(e.message));
       area.append(b);
     });
   }
   return el;
 }
 function render(){
   $('.metrics').querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.status===filter.value)));
   const q=search.value.toLowerCase().trim(),from=$('#from').value,to=$('#to').value;
   const list=rows.filter(r=>(!filter.value||r.status===filter.value)&&(!from||r.uploaded.slice(0,10)>=from)&&(!to||r.uploaded.slice(0,10)<=to)&&(!q||JSON.stringify(r).toLowerCase().includes(q)));
   $('#info').textContent=list.length+' of '+rows.length+' attachments · Expand history for decisions and dispatch details. Dates use the company time zone.';
   if(q)list.sort((a,b)=>Number(a.status==='Duplicate')-Number(b.status==='Duplicate'));
   const table=document.createElement('table');
   table.innerHTML='<thead><tr><th>Batch / receipt</th>'+(staff?'<th>Customer</th>':'')+'<th>Attachment</th><th>Status</th><th>Orders</th><th>Actions</th></tr></thead>';
   table.append(...list.map(card));
   $('#results').replaceChildren(list.length?table:'No matching uploads.');
 }
 async function load(){
   try{
     rows=await api('dashboard',{staff});
     const counts=new Map();
     rows.forEach(r=>counts.set(r.status,(counts.get(r.status)||0)+1));
     const old=filter.value;
     filter.replaceChildren(new Option('All statuses',''),...[...counts.keys()].map(s=>new Option(s,s)));
     filter.value=counts.has(old)?old:'';
     $('.metrics').replaceChildren();
     for(const [s,n] of [['',rows.length],...counts]){
       const b=document.createElement('button');b.innerHTML=esc(s||'All uploads')+'<b>'+n+'</b>';
       b.dataset.status=s;b.onclick=()=>{filter.value=s;render()};$('.metrics').append(b);
     }
     render();
     if(staff&&params.has('order')){
       const name=params.get('order');
       params.delete('order');
       const r=rows.find(x=>x.batch===params.get('batch')&&x.orders.some(o=>o.name===name));
       if(r)await review(r,r.orders.find(o=>o.name===name)).catch(e=>alert(e.message));
     }
   }catch{$('#info').textContent='Could not load submissions. Sign in again or refresh.'}
 }
 root.querySelectorAll('input,select').forEach(e=>e.oninput=render);
 $('#refresh').onclick=load;
 const params=new URLSearchParams(location.search);
 search.value=params.get('batch')||params.get('receipt')||'';
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',load);else load();
})();
