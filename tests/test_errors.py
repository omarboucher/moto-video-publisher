import _bootstrap  # noqa: F401

import unittest
from pathlib import Path

from fakes import ApiError

from motosempre_publisher.channel import channel_matches
from motosempre_publisher.errors import (
    is_quota_error,
    is_retryable,
    is_thumbnail_permission_error,
    parse_api_error,
    quota_message,
    redact,
    thumbnail_permission_message,
)
from motosempre_publisher.paths import SCOPES
from motosempre_publisher.queue_file import append_log
from motosempre_publisher.upload import resumable_upload


class ErrorTests(unittest.TestCase):
    def test_scopes_are_upload_plus_force_ssl(self):
        self.assertEqual(
            SCOPES,
            (
                "https://www.googleapis.com/auth/youtube.upload",
                "https://www.googleapis.com/auth/youtube.force-ssl",
            ),
        )

    def test_redact_removes_tokens(self):
        text = "access_token=ya29.TESTTOKEN refresh_token=1//refreshsecret client_secret=supersecret"
        cleaned = redact(text)
        self.assertNotIn("ya29", cleaned)
        self.assertNotIn("refreshsecret", cleaned)
        self.assertNotIn("supersecret", cleaned)
        self.assertIn("[redigido]", cleaned)

    def test_log_line_is_redacted(self):
        folder = Path(__file__).resolve().parent / "_tmp_log"
        folder.mkdir(exist_ok=True)
        path = folder / "publish-log.jsonl"
        if path.exists():
            path.unlink()
        append_log(path, {"id": "serra", "error": "falha ya29.TESTTOKEN no meio"})
        text = path.read_text(encoding="utf-8")
        self.assertNotIn("ya29", text)
        self.assertIn("serra", text)

    def test_quota_and_thumbnail_messages_in_portuguese(self):
        quota = ApiError(
            403,
            {"error": {"message": "Quota exceeded", "errors": [{"reason": "quotaExceeded"}]}},
        )
        status, reasons, message = parse_api_error(quota)
        self.assertTrue(is_quota_error(status, reasons, message))
        self.assertFalse(is_retryable(quota))
        text = quota_message(reasons, message)
        self.assertIn("cota", text.casefold())
        self.assertIn("yt_api_form", text)

        thumb = ApiError(
            403,
            {
                "error": {
                    "message": "The authenticated user doesn't have permissions to upload and set custom video thumbnails.",
                    "errors": [{"reason": "forbidden", "message": "forbidden"}],
                }
            },
        )
        status, reasons, message = parse_api_error(thumb)
        self.assertTrue(is_thumbnail_permission_error(status, reasons, message))
        self.assertIn("miniatura", thumbnail_permission_message().casefold())
        self.assertIn("youtube.com/verify", thumbnail_permission_message())

    def test_connection_reset_retries_then_succeeds(self):
        calls = {"n": 0}

        class Flaky:
            def next_chunk(self):
                calls["n"] += 1
                if calls["n"] < 3:
                    raise ConnectionResetError("reset")
                return None, {"id": "abc123XYZ09"}

        sleeps = []
        response = resumable_upload(
            Flaky(),
            on_progress=None,
            sleep=sleeps.append,
            max_retries=5,
            random_source=lambda: 0,
            printer=lambda _line: None,
        )
        self.assertEqual(response["id"], "abc123XYZ09")
        self.assertEqual(calls["n"], 3)
        self.assertEqual(sleeps, [1, 2])

    def test_retries_stop(self):
        class Always:
            def next_chunk(self):
                raise ConnectionResetError("reset")

        from motosempre_publisher.errors import PublisherError

        with self.assertRaises(PublisherError) as caught:
            resumable_upload(
                Always(),
                on_progress=None,
                sleep=lambda _seconds: None,
                max_retries=2,
                random_source=lambda: 0,
                printer=lambda _line: None,
            )
        self.assertIn("tentativas", str(caught.exception))

    def test_channel_handle(self):
        self.assertTrue(channel_matches({"title": "Outro", "customUrl": "@seucanal"}, "seucanal"))
        self.assertTrue(channel_matches({"title": "Outro", "customUrl": "SeuCanal"}, "@seucanal"))
        self.assertFalse(channel_matches({"title": "seucanal", "customUrl": ""}, "seucanal"))
        self.assertFalse(channel_matches({"title": "Outro canal", "customUrl": "@outro"}, "seucanal"))
        self.assertFalse(channel_matches({"title": "Outro canal"}, "seucanal"))
        self.assertFalse(channel_matches({"customUrl": "@seucanal"}, None))
        self.assertFalse(channel_matches({"customUrl": "@seucanal"}, ""))


if __name__ == "__main__":
    unittest.main()
