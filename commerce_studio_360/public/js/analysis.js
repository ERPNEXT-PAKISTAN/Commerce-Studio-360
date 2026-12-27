frappe.CommerceAnalysis = class {
    constructor(wrapper,title,dimension){
        this.page=frappe.ui.make_app_page({parent:wrapper,title,single_column:true});
        this.page.set_secondary_action('Refresh',()=>this.load(),'refresh');
        this.root=$('<div class="co-ops">').appendTo(this.page.main);
        const nav=$('<nav>').appendTo(this.root);
        for(const [slug,text] of Object.entries({dashboard:'Dashboard',daily:'Daily status',board:'Order board',trends:'Order trends',customers:'Customer analysis',items:'Item performance','item-review':'Item comparison',marketplaces:'Marketplace analysis',shipping:'Courier & shipping',status:'Order status'})){
            $('<a>').text(text).toggleClass('current',title===text).attr('href','/desk/commerce-'+slug).appendTo(nav);
        }
        this.dimensions={batch:'Import batch',customer:'Customer',item:'Item',marketplace:'Marketplace',carrier:'Courier',service:'Shipping service',country:'Country',city:'City',status:'Order status',printing:'Print status',payment:'Payment status',action:'Next action',order:'Order'};
        const filters=$('<div class="co-analysis">').appendTo(this.root);
        const control=(label,type='select')=>$('<'+type+' class="form-control">').appendTo($('<label>').text(label).appendTo(filters));
        this.group=control('Group by');
        for(const [k,v] of Object.entries(this.dimensions))this.group.append(new Option(v,k));
        this.group.val(dimension);
        this.period=control('Interval');
        for(const [k,v] of [[10,'Daily'],[7,'Monthly'],[4,'Yearly']])this.period.append(new Option(v,k));
        this.start=control('From','input').attr('type','date');
        this.end=control('Through','input').attr('type','date');
        this.filter={};
        for(const k of ['batch','customer','item','marketplace','carrier','service','status','printing','payment']){
            this.filter[k]=control(this.dimensions[k]);
        }
        filters.on('change',()=>this.draw());
        $('<p class="text-muted">Order date, or upload date when missing. Orders are counted once per group.</p>').appendTo(this.root);
        this.panel=$('<div>').appendTo(this.root);
    }
    async load(){
        this.rows=(await frappe.call('commerce_studio_360.item_verification.batch_facts')).message;
        for(const [k,el] of Object.entries(this.filter)){
            const previous=el.val();
            const options=k==='item'?this.rows.flatMap(r=>r.lines.map(l=>l.item)):this.rows.map(r=>r[k]);
            el.empty().append(new Option('All',''));
            for(const v of [...new Set(options.map(x=>x||'Unspecified'))].sort())el.append(new Option(v,v));
            el.val(previous||'');
        }
        this.draw();
    }
    draw(){
        const g=this.group.val(), n=Number(this.period.val());
        const body=this.panel.empty(), groups=new Map(), trend=new Map(), rank=new Map();
        const tally=(map,key,r,qty)=>{
            if(!map.has(key))map.set(key,{orders:new Map(),qty:0});
            const v=map.get(key);v.orders.set(r.order,r);v.qty+=qty;
        };
        const selected=[];
        let units=0;
        for(const r of this.rows){
            if((this.start.val()&&r.date<this.start.val())||(this.end.val()&&r.date>this.end.val()))continue;
            if(Object.entries(this.filter).some(([k,el])=>k!=='item'&&el.val()&&el.val()!==(r[k]||'Unspecified')))continue;
            const lines=r.lines.filter(l=>!this.filter.item.val()||l.item===this.filter.item.val());
            if(this.filter.item.val()&&!lines.length)continue;
            const period=r.date.slice(0,n),qty=lines.reduce((a,b)=>a+b.qty,0);
            selected.push(r);units+=qty;tally(trend,period,r,qty);
            if(!groups.has(period))groups.set(period,new Map());
            for(const line of g==='item'&&lines.length?lines:[{qty}]){
                const key=(g==='item'?line.item:r[g])||'Unspecified';
                tally(groups.get(period),key,r,line.qty);tally(rank,key,r,line.qty);
            }
        }
        const cards=$('<div class="co-cards">').appendTo(body);
        for(const [title,count] of [['Orders',selected.length],['Units',units],['Customers',new Set(selected.map(r=>r.customer)).size],['Printed',selected.filter(r=>r.printing==='Printed').length],['Complete',selected.filter(r=>r.action==='Complete').length]]){
            $('<div>').append($('<span>').text(title),$('<strong>').text(count.toLocaleString())).appendTo(cards);
        }
        if(!selected.length){body.append('No orders match these filters.');return}
        const charts=$('<div class="co-chart">').appendTo(body);
        const sorted=[...trend].sort(([a],[b])=>b.localeCompare(a));
        for(const [title,data] of [['Orders by period',sorted.slice(0,10)],['Top groups by order count',[...rank].sort((a,b)=>b[1].orders.size-a[1].orders.size).slice(0,10)]]){
            const p=$('<section>').append($('<h4>').text(title)).appendTo(charts);
            const max=Math.max(...data.map(([,v])=>v.orders.size));
            for(const [key,v] of data)$('<button>').append($('<span>').text(key),$('<progress>').attr('max',max).val(v.orders.size),$('<b>').text(v.orders.size)).click(()=>this.detail(key,v)).appendTo(p);
        }
        const table=$('<table class="co-metrics">').appendTo($('<div class="co-table">').appendTo(body));
        const header=$('<tr>').appendTo(table);
        for(const text of ['Period',this.dimensions[g],'Orders','Units','Printed','Not printed','Complete','Payment due'])$('<th>').text(text).appendTo(header);
        for(const [period] of sorted)for(const [key,v] of groups.get(period)){
            const row=$('<tr>').appendTo(table),orders=[...v.orders.values()];
            $('<td>').text(period).appendTo(row);
            $('<button class="btn btn-link">').text(key).attr('data-tone',['status','printing','payment','action'].includes(g)?frappe.commerceTone(key):'plum').click(()=>this.detail(key,v)).appendTo($('<td>').appendTo(row));
            const printed=orders.filter(r=>r.printing==='Printed').length;
            for(const count of [orders.length,v.qty,printed,orders.length-printed,orders.filter(r=>r.action==='Complete').length,orders.filter(r=>['Record payment','Open Payment Entry'].includes(r.action)).length])$('<td>').text(count.toLocaleString()).appendTo(row);
        }
    }
    detail(key,v){
        const dlg=new frappe.ui.Dialog({title:frappe.utils.escape_html(key),fields:[{fieldtype:'HTML',fieldname:'orders'}]});
        for(const r of v.orders.values()){
            $('<p>').append(frappe.utils.get_form_link('Commerce Order',r.order,true),$('<span>').text(' · '+[r.date,r.customer,r.reference,r.tracking_number,r.action].filter(Boolean).join(' · '))).appendTo(dlg.fields_dict.orders.$wrapper);
        }
        dlg.show();
    }
};
