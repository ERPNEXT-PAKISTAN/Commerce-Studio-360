window.CommerceBatchFlow=(()=>{
 const labels=['Upload','Submit','Process','Verify','Approve','Sales order','Dispatch','Settlement'];
 const colors=['Uploaded','Submitted','Processing','Needs review','Verified','Approved','Dispatched','Awaiting invoice'];
 const filters=['','','','Awaiting verification','Awaiting approval','Awaiting Sales Order','Awaiting dispatch','Awaiting settlement','Completed','Rejected','Needs attention'];
 function step(o){
   switch(o.stage){
     case 'Rejected':return 9;
     case 'Complete':return 8;
     case 'Verified':return 4;
     case 'Approved':case 'Sales draft':return 5;
     case 'Sales submitted':case 'Printed':case 'Packed':return 6;
     case 'Awaiting invoice':case 'Awaiting payment':case 'Check fulfilment':return 7;
     case 'Claim open':case 'Cancelled':case 'Closed':case 'On Hold':return 10;
     default:return 3;
   }
 }
 function render(rows,receipt={}){
   const counts=Array(11).fill(0);
   for(const o of rows)counts[step(o)]++;
   const n=rows.length,done=counts[8];
   const closed=!n&&['Duplicate','Rejected'].includes(receipt.status);
   if(closed)return '<div class="bf bf-closed" data-state="'+receipt.status+'">'+(receipt.status==='Duplicate'?'Duplicate · Follow the original batch.':'Rejected · See upload history.')+'</div>';
   const waiting=n?counts.findIndex((v,i)=>i<8&&v):receipt.manual?1:2;
   const owner=waiting===1?'Customer action required':waiting===-1&&!counts[10]?'Batch closed':'Customer complete → Company action';
   const button=(i,text)=>'<button type="button" data-flow="'+i+'">'+text+'</button>';
   const totals=n?button(-1,n+(n===1?' order':' orders'))+(done?button(8,done+' / '+n+' complete'):'<span>0 / '+n+' complete</span>')+
     (counts[9]?button(9,counts[9]+' rejected'):'')+(counts[10]?button(10,counts[10]+' need attention'):''):'No orders staged yet';
   const steps=labels.map((label,i)=>{
     const passed=i<3?i<waiting||n>0:rows.filter(o=>step(o)>i&&step(o)<=8).length;
     const active=counts[i]>0||(!n&&waiting===i);
     const finished=!active&&!!passed;
     const caption=counts[i]?counts[i]+' waiting':active?'Current':finished?'Done':'Pending';
     const content='<b>'+(finished?'✓':i+1)+'</b><span>'+label+'</span><small>'+caption+'</small>';
     return '<li data-state="'+colors[i]+'" class="'+(active?'bf-active':finished?'bf-done':'')+'">'+
      (counts[i]?button(i,content):'<div>'+content+'</div>')+'</li>';
   }).join('');
   return '<section class="bf"><div class="bf-top"><strong>'+owner+'</strong>'+totals+'</div><ol>'+steps+'</ol></section>';
 }
 return {render,step,filters};
})();
