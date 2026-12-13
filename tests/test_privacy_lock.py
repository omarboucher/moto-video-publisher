import _bootstrap  # noqa: F401

import unittest
from datetime import datetime, timezone
from pathlib import Path

from fakes import FakeYouTube, media_factory

from motosempre_publisher.privacy import interpret_privacy
from motosempre_publisher.upload import publish_item


class PrivacyLockTests(unittest.TestCase):
    def test_public_returned_as_private_is_a_lock(self):
        report = interpret_privacy(requested="public", actual="private", scheduled=False)
        self.assertTrue(report.locked_private)
        self.assertIn("privado", report.message)
        self.assertIn("público", report.message)

    def test_scheduled_private_is_not_a_lock(self):
        report = interpret_privacy(requested="private", actual="private", scheduled=True)
        self.assertFalse(report.locked_private)
        self.assertIn("agendado", report.message.casefold())

    def test_matching_public_is_not_a_lock(self):
        report = interpret_privacy(requested="public", actual="public", scheduled=False)
        self.assertFalse(report.locked_private)
        self.assertIn("confirmada", report.message)

    def test_scheduled_video_that_is_already_public_is_not_called_confirmed_by_mistake(self):
        report = interpret_privacy(requested="private", actual="public", scheduled=True)
        self.assertFalse(report.locked_private)
        self.assertIn("público", report.message)
        self.assertIn("pedido era privado", report.message)

    def test_unlisted_returned_as_private_is_a_lock(self):
        report = interpret_privacy(requested="não listado", actual="privado", scheduled=False)
        self.assertTrue(report.locked_private)
        self.assertEqual(report.requested, "unlisted")
        self.assertEqual(report.actual, "private")

    def test_upload_readback_reports_the_lock_and_saves_the_id(self):
        path = self._video()
        youtube = FakeYouTube(privacy="private")
        checkpoints = []
        outcome = publish_item(
            {
                "id": "serra",
                "approved": True,
                "title": "Trilha na serra",
                "description": "Descida.",
                "video_path": str(path),
                "privacy": "public",
                "tags": ["enduro"],
                "category": "Sports",
            },
            {},
            now=datetime(2026, 12, 1, tzinfo=timezone.utc),
            dry_run=False,
            force=False,
            youtube=youtube,
            media_factory=media_factory,
            sleep=lambda _seconds: None,
            on_checkpoint=checkpoints.append,
            skip_channel_check=True,
        )
        self.assertEqual(len(youtube.insert_calls), 1)
        self.assertEqual(youtube.insert_calls[0]["body"]["status"]["privacyStatus"], "public")
        self.assertIs(youtube.insert_calls[0]["notifySubscribers"], True)
        self.assertEqual(outcome.action, "uploaded")
        self.assertTrue(outcome.youtube["privacy_locked_private"])
        self.assertEqual(outcome.youtube["privacy_status"], "private")
        self.assertEqual(outcome.youtube["video_id"], "abc123XYZ09")
        self.assertEqual(
            outcome.youtube["url"],
            "https://www.youtube.com/watch?v=abc123XYZ09",
        )
        self.assertIn("deixou o vídeo privado", outcome.message)
        self.assertTrue(any(record.get("video_id") == "abc123XYZ09" for record in checkpoints))

    def _video(self):
        folder = Path(__file__).resolve().parent / "_tmp_media"
        folder.mkdir(exist_ok=True)
        path = folder / "vídeo final.mp4"
        path.write_bytes(b"not-a-real-video")
        return path


if __name__ == "__main__":
    unittest.main()
