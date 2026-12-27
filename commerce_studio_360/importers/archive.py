"""Bounded ZIP adapter for private PDF, CSV and XLSX sources."""

from __future__ import annotations

import stat
import tempfile
from pathlib import Path, PurePosixPath
from zipfile import BadZipFile, ZipFile

from commerce_studio_360.importers.pdf import analyze_pdf
from commerce_studio_360.importers.tabular import analyze_tabular

SUPPORTED = {'.pdf', '.csv', '.xlsx'}


def analyze_archive(path: str | Path, *, mapping=None, defaults=None, max_entries=100,
                    max_uncompressed_bytes=250 * 1024 * 1024, on_page=None,
                    cancel_check=None) -> dict:
    path = Path(path)
    orders, errors = [], []
    processed_pages = 0
    try:
        with ZipFile(path) as archive:
            entries = [entry for entry in archive.infolist() if not entry.is_dir()]
            if not entries or len(entries) > max_entries:
                raise ValueError('Archive entry count is outside the configured limit')
            if sum(entry.file_size for entry in entries) > max_uncompressed_bytes:
                raise ValueError('Archive exceeds the configured uncompressed size limit')
            for entry in entries:
                member = PurePosixPath(entry.filename)
                mode = entry.external_attr >> 16
                if (member.is_absolute() or '..' in member.parts or '\\' in entry.filename
                        or member.suffix.lower() not in SUPPORTED
                        or entry.flag_bits & 0x1 or stat.S_ISLNK(mode)
                        or (entry.compress_size and entry.file_size / entry.compress_size > 200)):
                    raise ValueError('Archive contains an unsafe or unsupported entry')
            with tempfile.TemporaryDirectory(prefix='commerce-import-') as folder:
                for index, entry in enumerate(entries, 1):
                    if cancel_check and cancel_check():
                        raise InterruptedError('Import cancelled')
                    destination = Path(folder) / f'{index}{PurePosixPath(entry.filename).suffix.lower()}'
                    with archive.open(entry) as source, destination.open('wb') as target:
                        written = 0
                        while chunk := source.read(1024 * 1024):
                            written += len(chunk)
                            if written > entry.file_size or written > max_uncompressed_bytes:
                                raise ValueError('Archive entry exceeded declared size')
                            target.write(chunk)
                    if destination.stat().st_size != entry.file_size:
                        raise ValueError('Archive entry size changed during extraction')
                    try:
                        if destination.suffix == '.pdf':
                            result = analyze_pdf(destination, on_page=lambda page, total: on_page(
                                processed_pages + page, processed_pages + total) if on_page else None,
                                cancel_check=cancel_check)
                            processed_pages += result['page_count']
                        else:
                            result = analyze_tabular(destination, mapping=mapping, defaults=defaults)
                        for order in result['orders']:
                            order['source_entry'] = entry.filename
                            orders.append(order)
                    except InterruptedError:
                        raise
                    except Exception as error:
                        errors.append({'entry': entry.filename, 'error': type(error).__name__})
    except BadZipFile as error:
        raise ValueError('Invalid ZIP archive') from error
    return {'source_type': 'ZIP', 'entry_count': len(entries), 'page_count': processed_pages,
            'orders': orders, 'errors': errors}
