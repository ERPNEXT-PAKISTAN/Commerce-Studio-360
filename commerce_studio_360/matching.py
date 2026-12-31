"""Conservative exact product matching. Shipping barcodes are never inputs."""
import frappe


def candidates(item):
    title = ' '.join(str(item.get('product_name') or '').split())
    variant = ' '.join(str(item.get('variant') or '').split())
    names = {title} if title else set()
    if title and variant:
        if title.casefold().startswith(variant.casefold() + ' '):
            names.add(title[len(variant):].strip() + ' ' + variant)
        elif not title.casefold().endswith(' ' + variant.casefold()):
            names.add(title + ' ' + variant)
    # Some labels prefix a product title with printer leader dots.
    # Keep the original as a candidate so conflicting Item names fail closed.
    if title.startswith('..') and title.lstrip('. ')[:1].isalpha():
        names.add(title.lstrip('. '))
    # A stray closing quote on a TOG label is not an inch measurement.
    if title.casefold().endswith(' tog"') and title.count('"') == 1:
        names.add(title[:-1])
    return names


def resolve(customer, item, store=None, marketplace=None):
    fields = ('external_sku','seller_sku','barcode','marketplace_product_id','platform_variant_id')
    values = {str(item.get(k) or '').strip() for k in fields} - {''}
    aliases = set()
    if customer and values:
        rows = frappe.get_all('Item Ecommerce SKU', filters={'customer':customer,'enabled':1},
            or_filters=[[k,'in',list(values)] for k in fields],
            fields=['parent','store','marketplace',*fields],limit_page_length=0)
        for row in rows:
            if row.get('store') and row.get('store') != store:
                continue
            if row.get('marketplace') and row.get('marketplace').casefold() != (marketplace or '').casefold():
                continue
            if values.intersection(str(row.get(k) or '').strip() for k in fields):
                aliases.add(row.get('parent'))
    if not aliases and customer and item.get('contribution_sku'):
        rows = frappe.get_all('Item Ecommerce SKU',
            filters={'customer':customer, 'enabled':1, 'contribution_sku':item.get('contribution_sku')},
            fields=['parent','store','marketplace','attributes'])
        for row in rows:
            if row.get('store') and row.get('store') != store:
                continue
            if row.get('marketplace') and row['marketplace'].casefold() != (marketplace or '').casefold():
                continue
            if (row.get('attributes') or '').strip().casefold() == (item.get('attributes') or '').strip().casefold():
                aliases.add(row['parent'])
    # A customer-specific title must also match the imported variant.
    # Never override an explicit customer SKU match with a title.
    if not aliases and customer and item.get('product_name'):
        title = str(item.get('product_name')).strip()
        variant = str(item.get('variant') or '').strip()
        rows = frappe.get_all('Item Ecommerce SKU',
            filters={'enabled':1, 'customer':customer, 'external_product_name':title},
            fields=['parent','store','marketplace','external_variant','external_product_name'])
        for row in rows:
            if row.get('store') and row.get('store') != store:
                continue
            if row.get('marketplace') and row.get('marketplace').casefold() != (marketplace or '').casefold():
                continue
            if (row.get('external_product_name') or '').strip().casefold() == title.casefold() and (row.get('external_variant') or '').strip().casefold() == variant.casefold():
                aliases.add(row.get('parent'))
    if aliases:
        if len(aliases)==1:
            code = next(iter(aliases))
            if not frappe.db.get_value('Item',code,'disabled'):
                return code
        return None
    names = candidates(item)
    keys = names | values
    barcode_keys = keys | ({str(item.get(k) or '').strip() for k in ('contribution_sku','attributes','variant')} - {''})
    if not barcode_keys:
        return None
    codes = set(frappe.get_all('Item Barcode', filters={'barcode':['in',list(barcode_keys)]},
                               pluck='parent',limit_page_length=0))
    codes = {c for c in codes if not frappe.db.get_value('Item',c,'disabled')}
    if not codes and keys:
        codes = set(frappe.get_all('Item',filters={'disabled':0,'has_variants':0},
            or_filters=[['item_code','in',list(keys)],['item_name','in',list(names or keys)]],
            pluck='name',limit_page_length=2))
    return next(iter(codes)) if len(codes)==1 else None


@frappe.whitelist()
def match(customer: str, item: str | dict, marketplace: str | None = None):
    frappe.get_doc('Customer',customer).check_permission('read')
    if not frappe.has_permission('Item','read'):
        frappe.throw('Item access required',frappe.PermissionError)
    from commerce_studio_360.api import _customer_order_defaults
    store = _customer_order_defaults(customer,marketplace).get('store')
    code = resolve(customer,frappe.parse_json(item),store,marketplace)
    if code and frappe.has_permission('Item','read',doc=code):
        return code
