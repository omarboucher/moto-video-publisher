import _bootstrap  # noqa: F401

import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from fakes import BombYouTube, FakeYouTube, media_factory

from motosempre_publisher.cli import main
from motosempre_publisher.errors import ExampleItemError, NotApprovedError
from motosempre_publisher.upload import publish_item


class IdempotencyTests(unittest.TestCase):
    def test_existing_video_id_skips_without_calling_the_api(self):
        item = {
            "id": "serra",
            "approved": True,
            "title": "Serra",
            "video_path": "nao-precisa-existir.mp4",
            "youtube": {"video_id": "abc123XYZ09"},
        }
        outcome = publish_item(
            item,
            {},
            now=datetime(2026, 12, 1, tzinfo=timezone.utc),
            dry_run=False,
            force=False,
            youtube=BombYouTube(),
            skip_channel_check=True,
        )
        self.assertEqual(outcome.action, "skipped")
        self.assertIn("abc123XYZ09", outcome.message)
        self.assertIn("Nada foi enviado", outcome.message)

    @patch(
        "motosempre_publisher.openssl_floor.ssl.OPENSSL_VERSION_INFO",
        (3, 5, 0, 0, 0),
    )
    def test_cli_skips_existing_video_without_credentials(self):
        from pathlib import Path

        folder = Path(__file__).resolve().parent / "_tmp_cli"
        folder.mkdir(exist_ok=True)
        queue = folder / "ja-enviado.yaml"
        queue.write_text(
            "\n".join(
                [
                    "items:",
                    "  - id: serra",
                    "    approved: true",
                    "    title: Trilha",
                    "    video_path: 'D:\\\\videos\\\\aprovado\\\\vídeo.mp4'",
                    "    youtube:",
                    "      video_id: abc123XYZ09",
                ]
            ),
            encoding="utf-8",
        )
        code = main(
            [
                "publish",
                "serra",
                "--queue",
                str(queue),
                "--token",
                str(folder / "sem-token.json"),
                "--client-secrets",
                str(folder / "sem-secret.json"),
            ]
        )
        self.assertEqual(code, 0)
        text = queue.read_text(encoding="utf-8")
        self.assertIn("abc123XYZ09", text)

    def test_force_does_not_bypass_approval_or_the_example_flag(self):
        now = datetime(2026, 12, 1, tzinfo=timezone.utc)
        with self.assertRaises(NotApprovedError):
            publish_item(
                {"id": "x", "approved": False, "youtube": {"video_id": "abc"}},
                {},
                now=now,
                dry_run=False,
                force=True,
                youtube=BombYouTube(),
                skip_channel_check=True,
            )
        with self.assertRaises(ExampleItemError):
            publish_item(
                {"id": "exemplo", "example": True, "approved": True},
                {},
                now=now,
                dry_run=True,
                force=True,
                youtube=BombYouTube(),
            )

    def test_force_uploads_another_copy_and_keeps_the_old_id(self):
        folder = self._video()
        item = {
            "id": "serra",
            "approved": True,
            "title": "Serra",
            "video_path": str(folder),
            "privacy": "private",
            "tags": ["enduro"],
            "youtube": {"video_id": "oldVideoId01"},
        }
        youtube = FakeYouTube(privacy="private")
        seen = []
        outcome = publish_item(
            item,
            {},
            now=datetime(2026, 12, 1, tzinfo=timezone.utc),
            dry_run=False,
            force=True,
            youtube=youtube,
            media_factory=media_factory,
            sleep=lambda _seconds: None,
            on_checkpoint=seen.append,
            skip_channel_check=True,
        )
        self.assertEqual(outcome.action, "uploaded")
        self.assertEqual(len(youtube.insert_calls), 1)
        self.assertEqual(outcome.youtube["video_id"], "abc123XYZ09")
        self.assertEqual(outcome.youtube["history"][0]["video_id"], "oldVideoId01")
        self.assertTrue(seen)

    def _video(self):
        from pathlib import Path

        folder = Path(__file__).resolve().parent / "_tmp_media"
        folder.mkdir(exist_ok=True)
        path = folder / "trilha da serra.mp4"
        path.write_bytes(b"not-a-real-video")
        return path


if __name__ == "__main__":
    unittest.main()
