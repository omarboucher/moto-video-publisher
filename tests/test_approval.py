import _bootstrap  # noqa: F401

import unittest
from datetime import datetime

from motosempre_publisher.errors import ExampleItemError, NotApprovedError
from motosempre_publisher.queue_file import approve_item, assert_publishable, is_approved
from motosempre_publisher.schedule import sao_paulo_zone


class ApprovalTests(unittest.TestCase):
    def test_only_boolean_true_is_approved(self):
        self.assertTrue(is_approved({"approved": True}))
        self.assertFalse(is_approved({"approved": False}))
        self.assertFalse(is_approved({}))
        self.assertFalse(is_approved({"approved": "true"}))
        self.assertFalse(is_approved({"approved": "yes"}))
        self.assertFalse(is_approved({"approved": 1}))

    def test_publish_refuses_unapproved(self):
        with self.assertRaises(NotApprovedError) as caught:
            assert_publishable({"id": "trilha", "approved": False})
        self.assertIn("não está aprovado", str(caught.exception))
        self.assertIn("approve", str(caught.exception))

    def test_publish_refuses_missing_flag(self):
        with self.assertRaises(NotApprovedError):
            assert_publishable({"id": "trilha"})

    def test_publish_refuses_example_even_if_approved(self):
        with self.assertRaises(ExampleItemError):
            assert_publishable({"id": "exemplo-trilha-serra", "example": True, "approved": True})

    def test_approve_command_sets_who_and_when(self):
        data = {
            "defaults": {},
            "items": [
                {
                    "id": "serra",
                    "approved": False,
                    "title": "Serra",
                    "video_path": r"D:\videos\aprovado\vídeo final.mp4",
                }
            ],
        }
        moment = datetime(2026, 12, 13, 16, 30, tzinfo=sao_paulo_zone())
        item = approve_item(data, "serra", by="Piloto", now=moment)
        self.assertIs(item["approved"], True)
        self.assertEqual(item["approved_by"], "Piloto")
        self.assertEqual(item["approved_at"], "2026-12-13T16:30:00-03:00")

    def test_approve_refuses_example_item(self):
        data = {"items": [{"id": "exemplo-trilha-serra", "example": True, "approved": False}]}
        moment = datetime(2026, 12, 13, 16, 30, tzinfo=sao_paulo_zone())
        with self.assertRaises(ExampleItemError):
            approve_item(data, "exemplo-trilha-serra", by="Piloto", now=moment)
        self.assertIs(data["items"][0]["approved"], False)


if __name__ == "__main__":
    unittest.main()
