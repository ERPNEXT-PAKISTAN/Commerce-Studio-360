# Server dependencies

Use the [installation instructions](../README.md#client-server-requirements) for first install, upgrades and verification. Frappe and ERPNext v16 are required. Python 3.14 and a MariaDB bench were used for release testing.

- Ubuntu packages include English Tesseract, Poppler utilities and fonts-dejavu-core. Install on both web and worker hosts.
- Python requirements are declared in [pyproject.toml](../pyproject.toml). The package zxing-cpp provides the zxingcpp Python import for QR, PDF417, Data Matrix and Code 128. ReportLab creates customer PDF codes. English OCR uses pytesseract and the system Tesseract executable.
- JavaScript dependency versions are in [package.json](../package.json) and [yarn.lock](../yarn.lock). A keyboard-style barcode scanner can enter one value per line in Dispatch Center.
- Compare pip check before and after installation. Never change unrelated apps' dependency versions as part of troubleshooting without reviewing compatibility.

The release check reports missing indexes, setup fields, navigation, scheduler registration, Guest permissions, server utilities, fonts, imports and assets. Real marketplace authorization, outgoing mail, worker connectivity and physical label printing require separate acceptance checks.
