# Commerce Studio 360 release checks

Use a dedicated ERPNext v16 staging bench. Review local changes, installed apps,
ERPNext and Frappe versions and dependency conflicts first. Verify OCR languages
with tesseract --list-langs. Confirm sufficient disk space. Protect private files,
database backups and site encryption keys and test restore on a separate bench.

Run from the bench root with SITE set to the target staging site. Review the output
and stop on failure at each step. Run migration only for reviewed schema changes.
It invokes hooks from every installed application. The current release
adds composite indexes. Allow time for index creation on large tables.

```sh
bench --site "$SITE" backup --with-files
bench --site "$SITE" list-apps
bench --site "$SITE" migrate
bench build --app commerce_studio_360
bench --site "$SITE" clear-cache
bench --site "$SITE" execute commerce_studio_360.release_check.run
env/bin/python -m commerce_studio_360.tests.benchmark_orders
bench doctor
```

Verify asset links, web and worker health, queues, Socket.IO, error logs, restricted
portal access and document downloads. Check the dashboard as a sales manager.
Rehearse duplicate upload, an unmapped SKU, wrong customer access, dispatch and
returns on disposable data. Compare the statement with the ERPNext ledger.
Measure full staging and report response time with realistic volumes separately
from CSV parsing. Verify the [marketplace connection](MARKETPLACES.md) on an
authorized test store. Do not enable unattended sync or posting.

For a production change obtain maintenance approval and record each deployed Git
revision. Reload only approved services when required. On failure disable the
connector and revert to the recorded release. For schema changes rehearse restoring
matching database and file backups in isolation before any approved cutover.
