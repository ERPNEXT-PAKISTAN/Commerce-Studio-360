"""Local PDF extraction. Never creates an ERPNext transaction.

Rules identify references, then join pages by exact IDs or tracking numbers.
Unknown identities remain review records. Barcode payloads are evidence, not
an order ID unless a document also labels them as such.
"""

from __future__ import annotations

import re
from pathlib import Path
from tempfile import TemporaryDirectory
from pypdf import PdfReader, PdfWriter

from commerce_studio_360.importers import layouts, courier
import pdfplumber
import pytesseract
import zxingcpp
from dateutil import parser as date_parser
from pdf2image import convert_from_path

TRACKING_RM = re.compile(r"\b[A-Z]{2}\s?\d{4}\s?\d{4}\s?\d[A-Z]{2}\b")
TRACKING_EVRI = re.compile(r"\bH-?[A-Z0-9-]{13,25}\b", re.I)
ORDER_ID = re.compile(r"Order ID:\s*(\d{12,25})", re.I)
PACKAGE_ID = re.compile(r"Package ID:\s*(\d{12,25})", re.I)
PURCHASE_ID = re.compile(r"Purchase Order ID:\s*\n?\s*(PO-[A-Z0-9-]+)", re.I)
REFERENCE_2 = re.compile(r"Reference 2\s+(\d{12,25})", re.I)
FULFILLMENT_REF = re.compile(r"\b\d{16,22}-\d{5,8}\b")
POSTCODE = re.compile(r"\b[A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2}\b", re.I)


def _tracking(value: str | None) -> str | None:
    if not value:
        return None
    compact = re.sub(r"[^A-Za-z0-9]", "", value).upper()
    return compact if TRACKING_RM.fullmatch(compact) or TRACKING_EVRI.fullmatch(compact) else None


def _barcodes(path: Path, page_number: int, dpi: int, ocr: bool = False) -> tuple[list[dict], str]:
    images = convert_from_path(str(path), dpi=dpi, first_page=page_number, last_page=page_number, thread_count=1)
    try:
        codes = [{"format": str(code.format), "value": code.text} for code in zxingcpp.read_barcodes(images[0])]
        return codes, pytesseract.image_to_string(images[0], lang='eng') if ocr else ''
    finally:
        for image in images:
            image.close()


def _field(pattern: re.Pattern, text: str) -> str | None:
    match = pattern.search(text)
    return match.group(1 if pattern.groups else 0).strip() if match else None


def _address(text: str, marketplace: str | None, kind: str) -> dict:
    if kind != "shipping_label":
        return {}
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    postcode_matches = POSTCODE.findall(text)
    postcode = postcode_matches[-1].upper() if postcode_matches else None
    result = {"postcode": postcode, "country": "United Kingdom" if postcode else None}
    if marketplace == "Temu" and "Destination COU-PNET" in lines:
        index = lines.index("Destination COU-PNET")
        result["recipient_name"] = lines[index + 1]
        street = next((line for line in lines[index + 2:] if re.match(r"^\d+\s+\S", line) and not line.startswith("VAN")), None)
        result["shipping_address"] = street
        if street and street in lines:
            result["city"] = lines[lines.index(street) + 1]
    elif marketplace == "TikTok Shop" and "Paid and printed from" in text:
        if postcode and postcode in lines:
            index = lines.index(postcode)
            if index >= 3:
                result["recipient_name"] = lines[index - 3]
                result["shipping_address"] = lines[index - 2]
                result["city"] = lines[index - 1]
    elif marketplace == "TikTok Shop" and "Destination" in lines:
        index = lines.index("Destination")
        van_index = next((i for i in range(index + 1, len(lines)) if lines[i].startswith("VAN ")), None)
        if van_index is not None and van_index + 1 < len(lines):
            result["recipient_name"] = lines[van_index + 1]
            region = lines[van_index + 2] if van_index + 2 < len(lines) else None
            street = lines[van_index + 3] if van_index + 3 < len(lines) else None
            result["shipping_address"] = street
            result["city"] = region
    elif "Postage on Account GB" in text:
        tracking_match = TRACKING_RM.search(text)
        if tracking_match:
            after = text[tracking_match.end():].splitlines()
            after = [line.strip() for line in after if line.strip()]
            if len(after) >= 3:
                result["recipient_name"] = after[0]
                result["shipping_address"] = after[1]
                result["city"] = after[2]
    return result


def _items(text: str, page=None) -> list[dict]:
    if "Goods SKU ID:" in text:
        return layouts.temu(text,page)
    if "Mattresstopper" in text and "Qty Total:" in text:
        rows = []
        for line in text.splitlines():
            match = re.fullmatch(r"(.+?Mattresstopper)\s+(\S+)\s+(\d+)", line.strip(), re.I)
            if match:
                rows.append({"product_name": match.group(1), "external_sku": match.group(2),
                             "variant": match.group(2), "qty": int(match.group(3))})
        return rows
    if ("Packing List" in text or "Product Name" in text) and "Qty Total:" in text:
        qty = _field(re.compile(r"Qty Total:\s*(\d+)", re.I), text)
        if page is not None:
            words = page.extract_words()
            header = next((word for word in words if word['text'] == 'Product' and
                           any(other['text'] == 'Name' and abs(other['top'] - word['top']) < 2 for other in words)), None)
            if header:
                header_y = header['top']
                same_line = [word for word in words if abs(word['top'] - header_y) < 2]
                def column(label):
                    return next((word['x0'] for word in same_line if word['text'] == label), None)
                sku_x, seller_x, price_x, qty_x = (column('SKU'), column('Seller'), column('Unit'), column('Qty'))
                total = next((word for word in words if word['text'] == 'Total:' and word['top'] > header_y), None)
                if all(value is not None for value in (sku_x, seller_x, price_x, qty_x, total)):
                    data = [word for word in words if header_y + 3 < word['top'] < total['top'] - 2]
                    data.sort(key=lambda word: (round(word['top'] / 3), word['x0']))
                    def cell(low, high):
                        return ' '.join(word['text'] for word in data if low <= word['x0'] < high).strip()
                    name = cell(0, sku_x)
                    sku = cell(sku_x, seller_x)
                    seller = cell(seller_x, price_x).replace('- ', '-')
                    price = cell(price_x, qty_x)
                    variant = sku or None
                    amount = re.search(r'\d+(?:\.\d+)?', price)
                    return [{"product_name": name, "external_sku": sku or None,
                             "seller_sku": seller or None, "variant": variant,
                             "marketplace_retail_price": float(amount.group()) if amount else None,
                             "qty": int(qty) if qty else None}]
        body = text.split("Product Name SKU Seller SKU Unit price Qty", 1)[-1].split("Qty Total:", 1)[0]
        size = re.search(r"\b(Super King|Single|Double|King)\b", body, re.I)
        tog = re.findall(r"\d+(?:\.\d+)?\s*Tog", body, re.I)
        variant = " / ".join(part for part in (size.group(1) if size else None, tog[-1] if tog else None) if part)
        return [{"product_name": " ".join(body.split()), "variant": variant or None,
                 "qty": int(qty) if qty else None}]
    if "name quantity" in text:
        match = re.search(r"^\s*\d+\s*\*\s*(.+?)\s+(\d+)\s*$", text, re.M)
        if match:
            return [{"product_name": match.group(1).strip(), "variant": match.group(1).strip(),
                     "qty": int(match.group(2))}]
    return []


def _page(path: Path, number: int, page, dpi: int) -> dict:
    text = (page.extract_text() or "").replace("\x00","")
    # Browser print-to-PDF can reduce the gaps between words below three points.
    if any(marker in text for marker in ("ProductName SKU", "QtyTotal:", "Weightinkg", "GoodsSKUID:")):
        spaced = (page.extract_text(x_tolerance=1) or "").replace("\x00", "")
        if any(marker in spaced for marker in ("Product Name SKU", "Qty Total:", "Weight in kg", "Goods SKU ID:")):
            text = spaced
    tables = page.extract_tables() if len(page.rects) < 300 else []
    # OCR is local and only runs when native extraction yields no useful words.
    needs_ocr = len(re.findall(r'[A-Za-z0-9]{2,}', text)) < 4
    codes, ocr_text = _barcodes(path, number, dpi, ocr=needs_ocr)
    extraction_method = 'ocr' if needs_ocr and ocr_text.strip() else 'native'
    if extraction_method == 'ocr':
        text = ocr_text
    marketplace = "Temu" if "TEMU-Fulfilment" in text or "Purchase Order ID:" in text else "TikTok Shop" if "TikTok" in text else None
    rm = "Royal Mail" in text or bool(TRACKING_RM.search(text))
    evri = "EVRI" in text.upper() or bool(TRACKING_EVRI.search(text))
    carrier = "Royal Mail" if rm else "Evri" if evri else None
    service = _field(re.compile(r"Shipping Service:\s*([^\n]+)", re.I), text)
    if not service and "Tracked 48" in text:
        service = "Tracked 48"
    order_date = None
    date_text = _field(re.compile(r"Order Date:\s*([^\n]+)", re.I), text)
    if date_text:
        try:
            order_date = date_parser.parse(date_text, tzinfos={'BST': 3600, 'GMT': 0}).date().isoformat()
        except (ValueError, OverflowError):
            pass
    kind = "packing_slip" if ("Packing List" in text or "Product Details" in text or "Product Name SKU Seller SKU Qty" in text) else "shipping_label" if ("Delivered" in text or "Destination" in text) else "unknown"
    order_id = _field(ORDER_ID, text) or (_field(REFERENCE_2, text) if marketplace == "TikTok Shop" else None)
    purchase_id = _field(PURCHASE_ID, text)
    package_id = _field(PACKAGE_ID, text)
    trackings = []
    for code in codes:
        if code["format"] == "Code 128":
            candidate = _tracking(code["value"])
            if candidate:
                trackings.append(candidate)
    for regex in (TRACKING_RM, TRACKING_EVRI):
        for match in regex.finditer(text):
            candidate = _tracking(match.group())
            if candidate:
                trackings.append(candidate)
    tracking = next(iter(dict.fromkeys(trackings)), None)
    result = {"page": number, "text": text, "table_count": len(tables), "barcodes": codes,
              "extraction_method": extraction_method,
              "extraction_confidence": 'review' if extraction_method == 'ocr' else 'native',
              "marketplace": marketplace, "carrier": carrier, "shipping_service": service,
              "order_date": order_date, "kind": kind, "external_order_id": order_id or purchase_id,
              "purchase_order_id": purchase_id, "package_id": package_id, "tracking_number": tracking,
              "fulfillment_reference": _field(FULFILLMENT_REF, text), "items": _items(text, page)}
    if 'Product Name' in text and 'Qty Total:' in text:
        result['kind']='packing_slip'
        printed=re.search(r'Tracking(?: number:)?\s+(\d{14})\b',text,re.I)
        if printed:result['tracking_number']=printed[1]
    result.update(_address(text, marketplace, kind))
    if 'Postage on Account GB' in text and 'Photo Only' in text:
        parsed=layouts.royal(page)
        if not parsed['items']:parsed.pop('items')
        if not parsed['fulfillment_reference']:parsed.pop('fulfillment_reference')
        result.update(parsed)
    result.update(layouts.dpd(page,text))
    result.update(layouts.cross_border(text))
    if 'Destination COU-PNET' in text:
        result['carrier']='Evri'
        lines=re.split(r'\bDROP\s+\d+',text.split('Destination COU-PNET',1)[1],maxsplit=1)[0].strip().splitlines()
        stop=len(lines)
        parts=[l.strip() for l in lines[:stop] if not l.startswith('VAN ')]
        if len(parts)>=3 and POSTCODE.fullmatch(parts[-1]):
            result.update(recipient_name=parts[0],shipping_address=', '.join(parts[1:-2] or parts[1:-1]),city=parts[-2] if len(parts)>3 else None,postcode=parts[-1],country='United Kingdom')
    courier.extract(page, result)
    slip=re.search(r'Page (\d+) / (\d+) Pages',text)
    if slip and 'Goods SKU ID:' in text:
        result['slip_part']=int(slip[1])
        result['slip_total']=int(slip[2])
        result['marketplace']='Temu'

    return result


def analyze_pdf(path: str | Path, dpi: int = 300, on_page=None, cancel_check=None) -> dict:
    """Extract one page at a time and join only pages with shared strong references."""
    path = Path(path)
    pages = []
    def scan(source, offset=0, total=None):
        with pdfplumber.open(source) as pdf:
            for number, page in enumerate(pdf.pages, 1):
                if cancel_check and cancel_check():
                    raise InterruptedError('Import cancelled')
                try:
                    safe_dpi = max(1, min(dpi, int(72 * (16000000 / max(page.width * page.height, 1)) ** 0.5)))
                    parsed = _page(source, number, page, safe_dpi)
                    parsed['page'] = offset + number
                    pages.append(parsed)
                finally:
                    page.close()
                if on_page:
                    on_page(offset + number, total or len(pdf.pages))

    # Keep Poppler from reopening a very large source for every barcode pass.
    # Reassemble across all chunks only after restoring original page numbers.
    if path.stat().st_size > 4 * 1024 * 1024:
        with TemporaryDirectory(prefix='commerce-pdf-') as temp, path.open('rb') as stream:
            reader = PdfReader(stream)
            count = len(reader.pages)
            chunk = Path(temp) / 'part.pdf'
            for offset in range(0, count, 10):
                if cancel_check and cancel_check():
                    raise InterruptedError('Import cancelled')
                writer = PdfWriter()
                for index in range(offset, min(offset + 10, count)):
                    writer.add_page(reader.pages[index])
                writer.write(chunk)
                writer.close()
                scan(chunk, offset, count)
    else:
        scan(path)
    parent = list(range(len(pages)))
    root_ids = [{page['external_order_id']} if page.get('external_order_id') else set() for page in pages]
    root_marketplaces = [{page['marketplace']} if page.get('marketplace') else set() for page in pages]
    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    def join(left, right):
        left, right = find(left), find(right)
        if left == right:
            return
        # A shared package or tracking reference can be ambiguous; never join
        # pages that carry different explicit external order identities.
        if root_ids[left] and root_ids[right] and root_ids[left] != root_ids[right]:
            return
        if root_marketplaces[left] and root_marketplaces[right] and root_marketplaces[left] != root_marketplaces[right]:
            return
        parent[left] = right
        root_ids[right].update(root_ids[left])
        root_marketplaces[right].update(root_marketplaces[left])
    tokens = {}
    for i, page in enumerate(pages):
        for field, prefix in (("external_order_id", "O"), ("purchase_order_id", "P"), ("tracking_number", "T"), ("package_id", "K")):
            value = page.get(field)
            if value:
                token = f"{prefix}:{value.upper()}"
                if token in tokens:
                    join(i, tokens[token])
                else:
                    tokens[token] = i
    groups = {}
    for i, page in enumerate(pages):
        groups.setdefault(find(i), []).append(page)
    orders = []
    for group in groups.values():
        def first(field): return next((page[field] for page in group if page.get(field)), None)
        items = [item for page in group for item in page['items']]
        labels = [page for page in group if page['kind'] == 'shipping_label']
        address = labels[0] if labels else {}
        order = {"pages": [page['page'] for page in group], "marketplace": first('marketplace'),
                 "carrier": first('carrier'), "shipping_service": first('shipping_service'),
                 "order_date": first('order_date'), "external_order_id": first('external_order_id'),
                 "purchase_order_id": first('purchase_order_id'), "fulfillment_reference": first('fulfillment_reference'),
                 "package_id": first('package_id'), "tracking_number": first('tracking_number'),
                 "recipient_name": address.get('recipient_name'), "shipping_address": address.get('shipping_address'),
                 "city": address.get('city'), "postcode": address.get('postcode'), "country": address.get('country'),
                 "items": items, "quantity_total": sum(item.get('qty') or 0 for item in items),
                 "needs_identity_review": not bool(first('external_order_id')),
                 "barcodes": [dict(page=page['page'], **code) for page in group for code in page['barcodes']]}
        order.update(courier.combine(group))
        errors=[e for p in group for e in p.get('errors',[])]
        parcels={}
        for p in group:
            if p.get('tracking_number'):
                parcels.setdefault(p['tracking_number'],[]).append(p['page'])
        order['parcels']=parcels
        if len(parcels)>1:
            order['tracking_number']=None
            errors.append('Split shipment. Verify each parcel before dispatch: '+', '.join(parcels))
        slips = {}
        for part in group:
            if 'slip_part' in part:
                slips.setdefault(part['tracking_number'], []).append(part)
        for parts in slips.values():
            expected = max(part['slip_total'] for part in parts)
            if sorted(part['slip_part'] for part in parts) != list(range(1, expected + 1)):
                errors.append('Missing or repeated packing slip pages. Check the source before approval.')
                break
        if len(labels)>1 and len(parcels)<=1:errors.append('Multiple labels share a reference. Check for duplicate items.')
        if not items or any(not row.get('qty') for row in items):errors.append('Check missing product or quantity.')
        if errors:
            order['errors']=errors
            order['needs_identity_review']=True
        orders.append(order)
    return {"page_count": len(pages), "orders": orders, "pages": pages}
