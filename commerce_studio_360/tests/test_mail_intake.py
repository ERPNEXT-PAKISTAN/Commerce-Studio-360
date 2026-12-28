import unittest
from unittest.mock import MagicMock, patch

import frappe

from commerce_studio_360 import mail_intake as mail


class MailIntakeTests(unittest.TestCase):
	def test_file_types(self):
		for suffix in (".pdf", ".csv", ".xlsx", ".zip", ".png", ".jpeg", ".xls", ".exe", ""):
			f = frappe._dict(
				file_name="sample" + suffix, file_url="/private/files/sample" + suffix, is_private=1
			)
			self.assertEqual(mail.supported(f, False), suffix in mail.ALLOWED_EXTENSIONS)
			self.assertEqual(
				mail.supported(f, True), suffix in mail.ALLOWED_EXTENSIONS or suffix in mail.IMAGES
			)
			f.is_private = 0
			self.assertFalse(mail.supported(f, True))

	@patch.object(mail, "frappe")
	def test_denied_message(self, f):
		f.PermissionError = PermissionError
		f.throw.side_effect = PermissionError
		f.get_doc.return_value = frappe._dict(
			attached_to_doctype="Communication",
			attached_to_name="msg",
			file_name="order.csv",
			file_url="/private/files/order.csv",
			is_private=1,
		)
		f.get_list.return_value = []
		with self.assertRaises(PermissionError):
			mail.checked("test")
		self.assertEqual(f.get_list.call_args.kwargs["filters"]["sent_or_received"], "Received")

	@patch.object(mail, "checked")
	def test_original_stays_attached(self, checked):
		file = MagicMock(
			file_url="/private/files/order.csv", attached_to_name="message", file_name="orders.csv"
		)
		checked.return_value = file, None
		batch = MagicMock()
		batch.name = "batch"
		mail.attach(batch, file, "test")
		file.create_attachment_copy.assert_called_once_with("Commerce Import Batch", "batch")
		self.assertEqual(file.attached_to_name, "message")
		self.assertIn("communication/message", batch.add_comment.call_args.args[1])
