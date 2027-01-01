(()=>{
 const root=document.querySelector('#my-orders'), $=q=>root.querySelector(q);
 const {orders,docs,receipts}=JSON.parse(root.dataset.records);
 root.removeAttribute('data-records');
 const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 const enc=encodeURIComponent,small=v=>v?'<small>'+esc(v)+'</small>':'';
 const badge=v=>'<span class="tag" data-state="'+esc(v)+'">'+esc(v)+'</span>';
 const link=(url,label)=>'<a href="'+esc(url)+'">'+esc(label)+'</a>';
 const jump=(tab,batch,label,order='')=>'<button data-go="'+tab+'" data-batch="'+esc(batch)+'" data-order="'+esc(order)+'">'+esc(label)+'</button>';
 const byId=new Map(orders.map(o=>[o.name,o]));
 const groups=(list,key)=>{
   const map=new Map();
   for(const row of list){const k=key(row);if(!map.has(k))map.set(k,[]);map.get(k).push(row)}
   return map;
 };
 const form=$('form'),grid=$('.mo-grid'),dialog=$('dialog'),tabs=[...root.querySelectorAll('[data-tab]')];
 const params=new URLSearchParams(location.search), requested=location.hash.slice(1);
 const legacy={orders:'tracking','batch-details':'details',sales:'documents',deliveries:'documents'};
 let tab=legacy[requested]||requested;
 if(!tabs.some(b=>b.dataset.tab===tab))tab='batches';
 const states=['Under Review','Approved','Printed','Dispatched','Completed','Rejected'];
 const field=k=>form.elements.namedItem(k);
 const flow=window.CommerceBatchFlow;
 [...new Set([...states,...flow.filters.filter(Boolean)])].forEach(s=>field('status').add(new Option(s,s)));
 for(const e of form.elements)if(e.name&&params.has(e.name))e.value=params.get(e.name);
 const receipt=receipts.find(r=>r.receipt===params.get('receipt'));
 if(receipt)field('batch').value=receipt.batch||receipt.receipt;
 if(params.has('q'))field('item').value=params.get('q');
 const stages={'Complete':'Completed','Sales draft':'Approved','Sales submitted':'Approved','Packed':'Printed','Verified':'Under Review','Needs review':'Under Review'};

 if(params.has('stage'))field('status').value=stages[params.get('stage')]||params.get('stage');
 for(const o of orders){
   o.state=o.stage==='Rejected'?'Rejected':o.stage==='Complete'?'Completed':o.dispatch?'Dispatched':
     o.print_time?'Printed':['Approved','Sales draft','Sales submitted'].includes(o.stage)?'Approved':'Under Review';
   o.print=o.print_time?'Printed':'Not printed';
   o.documents=[];
 }
 for(const d of docs)for(const name of d.orders)byId.get(name)?.documents.push(d);
 const includes=(v,q)=>String(v??'').toLowerCase().includes(q.trim().toLowerCase());
 const dateOK=(date,f)=>(!f.from||date>=f.from)&&(!f.to||date<=f.to);
 const matchItem=(line,q)=>[line.product,line.item,line.sku,line.key].some(v=>includes(v,q));
 function matches(o,f){
   return dateOK(o.date,f)&&includes(o.batch,f.batch)&&(!f.printed||o.print===f.printed)&&
    [o.name,o.reference,o.tracking,o.sale,...o.documents.map(d=>d.name)].some(v=>includes(v,f.order))&&
    (!f.item||o.lines.some(l=>matchItem(l,f.item)));
 }
 function sync(){
   const u=new URLSearchParams();
   for(const [k,v] of new FormData(form))if(v)u.set(k,v);
   history.replaceState(null,'',location.pathname+(u.size?'?'+u:'')+'#'+tab);
 }
 const cells=values=>'<tr>'+values.map(v=>'<td>'+(v||'—')+'</td>').join('')+'</tr>';
 const group=(n,title,note)=>'<tr><th scope="rowgroup" colspan="'+n+'"><div class="group">'+esc(title)+'<span>'+esc(note)+'</span></div></th></tr>';
 function table(headers,body){
   grid.innerHTML=body?'<table><thead><tr>'+headers.map(h=>'<th scope="col">'+esc(h)+'</th>').join('')+'</tr></thead><tbody>'+body+'</tbody></table>':'<div class="empty">No matching records. Reset the filters or choose another view.</div>';
   grid.scrollTop=0;
 }
 const order=o=>'<b>'+esc(o.name)+'</b>'+small(o.reference)+small(o.tracking);
 const pdf=o=>o.pdf?'<a target="_blank" rel="noopener" href="/api/method/commerce_studio_360.source_history.report_pdf?order='+enc(o.name)+'">View PDF ↗</a>':'—';
 const stage=o=>badge(o.state)+small(o.shipment)+
   (o.claims||[]).map(c=>small([c.name,c.request_type,c.status,c.refund_status].filter(Boolean).join(' · '))).join('');
 function timeline(o){
   const events=[['Order received',o.date],['Sales order',o.sale_date],['Printed',o.print_time],['Packed',o.packed],['Dispatched',o.dispatch]];
   return '<details><summary>History</summary>'+events.filter(x=>x[1]).map(([name,date])=>small(name+' · '+String(date).slice(0,19))).join('')+
     o.documents.map(d=>small(d.date+' · '+d.name+' · '+d.status)).join('')+'</details>';
 }
 function batches(list,f){
   const map=groups(list,o=>o.batch);
   const known=new Set(orders.map(o=>o.batch));
   const source=groups(receipts,r=>r.batch||r.receipt);
   const keys=new Set([...source.keys(),...map.keys()]);
   let body='';
   for(const key of keys){
     const rows=map.get(key)||[],uploads=source.get(key)||[];
     if(!rows.length&&known.has(key))continue;
     const original=uploads.find(r=>r.status!=='Duplicate')||uploads[0];
     if(!rows.length&&(f.item||f.order||f.printed||f.status||!original||!dateOK(original.uploaded.slice(0,10),f)||!includes(key,f.batch)))continue;
     const done=rows.filter(o=>o.state==='Completed').length;
     const actions=uploads.map(r=>{
       let html='<div><button data-view="'+esc(r.receipt)+'">View file</button>'+small(r.file)+small(r.receipt);
       if(r.manual)html+=link('/commerce-order-upload?receipt='+enc(r.receipt),'Review & submit')+' <button data-manual="'+esc(r.receipt)+'">Request manual review</button>';
       return html+'</div>';
     }).join('');
     const events=uploads.map(r=>'<div><b>'+esc(r.receipt)+'</b> '+badge(r.status)+small(r.reason)+r.events.map(e=>small(e.time+' · '+e.status+' · '+(e.reason||''))).join('')+'</div>').join('');
     const history=events?'<details><summary>Upload history</summary>'+events+'</details>':'';
     const counts=[...groups(rows,o=>o.state)].map(([s,os])=>'<button data-stage="'+s+'" data-batch="'+esc(key)+'">'+s+' · '+os.length+'</button>').join(' ');
     body+=cells([esc(original?.uploaded.slice(0,10)||rows[0]?.date),rows.length?jump('details',key,key||'Unbatched'):esc(key),
       actions||pdf(rows[0]),rows.length?done+' / '+rows.length+' completed'+small(rows.filter(o=>o.dispatch).length+' dispatched'):badge(original.status),
       '<div class="actions">'+counts+'</div>'+history,rows.length?jump('details',key,'View orders'):small(original.reason)]);
     const chart=flow.render(rows,original);
     body+='<tr><td class="bf-cell" colspan="6" data-key="'+esc(key)+'">'+chart+'</td></tr>';
   }
   table(['Date','Batch / receipt','Attachment','Progress','Stages & history','Next action'],body);
 }
 function lines(list,f,byItem){
   const data=list.flatMap(o=>(o.lines.length?o.lines:[{}]).filter(l=>!f.item||matchItem(l,f.item)).map(l=>({o,l})));
   const grouped=groups(data,x=>byItem?x.l.key||'Unmatched':x.o.batch);
   const headers=byItem?['Date','Item name','Qty','Order / batch','Status','Order PDF','Print status']:
    ['Date','Order / tracking','Uploaded item','ERP item','Qty','Delivery address','Status','Sales order','Dispatched','Invoice','PDF'];
   let body='';
   for(const [key,entries] of grouped){
     const qty=entries.reduce((s,x)=>s+Number(x.l.qty||0),0);
     body+=group(headers.length,byItem?entries[0].l.item||'Unmatched':key||'Unbatched',new Set(entries.map(x=>x.o.name)).size+' orders · Qty '+qty);
     for(const {o,l} of entries){
       const item=esc(l.item||'Unmatched'),qty=esc(l.qty)+small(l.unit);
       body+=cells(byItem?[esc(o.date),item,qty,jump('details',o.batch,o.name,o.name)+small(o.batch),stage(o),pdf(o),badge(o.print)+small(o.print_time)]:
        [esc(o.date),order(o),esc(l.product)+small(l.sku),item,qty,esc(o.address),stage(o)+timeline(o),o.sale?jump('documents',o.batch,o.sale,o.name):'',esc(o.dispatch||'No'),
         o.documents.filter(d=>d.kind==='invoice').map(download).join(' '),pdf(o)]);
     }
   }
   table(headers,body);
 }
 function tracking(list){
   table(['Date','Order','Batch','Status','Courier','Tracking number','Last update'],list.map(o=>cells([esc(o.date),esc(o.name)+small(o.reference),jump('details',o.batch,o.batch||'Details',o.name),stage(o),esc(o.carrier),esc(o.tracking)+'<div data-track="'+esc(o.name)+'"></div>',esc(o.updated)])).join(''));
   grid.querySelectorAll('[data-track]').forEach(el=>{const o=byId.get(el.dataset.track);if(o.tracking)CommerceParcel.mount(el,o.carrier,o.tracking)});
 }
 function download(d){return link('/api/method/commerce_studio_360.customer_pdf.download?kind='+d.kind+'&name='+enc(d.name),d.name)}
 function documents(list,f){
   const selected=new Set(list.map(o=>o.name));
   const rows=docs.filter(d=>d.orders.some(n=>selected.has(n))||(!d.orders.length&&!f.batch&&!f.item&&!f.status&&!f.printed&&dateOK(d.date,f)&&includes(d.name,f.order)));
   const kinds={order:'Sales Order',delivery:'Delivery Note',invoice:'Sales Invoice'};
   table(['Date','Document','Batch / order','Status','Download PDF'],rows.map(d=>cells([esc(d.date),d.returned?(d.kind==='delivery'?'Return':'Credit note'):kinds[d.kind],
     d.orders.map(n=>jump('details',byId.get(n)?.batch||'',n,n)+small(byId.get(n)?.batch)).join(' '),badge(d.status),download(d)])).join(''));
 }
 function render(){
   const f=Object.fromEntries(new FormData(form));
   const base=orders.filter(o=>matches(o,f)),list=base.filter(o=>!f.status||o.state===f.status||flow.filters[flow.step(o)]===f.status);
   $('.mo-counts').innerHTML=['',...states.slice(0,5)].map((s,i)=>'<button data-count="'+s+'" style="--accent:'+['#56456b','#995409','#365eac','#864599','#057583','#17683c'][i]+'" aria-pressed="'+(s===f.status)+'">'+(s||'Total Orders')+'<b>'+(s?base.filter(o=>o.state===s).length:base.length)+'</b></button>').join('');
   tabs.forEach(b=>{if(b.dataset.tab===tab)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current')});
   $('#view-title').textContent=tabs.find(b=>b.dataset.tab===tab).textContent;
   $('#count').textContent=list.length+' orders · Qty '+list.reduce((s,o)=>s+o.lines.filter(l=>!f.item||matchItem(l,f.item)).reduce((n,l)=>n+Number(l.qty),0),0);
   if(tab==='batches')batches(list,f);
   if(tab==='details'||tab==='items')lines(list,f,tab==='items');
   if(tab==='tracking')tracking(list);
   if(tab==='documents')documents(list,f);
   sync();
 }
 let url;
 async function fileAction(receipt,manual){
   if(manual&&!confirm('Send this upload to the company for manual review?'))return;
   const response=await fetch('/api/method/commerce_studio_360.submissions.'+(manual?'process':'attachment'),{method:'POST',headers:{'X-Frappe-CSRF-Token':window.frappe?.csrf_token||window.csrf_token||''},body:new URLSearchParams({receipt,action:'manual'})});
   if(!response.ok)throw Error('Unable to open or update this upload. Refresh and try again.');
   if(manual){location.reload();return}
   const viewer=$('#attachment');
   if(response.headers.get('content-type')?.includes('pdf')){
     url=URL.createObjectURL(await response.blob());
     viewer.innerHTML='<iframe title="Uploaded PDF" src="'+url+'"></iframe>';
   }else{
     const sheet=(await response.json()).message;
     viewer.innerHTML='<table><thead><tr>'+sheet.columns.map(c=>'<th>'+esc(c)+'</th>').join('')+'</tr></thead><tbody>'+sheet.rows.map(row=>cells(row.map(esc))).join('')+'</tbody></table>';
   }
   $('dialog b').textContent=receipt;dialog.showModal();
 }
 dialog.onclose=()=>{if(url)URL.revokeObjectURL(url);$('#attachment').replaceChildren()};
 $('dialog button').onclick=()=>dialog.close();
 root.onclick=async e=>{
   const b=e.target.closest('button');if(!b)return;
   const d=b.dataset;
   if(d.view||d.manual){
     b.disabled=true;
     try{await fileAction(d.view||d.manual,!!d.manual)}catch(err){alert(err.message)}finally{b.disabled=false}
     return;
   }
   if(b.id==='refresh'){location.reload();return}
   if('flow' in d){
     tab='details';
     field('batch').value=b.closest('.bf-cell').dataset.key;
     field('status').value=flow.filters[Number(d.flow)]||'';
     render();
     grid.scrollIntoView({block:'start'});
     return;
   }
   if(d.tab)tab=d.tab;
   else if('count' in d)field('status').value=d.count;
   else if(d.go||d.stage){
     tab=d.go||'details';field('batch').value=d.batch||'';
     if(d.stage)field('status').value=d.stage;
     if(d.order)field('order').value=d.order;
   }else return;
   render();
 };
 form.oninput=render;form.onreset=()=>setTimeout(render);form.onsubmit=e=>{e.preventDefault();render()};
 render();
})();
