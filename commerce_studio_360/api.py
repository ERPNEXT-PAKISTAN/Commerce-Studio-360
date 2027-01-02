"""Authenticated review APIs. No Sales Order creation lives here."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import frappe
from rapidfuzz import fuzz, process
from werkzeug.utils import secure_filename

from commerce_studio_360.identity import order_identity
from commerce_studio_360.importers.archive import analyze_archive
from commerce_studio_360.importers.pdf import analyze_pdf
from commerce_studio_360.importers.tabular import analyze_tabular, headers, suggest_mapping

ALLOWED_EXTENSIONS = {'.pdf': 'PDF', '.csv': 'CSV', '.xlsx': 'XLSX', '.zip': 'ZIP'}


def keep_customer_portal_user_on_website(doc, method=None):
    """Keep a portal-only Customer user out of Desk, including after User saves."""
    roles = {row.role for row in doc.get('roles', [])}
    if roles and roles != {'Customer'}:
        return
    linked = frappe.db.exists('Portal User', {
        'parenttype': 'Customer', 'parentfield': 'portal_users', 'user': doc.name,
    })
    if not linked or doc.user_type == 'Website User':
        return
    frappe.db.set_value('User', doc.name, 'user_type', 'Website User', update_modified=False)
    frappe.clear_cache(user=doc.name)


def _portal_customer(user: str | None = None) -> str:
    """Resolve the logged-in ERPNext Customer Portal User to one Customer."""
    user = user or frappe.session.user
    if not user or user == 'Guest':
        frappe.throw('Sign in with your customer portal account first', frappe.PermissionError)
    links = frappe.get_all('Portal User', filters={
        'parenttype': 'Customer', 'parentfield': 'portal_users', 'user': user,
    }, fields=['parent'], limit_page_length=3)
    customers = sorted({row.get('parent') for row in links if row.get('parent')})
    if len(customers) != 1:
        frappe.throw('Your login must be linked to exactly one ERPNext Customer. Contact your account manager.',
                     frappe.PermissionError)
    if frappe.db.get_value('Customer', customers[0], 'disabled'):
        frappe.throw('Your ERPNext Customer account is disabled', frappe.PermissionError)
    return customers[0]


def _customer_order_defaults(customer: str, marketplace: str | None = None) -> dict:
    """Resolve account defaults from a Customer; a channel store is optional metadata."""
    stores = frappe.get_all('Commerce Store', filters={'reseller': customer, 'enabled': 1},
                            fields=['name', 'company', 'warehouse', 'marketplace'], limit_page_length=200)
    matching = [row for row in stores if marketplace and row.get('marketplace')
                and row.marketplace.strip().casefold() == marketplace.strip().casefold()]
    companies = {row.get('company') for row in stores if row.get('company')}
    warehouses = {row.get('warehouse') for row in stores if row.get('warehouse')}
    defaults = {'customer': customer}
    if len(companies) == 1:
        defaults['company'] = next(iter(companies))
    if len(warehouses) == 1:
        defaults['warehouse'] = next(iter(warehouses))
    if len(matching) == 1:
        defaults.update({'store': matching[0].name,
                         'company': matching[0].company or defaults.get('company'),
                         'warehouse': matching[0].warehouse or defaults.get('warehouse')})
    from commerce_studio_360.fulfilment import account_defaults
    defaults.update(account_defaults(customer))
    return defaults


def _setting(field: str, fallback: int) -> int:
    if not frappe.db.exists('DocType', 'Commerce Settings'):
        return fallback
    return int(frappe.db.get_single_value('Commerce Settings', field) or fallback)


def _digest(path: Path) -> str:
    with path.open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


@frappe.whitelist()
def import_templates(source_type: str | None = None):
    if not frappe.has_permission('Commerce Import Template', 'read'):
        frappe.throw('Template access is required', frappe.PermissionError)
    filters = {'enabled': 1}
    if source_type:
        filters['source_type'] = source_type
    return frappe.get_list('Commerce Import Template', filters=filters,
                           fields=['name', 'template_name', 'source_type', 'store', 'marketplace'],
                           order_by='template_name asc', limit_page_length=200)


@frappe.whitelist()
def import_context():
    if not frappe.has_permission('Commerce Import Batch', 'create'):
        frappe.throw('Import permission is required', frappe.PermissionError)
    return {
        'customers': frappe.get_list('Customer', filters={'disabled': 0},
                                     fields=['name', 'customer_name'], order_by='customer_name asc',
                                     limit_page_length=500),
    }


@frappe.whitelist()
def customer_order_defaults(customer: str):
    customer_doc = frappe.get_doc('Customer', customer)
    if not frappe.has_permission('Customer', 'read', doc=customer_doc):
        frappe.throw('Customer read access is required', frappe.PermissionError)
    if frappe.db.get_value('Customer', customer, 'disabled'):
        frappe.throw('Select an enabled ERPNext Customer')
    return _customer_order_defaults(customer)


@frappe.whitelist()
def template_mapping(template: str):
    doc = frappe.get_doc('Commerce Import Template', template)
    if not frappe.has_permission('Commerce Import Template', 'read', doc=doc) or not doc.enabled:
        frappe.throw('Template access is required', frappe.PermissionError)
    return {'mapping': json.loads(doc.header_mapping_json or '{}'),
            'defaults': {'store': doc.store, 'marketplace': doc.marketplace}}


def _file(file_url: str, owner: str | None = None, require_import_permission: bool = True):
    if require_import_permission and not frappe.has_permission('Commerce Import Batch', 'create'):
        frappe.throw('Import permission is required', frappe.PermissionError)
    filters = {'file_url': file_url}
    if owner:
        filters['owner'] = owner
    rows = frappe.get_all('File', filters=filters, fields=['name'], order_by='creation desc', limit_page_length=1)
    name = rows[0].name if rows else None
    if not name:
        frappe.throw('Uploaded file was not found')
    doc = frappe.get_doc('File', name)
    if not frappe.has_permission('File', 'read', doc=doc):
        frappe.throw('File access is required', frappe.PermissionError)
    if not doc.is_private:
        frappe.throw('Commerce source files must be private')
    suffix = Path(doc.file_name or doc.file_url).suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        frappe.throw('Supported files are PDF, CSV, XLSX and ZIP')
    path = Path(doc.get_full_path()).resolve()
    private_root = Path(frappe.get_site_path('private', 'files')).resolve()
    if not path.is_relative_to(private_root) or not path.is_file():
        frappe.throw('File is outside the private upload directory')
    max_bytes = _setting('max_file_mb', 25) * 1024 * 1024
    if path.stat().st_size > max_bytes:
        frappe.throw('File exceeds the configured import limit')
    return doc, path, ALLOWED_EXTENSIONS[suffix]


def _analyze(path: Path, source_type: str, mapping=None, defaults=None, interactive=True,
             on_page=None, cancel_check=None):
    if source_type == 'ZIP':
        if interactive:
            frappe.throw('ZIP files must be processed in the background')
        return analyze_archive(path, mapping=mapping, defaults=defaults,
                               max_entries=_setting('max_archive_entries', 100),
                               max_uncompressed_bytes=_setting('max_uncompressed_mb', 250) * 1024 * 1024,
                               on_page=on_page, cancel_check=cancel_check)
    if source_type == 'PDF':
        if interactive:
            from commerce_studio_360.pdf_queue import cached_preview
            return cached_preview(path)
        return analyze_pdf(path, on_page=on_page, cancel_check=cancel_check)
    return analyze_tabular(path, mapping=mapping, defaults=defaults)


def _approved_item(customer: str | None, item: dict, store: str | None = None,
                   marketplace: str | None = None) -> str | None:
    from commerce_studio_360.matching import resolve
    return resolve(customer, item, store, marketplace)


@frappe.whitelist()
def suggest_items(customer: str | None = None, store: str | None = None, marketplace: str | None = None,
                  external_sku: str | None = None, product_name: str | None = None,
                  seller_sku: str | None = None, barcode: str | None = None,
                  marketplace_product_id: str | None = None, platform_variant_id: str | None = None,
                  contribution_sku: str | None = None, attributes: str | None = None):
    """Return candidate ERPNext Items; aliases are maintained on each Item."""
    if not frappe.has_permission('Item', 'read'):
        frappe.throw('Item read access is required', frappe.PermissionError)
    if customer and not frappe.has_permission('Customer', 'read'):
        frappe.throw('Customer read access is required', frappe.PermissionError)
    if store and frappe.db.exists('Commerce Store', store):
        store_doc = frappe.get_doc('Commerce Store', store)
        if not frappe.has_permission('Commerce Store', 'read', doc=store_doc):
            frappe.throw('Store access is required', frappe.PermissionError)
    approved = _approved_item(customer, {'external_sku': external_sku, 'seller_sku': seller_sku,
                                         'contribution_sku': contribution_sku, 'attributes': attributes,
                                         'barcode': barcode, 'product_name': product_name,
                                         'marketplace_product_id': marketplace_product_id,
                                         'platform_variant_id': platform_variant_id}, store, marketplace)
    if approved:
        return [{'item_code': approved, 'reason': 'exact Customer ecommerce SKU or ERPNext Item Barcode', 'score': 100}]
    candidates = []
    if external_sku:
        exact = frappe.get_list('Item', filters={'item_code': external_sku, 'disabled': 0},
                                fields=['item_code'], limit_page_length=1)
        candidates.extend({'item_code': row.item_code, 'reason': 'exact item code', 'score': 100}
                          for row in exact)
    exact_values = {str(value).strip() for value in (external_sku, seller_sku, barcode, product_name) if value}
    for value in exact_values:
        parents = frappe.get_all('Item Barcode', filters={'barcode': value},
                                 pluck='parent', limit_page_length=3)
        if len(set(parents)) == 1 and not frappe.db.get_value('Item', parents[0], 'disabled'):
            code = parents[0]
            if not any(candidate['item_code'] == code for candidate in candidates):
                candidates.append({'item_code': code, 'reason': 'exact ERPNext Item Barcode', 'score': 100})
    if product_name:
        items = frappe.get_list('Item', filters={'disabled': 0},
                                fields=['item_code', 'item_name'], limit_page_length=500)
        names = [row.item_name or row.item_code for row in items]
        for _, score, index in process.extract(product_name, names, scorer=fuzz.WRatio,
                                               score_cutoff=70, limit=5):
            code = items[index].item_code
            if not any(candidate['item_code'] == code for candidate in candidates):
                candidates.append({'item_code': code, 'reason': 'similar item name',
                                   'score': round(score)})
    return candidates[:5]


@frappe.whitelist(methods=["POST"])
def mark_order_ready_for_draft(order_name: str, modified: str | None = None):
    order = frappe.get_doc('Commerce Order', order_name, for_update=True)
    if not frappe.has_permission('Commerce Order', 'write', doc=order):
        frappe.throw('Order review permission is required', frappe.PermissionError)
    from commerce_studio_360.readiness import guard
    guard(order, modified)
    if not (order.external_order_id or '').strip():
        frappe.throw('Enter the order reference printed on the packing slip or customer order')
    if not order.identity_verified:
        frappe.throw('Compare External Order ID with the source, check External Order ID Verified and save')
    # Rebuild missing legacy identity keys and check duplicates before approval.
    # Manual validation needs the saved rows so pricing preserves reviewed overrides.
    order.load_doc_before_save(raise_exception=True)
    reviewed_rates = [row.wholesale_rate for row in order.items]
    order.validate()
    if reviewed_rates != [row.wholesale_rate for row in order.items]:
        frappe.throw("Prices changed. Review the updated rates before approval.")
    if not order.identity_key:
        frappe.throw('Complete Customer, Company, Marketplace and External Order ID before approval')
    if not order.customer or not order.company or not order.marketplace:
        frappe.throw('Select the ERPNext Customer, Company and Marketplace')
    store = frappe.get_doc('Commerce Store', order.store) if order.store else None
    if store and (not store.enabled or store.reseller != order.customer
                  or store.company != order.company
                  or store.marketplace.casefold() != order.marketplace.strip().casefold()):
        frappe.throw('The optional store must belong to this Customer and match the marketplace')
    if not (order.warehouse or (store and store.warehouse)):
        frappe.throw('Select a Warehouse for this Customer order')
    if not order.items or any(not row.item_code or not row.qty or row.qty <= 0 for row in order.items):
        frappe.throw('Map every product to an Item and enter a positive quantity')
    from commerce_studio_360.pricing import require_prices
    from commerce_studio_360.credit import check_order
    check_order(order, require_prices(order))
    from commerce_studio_360.fulfilment import check_stock
    check_stock(order)
    order.flags.approve_review = True
    order.status = 'Ready for Draft'
    order.save()
    return {'status': order.status}


@frappe.whitelist(methods=["POST"])
def create_sales_order_draft(order_name: str, modified: str | None = None):
    """Create one idempotent ERPNext draft after explicit identity verification."""
    order = frappe.get_doc('Commerce Order', order_name, for_update=True)
    if not frappe.has_permission('Commerce Order', 'write', doc=order):
        frappe.throw('Order review permission is required', frappe.PermissionError)
    if order.sales_order:
        return {'sales_order': order.sales_order, 'already_created': True}
    from commerce_studio_360.readiness import guard
    guard(order, modified)
    if not order.identity_verified or not order.identity_key:
        frappe.throw('Verify the external order ID before creating a draft')
    if frappe.db.get_value('Commerce Order', {'identity_key': order.identity_key, 'name': ['!=', order.name]}, 'name'):
        frappe.throw('Another staged order already has this external identity')
    if order.status not in ('Ready for Draft',):
        frappe.throw('Mark the order Ready for Draft after reviewing all fields')
    if not order.items:
        frappe.throw('At least one mapped item is required')
    customer = order.customer
    if not customer:
        frappe.throw('Select the ERPNext Customer before creating a draft')
    store = frappe.get_doc('Commerce Store', order.store) if order.store else None
    if store:
        if not frappe.has_permission('Commerce Store', 'read', doc=store):
            frappe.throw('Store access is required', frappe.PermissionError)
        if (not store.enabled or store.reseller != customer or store.company != order.company
                or store.marketplace.casefold() != order.marketplace.strip().casefold()):
            frappe.throw('The optional store must belong to this Customer and match the marketplace')
    warehouse = order.warehouse or (store.warehouse if store else None)
    if not warehouse or frappe.db.get_value('Warehouse', warehouse, 'company') != order.company:
        frappe.throw('Select a Warehouse belonging to the order Company')
    from commerce_studio_360.pricing import require_prices
    price_currency = require_prices(order)
    from commerce_studio_360.credit import check_order
    check_order(order, price_currency)
    item_rows = []
    for row in order.items:
        if not row.item_code or not row.qty or row.qty <= 0:
            frappe.throw('Every row needs a mapped Item and positive quantity')
        if frappe.db.get_value('Item', row.item_code, 'disabled'):
            frappe.throw(f'Item {row.item_code} is disabled')
        item_rows.append({'item_code': row.item_code, 'qty': row.qty,
                          'uom': row.uom or frappe.db.get_value('Item', row.item_code, 'stock_uom'),
                          'rate': row.wholesale_rate, 'price_list_rate': row.wholesale_rate,
                          'custom_marketplace_retail_price': row.marketplace_retail_price,
                          'warehouse': warehouse})
    sales_order_values = {'doctype': 'Sales Order', 'customer': customer,
                                  'company': order.company,
                                  'delivery_date': frappe.utils.today(), 'items': item_rows,
                                  'remarks': f'Commerce marketplace order {order.external_order_id}; '
                                             f'Commerce Order {order.name}. Draft created for review.'}
    sales_order_values.update(currency=price_currency, selling_price_list=order.selling_price_list,
                              ignore_pricing_rule=1)
    if store:
        sales_order_values['payment_terms_template'] = store.payment_terms
    sales_order = frappe.get_doc(sales_order_values)
    sales_order.insert()
    for source, target in zip(order.items, sales_order.items, strict=True):
        if frappe.utils.flt(target.rate, target.precision('rate')) != frappe.utils.flt(source.wholesale_rate, target.precision('rate')):
            frappe.throw('ERPNext changed the reviewed wholesale rate. Check the selling price settings.')
    order.db_set({'sales_order': sales_order.name, 'status': 'Draft Created'}, update_modified=True)
    from commerce_studio_360.workflow import sync_batch
    sync_batch(order.import_batch)
    if order.source_file:
        file_name = frappe.db.get_value('File', {'file_url': order.source_file,
            'attached_to_doctype': 'Commerce Import Batch' if order.import_batch else 'Commerce Order', 'attached_to_name': order.import_batch or order.name}, 'name')
        if file_name:
            frappe.get_doc('File', file_name).create_attachment_copy(
                attached_to_doctype='Sales Order', attached_to_name=sales_order.name)
    return {'sales_order': sales_order.name, 'already_created': False}


@frappe.whitelist()
def get_columns(file_url: str):
    _, path, source_type = _file(file_url)
    if source_type in ('PDF', 'ZIP'):
        return {'source_type': source_type, 'headers': [], 'suggested_mapping': {}}
    columns = headers(path)
    return {'source_type': source_type, 'headers': columns, 'suggested_mapping': suggest_mapping(columns)}


@frappe.whitelist()
def recent_batches():
    if not frappe.has_permission('Commerce Import Batch', 'read'):
        frappe.throw('Import permission is required', frappe.PermissionError)
    rows = frappe.get_list('Commerce Import Batch',
                           fields=['name', 'source_file', 'source_type', 'total_orders'],
                           filters={'source_file': ['is', 'set']}, order_by='creation desc', limit_page_length=10)
    return [{'batch': row.name, 'url': row.source_file,
             'name': row.source_file.rsplit('/', 1)[-1], 'source_type': row.source_type,
             'total_orders': row.total_orders} for row in rows]


@frappe.whitelist()
def portal_context():
    """Return the signed-in Customer; marketplace stores are resolved automatically."""
    customer = _portal_customer()
    return {'customer': customer, 'defaults': _customer_order_defaults(customer)}


@frappe.whitelist()
def portal_upload():
    """Save a private customer-owned source file with a unique storage name."""
    _portal_customer()
    uploaded = getattr(frappe.local.request, 'files', {}).get('file')
    if not uploaded or not uploaded.filename:
        frappe.throw('Choose a PDF, CSV, or Excel file first')
    original_name = secure_filename(Path(uploaded.filename).name)
    suffix = Path(original_name).suffix.lower()
    if suffix not in ('.pdf', '.csv', '.xlsx'):
        frappe.throw('Customer uploads support PDF, CSV, and XLSX files')
    content = uploaded.stream.read(_setting('max_file_mb', 25) * 1024 * 1024 + 1)
    if len(content) > _setting('max_file_mb', 25) * 1024 * 1024:
        frappe.throw('File exceeds the configured import limit')
    # Do not use save_file here: Frappe deduplicates identical content across
    # users, then rejects a customer attaching a private file owned by another
    # user. Each portal upload needs its own private File record and path.
    from frappe.utils.file_manager import write_file

    stored_name = f"commerce-{frappe.generate_hash(length=12)}-{original_name}"
    stored_path = Path(write_file(content, stored_name, is_private=1))
    try:
        doc = frappe.get_doc({
            'doctype': 'File', 'file_name': original_name,
            'file_url': f'/private/files/{stored_name}', 'is_private': 1,
            'file_size': len(content), 'content_hash': hashlib.sha256(content).hexdigest(),
            'folder': 'Home/Attachments',
        })
        doc.insert(ignore_permissions=True)
    except Exception:
        stored_path.unlink(missing_ok=True)
        raise
    return {'file_url': doc.file_url, 'file_name': original_name, 'is_private': doc.is_private}


def _portal_order_defaults(customer: str, marketplace: str | None = None):
    return _customer_order_defaults(customer, marketplace)


@frappe.whitelist()
def portal_analyze(file_url: str):
    from commerce_studio_360.portal_preview import portal_analyze as preview
    return preview(file_url)


@frappe.whitelist()
def portal_stage(file_url: str, corrections=None):
    """Stage only the signed-in Customer's reviewed orders for ERP staff."""
    customer = _portal_customer()
    file_doc, _, source_type = _file(file_url, owner=frappe.session.user, require_import_permission=False)
    defaults = _customer_order_defaults(customer)
    corrections = json.loads(corrections) if isinstance(corrections, str) else (corrections or {})
    if not isinstance(corrections, dict):
        frappe.throw('Corrections must be an order-indexed object')
    safe_corrections = {}
    allowed_order_fields = {'external_order_id', 'recipient_name', 'shipping_address', 'city', 'postcode', 'country'}
    allowed_item_fields = {'contribution_sku', 'attributes', 'product_name', 'external_sku', 'seller_sku', 'barcode', 'variant', 'qty',
                           'marketplace_retail_price', 'marketplace_product_id', 'platform_variant_id'}
    for index, changes in corrections.items():
        if not isinstance(changes, dict):
            frappe.throw('Invalid order correction')
        safe = {key: value for key, value in changes.items() if key in allowed_order_fields}
        if 'items' in changes:
            if not isinstance(changes['items'], list) or len(changes['items']) > 200:
                frappe.throw('Each order can contain up to 200 reviewed item rows')
            safe['items'] = [{key: row.get(key) for key in allowed_item_fields if key in row}
                             for row in changes['items'] if isinstance(row, dict)]
        safe_corrections[str(index)] = safe
    result = _stage_file(file_url, defaults=defaults, corrections=safe_corrections,
                         interactive=True, portal_customer=customer, file_owner=frappe.session.user)
    return {'batch': result['batch'], 'created': result.get('created', []),
            'duplicates': result.get('duplicates', []), 'already_staged': result.get('already_staged', False),
            'detected_orders': result.get('detected_orders', 0), 'detected_item_rows': result.get('detected_item_rows', 0),
            'total_quantity': result.get('total_quantity', 0)}


@frappe.whitelist()
def portal_my_orders():
    customer = _portal_customer()
    return frappe.get_all('Commerce Order', filters={'customer': customer},
                          fields=['name', 'external_order_id', 'marketplace', 'store', 'status',
                                  'creation', 'sales_order'], order_by='creation desc', limit_page_length=50)


@frappe.whitelist()
def analyze_file(file_url: str, mapping=None, defaults=None):
    _, path, source_type = _file(file_url)
    mapping = json.loads(mapping) if isinstance(mapping, str) else mapping
    defaults = json.loads(defaults) if isinstance(defaults, str) else defaults
    result = _analyze(path, source_type, mapping=mapping, defaults=defaults)
    store = (defaults or {}).get('store') if isinstance(defaults, dict) else None
    for order in result.get('orders', []):
        order['store'] = order.get('store') or store
        order['customer'] = (defaults or {}).get('customer') or order.get('customer')
        if order.get('customer'):
            order_defaults = _customer_order_defaults(order['customer'], order.get('marketplace'))
            for field in ('store', 'company', 'warehouse'):
                order[field] = order.get(field) or order_defaults.get(field)
        if not order.get('customer') and order.get('store'):
            order['customer'] = frappe.db.get_value('Commerce Store', order['store'], 'reseller')
        for item in order.get('items', []):
            item['item_code'] = item.get('item_code') or _approved_item(order.get('customer'), item, order.get('store'), order.get('marketplace'))
            if item.get('item_code'):
                item['item_code_match_reason'] = 'Exact ERPNext product match'
    result['source_type'] = source_type
    result['file_url'] = file_url
    result['file_sha256'] = _digest(path)
    if source_type == 'PDF':
        # Native text stays server-side; the original file remains available in the left preview.
        result['pages'] = [{key: value for key, value in page.items() if key != 'text'} for page in result['pages']]
    return result


@frappe.whitelist()
def stage_file(file_url: str, mapping=None, defaults=None, corrections=None):
    """Persist review records only. This method cannot create a Sales Order."""
    return _stage_file(file_url, mapping=mapping, defaults=defaults, corrections=corrections)


def _stage_file(file_url: str, mapping=None, defaults=None, corrections=None,
                interactive=True, on_page=None, cancel_check=None,
                portal_customer: str | None = None, file_owner: str | None = None):
    file_doc, path, source_type = _file(file_url, owner=file_owner,
                                        require_import_permission=not bool(portal_customer))
    mapping = json.loads(mapping) if isinstance(mapping, str) else mapping
    defaults = json.loads(defaults) if isinstance(defaults, str) else defaults
    corrections = json.loads(corrections) if isinstance(corrections, str) else (corrections or {})
    if not isinstance(corrections, dict):
        frappe.throw('Corrections must be an order-indexed object')
    if not portal_customer:
        if not (defaults or {}).get('customer'):
            frappe.throw('Select the Customer before processing')
        customer_order_defaults(defaults['customer'])
    digest = _digest(path)
    from commerce_studio_360.upload_batch import pending
    reserved = None
    prior = frappe.db.get_value('Commerce Import Batch', {'file_sha256': digest}, 'name', for_update=True)
    if prior:
        prior_doc = frappe.get_doc('Commerce Import Batch', prior, for_update=True)
        prior_customer = frappe.db.get_value('Commerce Store', prior_doc.store, 'reseller') if prior_doc.store else None
        prior_customer = prior_customer or prior_doc.get('customer')
        if prior_customer != (portal_customer or defaults['customer']):
            frappe.throw('This source file is already used by another customer', frappe.PermissionError)
        if not portal_customer and not frappe.has_permission('Commerce Import Batch', 'read', doc=prior_doc):
            frappe.throw('This source file cannot be staged', frappe.PermissionError)
        requested_store = (defaults or {}).get('store')
        if requested_store and prior_doc.store != requested_store and (prior_doc.store or not pending(prior_doc)):
            frappe.throw('This source file is already assigned to a different store')
        if not pending(prior_doc):
            return {'batch': prior, 'created': [], 'duplicates': [], 'already_staged': True}
        if prior_doc.source_file != file_url:
            frappe.throw('Use the original upload for this pending batch.')
        if not portal_customer and frappe.db.exists('Commerce Submission',
                {'batch':prior,'status':['not in',['Accepted','Duplicate','Rejected']]}):
            frappe.throw('Wait for the customer to submit, or accept a manual review request first.')
        reserved = prior_doc
    result = _analyze(path, source_type, mapping=mapping, defaults=defaults,
                      interactive=interactive, on_page=on_page, cancel_check=cancel_check)
    batch = reserved or frappe.new_doc('Commerce Import Batch')
    batch.update({'source_type': source_type, 'source_file': file_url, 'file_sha256': digest,
                  'customer': portal_customer or defaults['customer'], 'store': defaults.get('store'),
                  'status': 'Needs Review', 'total_orders': len(result['orders'])})
    if reserved:
        batch.save(ignore_permissions=bool(portal_customer))
    else:
        batch.insert(ignore_permissions=bool(portal_customer))
    mail_source = (defaults or {}).get("email_file") if not portal_customer else None
    if mail_source or file_doc.attached_to_doctype == "Communication":
        from commerce_studio_360.mail_intake import attach
        attach(batch, file_doc, mail_source or file_doc.name)
    else:
        frappe.db.set_value('File', file_doc.name,
                            {'attached_to_doctype': 'Commerce Import Batch', 'attached_to_name': batch.name},
                            update_modified=False)
    created, duplicates = [], []
    for index, extracted in enumerate(result['orders']):
        from commerce_studio_360.importers.courier import FIELDS as COURIER_FIELDS
        order = dict(extracted)
        for field in ('company', 'store', 'marketplace', 'warehouse', 'customer'):
            if (defaults or {}).get(field) and not order.get(field):
                order[field] = defaults[field]
        changes = corrections.get(str(index), {})
        allowed = {'company', 'marketplace', 'store', 'customer', 'warehouse', 'external_order_id', 'recipient_name',
                   'shipping_address', 'city', 'postcode', 'country', 'tracking_number',
                   'fulfillment_reference', 'package_id', 'carrier', 'shipping_service', 'order_date'}
        order.update({key: value for key, value in changes.items() if key in allowed})
        if (defaults or {}).get('customer'):
            order['customer'] = defaults['customer']
        if order.get('customer'):
            order_defaults = _customer_order_defaults(order['customer'], order.get('marketplace'))
            for field in ('store', 'company', 'warehouse'):
                order[field] = order.get(field) or order_defaults.get(field)
        if portal_customer:
            order_defaults = _customer_order_defaults(portal_customer, order.get('marketplace'))
            order['customer'] = portal_customer
            for field in ('store', 'company', 'warehouse'):
                order[field] = order.get(field) or order_defaults.get(field)
        order['customer'] = order.get('customer') or (defaults or {}).get('customer')
        if not order.get('customer') and order.get('store'):
            order['customer'] = frappe.db.get_value('Commerce Store', order['store'], 'reseller')
        if 'items' in changes:
            if not isinstance(changes['items'], list) or len(changes['items']) > 200:
                frappe.throw('Corrected items must be a list of no more than 200 rows')
            allowed_item_fields = ('contribution_sku', 'attributes', 'product_name', 'external_sku', 'seller_sku', 'variant', 'qty',
                                   'marketplace_retail_price', 'item_code', 'barcode', 'marketplace_product_id', 'platform_variant_id')
            order['items'] = [{key: value for key, value in change.items() if key in allowed_item_fields}
                              for change in changes['items']]
            for item in order['items']:
                item['item_code'] = item.get('item_code') or _approved_item(order.get('customer'), item, order.get('store'), order.get('marketplace'))
        for item in order['items']:
            if item.get('qty') not in (None, ''):
                try:
                    item['qty'] = float(item['qty'])
                    if not math.isfinite(item['qty']) or item['qty'] <= 0:
                        frappe.throw('Quantity must be a finite positive number')
                except (TypeError, ValueError):
                    frappe.throw('Corrected quantity must be numeric')
            else:
                item['qty'] = None
            item['item_code'] = item.get('item_code') or _approved_item(order.get('customer'), item, order.get('store'), order.get('marketplace'))
        order['marketplace'] = order.get('marketplace') or 'Direct'
        identity = order_identity(str(order.get('company') or ''), str(order.get('customer') or ''),
                                  str(order.get('marketplace') or ''), str(order.get('external_order_id') or ''))
        if identity and (existing := frappe.db.get_value('Commerce Order', {'identity_key': identity}, 'name')):
            duplicates.append({'index': index, 'order': existing})
            continue
        status = ('Needs Identity Review' if not identity else
                  'Needs SKU Mapping' if not order['items'] or any(not item.get('item_code') for item in order['items']) else
                  'Needs Review')
        doc = frappe.get_doc({'doctype': 'Commerce Order', 'import_batch': batch.name,
                              'company': order.get('company'), 'marketplace': order.get('marketplace'),
                              'store': order.get('store'), 'warehouse': order.get('warehouse'),
                              'customer': order.get('customer'),
                              'external_order_id': order.get('external_order_id'),
                              'status': status, 'source_file': file_url,
                              'source_pages': ','.join(str(n) for n in order.get('pages', [])),
                              'fulfillment_reference': order.get('fulfillment_reference'),
                              'package_id': order.get('package_id'), 'carrier': order.get('carrier'),
                              'shipping_service': order.get('shipping_service'),
                              'order_date': order.get('order_date'),
                              'tracking_number': order.get('tracking_number'),
                              'recipient_name': order.get('recipient_name'),
                              'shipping_address': order.get('shipping_address'),
                              'city': order.get('city'), 'postcode': order.get('postcode'),
                              'country': order.get('country'),
                              'review_notes': '\n'.join(order.get('errors', [])),
                              'extraction_json': json.dumps({'barcodes': order.get('barcodes', []),
                                                             'parcels': order.get('parcels', {}),
                                                             'warnings': order.get('errors', []),
                                                             'source_rows': order.get('source_rows', []),
                                                             'source_entry': order.get('source_entry')}),
                              **{k: order.get(k) for k in COURIER_FIELDS},
                              'items': [{'contribution_sku': item.get('contribution_sku'), 'attributes': item.get('attributes'),
                                         'product_name': item.get('product_name'),
                                         'external_sku': item.get('external_sku'),
                                         'seller_sku': item.get('seller_sku'),
                                         'barcode': item.get('barcode'),
                                         'variant': item.get('variant'),
                                         'qty': item.get('qty'),
                                         'marketplace_retail_price': item.get('marketplace_retail_price'),
                                         'item_code': item.get('item_code')}
                                        for item in order['items']]})
        doc.insert(ignore_permissions=bool(portal_customer))
        created.append({'index': index, 'order': doc.name, 'status': doc.status})
    if not created:
        frappe.throw('No new orders found. Check the source or open the existing orders.')
    batch.db_set('error_count', len(duplicates) + len(result.get('errors', [])), update_modified=False)
    return {'batch': batch.name, 'created': created, 'duplicates': duplicates,
            'already_staged': False, 'detected_orders': len(result['orders']),
            'detected_item_rows': sum(len(order['items']) for order in result['orders']),
            'total_quantity': sum(order.get('quantity_total') or 0 for order in result['orders']),
            'failed_records': len(result.get('errors', []))}
