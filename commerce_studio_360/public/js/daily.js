frappe.CommerceDay = class {
    constructor(wrapper,route,title){
        const page=frappe.ui.make_app_page({parent:wrapper,title,single_column:true});
        page.set_secondary_action('Refresh',()=>this.load(),'refresh');
        this.root=$('<div class="co-ops co-day">').appendTo(page.main);
        $('<nav><a href="/desk/commerce-dashboard">Overview</a><a class="current">Daily calendar</a></nav>').insertBefore(this.root).wrap('<div class="co-ops"></div>');
        this.day=frappe.datetime.get_today();
    }
    async load(){
        const {message}=await frappe.call('commerce_studio_360.analysis.facts');
        this.rows=message;
        this.draw();
    }
    draw(){
        const root=this.root.empty();
        const [year,month,day]=this.day.split('-').map(Number);
        const date=new Date(year,month-1,day);
        const today=frappe.datetime.get_today();
        const first=new Date(year,month-1,1),last=new Date(year,month,0).getDate();
        const change=step=>{
            const d=new Date(year,month-1+step,1);
            this.day=frappe.datetime.obj_to_str(d);
            this.draw();
        };
        const grid=$('<div class="co-day-grid">').appendTo(root);
        const panel=$('<section class="co-month">').appendTo(grid);
        const top=$('<header>').appendTo(panel);
        const btn=(el,label,fn)=>$('<button type="button" class="btn btn-default btn-sm">').text(label).click(fn).appendTo(el);
        btn(top,'‹',()=>change(-1)).attr('aria-label','Previous month');
        $('<strong>').text(date.toLocaleDateString('en-GB',{month:'long',year:'numeric'})).appendTo(top);
        btn(top,'›',()=>change(1)).attr('aria-label','Next month');
        const days=$('<div class="co-days">').appendTo(panel);
        for(const name of ['Mo','Tu','We','Th','Fr','Sa','Su'])$('<small>').text(name).appendTo(days);
        for(let i=0;i<(first.getDay()+6)%7;i++)days.append('<span></span>');
        const totals=new Map();
        for(const row of this.rows)totals.set(row.date,(totals.get(row.date)||0)+1);
        for(let i=1;i<=last;i++){
            const key=this.day.slice(0,8)+String(i).padStart(2,'0');
            const count=totals.get(key)||0;
            const label=key+' · '+count+' orders';
            $('<button>').text(i).attr({'aria-label':label,'title':label,'aria-pressed':key===this.day?'true':'false'})
                .toggleClass('today',key===today).toggleClass('has-orders',!!count)
                .click(()=>{this.day=key;this.draw()}).appendTo(days);
        }
        btn(panel,'Today',()=>{this.day=today;this.draw()});
        panel.append('<p><i></i> Orders on this date</p>');
        const main=$('<section class="co-day-summary">').appendTo(grid);
        $('<h3>').text(date.toLocaleDateString('en-GB',{weekday:'long',day:'numeric',month:'long',year:'numeric'})).appendTo(main);
        main.append('<p class="text-muted">Current status by order date. Missing dates use the upload date.</p>');
        const rows=this.rows.filter(r=>r.date===this.day);
        const cards=$('<div class="co-cards">').appendTo(main);
        const units=rows.reduce((s,r)=>s+r.lines.reduce((n,i)=>n+i.qty,0),0);
        for(const [label,count] of [['Orders',rows.length],['Units',units],['Not printed',rows.filter(r=>r.printing==='Not printed').length],['Complete',rows.filter(r=>r.action==='Complete').length]]){
            $('<div>').append($('<span>').text(label),$('<strong>').text(count)).appendTo(cards);
        }
        if(!rows.length){main.append('<div class="co-empty">No orders for this day. Choose another date on the calendar.</div>');return}
        const table=$('<table>').appendTo($('<div class="co-table">').appendTo(main));
        const header=$('<tr>').appendTo(table);
        for(const label of ['Order','Customer','Status','Printing','Payment','Next action'])$('<th>').text(label).appendTo(header);
        for(const r of rows){
            const tr=$('<tr>').appendTo(table);
            $('<td>').append(frappe.utils.get_form_link('Commerce Order',r.order,true)).appendTo(tr);
            $('<td>').text(r.customer).appendTo(tr);
            for(const status of [r.status,r.printing,r.payment])$('<td>').append(frappe.commerceBadge(status)).appendTo(tr);
            btn($('<td>').appendTo(tr),r.action,()=>{frappe.commerce_filter=r.order;frappe.set_route('commerce-board')}).addClass('co-action').attr('data-tone',frappe.commerceTone(r.action));
        }
    }
};
