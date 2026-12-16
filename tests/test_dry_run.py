import _bootstrap  # noqa: F401

import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from fakes import BombYouTube

from motosempre_publisher.cli import main
from motosempre_publisher.upload import publish_item


class DryRunTests(unittest.TestCase):
    def test_dry_run_validates_and_does_not_touch_the_client(self):
        path = self._video("trilha da serra.mp4")
        outcome = publish_item(
            {
                "id": "serra",
                "approved": True,
                "approved_by": "Piloto",
                "title": "Trilha na serra",
                "description": "Linha 1",
                "video_path": str(path),
                "privacy": "private",
                "publish_at": "2026-12-20T18:00:00",
                "tags": ["enduro", "trilha"],
                "category": "Sports",
                "made_for_kids": False,
            },
            {},
            now=datetime(2026, 12, 1, tzinfo=timezone.utc),
            dry_run=True,
            force=False,
            youtube=BombYouTube(),
        )
        self.assertEqual(outcome.action, "dry_run")
        self.assertIn("Nenhuma chamada à API foi feita", outcome.message)
        self.assertIn("2026-12-20T21:00:00Z", outcome.message)
        self.assertIn("Trilha na serra", outcome.message)

    @patch(
        "motosempre_publisher.openssl_floor.ssl.OPENSSL_VERSION_INFO",
        (3, 5, 0, 0, 0),
    )
    def test_cli_dry_run_does_not_need_credentials(self):
        folder = Path(__file__).resolve().parent / "_tmp_cli"
        folder.mkdir(exist_ok=True)
        video = folder / "vídeo final.mp4"
        video.write_bytes(b"bytes")
        queue = folder / "queue.yaml"
        queue.write_text(
            "\n".join(
                [
                    "defaults:",
                    "  category: Sports",
                    "  privacy: private",
                    "items:",
                    "  - id: serra",
                    "    approved: true",
                    "    title: Trilha na serra",
                    "    video_path: " + _yaml_quote(str(video)),
                    "    publish_at: '2026-12-20T18:00:00'",
                    "    tags: [enduro]",
                ]
            ),
            encoding="utf-8",
        )
        code = main(
            [
                "publish",
                "serra",
                "--dry-run",
                "--queue",
                str(queue),
                "--token",
                str(folder / "ausente-token.json"),
                "--client-secrets",
                str(folder / "ausente-secret.json"),
            ]
        )
        self.assertEqual(code, 0)

    @patch(
        "motosempre_publisher.openssl_floor.ssl.OPENSSL_VERSION_INFO",
        (3, 5, 0, 0, 0),
    )
    def test_cli_refuses_unapproved_without_credentials(self):
        folder = Path(__file__).resolve().parent / "_tmp_cli"
        folder.mkdir(exist_ok=True)
        queue = folder / "recusa.yaml"
        queue.write_text(
            "items:\n  - id: serra\n    approved: false\n    title: Trilha\n    video_path: 'D:\\\\videos\\\\falta.mp4'\n",
            encoding="utf-8",
        )
        code = main(
            [
                "publish",
                "serra",
                "--dry-run",
                "--queue",
                str(queue),
                "--token",
                str(folder / "ausente-token.json"),
                "--client-secrets",
                str(folder / "ausente-secret.json"),
            ]
        )
        self.assertEqual(code, 2)

    def _video(self, name):
        folder = Path(__file__).resolve().parent / "_tmp_media"
        folder.mkdir(exist_ok=True)
        path = folder / name
        path.write_bytes(b"not-a-real-video")
        return path


def _yaml_quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


if __name__ == "__main__":
    unittest.main()
