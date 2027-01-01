(()=>{
 const root=document.querySelector('#c360-portal'), $=s=>root.querySelector(s);
 const entries=[], input=$('#c360-files'), all=$('#select-all'), modal=$('#source-modal');
 const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
 const size=n=>n>1048576?(n/1048576).toFixed(1)+' MB':Math.ceil(n/1024)+' KB';
 const selected=()=>entries.filter(e=>e.check.checked&&!e.done);
 const fmt=name=>name.split('.').pop().toLowerCase();
 let busy=false,viewSeq=0;
 async function api(method,args={},binary=false){
   const res=await fetch('/api/method/commerce_studio_360.'+method,{method:'POST',credentials:'same-origin',
    headers:{'X-Frappe-CSRF-Token':window.frappe?.csrf_token||window.csrf_token||''},
    body:args instanceof FormData?args:new URLSearchParams(args)});
   if(!res.ok)throw Error('Request failed');
   if(binary){if(!res.headers.get('content-type')?.includes('pdf'))throw Error();return res.blob();}
   return (await res.json()).message;
 }
 function say(s,warn=false){const m=$('#c360-message');m.hidden=false;m.textContent=s;m.classList.toggle('warn',warn)}
 function trace(e,saved){
   e.batch=saved.batch;
   const line=e.status.closest('.fileline'),name=line.querySelector('.grow b');
   const link=document.createElement('a');
   link.textContent=saved.batch||saved.receipt;
   link.href='/commerce-submissions?'+(saved.batch?'batch='+encodeURIComponent(saved.batch):'receipt='+encodeURIComponent(saved.receipt));
   link.title='Track this upload in My uploads';
   name.replaceChildren(link);
   line.querySelector('.grow small').textContent=e.file.name+' · '+size(e.file.size)+' · '+saved.receipt;
 }
 async function save(e){
   if(!e.saved){
     const data=new FormData();data.append('file',e.file);
     const large=fmt(e.file.name)==='pdf'&&e.file.size>CommercePDF.chunkSize;
     e.saved=(large?CommercePDF.upload(e.file,1,msg=>e.status.textContent=msg):api('submissions.upload',data)).then(saved=>{
       trace(e,saved);return saved;
     }).catch(err=>{e.saved=null;throw err});
   }
   return e.saved;
 }
 function table(cols,rows){
   return '<table><thead><tr>'+cols.map(c=>'<th>'+esc(c)+'</th>').join('')+'</tr></thead><tbody>'+
    rows.map(r=>'<tr>'+r.map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>').join('')+'</tbody></table>';
 }
 async function source(e){
   if(e.html)return e.html;
   const type=fmt(e.file.name);
   if(['xlsx','csv'].includes(type)){
     const grid=e.order?await api('source_history.view',{order:e.order}):
       await api('attachments.spreadsheet',{file_url:(await save(e)).file_url});
     e.html=(grid.limited?'<div class="note">Preview limited to 100 rows and 40 columns.</div>':'')+table(grid.columns,grid.rows);
   }else{
     const file=e.order?await api('source_history.view',{order:e.order},true):e.file;
     const pdf=type==='pdf';
     if(pdf && !(await file.slice(0,5).text()).startsWith('%PDF-'))throw Error();
     e.url=URL.createObjectURL(new Blob([file],{type:pdf?'application/pdf':'image/'+type}));
     e.html=pdf?'<a download="'+esc(e.file.name)+'" href="'+e.url+'">Download PDF ↓</a><iframe title="Source PDF" src="'+e.url+'"></iframe>':
       '<img alt="Order attachment" src="'+e.url+'">';
   }
   return e.html;
 }
 async function view(e){
   const seq=++viewSeq;
   modal.querySelector('strong').textContent=e.title||e.file.name+' · '+size(e.file.size);
   const box=modal.querySelector('.viewer');box.textContent='Loading attachment…';modal.showModal();
   try{const html=await source(e);if(seq===viewSeq)box.innerHTML=html}
   catch{if(seq===viewSeq)box.textContent='Attachment unavailable. Check the format and your login.'}
 }
 modal.querySelector('button').onclick=()=>modal.close();
 modal.onclose=()=>{viewSeq++;modal.querySelector('.viewer').replaceChildren()};
 function update(){
   const pending=entries.filter(e=>!e.done),chosen=selected();
   all.disabled=busy||!pending.length;all.checked=!!pending.length&&pending.length===chosen.length;
   all.indeterminate=chosen.length>0&&pending.length!==chosen.length;
   input.disabled=$('#pick').disabled=busy;
   $('#selection').textContent=chosen.length+' of '+pending.length+' pending files selected';
   $('#c360-upload').disabled=busy||!chosen.some(e=>!e.card);
   $('#send-selected').disabled=busy||!chosen.length||chosen.some(e=>!e.card||e.invalid);
   $('#submit-panel').hidden=!chosen.some(e=>e.card);
   $('#review-heading').hidden=!entries.some(e=>e.card&&(e.done||e.check.checked));
   let count=0,units=0;
   for(const e of entries){
     e.check.disabled=busy||e.done;
     if(!e.card)continue;
     e.card.hidden=!e.done&&!e.check.checked;
     e.card.querySelectorAll('input,.add,.remove').forEach(i=>i.disabled=busy||!!e.done);
     const matched=e.card.querySelectorAll('.item .pill:not(.warn)').length;
     const total=e.card.querySelectorAll('.item').length;
     const matchLabel=e.card.querySelector('.match-total');
     matchLabel.textContent=matched+' of '+total+' items matched';
     matchLabel.classList.toggle('warn',matched!==total);
     const qty=[...e.card.querySelectorAll('input[type=number]')].reduce((n,i)=>n+Number(i.value),0);
     e.card.querySelector('.units').textContent=Number(qty.toFixed(4))+' units';
     if(!e.done&&e.check.checked){count+=e.orders.length;units+=qty}
   }
   $('#summary').textContent=chosen.length+' files · '+count+' orders · '+Number(units.toFixed(4))+' units';
 }
 function add(files){
   if(busy)return;
   for(const file of files){
     if(!/\.(pdf|csv|xlsx|png|jpe?g|webp)$/i.test(file.name)){say('Unsupported file. For older Excel files, save as XLSX.',true);continue}
     if(entries.some(e=>e.file.name===file.name&&e.file.size===file.size&&e.file.lastModified===file.lastModified))continue;
     const line=document.createElement('div');line.className='fileline rowbar';
     line.innerHTML='<input type="checkbox" checked aria-label="Select file"><div class="grow"><b>'+esc(file.name)+'</b><small>'+fmt(file.name).toUpperCase()+' · '+size(file.size)+'</small></div><span class="pill">Waiting for extraction</span><button class="light">View</button>';
     const e={file,check:line.querySelector('input'),status:line.querySelector('span')};
     e.check.onchange=update;line.querySelector('button').onclick=()=>view(e);
     entries.push(e);$('#file-list').append(line);
   }
   input.value='';update();
 }
 const field=(label,key,obj,qty=false)=>key==='shipping_address'?'<label>Shipping address<textarea rows="4" data-key="shipping_address">'+esc(obj[key])+'</textarea></label>':'<label>'+label+'<input data-key="'+key+'" value="'+esc(obj[key])+'" '+(qty?'type="number" required min="0.001" step="any"':'')+'></label>';
 const detail=(label,value)=>value?'<div><small>'+label+'</small>'+esc(value)+'</div>':'';
 function orderHTML(o,i){
   const ref=o.pages?.length?'Pages '+o.pages.join(', '):'Data rows '+(o.source_rows||[]).join(', ');
   const fields=[['External order ID','external_order_id'],['Recipient','recipient_name'],['Shipping address','shipping_address'],['City','city'],['Postcode','postcode'],['Country','country']];
   return '<article class="order"><div class="rowbar"><b class="grow">Order '+(i+1)+' · '+esc(o.marketplace||'Direct')+'</b><span class="pill">'+esc(ref)+'</span></div>'+
    (!o.external_order_id?(o.carrier==='Royal Mail'&&/^\d{16,22}-\d{5,8}$/.test(o.fulfillment_reference||'')?
      '<div class="note">Customer reference · '+esc(o.fulfillment_reference)+'. Company staff can check this printed reference. Enter a marketplace order ID only if known.</div>':
      '<div class="note warn">No confirmed order ID. Leave blank for manual review if unknown.</div>'):'')+
    (o.errors||[]).map(err=>'<div class="note warn">'+esc(err)+'</div>').join('')+
    '<div class="details">'+detail('Courier',o.carrier)+detail('Tracking',o.tracking_number)+detail('Service',o.shipping_service)+detail('Order date',o.order_date)+detail('Fulfilment reference',o.fulfillment_reference)+detail('Package',o.package_id)+
    fields.map(([label,key])=>field(label,key,o)).join('')+'</div>'+
    '<div class="items">'+o.items.map(itemHTML).join('')+'</div>'+
    '<div class="note warn empty" '+(o.items.length?'hidden':'')+'>No product rows. Add the items below or upload a packing slip.</div>'+
    '<button class="light add" type="button">+ Add item</button></article>';
 }
 function itemHTML(item,j){
   return '<div class="item"><b>Item '+(j+1)+'</b> <span class="pill '+(item.item_code?'':'warn')+'">'+esc(item.item_code?'Matched · '+item.item_code:'ERP team to match')+'</span><div class="details">'+
       field('Product','product_name',item)+field('Quantity','qty',item,true)+field('External SKU','external_sku',item)+field('Seller SKU','seller_sku',item)+
       detail('Contribution SKU',item.contribution_sku)+detail('Attributes',item.attributes)+detail('Variant',item.variant)+detail('Barcode',item.barcode)+detail('Retail price',item.marketplace_retail_price??'')+detail('Marketplace product',item.marketplace_product_id)+detail('Variant ID',item.platform_variant_id)+'</div><button type="button" class="light remove">Remove item</button></div>';
 }
 async function render(e,a){
   const card=document.createElement('section');card.className='panel';
   const lines=a.orders.reduce((n,o)=>n+o.items.length,0);
   const info=a.pages.length?a.pages.map(p=>'Page '+p.page+' · '+p.kind+' · '+p.extraction_method+' · '+p.barcodes.length+' codes').join(' / '):
     a.row_count+' data rows · '+Object.keys(a.mapping).length+' mapped columns';
   card.innerHTML='<div class="rowbar"><h2 class="grow">'+esc(e.batch||e.file.name)+'</h2><span class="pill">'+a.orders.length+' orders</span><span class="pill line-count">'+lines+' items</span><span class="pill units"></span><span class="pill match-total"></span></div><small>'+esc(e.file.name+' · '+info)+'</small>'+
    '<div class="split"><div class="source"><div class="rowbar"><b class="grow">Source attachment</b><button class="light">Expand</button></div><div class="viewer"></div></div>'+
    '<div class="review">'+a.orders.map(orderHTML).join('')+'</div></div>';
   card.querySelector('.viewer').innerHTML=await source(e);
   card.querySelector('button').onclick=()=>view(e);
   card.querySelectorAll('.order').forEach((article,i)=>{
     const items=a.orders[i].items;
     const box=article.querySelector('.items');
     article.onclick=ev=>{
       if(busy||e.done)return;
       if(ev.target.matches('.add')){
         if(items.length>=200)return say('Up to 200 items per order.',true);
         box.insertAdjacentHTML('beforeend',itemHTML({},items.length));
         items.push({});
         box.lastChild.querySelector('input').focus();
       }else if(ev.target.matches('.remove')){
         const row=ev.target.closest('.item');
         items.splice([...box.children].indexOf(row),1);
         row.remove();
       }else return;
       [...box.children].forEach((row,j)=>row.querySelector('b').textContent='Item '+(j+1));
       article.querySelector('.empty').hidden=!!items.length;
       e.invalid=a.orders.some(o=>!o.items.length);
       e.status.textContent=e.invalid?'Missing items':'Edited · check details';
       e.status.classList.toggle('warn',e.invalid);
       card.querySelector('.line-count').textContent=a.orders.reduce((n,o)=>n+o.items.length,0)+' items';
       update();
     };
   });
   card.oninput=ev=>{
     const item=ev.target.closest('.item');
     if(item&&ev.target.dataset.key!=='qty'){item.querySelector('.pill').textContent='Edited · ERP team to recheck';item.querySelector('.pill').classList.add('warn')}
     update();
   };
   e.orders=a.orders;e.card=card;e.invalid=a.orders.some(o=>!o.items.length);
   $('#c360-previews').append(card);
   e.status.textContent=e.invalid?'Missing items · check source':a.orders.length+' orders · check details';
   e.status.classList.toggle('warn',e.invalid);
 }
 function values(el){return Object.fromEntries([...el.querySelectorAll(':scope > .details input, :scope > .details textarea')].map(i=>[i.dataset.key,i.value.trim()]))}
 async function submit(e){
   const corrections={};
   e.card.querySelectorAll('.order').forEach((el,i)=>{
     corrections[i]={...values(el),items:[...el.querySelectorAll('.item')].map((item,j)=>({...e.orders[i].items[j],...values(item)}))};
   });
   const saved=await save(e);
   if(fmt(e.file.name)==='pdf')await CommercePDF.prepare(saved.file_url,1,msg=>e.status.textContent=msg);
   const args={receipt:saved.receipt,action:'submit',corrections:JSON.stringify(corrections)};
   const result=fmt(e.file.name)==='pdf'?await CommercePDF.review(args):await api('submissions.process',args);
   e.status.textContent=result.status+' · '+result.reason;
   if(result.status==='Submission failed'){e.status.classList.add('warn');return false}
   e.done=true;e.check.checked=false;
   const note=document.createElement('div');note.className='note';note.textContent=result.receipt+' · '+e.status.textContent;e.card.prepend(note);
   if(result.batch){
     const link=document.createElement('a');
     link.href='/commerce-batch-report?batch='+encodeURIComponent(result.batch);
     link.textContent=result.batch+' · View orders and items';
     note.append(' · ',link);e.status.parentNode.append(link.cloneNode(true));
   }
   return true;
 }
 async function run(send){
   if(busy)return;
   const queue=selected().filter(e=>send||!e.card);
   if(send)for(const e of queue){
     for(const el of e.card.querySelectorAll('input'))if(!el.reportValidity())return;
     for(const item of e.card.querySelectorAll('.item')){
       const v=values(item);
       if(!v.product_name&&!v.external_sku&&!v.seller_sku&&!item.querySelector('.pill:not(.warn)')){
         const first=item.querySelector('input');
         first.setCustomValidity('Enter a product name or SKU.');first.reportValidity();first.setCustomValidity('');return;
       }
     }
   }
   busy=true;update();let failed=0;
   try{
     for(const e of queue){
       e.status.textContent=send?'Sending…':'Extracting…';
       try{
         if(send){if(!await submit(e))failed++;}
         else{
           const saved=await save(e);
           if(fmt(e.file.name)==='pdf'&&saved.status!=='Duplicate')await CommercePDF.prepare(saved.file_url,1,msg=>e.status.textContent=msg);
           const args={receipt:saved.receipt,action:'extract'};
           const a=fmt(e.file.name)==='pdf'?await CommercePDF.review(args):await api('submissions.process',args);
           if(a.status){
             e.status.textContent=a.status+' · '+a.reason;e.check.checked=false;
             e.done=a.status==='Duplicate'||a.closed;
             failed++;continue;
           }
           if(!a.orders.length){e.status.textContent='No orders found · open Status for manual review';e.check.checked=false;failed++;continue;}
           await render(e,a);
         }
       }catch{
         failed++;if(!send)e.check.checked=false;
         e.status.classList.add('warn');e.status.textContent=send?'Submission failed · check details and retry':'Could not extract · view file or select to retry';
       }
     }
     say(failed?failed+' files need attention. Check each status.':send?'Processing finished. Check the receipt beside each file.':'Extraction complete. Compare each order with its source below.',!!failed);
     if(send)await historyRows();
   }finally{busy=false;update()}
 }
 async function historyRows(){
   const target=$('#c360-orders');
   try{
     const rows=await api('source_history.history');
     const headers=['Order','Batch','Reference','Marketplace','Status','Tracking','Courier status','Last update','Sales Order','Attachment'];
     const values=rows.map(r=>[r.name,r.import_batch||"—",r.external_order_id||'—',r.marketplace||'—',r.status||'—',
       r.tracking_number||'—',r.shipment_status||'Pending',String(r.shipment_updated||r.creation||'—').split('.')[0],
       r.sales_order||'Pending','Not available']);
     target.innerHTML=rows.length?table(headers,values):'No orders yet.';
     target.querySelectorAll('tbody tr').forEach((tr,i)=>{
       const r=rows[i], cells=tr.cells;
       Array.from(cells).forEach((cell,j)=>cell.dataset.label=headers[j]);
       function link(cell,href,title){
         const a=document.createElement('a');
         a.href=href;a.title=title;a.textContent=cell.textContent;
         cell.replaceChildren(a);
       }
       link(cells[0],'/commerce-account?order='+encodeURIComponent(r.name)+'#orders','Find this order in My account');
       if(r.import_batch)link(cells[1],'/commerce-batch-report?batch='+encodeURIComponent(r.import_batch),'Show orders in this batch');
       if(r.sales_order)link(cells[8],'/api/method/commerce_studio_360.customer_pdf.download?kind=order&name='+encodeURIComponent(r.sales_order),'Download Sales Order PDF');
       if(r.carrier){
         const courier=document.createElement('small');
         courier.textContent=r.carrier;cells[6].prepend(courier);
       }
       if(!r.shipment_updated && r.creation){
         const label=document.createElement('small');label.textContent='Created';cells[7].prepend(label);
       }
       CommerceParcel.mount(cells[5],r.carrier,r.tracking_number);
       if(!r.attachment)return;
       const pdf=fmt(r.attachment)==='pdf';
       const e={order:r.name,file:{name:pdf?r.name+'.pdf':r.attachment,size:r.bytes},
         title:[r.import_batch,r.attachment,pdf?'Pages '+r.source_pages:''].filter(Boolean).join(' · ')};
       const b=document.createElement('button');b.className='light';b.textContent=pdf?'View PDF':'View file';b.title=e.title;b.onclick=()=>view(e);
       const label=document.createElement('small');
       label.textContent=pdf?'Pages '+r.source_pages:r.attachment;
       tr.lastChild.replaceChildren(b,label);
     });
   }catch{target.textContent='Could not load recent orders.'}
 }
 $('#pick').onclick=()=>input.click();input.onchange=()=>add(input.files);
 const drop=$('.drop');
 drop.ondragover=ev=>{ev.preventDefault();drop.classList.add('over')};
 drop.ondragleave=()=>drop.classList.remove('over');
 drop.ondrop=ev=>{ev.preventDefault();drop.classList.remove('over');add(ev.dataTransfer.files)};
 all.onchange=()=>{entries.forEach(e=>{if(!e.done)e.check.checked=all.checked});update()};
 $('#c360-upload').onclick=()=>run(false);$('#send-selected').onclick=()=>run(true);
 update();
 async function start(){
   historyRows();
   const receipt=new URLSearchParams(location.search).get('receipt');
   if(!receipt)return;
   try{
     busy=true;update();say('Opening private attachment…');
     const saved=await api('resume_upload.resume',{receipt});
     const pdf=fmt(saved.file_name)==='pdf';
     const blob=pdf?await api('submissions.attachment',{receipt},true):null;
     busy=false;
     add([pdf?new File([blob],saved.file_name,{type:'application/pdf'}):{name:saved.file_name,size:saved.file_size}]);
     const e=entries[0];
     e.saved=Promise.resolve(saved);
     trace(e,saved);
     await run(false);
   }catch{say('Could not resume this file. Check My uploads & status.',true)}
   finally{busy=false;update()}
 }
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start);else start();
})();
