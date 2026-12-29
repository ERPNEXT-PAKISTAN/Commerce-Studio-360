import csv
import os
import tempfile
import unittest
import zipfile
from pathlib import Path

import zxingcpp
from openpyxl import Workbook
from pypdf import PdfReader, PdfWriter
from reportlab.pdfgen import canvas
from PIL import Image, ImageDraw, ImageFont

from commerce_studio_360.importers.pdf import analyze_pdf
from commerce_studio_360.importers.archive import analyze_archive
from commerce_studio_360.importers.tabular import analyze_tabular


class TestTabularImport(unittest.TestCase):
    def test_three_items_in_one_order_and_distinct_order(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'orders.csv'
            with path.open('w', newline='') as handle:
                writer = csv.writer(handle)
                writer.writerow(['Order ID', 'SKU', 'Quantity'])
                writer.writerows([['A-100', 'S1', 1], ['A-100', 'S2', 2], ['A-100', 'S3', 1], ['A-101', 'S1', 1]])
            result = analyze_tabular(path, defaults={'company': 'Example UK', 'marketplace': 'Test', 'store': 'Test Store'})
            self.assertEqual(len(result['orders']), 2)
            self.assertEqual([len(order['items']) for order in result['orders']], [3, 1])
            self.assertEqual(result['orders'][0]['quantity_total'], 4)

    def test_customer_files_without_store(self):
        with tempfile.TemporaryDirectory() as folder:
            rows = [
                ['Order ID', 'SKU', 'Quantity'],
                ['  SAMPLE-A  ', 'A', 1],
                ['SAMPLE-A', 'B', 2],
                [' ', ' ', ' '],
                ['SAMPLE-B', 'C', 1],
                [' ', 'D', 1],
            ]
            for extension in ('csv', 'xlsx'):
                path = Path(folder) / ('orders.' + extension)
                if extension == 'csv':
                    with path.open('w', newline='') as output:
                        csv.writer(output).writerows(rows)
                else:
                    book = Workbook()
                    for row in rows:
                        book.active.append(row)
                    book.save(path)
                orders = analyze_tabular(path, defaults={'customer': 'Example'})['orders']
                self.assertEqual([o['quantity_total'] for o in orders], [3, 1, 1])
                self.assertEqual([o['needs_identity_review'] for o in orders], [False, False, True])
                self.assertEqual(orders[0]['external_order_id'], 'SAMPLE-A')

    def test_missing_and_nonfinite_quantities_are_flagged(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'orders.csv'
            path.write_text('Order ID,SKU,Quantity\nA,A,inf\nA,B,NaN\nA,C,\nA,D,-1\n')
            order = analyze_tabular(path)['orders'][0]
            self.assertEqual(len(order['errors']), 4)
            self.assertEqual(order['quantity_total'], 0)

    def test_missing_id_rows_are_not_merged(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'orders.xlsx'
            workbook = Workbook(); sheet = workbook.active
            sheet.append(['Order ID', 'SKU', 'Quantity'])
            sheet.append(['', 'S1', 1]); sheet.append(['', 'S2', 1])
            workbook.save(path)
            result = analyze_tabular(path)
            self.assertEqual(len(result['orders']), 2)
            self.assertTrue(all(order['needs_identity_review'] for order in result['orders']))

    def test_conflicting_shipping_address_is_reported(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'orders.csv'
            with path.open('w', newline='') as handle:
                writer = csv.writer(handle)
                writer.writerow(['Order ID', 'Address', 'Quantity'])
                writer.writerows([['A-100', 'A Street', 1], ['A-100', 'B Street', 1]])
            result = analyze_tabular(path)
            self.assertEqual(len(result['orders']), 1)
            self.assertTrue(result['orders'][0]['errors'])


class TestArchiveImport(unittest.TestCase):
    def test_two_csv_sources_keep_orders_separate(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'orders.zip'
            with zipfile.ZipFile(path, 'w') as archive:
                archive.writestr('first.csv', 'Order ID,SKU,Quantity\nA-1,S1,1\n')
                archive.writestr('second.csv', 'Order ID,SKU,Quantity\nA-2,S2,2\n')
            result = analyze_archive(path)
            self.assertEqual((result['entry_count'], len(result['orders'])), (2, 2))
            self.assertEqual(sum(order['quantity_total'] for order in result['orders']), 3)

    def test_rejects_parent_traversal_and_expansion_limit(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'unsafe.zip'
            with zipfile.ZipFile(path, 'w') as archive:
                archive.writestr('../outside.csv', 'Order ID\nA-1\n')
            with self.assertRaises(ValueError):
                analyze_archive(path)
            with zipfile.ZipFile(path, 'w') as archive:
                archive.writestr('safe.csv', 'A' * 2048)
            with self.assertRaises(ValueError):
                analyze_archive(path, max_uncompressed_bytes=1024)

    def test_bad_pdf_is_reported_without_losing_good_csv(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'partial.zip'
            with zipfile.ZipFile(path, 'w') as archive:
                archive.writestr('bad.pdf', b'not a PDF')
                archive.writestr('good.csv', 'Order ID,SKU,Quantity\nA-3,S3,1\n')
            result = analyze_archive(path)
            self.assertEqual(len(result['errors']), 1)
            self.assertEqual(len(result['orders']), 1)


class TestBarcodes(unittest.TestCase):
    def test_supported_formats_decode(self):
        for name in ('Code128', 'DataMatrix', 'PDF417', 'QRCode'):
            with self.subTest(name=name):
                barcode = zxingcpp.create_barcode('SANITIZED-ORDER-123', getattr(zxingcpp.BarcodeFormat, name))
                image = zxingcpp.write_barcode_to_image(barcode, scale=4)
                decoded = zxingcpp.read_barcodes(image)
                self.assertTrue(any(item.text == 'SANITIZED-ORDER-123' for item in decoded))


class TestPdfSeparation(unittest.TestCase):
    def test_cancel_between_pdf_pages(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'cancel.pdf'
            document = canvas.Canvas(str(path))
            document.drawString(40, 700, 'Order ID: 123456789012345678')
            document.save()
            with self.assertRaises(InterruptedError):
                analyze_pdf(path, cancel_check=lambda: True)

    def test_image_only_pdf_uses_local_ocr_and_keeps_identity(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'scanned.pdf'
            image = Image.new('RGB', (1800, 1000), 'white')
            draw = ImageDraw.Draw(image)
            font = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 48)
            draw.text((80, 90), 'Order ID: 123456789012345678', fill='black', font=font)
            draw.text((80, 170), 'Packing List', fill='black', font=font)
            image.save(path, 'PDF', resolution=150)
            result = analyze_pdf(path, dpi=150)
            self.assertEqual(result['pages'][0]['extraction_method'], 'ocr')
            self.assertEqual(result['orders'][0]['external_order_id'], '123456789012345678')

    def test_conflicting_order_ids_do_not_merge_on_shared_tracking(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'conflicting.pdf'
            document = canvas.Canvas(str(path), pagesize=(300, 400))
            for order_id in ('111111111111111111', '222222222222222222'):
                document.drawString(20, 330, f'Order ID: {order_id}')
                document.drawString(20, 310, 'Tracking number: ZZ123456789GB')
                document.showPage()
            document.save()
            result = analyze_pdf(path, dpi=100)
            self.assertEqual(len(result['orders']), 2)


class TestRealSamples(unittest.TestCase):
    def test_four_documents_and_interleaved_combination(self):
        folder = os.getenv('COMMERCE_SAMPLES_DIR')
        if not folder:
            self.skipTest('Real customer documents are outside the repository')
        root = Path(folder)
        documents = sorted(root.glob('*.pdf'))
        self.assertEqual(len(documents), 4)
        results = [analyze_pdf(path) for path in documents]
        self.assertEqual(sum(result['page_count'] for result in results), 7)
        self.assertEqual(sum(len(result['orders']) for result in results), 4)
        self.assertEqual(sum(len(order['items']) for result in results for order in result['orders']), 5)
        self.assertEqual(sum(order['quantity_total'] for result in results for order in result['orders']), 6)
        readers = {path.name: PdfReader(path) for path in documents}
        tiktok = next(r for name, r in readers.items() if name.startswith('11-27'))
        hf = next(r for name, r in readers.items() if name.startswith('HF Order'))
        missing = next(r for name, r in readers.items() if name.startswith('Missing'))
        temu = next(r for name, r in readers.items() if name.startswith('Temu'))
        writer = PdfWriter()
        for page in (tiktok.pages[1], missing.pages[0], temu.pages[1], hf.pages[0],
                     tiktok.pages[0], temu.pages[0], missing.pages[1]):
            writer.add_page(page)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'interleaved.pdf'
            with path.open('wb') as handle:
                writer.write(handle)
            result = analyze_pdf(path)
        self.assertEqual((result['page_count'], len(result['orders'])), (7, 4))
        self.assertEqual(sum(len(order['items']) for order in result['orders']), 5)
        self.assertEqual(sum(order['quantity_total'] for order in result['orders']), 6)
        self.assertEqual(sum(order['needs_identity_review'] for order in result['orders']), 1)
        formats = {code['format'] for page in result['pages'] for code in page['barcodes']}
        self.assertTrue({'Code 128', 'Data Matrix', 'PDF417'}.issubset(formats))
