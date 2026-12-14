import _bootstrap  # noqa: F401

import os
import unittest
from datetime import datetime, timezone
from pathlib import Path

from fakes import FakeYouTube, media_factory

from motosempre_publisher.channel import resolve_expected_handle
from motosempre_publisher.errors import PublisherError
from motosempre_publisher.upload import publish_item


class ExpectedHandleTests(unittest.TestCase):
    def test_resolution_order_is_explicit_then_env_then_queue(self):
        defaults = {"expected_handle": "@dafila"}
        self.assertEqual(
            resolve_expected_handle(
                explicit="@naflag",
                defaults=defaults,
                environ={"EXPECTED_HANDLE": "noenv"},
            ),
            "naflag",
        )
        self.assertEqual(
            resolve_expected_handle(
                explicit="  ",
                defaults=defaults,
                environ={"EXPECTED_HANDLE": "@NoEnv"},
            ),
            "noenv",
        )
        self.assertEqual(
            resolve_expected_handle(explicit=None, defaults=defaults, environ={}),
            "dafila",
        )
        self.assertEqual(resolve_expected_handle(explicit=None, defaults={}, environ={}), "")

    def test_publish_refuses_when_the_authorized_handle_differs(self):
        path = self._video()
        youtube = FakeYouTube(custom_url="@outrocanal", channel_title="Outro canal")
        with self.assertRaises(PublisherError) as caught:
            with self._without_env_handle():
                publish_item(
                {
                    "id": "serra",
                    "approved": True,
                    "title": "Trilha na serra",
                    "description": "Descida.",
                    "video_path": str(path),
                    "privacy": "private",
                    "tags": ["enduro"],
                    "category": "Sports",
                },
                {"expected_handle": "seucanal"},
                now=datetime(2026, 12, 1, tzinfo=timezone.utc),
                dry_run=False,
                force=False,
                youtube=youtube,
                media_factory=media_factory,
                sleep=lambda _seconds: None,
            )
        self.assertIn("@seucanal", str(caught.exception))
        self.assertIn("@outrocanal", str(caught.exception))
        self.assertEqual(youtube.insert_calls, [])

    def test_publish_refuses_when_no_handle_is_configured(self):
        path = self._video()
        youtube = FakeYouTube(custom_url="@seucanal")
        with self.assertRaises(PublisherError) as caught:
            with self._without_env_handle():
                publish_item(
                {
                    "id": "serra",
                    "approved": True,
                    "title": "Trilha na serra",
                    "description": "Descida.",
                    "video_path": str(path),
                    "privacy": "private",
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
                expected_handle="",
            )
        self.assertIn("EXPECTED_HANDLE", str(caught.exception))
        self.assertEqual(youtube.insert_calls, [])

    def test_publish_uploads_when_the_handle_matches(self):
        path = self._video()
        youtube = FakeYouTube(custom_url="@seucanal", privacy="private")
        with self._without_env_handle():
            outcome = publish_item(
            {
                "id": "serra",
                "approved": True,
                "title": "Trilha na serra",
                "description": "Descida.",
                "video_path": str(path),
                "privacy": "private",
                "tags": ["enduro"],
                "category": "Sports",
            },
            {"expected_handle": "seucanal"},
            now=datetime(2026, 12, 1, tzinfo=timezone.utc),
            dry_run=False,
            force=False,
            youtube=youtube,
            media_factory=media_factory,
            sleep=lambda _seconds: None,
        )
        self.assertEqual(outcome.action, "uploaded")
        self.assertEqual(len(youtube.insert_calls), 1)

    def _without_env_handle(self):
        return _HideEnv("EXPECTED_HANDLE")

    def _video(self):
        folder = Path(__file__).resolve().parent / "_tmp_media"
        folder.mkdir(exist_ok=True)
        path = folder / "canal.mp4"
        path.write_bytes(b"not-a-real-video")
        return path


class _HideEnv:
    def __init__(self, key: str):
        self.key = key
        self.saved = None
        self.present = False

    def __enter__(self):
        self.present = self.key in os.environ
        self.saved = os.environ.pop(self.key, None)
        return self

    def __exit__(self, *_exc):
        if self.present and self.saved is not None:
            os.environ[self.key] = self.saved
        return False


if __name__ == "__main__":
    unittest.main()
