"""Review-only background imports. No ERPNext transactions are created."""

from __future__ import annotations

import json

import frappe
from frappe.utils import now_datetime

from commerce_studio_360.api import _file, _setting, _stage_file


def job_query_conditions(user=None):
    user = user or frappe.session.user
    if 'System Manager' in frappe.get_roles(user):
        return None
    return f'`tabCommerce Import Job`.`requested_by` = {frappe.db.escape(user)}'


def job_has_permission(doc, ptype=None, user=None):
    user = user or frappe.session.user
    return doc.requested_by == user or 'System Manager' in frappe.get_roles(user)


def _permitted_job(name: str, permission: str = 'read'):
    job = frappe.get_doc('Commerce Import Job', name)
    if not frappe.has_permission('Commerce Import Job', permission, doc=job):
        frappe.throw('Import job access is required', frappe.PermissionError)
    if job.requested_by != frappe.session.user and 'System Manager' not in frappe.get_roles():
        frappe.throw('Import job belongs to another user', frappe.PermissionError)
    return job


@frappe.whitelist()
def start_import(file_url: str, mapping=None, defaults=None):
    _, _, source_type = _file(file_url)
    if source_type not in ('PDF', 'CSV', 'XLSX', 'ZIP'):
        frappe.throw('Unsupported background import source')
    mapping = json.loads(mapping) if isinstance(mapping, str) else (mapping or {})
    defaults = json.loads(defaults) if isinstance(defaults, str) else (defaults or {})
    if not isinstance(mapping, dict) or not isinstance(defaults, dict):
        frappe.throw('Mapping and defaults must be objects')
    active = frappe.db.count('Commerce Import Job', {'status': ['in', ['Queued', 'Processing', 'Validating']]})
    if active >= _setting('max_concurrent_jobs', 2):
        frappe.throw('The configured import job limit has been reached')
    job = frappe.get_doc({'doctype': 'Commerce Import Job', 'source_file': file_url,
                          'source_type': source_type, 'store': defaults.get('store'),
                          'status': 'Queued', 'requested_by': frappe.session.user,
                          'mapping_json': json.dumps(mapping), 'defaults_json': json.dumps(defaults)})
    job.insert()
    frappe.enqueue('commerce_studio_360.jobs.process_import', queue='long',
                   job_name=f'commerce-import-{job.name}', enqueue_after_commit=True,
                   job_id=f'commerce-import-{job.name}', job_id_arg=job.name)
    return {'job': job.name, 'status': job.status}


@frappe.whitelist()
def job_status(name: str):
    job = _permitted_job(name)
    return {field: job.get(field) for field in ('name', 'status', 'processed_pages', 'total_pages',
            'detected_orders', 'detected_item_rows', 'total_quantity', 'duplicate_orders',
            'failed_records', 'batch', 'error_summary', 'cancel_requested')}


@frappe.whitelist()
def cancel_import(name: str):
    job = _permitted_job(name, 'write')
    if job.status in ('Queued', 'Processing', 'Validating'):
        job.db_set('cancel_requested', 1)
    return job_status(name)


def process_import(job_id_arg: str):
    job = frappe.get_doc('Commerce Import Job', job_id_arg)
    frappe.set_user(job.requested_by)
    if job.cancel_requested:
        job.db_set({'status': 'Cancelled', 'finished_at': now_datetime()})
        return
    job.db_set({'status': 'Processing', 'started_at': now_datetime()})
    frappe.db.commit()

    def cancelled():
        return bool(frappe.db.get_value('Commerce Import Job', job.name, 'cancel_requested'))

    def progress(page, total):
        if page == 1 or page % 10 == 0 or page == total:
            frappe.db.set_value('Commerce Import Job', job.name,
                                {'processed_pages': page, 'total_pages': total}, update_modified=False)
            frappe.db.commit()

    try:
        result = _stage_file(job.source_file, mapping=json.loads(job.mapping_json or '{}'),
                             defaults=json.loads(job.defaults_json or '{}'), interactive=False,
                             on_page=progress, cancel_check=cancelled)
        job.db_set({'status': 'Partially Completed' if result.get('failed_records') else 'Awaiting Review',
                    'batch': result['batch'],
                    'detected_orders': result.get('detected_orders', 0),
                    'detected_item_rows': result.get('detected_item_rows', 0),
                    'total_quantity': result.get('total_quantity', 0),
                    'duplicate_orders': len(result['duplicates']),
                    'failed_records': result.get('failed_records', 0),
                    'finished_at': now_datetime()})
        frappe.db.commit()
    except InterruptedError:
        frappe.db.rollback()
        job.db_set({'status': 'Cancelled', 'finished_at': now_datetime()})
        frappe.db.commit()
    except Exception as error:
        frappe.db.rollback()
        # Details can contain recipient data. Keep the visible error generic.
        job.db_set({'status': 'Failed', 'failed_records': 1,
                    'error_summary': f'Import failed ({type(error).__name__}); review server logs.',
                    'finished_at': now_datetime()})
        frappe.db.commit()
        raise
