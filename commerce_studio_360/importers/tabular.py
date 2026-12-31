"""CSV and XLSX adapters feeding the same review-first order structure."""

from __future__ import annotations

import csv
import math
from collections import OrderedDict
from pathlib import Path

from openpyxl import load_workbook

from commerce_studio_360.importers.courier import FIELDS as COURIER_FIELDS

FIELDS = (*COURIER_FIELDS, 'carrier', 'shipping_service', 'company', 'marketplace', 'store', 'external_order_id', 'recipient_name',
          'shipping_address', 'city', 'postcode', 'country', 'tracking_number',
          'external_sku', 'seller_sku', 'contribution_sku', 'attributes', 'barcode', 'marketplace_product_id', 'platform_variant_id', 'product_name', 'qty', 'marketplace_retail_price')
ALIASES = {
    'order id': 'external_order_id', 'order number': 'external_order_id',
    'purchase order id': 'external_order_id', 'po id': 'external_order_id',
    'item name': 'product_name', 'item description': 'product_name',
    'item code': 'external_sku', 'item sku': 'external_sku', 'product sku id': 'seller_sku',
    'ean': 'barcode', 'ean13': 'barcode', 'upc': 'barcode',
    'pdf product name': 'product_name', 'commerce sku': 'external_sku',
    'sku': 'external_sku', 'goods sku id': 'external_sku', 'barcode': 'barcode',
    'marketplace product id': 'marketplace_product_id', 'platform variant id': 'platform_variant_id',
    'seller sku': 'seller_sku', 'product': 'product_name', 'product title': 'product_name',
    'quantity': 'qty', 'qty ordered': 'qty', 'recipient': 'recipient_name',
    'customer name': 'recipient_name', 'address': 'shipping_address',
    'postal code': 'postcode', 'zip': 'postcode', 'tracking': 'tracking_number',
}


def suggest_mapping(headers: list[str]) -> dict[str, str]:
    result = {}
    for header in headers:
        key = str(header or '').strip().lower().replace('_', ' ')
        field = ALIASES.get(key) or key.replace(' ', '_')
        if field in FIELDS and field not in result:
            result[field] = str(header)
    return result


def _rows(path: Path):
    if path.suffix.lower() == '.csv':
        with path.open('r', encoding='utf-8-sig', newline='') as handle:
            reader = csv.DictReader(handle)
            yield from reader
    elif path.suffix.lower() in ('.xlsx', '.xlsm'):
        workbook = load_workbook(path, read_only=True, data_only=True)
        try:
            sheet = workbook.active
            iterator = sheet.iter_rows(values_only=True)
            headers = [str(value or '') for value in next(iterator)]
            for values in iterator:
                yield dict(zip(headers, values))
        finally:
            workbook.close()
    else:
        raise ValueError('Only CSV and XLSX files are supported')


def headers(path: str | Path) -> list[str]:
    path = Path(path)
    if path.suffix.lower() == '.csv':
        with path.open('r', encoding='utf-8-sig', newline='') as handle:
            return next(csv.reader(handle), [])
    if path.suffix.lower() in ('.xlsx', '.xlsm'):
        workbook = load_workbook(path, read_only=True, data_only=True)
        try:
            return [str(value or '') for value in next(workbook.active.iter_rows(values_only=True))]
        finally:
            workbook.close()
    raise ValueError('Only CSV and XLSX files are supported')


def analyze_tabular(path: str | Path, mapping: dict[str, str] | None = None, defaults: dict | None = None,
                    max_rows: int = 10000) -> dict:
    path = Path(path)
    columns = headers(path)
    mapping = mapping or suggest_mapping(columns)
    if not set(mapping).issubset(FIELDS) or any(column not in columns for column in mapping.values()):
        raise ValueError('Field mapping contains an unknown field or column')
    defaults = defaults or {}
    groups = OrderedDict()
    row_count = 0
    for row_count, raw in enumerate(_rows(path), 1):
        if row_count > max_rows:
            raise ValueError(f'File exceeds {max_rows} rows')
        if not any(str(v).strip() for v in raw.values() if v is not None):
            continue
        values = {field: raw.get(column) for field, column in mapping.items()}
        values = {**defaults, **{key: value for key, value in values.items() if value not in (None, '')}}
        external_id = str(values.get('external_order_id') or '').strip()
        values['external_order_id'] = external_id or None
        # Never combine rows with missing identity solely by address or customer.
        key = (str(values.get('company') or ''), str(values.get('marketplace') or '').casefold(),
               str(values.get('store') or ''), external_id) if external_id else ('review-row', row_count)
        if key not in groups:
            groups[key] = {field: values.get(field) for field in FIELDS if field not in
                           ('external_sku', 'seller_sku', 'contribution_sku', 'attributes', 'barcode', 'marketplace_product_id', 'platform_variant_id', 'product_name', 'qty', 'marketplace_retail_price')}
            groups[key].update(items=[], source_rows=[], errors=[])
        order = groups[key]
        order['source_rows'].append(row_count)
        for field in ('recipient_name', 'shipping_address', 'postcode', 'tracking_number'):
            if values.get(field) and order.get(field) and str(values[field]) != str(order[field]):
                order['errors'].append(f'Conflicting {field} on row {row_count}')
        qty = values.get('qty')
        try:
            qty = float(qty)
            if qty <= 0 or not math.isfinite(qty):
                raise ValueError
        except (ValueError, TypeError):
            order['errors'].append(f'Invalid quantity on row {row_count}')
            qty = None
        item = {field: values.get(field) for field in ('external_sku', 'seller_sku', 'contribution_sku', 'attributes', 'barcode', 'marketplace_product_id', 'platform_variant_id', 'product_name', 'marketplace_retail_price')}
        item['qty'] = qty
        order['items'].append(item)
    orders = list(groups.values())
    for order in orders:
        order['quantity_total'] = sum(item.get('qty') or 0 for item in order['items'])
        order['needs_identity_review'] = not bool(order['external_order_id'])
    return {'headers': columns, 'mapping': mapping, 'row_count': row_count, 'orders': orders}
