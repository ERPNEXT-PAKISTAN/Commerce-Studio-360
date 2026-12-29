"""Run with ./env/bin/python from a Frappe v16 bench root."""

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

APP = "commerce_studio_360"
REPO = "https://github.com/ERPNEXT-PAKISTAN/Commerce-Studio-360.git"
CHECKOUT = Path("apps") / APP
PY = "./env/bin/python"


def require(condition, message):
	if not condition:
		raise SystemExit(message)


def run(*args, capture=False):
	print("+", *args, flush=True)
	return subprocess.run(args, check=True, text=True, stdout=subprocess.PIPE if capture else None).stdout


def installed(site):
	raw = run("bench", "--site", site, "list-apps", "--format", "json", capture=True)
	return json.loads(raw)[site]


def conflicts():
	p = subprocess.run([PY, "-m", "pip", "check"], capture_output=True, text=True)
	require(
		p.returncode == 0 or (p.returncode == 1 and p.stdout.strip()),
		"Cannot check Python dependencies. Verify pip in the bench environment.",
	)
	return set(p.stdout.splitlines()) if p.returncode else set()


def preflight(site):
	require(
		re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", site) and site != "all",
		"Supply a single site directory name.",
	)
	require(
		(Path("sites") / site / "site_config.json").is_file(),
		"Run from the bench root and check the site name.",
	)
	require(
		sys.version_info[:2] == (3, 14) and Path(sys.prefix).resolve() == Path("env").resolve(),
		"Run using the bench's ./env/bin/python (3.14).",
	)
	for cmd in ("bench", "git", "node", "yarn", "tesseract", "pdfinfo", "pdftoppm", "gzip", "tar"):
		require(shutil.which(cmd), f"Missing program: {cmd}. See README requirements.")
	require(
		"eng" in run("tesseract", "--list-langs", capture=True).splitlines(), "Install tesseract-ocr-eng."
	)
	for suffix in ("", "-Bold"):
		require(
			Path(f"/usr/share/fonts/truetype/dejavu/DejaVuSans{suffix}.ttf").is_file(),
			"Install fonts-dejavu-core.",
		)
	require(
		Path("apps/frappe/frappe/desk/doctype/sidebar/sidebar.json").is_file(),
		"This Frappe build lacks Sidebar support.",
	)
	apps = installed(site)
	require({"frappe", "erpnext"} <= set(apps), "Install ERPNext v16 first.")
	import erpnext
	import frappe

	print("Frappe", frappe.__version__, "ERPNext", erpnext.__version__, "Site", site)
	require(
		all(v.startswith("16.") for v in (frappe.__version__, erpnext.__version__)), "Expected a v16 bench."
	)
	old = conflicts()
	for problem in sorted(old):
		print("Existing dependency conflict:", problem)
	print("Commerce installed on this site:", APP in apps)
	return APP in apps, old


def backup(site):
	folder = Path(tempfile.mkdtemp(prefix="commerce-backup-", dir=Path.home()))
	print("Keep this private backup:", folder, flush=True)
	run(
		"bench",
		"--site",
		site,
		"backup",
		"--with-files",
		"--ignore-backup-conf",
		"--backup-path",
		str(folder),
	)
	db = list(folder.glob("*-database*.sql.gz"))
	require(len(db) == 1 and "-partial-database" not in db[0].name, "Full database backup missing.")
	prefix = db[0].name.rsplit("-database", 1)[0]
	encrypted = db[0].name.endswith("-enc.sql.gz")
	tag = "-enc" if encrypted else ""
	files = [folder / f"{prefix}-{kind}{tag}.tar" for kind in ("files", "private-files")]
	config = folder / f"{prefix}-site_config_backup{tag}.json"
	for path in [db[0], config, *files]:
		require(path.is_file() and path.stat().st_size > 0, f"Missing backup component: {path.name}")
	if encrypted:
		print("Encrypted files present. Retain your encryption key and verify the restore separately.")
	else:
		run("gzip", "-t", str(db[0]))
		for path in files:
			subprocess.run(["tar", "-tf", path], stdout=subprocess.DEVNULL, check=True)
		require(isinstance(json.loads(config.read_text()), dict), "Invalid configuration backup.")
	return folder


def checkout():
	def git(*args):
		return run("git", "-C", str(CHECKOUT), *args, capture=True).strip()

	require(
		not git("status", "--porcelain"), "Local changes found. Preserve and review them before updating."
	)
	require(git("branch", "--show-current") == "main", "Expected main.")
	urls = [git("remote", "get-url", remote) for remote in git("remote").splitlines()]
	require(
		any(
			url.removesuffix(".git").replace("git@github.com:", "https://github.com/") == REPO[:-4]
			for url in urls
		),
		"Check the Commerce repository URL.",
	)
	return git("rev-parse", "HEAD")


def verify(site):
	require(APP in installed(site), "Commerce Studio 360 is not installed on this site.")
	result = json.loads(run("bench", "--site", site, "execute", APP + ".release_check.run", capture=True))
	print(json.dumps(result, indent=2))
	run(
		PY,
		"-m",
		"unittest",
		APP + ".tests.test_importers.TestBarcodes",
		APP + ".tests.test_importers.TestTabularImport",
		APP + ".tests.test_importers.TestPdfSeparation.test_image_only_pdf_uses_local_ocr_and_keeps_identity",
		APP + ".tests.test_mail_intake",
	)
	require(result.get("checks_passed") is True, "Resolve the listed site findings before go-live.")
	print("Site and synthetic document checks passed. Verify workers and customer workflows separately.")


def main():
	parser = argparse.ArgumentParser(description=__doc__)
	parser.add_argument("mode", choices=("check", "install", "update", "verify"))
	parser.add_argument("site")
	args = parser.parse_args()
	site = args.site
	present, baseline = preflight(site)
	if args.mode == "check":
		return
	if args.mode == "verify":
		verify(site)
		return
	require(
		present == (args.mode == "update"), "Choose update for an installed site or install for a new site."
	)
	require(not present or CHECKOUT.is_dir(), "Missing app checkout. Repair the bench before updating.")
	old = checkout() if CHECKOUT.exists() else None
	if old:
		print("Current Commerce revision", old)
		require(
			present or (CHECKOUT / APP / "release_check.py").is_file(),
			"This shared checkout predates the deployment checks. Update the existing installation first.",
		)
	backup(site)
	if not old:
		run("bench", "get-app", "--branch", "main", APP, REPO)
	elif present:
		run("git", "-C", str(CHECKOUT), "fetch", REPO, "main")
		run("git", "-C", str(CHECKOUT), "merge-base", "--is-ancestor", "HEAD", "FETCH_HEAD")
		run("git", "-C", str(CHECKOUT), "merge", "--ff-only", "FETCH_HEAD")
	if old:
		run(PY, "-m", "pip", "install", "-e", str(CHECKOUT))
		run("yarn", "--cwd", str(CHECKOUT), "install", "--frozen-lockfile")
	new = conflicts() - baseline
	require(not new, "New dependency conflicts. Review before migration: " + " / ".join(sorted(new)))
	if not present:
		run("bench", "--site", site, "install-app", APP)
	run("bench", "--site", site, "migrate")
	run("bench", "build", "--app", APP)
	run("bench", "--site", site, "clear-cache")
	print("Reload the approved web and background services and run verify again.")
	verify(site)


if __name__ == "__main__":
	try:
		main()
	except subprocess.CalledProcessError as exc:
		if exc.stdout:
			print(exc.stdout, file=sys.stderr)
		raise SystemExit(f"Stopped after command failed with exit status {exc.returncode}.") from None
