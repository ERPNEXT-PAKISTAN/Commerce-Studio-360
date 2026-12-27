# Dependencies

Python 3.14 compatibility was checked in a temporary venv before adding missing packages to the shared bench. Exact Python and frontend versions are in `pyproject.toml`, `package.json`, and `yarn.lock`.

Ubuntu packages: poppler-utils and build-essential were present. Tesseract OCR and English language data were absent during Phase 1 inspection; OCR requires their installation. Native PDF text and barcode processing do not require OCR.

The shared bench had two `pip check` conflicts before Commerce Studio 360 installation: Frappe's google-api-python-client requirement and litellm's boto3 requirement. They are unrelated to this app and were not upgraded.

Node packages are local to this app: Chart.js, Apache ECharts, PDF.js, and ZXing browser. They are registered for later frontend work; no charts, PDF preview, or mobile camera scanner are claimed functional yet.
