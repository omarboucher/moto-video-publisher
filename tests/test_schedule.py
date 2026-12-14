import _bootstrap  # noqa: F401

import unittest
from datetime import datetime, timezone

from motosempre_publisher.metadata import build_video_body
from motosempre_publisher.schedule import publish_at_to_utc_string, schedule_decision


class ScheduleTests(unittest.TestCase):
    def test_brasilia_to_utc_without_dst(self):
        self.assertEqual(publish_at_to_utc_string("2026-12-20T18:00:00"), "2026-12-20T21:00:00Z")
        self.assertEqual(publish_at_to_utc_string("2026-06-15T09:30:00"), "2026-06-15T12:30:00Z")

    def test_historical_dst_is_not_a_fixed_offset(self):
        # Janeiro de 2018 ainda era horário de verão (UTC−2). Julho era UTC−3.
        self.assertEqual(publish_at_to_utc_string("2018-01-15T15:00:00"), "2018-01-15T17:00:00Z")
        self.assertEqual(publish_at_to_utc_string("2018-07-15T15:00:00"), "2018-07-15T18:00:00Z")

    def test_explicit_offset_and_z_are_kept_as_instants(self):
        self.assertEqual(
            publish_at_to_utc_string("2026-12-20T18:00:00-03:00"),
            "2026-12-20T21:00:00Z",
        )
        self.assertEqual(publish_at_to_utc_string("2026-12-20T21:00:00Z"), "2026-12-20T21:00:00Z")

    def test_video_body_sends_publish_at_in_utc_and_private(self):
        now = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
        body = build_video_body(
            {
                "title": "Trilha",
                "description": "Descida da serra",
                "tags": ["enduro"],
                "category": "Sports",
                "privacy": "private",
                "publish_at": "2026-12-20T18:00:00",
                "language": "pt-BR",
                "made_for_kids": False,
            },
            now,
        )
        self.assertEqual(body["status"]["publishAt"], "2026-12-20T21:00:00Z")
        self.assertEqual(body["status"]["privacyStatus"], "private")
        self.assertIs(body["status"]["selfDeclaredMadeForKids"], False)
        self.assertIs(body["status"]["containsSyntheticMedia"], False)
        self.assertEqual(body["snippet"]["categoryId"], "17")
        self.assertEqual(body["snippet"]["defaultLanguage"], "pt-BR")
        self.assertEqual(body["snippet"]["defaultAudioLanguage"], "pt-BR")

    def test_future_schedule_rejects_public(self):
        now = datetime(2026, 12, 1, tzinfo=timezone.utc)
        from motosempre_publisher.metadata import validate_item

        errors = validate_item(
            {
                "title": "Trilha",
                "video_path": "x.mp4",
                "privacy": "public",
                "publish_at": "2026-12-20T18:00:00",
                "tags": [],
            },
            now,
            check_files=False,
        )
        self.assertTrue(any("privacy precisa ser private" in error for error in errors))

    def test_past_slot_is_not_sent_as_publish_at(self):
        now = datetime(2026, 12, 21, 0, 0, tzinfo=timezone.utc)
        stamp, warning = schedule_decision("2026-12-20T18:00:00", now)
        self.assertIsNone(stamp)
        self.assertIn("já passou", warning)

    def test_autos_category_is_available(self):
        now = datetime(2026, 12, 1, tzinfo=timezone.utc)
        body = build_video_body(
            {
                "title": "Moto",
                "privacy": "private",
                "category": "Autos",
                "tags": [],
                "made_for_kids": False,
            },
            now,
        )
        self.assertEqual(body["snippet"]["categoryId"], "2")


if __name__ == "__main__":
    unittest.main()
