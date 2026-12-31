const C360_API = "commerce_studio_360.api";
const C360_JOB_API = "commerce_studio_360.jobs";
const C360_FIELDS = ["customer", "external_order_id", "marketplace", "company", "warehouse", "recipient_name", "shipping_address", "city", "postcode", "country", "tracking_number", "carrier", "shipping_service", "package_id", "fulfillment_reference", "order_date"];

frappe.pages["commerce-import-center"].on_page_load = function (wrapper) {
    const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Commerce Import Center"), single_column: true });
    if (frappe.user_roles.some(role=>['System Manager','Sales Manager'].includes(role))) {
        page.add_inner_button(__('Batch report'),()=>window.open('/commerce-batch-report?staff=1','_blank','noopener'));
    }
    wrapper.c360 = new CommerceImportCenter(page);
};

class CommerceImportCenter {
    constructor(page) {
        this.page = page;
        this.files = [];
        this.active = -1;
        this.preview = null;
        this.mapping = {};
        this.defaults = {};
        this.corrections = {};
        this.orderIndex = 0;
        this.pageNumber = 1;
        this.$root = $(this.template()).appendTo(page.main);
        this.bind();
        this.ready = Promise.all([this.loadContext(),frappe.require("/assets/commerce_studio_360/js/pdf_transfer.js")]);
    }
    esc(value) { return frappe.utils.escape_html(String(value ?? "")); }
    template() {
        return `<div class="c360-root">
            <div class="c360-navlinks"><a href="/desk/commerce-dashboard">Dashboard</a><b>Import</b><a href="/desk/commerce-item-review">Staged item comparison</a><a href="/desk/commerce-daily">Daily status</a><a href="/desk/commerce-board">Order board</a><a href="/desk/commerce-orders">Order processing</a><a href="/desk/commerce-status">Status report</a></div><div class="c360-hero"><div><div class="c360-eyebrow">COMMERCE STUDIO 360</div><h2>Import orders</h2><p>Choose a customer, upload documents and check the extracted items.</p></div><div class="c360-hero-actions"><button class="btn btn-primary c360-upload">Upload files</button><button class="btn btn-default c360-email" hidden>From email</button><input class="c360-file-input" type="file" multiple accept=".pdf,.csv,.xlsx,.zip" hidden><button class="btn btn-default c360-compare">Compare all items</button><button class="btn btn-default c360-background" disabled>Process in background</button><button class="btn btn-default c360-stage" disabled>Send to review</button></div></div>
            <div class="c360-context"><div><label>ERPNext Customer</label><div class="c360-link" data-field="customer"></div><small hidden class="c360-customer-defaults">Choose the customer who sent this order. Marketplace is read from the document.</small></div><label>Saved column template <select class="form-control c360-template"><option value="">Automatic columns</option></select></label><a class="btn btn-default" href="/desk/commerce-import-template">Manage templates</a><button class="btn btn-default c360-context-refresh">Refresh preview</button></div>
            <div class="c360-status" aria-live="polite">Choose a PDF, CSV or XLSX file to begin.</div>
            <div class="c360-job" hidden><span class="c360-job-status"></span><progress class="c360-job-progress" max="100" value="0"></progress><button class="btn btn-default c360-cancel-job">Cancel job</button></div>
            <div class="c360-layout"><aside class="c360-source"><h3>Sources</h3><div class="c360-files"></div><div class="c360-mapping"></div><div class="c360-preview"><div class="c360-empty">The original document appears here.</div></div><div class="c360-pages"></div><div class="c360-codes"></div></aside><section class="c360-review"><div class="c360-review-header"><div><div class="c360-eyebrow">EXTRACTION REVIEW</div><h3>Order details</h3><div class="c360-selected-recipient"></div></div><div class="c360-count"></div></div><div class="c360-orders"></div><div class="c360-details"></div><div class="c360-nav"><button class="btn btn-default c360-prev">Previous order</button><button class="btn btn-default c360-next">Next order</button></div></section></div>
        </div>`;
    }
    fileDefaults() {
        const source=this.files[this.active];
        return source?.email_file ? {...this.defaults,email_file:source.email_file} : this.defaults;
    }
    bind() {
        if(['System Manager','Sales Manager'].some(role=>frappe.user.has_role(role))){
            this.$root.find('.c360-email').prop('hidden',false).on('click',async()=>{
                await this.ready;
                await frappe.require('/assets/commerce_studio_360/js/mail_intake.js');
                frappe.commerceMailbox(this);
            });
        }
        this.$root.find(".c360-upload").on("click", () => this.$root.find(".c360-file-input").trigger("click"));
        this.$root.find(".c360-file-input").on("change", e => this.uploadFiles([...e.target.files]));
        this.$root.find(".c360-compare").on("click",()=>this.compareItems());
        this.$root.find(".c360-stage").on("click", () => this.stage());
        this.$root.find(".c360-background").on("click", () => this.startBackground());
        this.$root.find(".c360-cancel-job").on("click", () => this.cancelBackground());
        this.$root.find(".c360-context-refresh").on("click", () => this.refreshContextPreview());
        this.$root.find(".c360-prev").on("click", () => this.selectOrder(this.orderIndex - 1));
        this.$root.find(".c360-next").on("click", () => this.selectOrder(this.orderIndex + 1));
        this.$root.on("click", ".c360-file", e => this.selectFile(Number(e.currentTarget.dataset.index)));
        this.$root.on("click", ".c360-order", e => this.selectOrder(Number(e.currentTarget.dataset.index)));
        this.$root.on("click", ".c360-page", e => this.selectPage(Number(e.currentTarget.dataset.page)));
        this.$root.on("change", ".c360-field", e => this.setCorrection(e.currentTarget));
        this.$root.on("change", ".c360-item-field", e => this.setItemCorrection(e.currentTarget));
        this.$root.on("click", ".c360-suggest", e => this.suggestItem(Number(e.currentTarget.dataset.index)));
        this.$root.on("click", ".c360-add-item", () => this.addItemRow());
        this.$root.on("click", ".c360-remove-item", e => this.removeItemRow(Number(e.currentTarget.dataset.index)));
        this.$root.on("click", ".c360-choose-suggestion", e => this.chooseSuggestion(e.currentTarget));
        this.$root.on("change", ".c360-map-field", e => { this.mapping[e.currentTarget.dataset.field] = e.currentTarget.value; });
        this.$root.on("click", ".c360-reanalyze", () => this.analyze());
        this.$root.on("change", ".c360-template", async e => {
            if (!e.currentTarget.value) return;
            try {
                const saved = await this.call("template_mapping", { template: e.currentTarget.value });
                this.mapping = saved.mapping || {};
                this.defaults = { ...this.defaults, marketplace: saved.defaults.marketplace || this.defaults.marketplace };
                this.setContextValues(this.defaults);
                this.renderMapping(this.headers || []);
                await this.analyze();
            } catch (error) { this.status(String(error), true); }
        });
        this.$root.on("dragover", ".c360-source", e => { e.preventDefault(); this.$root.addClass("c360-dragging"); });
        this.$root.on("dragleave", ".c360-source", () => this.$root.removeClass("c360-dragging"));
        this.$root.on("drop", ".c360-source", e => {
            e.preventDefault(); this.$root.removeClass("c360-dragging");
            this.uploadFiles([...e.originalEvent.dataTransfer.files]);
        });
    }
    status(message, error = false) {
        this.$root.find(".c360-status").text(message).toggleClass("c360-error", error);
    }
    async call(method, args) {
        return (await frappe.call({ method: `${C360_API}.${method}`, args })).message;
    }
    async loadContext() {
        try {
            this.context = await this.call('import_context', {});
            this.contextControls = {};
            const control = frappe.ui.form.make_control({ parent: this.$root.find('.c360-link[data-field="customer"]'),
                df: { fieldtype: 'Link', options: 'Customer', fieldname: 'c360_customer', placeholder: __('Select Customer'),
                    get_query: () => ({ filters: { disabled: 0 } }),
                    onchange: () => this.contextChanged('customer', control.get_value()) }, render_input: true });
            control.refresh(); this.contextControls.customer = control;
            this.setContextValues(this.defaults);
        } catch (_) { /* Older site schema remains usable until approved migration. */ }
    }
    setContextValues(values) {
        this.settingContext = true;
        try { if (this.contextControls?.customer && values.customer !== undefined) this.contextControls.customer.set_value(values.customer || ''); }
        finally { this.settingContext = false; }
    }
    async contextChanged(field, value) {
        if (this.settingContext) return;
        value = value || '';
        if ((this.defaults[field] || '') === value) return;
        if(this.files.some(f=>f.email_file&&f.customer!==value)){
            this.files=this.files.filter(f=>!f.email_file);
            this.active=-1;this.renderFiles();
            this.$root.find('.c360-preview,.c360-pages,.c360-codes,.c360-mapping').empty();
            this.$root.find('.c360-background').prop('disabled',true);
        }
        this.defaults.customer = value;
        this.preview = null;
        this.corrections = {};
        this.$root.find('.c360-stage').prop('disabled',true);
        this.$root.find('.c360-orders,.c360-details,.c360-selected-recipient').empty();

        delete this.defaults.company;
        delete this.defaults.warehouse;
        delete this.defaults.store;
        delete this.defaults.marketplace;
        if (value) {
            try {
                const resolved = await this.call('customer_order_defaults', { customer: value });
                if (this.defaults.customer !== value) return;
                this.defaults = { ...this.defaults, ...resolved };
                this.$root.find('.c360-customer-defaults').text(`Orders will be linked to ${value}. Company and warehouse defaults are loaded from this Customer's setup; marketplace is detected from each document.`);
                if (this.files[this.active] && !this.files[this.active].name.toLowerCase().endsWith('.zip')) await this.analyze();
            } catch (error) { this.status(String(error), true); }
        }

    }
    orderCustomer(order) {
        return order?.customer || this.defaults.customer || '';
    }
    refreshContextPreview() {
        if (!this.preview) return;
        if (Object.keys(this.corrections).length) {
            frappe.confirm(__('Refresh extraction and discard the current unsaved corrections?'), () => this.analyze());
            return;
        }
        this.analyze();
    }
    async jobCall(method, args) {
        return (await frappe.call({ method: `${C360_JOB_API}.${method}`, args })).message;
    }
    async loadRecent() {
        try {
            const recent = await this.call("recent_batches", {});
            this.files = recent.map(row => ({ name: row.name, url: row.url, batch: row.batch }));
            this.renderFiles();
            if (this.files.length) await this.selectFile(0);
        } catch (error) { this.status(String(error), true); }
    }
    async uploadFiles(files) {
        if (!this.defaults.customer) return this.status('Select the Customer before uploading.',true);
        for (const file of files) {
            if (!/\.(pdf|csv|xlsx|zip)$/i.test(file.name)) { this.status(`Unsupported file: ${file.name}`, true); continue; }
            const body = new FormData(); body.append("file", file); body.append("is_private", "1");
            this.status(`Uploading ${file.name} privately…`);
            try {
                await this.ready;
                let data;
                if (/\.pdf$/i.test(file.name) && file.size>CommercePDF.chunkSize) {
                    data={message:await CommercePDF.upload(file,0,msg=>this.status(msg))};
                } else {
                const response = await fetch("/api/method/upload_file", { method: "POST", body, credentials: "same-origin", headers: { "X-Frappe-CSRF-Token": frappe.csrf_token } });
                data = await response.json();
                if (!response.ok || !data.message?.file_url) throw new Error(data._server_messages || data.exc || "Upload failed");
                }
                const batch=await frappe.xcall('commerce_studio_360.upload_batch.desk',{file_url:data.message.file_url,customer:this.defaults.customer});
                this.files.push({ name: file.name, url: data.message.file_url, batch });
                this.renderFiles();
                await this.selectFile(this.files.length - 1);
            } catch (error) { this.status(String(error), true); }
        }
        this.$root.find(".c360-file-input").val("");
    }
    renderFiles() {
        this.$root.find(".c360-files").html(this.files.map((file, index) => `<button class="c360-file ${index === this.active ? "active" : ""}" data-index="${index}" title="${this.esc(file.name)}">${this.esc(file.batch || file.name)}</button>`).join(""));
    }
    async selectFile(index) {
        const file=this.files[index];
        this.$root.find('.c360-current-upload').remove();
        if(file.batch){
            $('<div class="c360-current-upload"></div>').append(
                $('<a>').attr('href','/desk/commerce-import-batch/'+encodeURIComponent(file.batch)).text(file.batch),
                document.createTextNode(' · '+file.name+' · '),
                $('<a>').attr('href','/commerce-batch-report?staff=1&batch='+encodeURIComponent(file.batch)).text('Batch report'),
                $('<div class="text-muted">Uploaded → Check extracted items → Stage reviewed orders → Verify each order → Approve → Draft</div>')
            ).insertAfter(this.$root.find('.c360-files'));
        }
        this.active = index; this.preview = null; this.corrections = {}; this.orderIndex = 0; this.mapping = {};
        this.renderFiles(); this.$root.find(".c360-stage").prop("disabled", true);
        this.$root.find(".c360-background").prop("disabled", true);
        try {
            const columns = await this.call("get_columns", { file_url: this.files[index].url });
            this.mapping = columns.suggested_mapping || {};
            this.headers = columns.headers || [];
            this.renderMapping(columns.headers || []);
            try {
                const templates = await this.call("import_templates", { source_type: columns.source_type });
                this.$root.find('.c360-template').html('<option value="">Automatic columns</option>' + templates.map(row => `<option value="${this.esc(row.name)}">${this.esc(row.template_name)}</option>`).join(''));
                this.$root.find(".c360-background").prop("disabled", false);
            } catch (_) {
                this.$root.find('.c360-template').html('<option value="">Templates pending site activation</option>');
            }
            if (columns.source_type === 'ZIP') {
                this.$root.find('.c360-preview').html('<div class="c360-tabular-note">ZIP archives are processed in the background. Each contained order stays separate.</div>');
                this.$root.find('.c360-pages,.c360-codes,.c360-orders,.c360-details').empty();
                this.status('ZIP source ready for background processing.');
            } else await this.analyze();
        } catch (error) { this.status(String(error), true); }
    }
    renderMapping(headers) {
        if (!headers.length) { this.$root.find(".c360-mapping").empty(); return; }
        const fields = ["external_order_id", "external_sku", "seller_sku", "contribution_sku", "attributes", "barcode", "marketplace_product_id", "platform_variant_id", "product_name", "qty", "recipient_name", "shipping_address", "postcode", "tracking_number", "marketplace"];
        this.$root.find(".c360-mapping").html(`<h4>Column mapping</h4><div class="c360-map-grid">${fields.map(field => `<label>${this.esc(field.replaceAll("_", " "))}<select class="form-control c360-map-field" data-field="${field}"><option value="">—</option>${headers.map(header => `<option value="${this.esc(header)}" ${this.mapping[field] === header ? "selected" : ""}>${this.esc(header)}</option>`).join("")}</select></label>`).join("")}</div><button class="btn btn-default c360-reanalyze">Apply mapping</button>`);
    }
    async analyze() {
        if (!this.defaults.customer) return this.status('Choose a Customer first.', true);
        const file = this.files[this.active]; if (!file) return;
        this.status(`Extracting ${file.name} locally…`);
        try {
            const customer = this.defaults.customer;
            if (/\.pdf$/i.test(file.url)) {
                await frappe.require("/assets/commerce_studio_360/js/pdf_transfer.js");
                await CommercePDF.prepare(file.url,0,msg=>{if(file===this.files[this.active])this.status(msg)});
            }
            const preview = /\.pdf$/i.test(file.url) ? await CommercePDF.review({action:"extract",file_url:file.url,defaults:JSON.stringify(this.fileDefaults())}) : await this.call("analyze_file", { file_url: file.url, mapping: JSON.stringify(this.mapping), defaults: JSON.stringify(this.fileDefaults()) });
            if (customer !== this.defaults.customer || file !== this.files[this.active]) return;
            this.preview = preview;
            this.corrections = {}; this.orderIndex = 0; this.pageNumber = 1;
            this.renderPreview(); this.selectOrder(0);
            this.$root.find(".c360-stage").prop("disabled", !(this.preview.orders || []).length);
            this.status(`${this.preview.orders.length} separate order or fulfillment reference(s) found. Review and correct before staging.`);
        } catch (error) { this.status(String(error), true); }
    }
    renderPreview() {
        const file = this.files[this.active];
        if (this.preview.source_type === "PDF") {
            this.$root.find(".c360-preview").html(`<iframe title="Original PDF" src="${this.esc(file.url)}#page=1" loading="lazy"></iframe>`);
            this.$root.find(".c360-pages").html((this.preview.pages || []).map(page => `<button class="c360-page" data-page="${page.page}">Page ${page.page} · ${this.esc(page.kind)}</button>`).join(""));
            this.$root.find(".c360-codes").html(`<h4>Decoded barcodes</h4>${(this.preview.pages || []).flatMap(page => page.barcodes.map(code => `<div class="c360-code">Page ${page.page} · ${this.esc(code.format)}: ${this.esc(code.value).slice(0, 100)}</div>`)).join("") || '<span class="text-muted">None detected</span>'}`);
        } else {
            this.$root.find(".c360-preview").html(`<div class="c360-tabular-note">${this.preview.row_count} data row(s) · ${this.preview.headers.length} columns. Select an order on the right to review its values.</div>`);
            this.$root.find(".c360-pages,.c360-codes").empty();
        }
        this.$root.find(".c360-count").text(`${this.preview.orders.length} records`);
        this.$root.find(".c360-orders").html(this.preview.orders.map((order, index) => `<button class="c360-order" data-index="${index}"><strong>${this.esc(order.external_order_id || order.fulfillment_reference || order.tracking_number || `Unidentified #${index + 1}`)}</strong><span class="c360-order-recipient">PDF recipient: ${this.esc(order.recipient_name || "not detected")}</span><span>ERPNext Customer: ${this.esc(this.orderCustomer(order) || "select Customer above")}</span><span>${this.esc(order.marketplace || "Marketplace unknown")} · ${order.items.length} item row(s)</span></button>`).join(""));
    }
    async compareItems(){
        if(!this.preview?.orders?.length)return this.status('Extract a file first.',true);
        const entries=[];
        this.preview.orders.forEach((order,index)=>{
            const change=this.corrections[String(index)]||{};
            (change.items||order.items).forEach((item,pos)=>entries.push({index,pos,item,order,change}));
        });
        const dlg=new frappe.ui.Dialog({title:'Compare imported products with ERPNext',size:'extra-large',
            fields:[{fieldtype:'HTML',fieldname:'comparison'}]});
        const panel=dlg.fields_dict.comparison.$wrapper;
        const controls=$('<div class="cc-controls">').appendTo(panel);
        const search=$('<input type="search" class="form-control" placeholder="Find tracking, order, SKU, product or variant">').appendTo(controls);
        const missing=$('<label><input type="checkbox"> Missing only</label>').appendTo(controls).find('input');
        const count=$('<b>').appendTo(controls);
        const body=$('<div class="cc-scroll"><table><thead><tr><th>Order / page</th><th>Imported product & variant</th><th>Source SKU / barcode</th><th>Qty</th><th>ERPNext Item</th><th>Action</th></tr></thead><tbody></tbody></table></div>').appendTo(panel).find('tbody');
        $('<p class="text-muted">Use Select or Correct to edit the row beside its source page. Changes are saved when you send this file to review.</p>').appendTo(panel);
        dlg.show();
        const codes=[...new Set(entries.map(e=>e.item.item_code).filter(Boolean))];
        const items={};
        for(let i=0;i<codes.length;i+=500)Object.assign(items,(await frappe.call('commerce_studio_360.item_review.details',{codes:JSON.stringify(codes.slice(i,i+500))})).message);
        const render=()=>{
            body.empty();
            const q=search.val().toLowerCase().trim();
            let n=0,units=0;
            for(const {index,pos,item,order,change} of entries){
                const ref=change.external_order_id||order.external_order_id||order.fulfillment_reference||'#'+(index+1);
                const erp=items[item.item_code];
                if(missing.prop('checked')&&item.item_code)continue;
                if(q&&!JSON.stringify([ref,item,erp,order.pages,order.tracking_number]).toLowerCase().includes(q))continue;
                n++;units+=Number(item.qty||0);
                const tr=$('<tr>').appendTo(body);
                const cell=(main,sub)=>$('<td>').append($('<b>').text(main||'—'),$('<small>').text(sub||'')).appendTo(tr);
                cell(ref,[order.tracking_number,(order.pages||order.source_rows||[]).join(', ')].filter(Boolean).join(' · '));
                cell(item.product_name,item.variant);
                cell(item.external_sku,[item.seller_sku,item.barcode,item.contribution_sku&&'Contribution SKU: '+item.contribution_sku,item.attributes&&'Attributes: '+item.attributes].filter(Boolean).join(' · '));
                cell(item.qty);
                cell(item.item_code||'Missing',[erp?.item_name,erp?.item_group,erp?.stock_uom,...(erp?.barcodes||[]).map(b=>([item.barcode,item.external_sku,item.seller_sku,item.contribution_sku,item.attributes,item.variant,item.product_name].includes(b)?'Matched barcode: ':'ERP barcode: ')+b)].filter(Boolean).join(' · '));
                $('<button class="btn btn-sm btn-default">').text(item.item_code?'Correct':'Select').appendTo($('<td>').appendTo(tr)).click(()=>{
                    dlg.hide();this.selectOrder(index);
                    const field=this.$root.find('.c360-item-link').eq(pos);
                    field[0]?.scrollIntoView({block:'center'});
                    field.find('input').first().trigger('focus');
                });
            }
            count.text(n+' rows · '+units+' units');
        };
        controls.on('input',render);render();
    }
    selectPage(page) {
        this.pageNumber = page;
        const frame = this.$root.find(".c360-preview iframe")[0];
        if (frame) frame.src = `${this.files[this.active].url}#page=${page}`;
        this.$root.find(".c360-page").removeClass("active").filter(`[data-page="${page}"]`).addClass("active");
    }
    selectOrder(index) {
        if (!this.preview?.orders?.length) return;
        this.orderIndex = Math.max(0, Math.min(index, this.preview.orders.length - 1));
        const order = this.preview.orders[this.orderIndex];
        const change = this.corrections[String(this.orderIndex)] || {};
        const current = { ...order, ...change };
        current.customer = change.customer || this.defaults.customer || current.customer || this.orderCustomer(current);
        this.reviewItems = change.items || order.items;
        this.$root.find(".c360-order").removeClass("active").filter(`[data-index="${this.orderIndex}"]`).addClass("active");
        this.$root.find(".c360-selected-recipient").text(`PDF recipient: ${order.recipient_name || 'not detected'} · ERPNext Customer: ${order.customer || this.defaults.customer || 'select Customer above'}`);
        this.$root.find(".c360-details").html(`${(order.errors||[]).map(msg=>`<div class="c360-review-note warn">${this.esc(msg)}</div>`).join("")}<div class="c360-review-note ${order.needs_identity_review ? "warn" : ""}">${order.needs_identity_review ? "External Order ID is optional for staging. If unavailable, leave it blank and keep this order in review. Verify it only against the marketplace order page or a source document that clearly identifies the order; tracking and package numbers are not order IDs." : "External order reference detected. Confirm it against the source before marking it verified."} ${order.pages ? `Source pages: ${order.pages.join(", ")}.` : ""} Staging does not create a Sales Order. PDF recipient is separate from the ERPNext reseller Customer.</div><div class="c360-fields">${C360_FIELDS.map(field => field === 'customer' ? `<label>ERPNext Customer<div class="c360-customer-link"></div></label>` : field==="shipping_address" ? `<label>Shipping address<textarea rows="4" class="form-control c360-field" data-field="shipping_address">${this.esc(current[field])}</textarea></label>` : `<label>${this.esc(field.replaceAll("_", " "))}<input class="form-control c360-field" data-field="${field}" value="${this.esc(current[field])}"></label>`).join("")}</div><h4>Product rows</h4><div class="c360-items">${this.reviewItems.map((item, i) => `<div class="c360-item"><div class="c360-item-title">Item ${i + 1}</div>${["product_name", "external_sku", "seller_sku", "contribution_sku", "attributes", "barcode", "marketplace_product_id", "platform_variant_id", "variant", "qty", "marketplace_retail_price"].map(field => `<label>${this.esc(field === 'marketplace_retail_price' ? 'Marketplace retail price (source)' : field === 'barcode' ? 'Product Barcode' : field.replaceAll("_", " "))}<input class="form-control c360-item-field" data-index="${i}" data-field="${field}" value="${this.esc(item[field])}"></label>`).join("")}<label>ERPNext Item<div class="c360-item-link" data-index="${i}"></div>${item.item_code_match_reason ? `<small class="c360-match-note">${this.esc(item.item_code_match_reason)}</small>` : ""}</label><button class="btn btn-default c360-suggest" data-index="${i}">Suggest ERPNext Item</button><button class="btn btn-default c360-remove-item" data-index="${i}">Remove item row</button><div class="c360-suggestions" data-index="${i}"></div></div>`).join("")}<button class="btn btn-default c360-add-item">Add item row</button></div>`);
        const trace=['destination_address','decoded_address','return_address','label_date','weight_kg','reference_1','reference_2','consignment_number','package_count','service_code','routing_details','delivery_options','transit_by','buyer_id','buyer_nickname','created_time'].filter(k=>order[k]);
        if(trace.length){
            const details=$('<details class="c360-review-note"><summary>Courier and destination details</summary></details>').prependTo(this.$root.find('.c360-details'));
            for(const k of trace) $('<div>').css('white-space','pre-line').text(k.replaceAll('_',' ')+': '+order[k]).appendTo(details);
        }
        const customerControl = frappe.ui.form.make_control({ parent: this.$root.find('.c360-customer-link'),
            df: { fieldtype: 'Link', options: 'Customer', fieldname: 'c360_order_customer', read_only: true,
                placeholder: __('Select Customer above'),
                onchange: () => this.setCorrection({ dataset: { field: 'customer' }, value: customerControl.get_value() }) }, render_input: true });
        customerControl.refresh();
        if (current.customer) customerControl.set_value(current.customer);
        this.$root.find('.c360-item').each((i,el)=>{
            const box=$(el),labels=box.children('label');
            const source=$('<div class="cc-inputs"><b>Imported product</b></div>').appendTo(box);
            labels.filter((_,e)=>!$(e).find('.c360-item-link').length).appendTo(source);
            const side=$('<div class="cc-erp"><b>ERPNext match</b></div>').appendTo(box);
            labels.filter((_,e)=>$(e).find('.c360-item-link').length).appendTo(side);
            $('<div class="cc-info">').appendTo(side);
            box.find('.c360-suggest,.c360-suggestions,.c360-remove-item').appendTo(side);
            const original=order.items[i];
            if(original)$('<p>').text([original.product_name,original.variant].filter(Boolean).join(' · ')).insertAfter(source.children('b'));
        });
        this.itemControls = {};
        this.reviewItems.forEach((item, i) => {
            const control = frappe.ui.form.make_control({ parent: this.$root.find(`.c360-item-link[data-index="${i}"]`),
                df: { fieldtype: 'Link', options: 'Item', fieldname: `c360_item_${i}`, placeholder: __('Select ERPNext Item'),
                    get_query: () => ({ filters: { disabled: 0, has_variants:0, is_sales_item:1 } }),
                    onchange: () => { const input = { dataset: { index: String(i), field: 'item_code' }, value: control.get_value() }; this.setItemCorrection(input); this.showERP(i,control.get_value()); } }, render_input: true });
            control.refresh();
            const selected = change.items?.[i]?.item_code ?? item.item_code;
            if (selected) control.set_value(selected);
            this.showERP(i,selected);
            this.itemControls[i] = control;
        });
        this.$root.find(".c360-prev").prop("disabled", this.orderIndex === 0);
        this.$root.find(".c360-next").prop("disabled", this.orderIndex === this.preview.orders.length - 1);
        if (order.pages?.length) this.selectPage(order.pages[0]);
    }
    async showERP(index,code){
        const node=this.$root.find('.cc-info').eq(index);
        node.empty().text(code?'Looking up item…':'No match yet · choose an ERPNext Item');
        if(!code){node.removeData('code');return;}
        node.data('code',code);
        const item=(await frappe.call('commerce_studio_360.item_review.details',{codes:JSON.stringify([code])})).message[code];
        if(node.data('code')!==code)return;
        node.text(item?[item.item_name,item.item_group,item.stock_uom].join(' · '):'Check this item code');
    }
    setCorrection(input) {
        const index = String(this.orderIndex); this.corrections[index] ||= {};
        this.corrections[index][input.dataset.field] = input.value;
    }
    async setItemCorrection(input) {
        const index = String(this.orderIndex); this.corrections[index] ||= {};
        this.corrections[index].items ||= this.preview.orders[this.orderIndex].items.map(item => ({ ...item }));
        const position = Number(input.dataset.index);
        const item = this.corrections[index].items[position];
        item[input.dataset.field] = input.value;
        if (!['external_sku','seller_sku','contribution_sku','attributes','barcode','product_name','variant','marketplace_product_id','platform_variant_id'].includes(input.dataset.field)) return;
        const control = this.itemControls[position];
        const version = JSON.stringify(item);
        const {message} = await frappe.call('commerce_studio_360.matching.match',{
            customer:this.defaults.customer, marketplace:this.corrections[index].marketplace || this.preview.orders[this.orderIndex].marketplace,
            item:version
        });
        if (control!==this.itemControls[position] || version!==JSON.stringify(item)) return;
        item.item_code=message||'';
        await control.set_value(item.item_code);
        this.status(message ? 'Matched ERPNext Item · '+message : 'No unique product match. Choose the ERPNext Item.',!message);
    }
    addItemRow() {
        const index = String(this.orderIndex); this.corrections[index] ||= {};
        this.corrections[index].items ||= this.preview.orders[this.orderIndex].items.map(item => ({ ...item }));
        this.corrections[index].items.push({ product_name: '', external_sku: '', seller_sku: '', barcode: '', marketplace_product_id: '', platform_variant_id: '', variant: '', qty: 1, marketplace_retail_price: null, item_code: '' });
        this.renderPreview(); this.selectOrder(this.orderIndex);
    }
    removeItemRow(itemIndex) {
        const index = String(this.orderIndex); this.corrections[index] ||= {};
        this.corrections[index].items ||= this.preview.orders[this.orderIndex].items.map(item => ({ ...item }));
        this.corrections[index].items.splice(itemIndex, 1);
        this.renderPreview(); this.selectOrder(this.orderIndex);
    }
    async suggestItem(index) {
        const order = this.preview.orders[this.orderIndex];
        const customer = this.corrections[String(this.orderIndex)]?.customer || order.customer || this.defaults.customer;
        if (!customer) { this.status('Select the ERPNext reseller Customer before requesting Item suggestions.', true); return; }
        const item = this.reviewItems[index];
        const changes = this.corrections[String(this.orderIndex)]?.items?.[index] || {};
        try {
            const matches = await this.call('suggest_items', { customer, marketplace: this.corrections[String(this.orderIndex)]?.marketplace || order.marketplace || this.defaults.marketplace, external_sku: changes.external_sku ?? item.external_sku, seller_sku: changes.seller_sku ?? item.seller_sku, contribution_sku: changes.contribution_sku ?? item.contribution_sku, attributes: changes.attributes ?? item.attributes, barcode: changes.barcode ?? item.barcode, marketplace_product_id: changes.marketplace_product_id ?? item.marketplace_product_id, platform_variant_id: changes.platform_variant_id ?? item.platform_variant_id, product_name: changes.product_name ?? item.product_name });
            this.$root.find(`.c360-suggestions[data-index="${index}"]`).html(matches.length ? matches.map(match => `<button class="btn btn-default c360-choose-suggestion" data-index="${index}" data-code="${this.esc(match.item_code)}">${this.esc(match.item_code)} · ${this.esc(match.reason)} (${match.score})</button>`).join('') : 'No suggestions. Map the SKU manually.');
        } catch (error) { this.status(String(error), true); }
    }
    chooseSuggestion(button) {
        const index = Number(button.dataset.index);
        this.itemControls[index]?.set_value(button.dataset.code);
        this.status('Suggested Item selected for review. It is not an approved SKU mapping.');
    }
    async stage() {
        if (!this.preview) return;
        if (!this.defaults.customer) { this.status('Select the ERPNext Customer at the top before staging this file.', true); return; }
        this.$root.find(".c360-stage").prop("disabled", true);
        this.status("Saving review records only. No Sales Orders will be created…");
        try {
            const result = this.preview.source_type==="PDF" ? await CommercePDF.review({action:"submit",file_url:this.files[this.active].url,defaults:JSON.stringify(this.fileDefaults()),corrections:JSON.stringify(this.corrections)}) : await this.call("stage_file", { file_url: this.files[this.active].url, mapping: JSON.stringify(this.mapping), defaults: JSON.stringify(this.fileDefaults()), corrections: JSON.stringify(this.corrections) });

            const link = `<a href="/commerce-batch-report?staff=1&batch=${encodeURIComponent(result.batch)}">Batch report</a> · <a href="/desk/commerce-item-review?batch=${encodeURIComponent(result.batch)}">Compare staged items</a> · <a href="/desk/commerce-import-batch/${encodeURIComponent(result.batch)}">Open batch ${this.esc(result.batch)}</a>`;
            const message = result.already_staged ? "This exact file was already staged." : `${result.created.length} staged, ${result.duplicates.length} duplicate(s).`;
            this.$root.find(".c360-status").html(`${message} ${link}. Linked to Customer ${this.esc(this.defaults.customer)}. <a href="/desk/commerce-orders">Review orders →</a>`);
        } catch (error) { this.status(String(error), true); this.$root.find(".c360-stage").prop("disabled", false); }
    }
    async startBackground() {
        if (!this.defaults.customer) return this.status('Choose a Customer first.', true);
        const file = this.files[this.active]; if (!file) return;
        this.$root.find('.c360-background').prop('disabled', true);
        try {
            const response = await this.jobCall('start_import', { file_url: file.url, mapping: JSON.stringify(this.mapping), defaults: JSON.stringify(this.fileDefaults()) });
            this.jobName = response.job;
            this.$root.find('.c360-job').prop('hidden', false);
            this.status('Import queued. Staged orders will remain review-only.');
            await this.pollBackground();
        } catch (error) { this.status(String(error), true); this.$root.find('.c360-background').prop('disabled', false); }
    }
    async pollBackground() {
        if (!this.jobName) return;
        try {
            const job = await this.jobCall('job_status', { name: this.jobName });
            this.$root.find('.c360-job-status').text(`${job.status}: ${job.processed_pages || 0}/${job.total_pages || '?'} pages · ${job.detected_orders || 0} orders`);
            this.$root.find('.c360-job-progress').val(job.total_pages ? Math.round(100 * job.processed_pages / job.total_pages) : 0);
            const active = ['Queued', 'Processing', 'Validating'].includes(job.status);
            this.$root.find('.c360-cancel-job').prop('disabled', !active);
            if (active) this.jobTimer = setTimeout(() => this.pollBackground(), 2000);
            else {
                this.jobName = null;
                if (job.batch) this.$root.find('.c360-job-status').append($('<a>').attr('href', `/desk/commerce-import-batch/${encodeURIComponent(job.batch)}`).text(' · Open staged batch'));
                if (job.error_summary) this.status(job.error_summary, true);
            }
        } catch (error) { this.status(String(error), true); }
    }
    async cancelBackground() {
        if (!this.jobName) return;
        try { await this.jobCall('cancel_import', { name: this.jobName }); this.status('Cancellation requested.'); }
        catch (error) { this.status(String(error), true); }
    }
}

frappe.pages['commerce-import-center'].on_page_show = async function(wrapper) {
    const center = wrapper.c360;
    const receipt = sessionStorage.getItem('commerce_receipt');
    sessionStorage.removeItem('commerce_receipt');
    const opts = frappe.c360_pending_upload || (receipt ? await frappe.xcall('commerce_studio_360.submissions.import_source',{receipt}) : {});
    frappe.c360_pending_upload = null;
    await center.ready;
    if (opts.source_file && opts.customer) {
        center.files = [];
        center.defaults = {customer:opts.customer};
        center.setContextValues(center.defaults);
        Object.assign(center.defaults,await center.call('customer_order_defaults',{customer:opts.customer}));
        center.files = [{name:opts.source_file.split('/').pop(),url:opts.source_file,batch:opts.batch}];
        await center.selectFile(0);
    }

};
