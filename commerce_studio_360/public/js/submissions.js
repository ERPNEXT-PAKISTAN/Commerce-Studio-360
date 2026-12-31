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
   $('dialog b').textContent=r.file;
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
 function card(r){
   const el=document.createElement('section');el.className='panel';
   el.innerHTML='<div class="rowbar"><div class="grow"><b>'+esc(r.file)+'</b><small>'+esc(r.receipt)+' · '+Math.ceil(r.size/1024)+' KB'+(staff?' · '+esc(r.customer)+' · '+esc(r.uploader):'')+'</small></div>'+badge(r.status)+'</div>'+
    '<div class="reason">'+esc(r.reason)+'</div><small>Attached '+date(r.uploaded)+' · Submitted '+(r.submitted?date(r.submitted):'no recorded submission')+(r.batch?' · Batch '+link('commerce-import-batch',r.batch):'')+'</small>'+
    '<div class="rowbar buttons"></div><details class="detail"><summary>Activity &amp; order details · '+r.orders.length+' linked</summary>'+
    r.events.map(e=>'<div class="event"><small>'+date(e.time)+'</small><b>'+esc(e.status)+'</b> · '+esc(e.reason)+'</div>').join('')+
    r.duplicates.map(d=>'<div class="event">Duplicate group '+(d.index+1)+' · '+link('commerce-order',d.order)+'</div>').join('')+
    r.orders.map(order).join('')+'</details>';
   const actions=el.querySelector('.buttons');
   if(r.batch){
     const report=document.createElement('a');
     report.href='/commerce-batch-report?'+(staff?'staff=1&':'')+'batch='+encodeURIComponent(r.batch);
     report.textContent=r.batch+' · '+r.orders.length+' orders · View items';
     actions.append(report);
   }
   function button(label,fn,light=false){
     const b=document.createElement('button');b.textContent=label;if(light)b.className='light';
     b.onclick=async()=>{b.disabled=true;try{await fn()}catch{alert('Could not complete this action. Refresh the inbox and check your permissions.')}finally{b.disabled=false}};
     actions.append(b);
   }
   button('View attachment',()=>view(r),true);
   if(!staff&&r.manual&&/\.pdf$/i.test(r.file))button('Review saved PDF',()=>{
     location.href='/commerce-order-upload?receipt='+encodeURIComponent(r.receipt);
   });
   if(!staff&&r.manual)button('Send for manual review',async()=>{
     if(!confirm('Send '+r.file+' to the company for manual review? No Sales Order will be created.'))return;
     await api('process',{receipt:r.receipt,action:'manual'});await load();
   });
   if(staff&&!r.batch&&['Manual review','Accepted'].includes(r.status)){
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
   if(staff&&r.batch&&['Submitted','Partial'].includes(r.status)){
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
   const q=search.value.toLowerCase().trim(),from=$('#from').value,to=$('#to').value;
   const list=rows.filter(r=>(!filter.value||r.status===filter.value)&&(!from||r.uploaded.slice(0,10)>=from)&&(!to||r.uploaded.slice(0,10)<=to)&&(!q||JSON.stringify(r).toLowerCase().includes(q)));
   $('#info').textContent=list.length+' of '+rows.length+' attachments · Open activity for order and dispatch details. Dates use the company time zone.';
   $('#results').replaceChildren(...list.map(card));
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
       b.onclick=()=>{filter.value=s;render()};$('.metrics').append(b);
     }
     render();
   }catch{$('#info').textContent='Could not load submissions. Sign in again or refresh.'}
 }
 root.querySelectorAll('input,select').forEach(e=>e.oninput=render);
 $('#refresh').onclick=load;
 search.value=new URLSearchParams(location.search).get('receipt')||'';
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',load);else load();
})();
