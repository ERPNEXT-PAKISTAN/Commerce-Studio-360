(()=>{
 const root=document.querySelector('#receipts'),$=s=>root.querySelector(s);
 const staff=Number(root.dataset.staff), filter=$('select'), search=$('input[type=search]'),modal=$('dialog');
 const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 const date=v=>v?esc(String(v).slice(0,19)):'—';
 const warn=['Uploaded','Needs attention','Submission failed','Extraction failed','Ready to submit'];
 const color=s=>warn.includes(s)?'warn':s==='Rejected'?'red':['Duplicate','Partial','Manual review'].includes(s)?'blue':'';
 const badge=s=>'<span class="pill '+color(s)+'">'+esc(s)+'</span>';
 let rows=[],url;
 async function api(method,args={}){
   const prefix=method==='decide_order'?'submission_review':'submissions';
   const res=await fetch('/api/method/commerce_studio_360.'+prefix+'.'+method,{method:'POST',credentials:'same-origin',
    headers:{'X-Frappe-CSRF-Token':window.frappe?.csrf_token||window.csrf_token||''},body:new URLSearchParams(args)});
   if(!res.ok)throw Error();
   return res.headers.get('content-type')?.includes('pdf')?res.blob():(await res.json()).message;
 }
 function link(dt,id){
   return staff?'<a href="/desk/'+dt+'/'+encodeURIComponent(id)+'">'+esc(id)+'</a>':esc(id);
 }
 function order(o){
   const steps=[['Staged',o.creation],['Identity verified',o.identity_verified_on],['Sales Order prepared',o.sale_date],['Printed',o.printed_on],['Packed',o.packed_on],['Handed to courier',o.handed_over_on]];
   return '<div class="detail"><b>'+link('commerce-order',o.name)+' · '+esc(o.external_order_id||'Reference pending')+'</b> '+badge(o.status)+
    '<p>'+esc(o.reason)+'</p>'+steps.filter(s=>s[1]).map(s=>'<div class="event">'+date(s[1])+' · '+s[0]+'</div>').join('')+
    (o.tracking_number?'<p>Tracking · '+esc(o.tracking_number)+'</p>':'')+
    (o.sale_status?'<p>Sales Order · '+(o.sales_order?link('sales-order',o.sales_order):'')+' '+badge(o.sale_status)+'</p>':'')+
    (o.documents||[]).map(d=>'<div>'+date(d.posting_date)+' · '+link(d.kind.toLowerCase().replace(' ','-'),d.name)+' '+badge(d.status)+'</div>').join('')+'</div>';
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
   const pending=orders.filter(o=>!['Reviewed','Ready for Draft','Draft Created'].includes(o.status));
   const verify=pending.find(o=>o.status==='Needs Identity Review');
   if(pending.length)return {step:3,order:verify||pending[0],next:'Company · '+pending.length+(verify?' awaiting review. Verify order references against the source.':' awaiting item, quantity and price review.')};
   const approval=orders.find(o=>o.status==='Reviewed');
   if(approval)return {step:4,order:approval,next:'Company · Review checks are complete. Approval is pending.'};
   const draft=orders.find(o=>o.status==='Ready for Draft');
   if(draft)return {step:5,order:draft,next:'Company · Prepare the approved Sales Order draft.'};
   const outstanding=orders.find(o=>!o.handed_over_on);
   return {step:6,order:outstanding,next:outstanding?'Company · Check Sales Order and dispatch status.':'Courier handover recorded. Track individual shipments below.'};
 }
 function journey(state){
   const labels=['Uploaded','Submit','Process','Verify','Approve','Sales order','Dispatch'];
   const path=state.step<0?'':'<ol class="journey">'+labels.map((label,i)=>'<li '+(i===state.step?'aria-current="step"':i<state.step?'class="passed"':'')+'>'+(i<state.step?'✓ ':'')+label+'</li>').join('')+'</ol>';
   return path+'<div class="next-step">'+esc(state.next)+'</div>';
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
     count?(state.step<6?'Company review':'Track dispatch'):'Check activity';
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
    r.events.map(e=>'<div class="event"><small>'+date(e.time)+'</small><b>'+esc(e.status)+'</b> · '+esc(e.reason)+'</div>').join('')+
    r.duplicates.map(d=>'<div class="event">Duplicate group '+(d.index+1)+' · '+link('commerce-order',d.order)+'</div>').join('')+
    (count?r.orders.map(order).join(''):'')+'</details></td></tr>';
   const actions=el.querySelector('.buttons');
   if(r.status==='Duplicate'&&r.batch){
     const original=rows.find(x=>x.batch===r.batch&&x.status!=='Duplicate');
     if(original){
       const follow=document.createElement('a');
       follow.href='/commerce-submissions?'+(staff?'staff=1&':'')+'receipt='+encodeURIComponent(original.receipt);
       follow.textContent='Original · '+original.receipt;actions.append(follow);
     }
   }
   if(staff&&state.order){
     const act=document.createElement('a');
     act.href='/desk/commerce-order/'+encodeURIComponent(state.order.name);
     act.textContent=({3:'Verify order',4:'Review approval',5:'Prepare draft',6:'Check dispatch'})[state.step]+' · '+state.order.name;
     actions.append(act);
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
   if(staff&&count&&['Submitted','Partial'].includes(r.status)){
     for(const [i,o] of r.orders.entries()){
       if(o.sale_status||['Ready for Draft','Draft Created','Rejected'].includes(o.status))continue;
       const area=el.querySelectorAll('details .detail')[i];
       for(const decision of o.status==='Reviewed'?['Approve','Reject']:['Reject']){
         const b=document.createElement('button');b.className='light';b.textContent=decision+' '+o.name;
         b.onclick=async()=>{
           const reason=prompt(decision+' '+o.name+' · Give a customer-visible reason (4–500 characters)');
           if(!reason)return;
           if(reason.trim().length<4||reason.length>500)return alert('Use 4–500 characters.');
           b.disabled=true;
           try{await api('decide_order',{receipt:r.receipt,order:o.name,decision,reason});await load()}
           catch{alert('Decision not saved. Open the order and check review, pricing and stock.')}
           finally{b.disabled=false}
         };
         area.append(b);
       }
     }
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
   }catch{$('#info').textContent='Could not load submissions. Sign in again or refresh.'}
 }
 root.querySelectorAll('input,select').forEach(e=>e.oninput=render);
 $('#refresh').onclick=load;
 const params=new URLSearchParams(location.search);
 search.value=params.get('batch')||params.get('receipt')||'';
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',load);else load();
})();
