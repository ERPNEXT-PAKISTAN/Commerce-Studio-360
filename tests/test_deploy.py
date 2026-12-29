"""Offline orchestration checks. Never start a real install or migration."""

import importlib.util
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
	"deploy", Path(__file__).resolve().parents[1] / "scripts" / "deploy.py"
)
deploy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(deploy)


class Deployment(unittest.TestCase):
	def simulate(self, mode, installed, broken=False, conflict=False):
		events = []

		def command(*args, **kwargs):
			events.append(args)

		def backup(site):
			events.append(("backup", site))
			if broken:
				raise SystemExit("incomplete")

		with (
			patch.object(deploy.sys, "argv", ["deploy", mode, "site1.local"]),
			patch.object(deploy, "preflight", return_value=(installed, set())),
			patch.object(deploy, "checkout", return_value="old"),
			patch.object(deploy.Path, "exists", return_value=installed),
			patch.object(deploy.Path, "is_dir", return_value=installed),
			patch.object(deploy, "backup", side_effect=backup),
			patch.object(deploy, "conflicts", return_value={"a conflict"} if conflict else set()),
			patch.object(deploy, "run", side_effect=command),
			patch.object(deploy, "verify", side_effect=lambda site: events.append(("verify", site))),
		):
			if broken or conflict or installed != (mode == "update"):
				with self.assertRaises(SystemExit):
					deploy.main()
			else:
				deploy.main()
		return events

	def test_install(self):
		events = self.simulate("install", False)
		self.assertEqual(events[0], ("backup", "site1.local"))
		self.assertEqual(events[1][:2], ("bench", "get-app"))
		self.assertIn(("bench", "--site", "site1.local", "install-app", deploy.APP), events)
		self.assertEqual(events[-1], ("verify", "site1.local"))

	def test_update(self):
		events = self.simulate("update", True)
		self.assertEqual(events[0], ("backup", "site1.local"))
		self.assertTrue(any("--ff-only" in cmd for cmd in events))
		self.assertFalse(any("install-app" in cmd for cmd in events))
		self.assertIn(("bench", "--site", "site1.local", "migrate"), events)

	def test_stop(self):
		self.assertEqual(self.simulate("install", True), [])
		self.assertEqual(self.simulate("update", False), [])
		self.assertEqual(self.simulate("install", False, broken=True), [("backup", "site1.local")])
		self.assertFalse(any("migrate" in cmd for cmd in self.simulate("update", True, conflict=True)))

	def test_invalid_site(self):
		for value in ("all", "../other", "--force", ""):
			with self.assertRaises(SystemExit):
				deploy.preflight(value)
