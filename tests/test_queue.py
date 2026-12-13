import _bootstrap  # noqa: F401

import unittest
from datetime import datetime, timezone
from pathlib import Path

from motosempre_publisher.queue_file import load_queue, merge_item, save_queue, select_due

ROOT = Path(__file__).resolve().parents[1]


class QueueTests(unittest.TestCase):
    def test_example_file_parses_accents_and_is_not_approved(self):
        data = load_queue(ROOT / "queue.example.yaml")
        self.assertEqual(data["defaults"]["category"], "Sports")
        self.assertEqual(data["defaults"]["privacy"], "private")
        self.assertEqual(len(data["items"]), 1)
        item = data["items"][0]
        self.assertEqual(item["id"], "exemplo-trilha-serra")
        self.assertIs(item["example"], True)
        self.assertIs(item["approved"], False)
        self.assertIn("aprovado", item["video_path"])
        self.assertIn("vídeo final.mp4", item["video_path"])
        self.assertEqual(data["defaults"]["expected_handle"], "seucanal")
        self.assertIn(" ", item["video_path"])
        self.assertIn("modelo da descrição", item["description"])
        self.assertEqual(item["tags"], ["enduro", "trilha", "motosempre"])
        self.assertEqual(item["publish_at"], "2026-12-20T18:00:00")

    def test_roundtrip_keeps_path_title_and_description(self):
        data = load_queue(ROOT / "queue.example.yaml")
        dest = Path(self.id().replace(".", "_") + ".yaml")
        try:
            folder = Path(__file__).resolve().parent / "_tmp_queue"
            folder.mkdir(exist_ok=True)
            dest = folder / "fila.yaml"
            save_queue(dest, data)
            again = load_queue(dest)
        finally:
            if dest.exists():
                dest.unlink()
        self.assertEqual(again["items"][0]["video_path"], data["items"][0]["video_path"])
        self.assertEqual(again["items"][0]["title"], data["items"][0]["title"])
        self.assertEqual(again["items"][0]["description"].strip(), data["items"][0]["description"].strip())
        self.assertIs(again["items"][0]["approved"], False)

    def test_defaults_apply_when_the_item_omits_them(self):
        merged = merge_item(
            {"id": "real", "title": "Trilha", "video_path": "a.mp4", "approved": True},
            {"category": "Sports", "privacy": "private", "language": "pt-BR"},
        )
        self.assertEqual(merged["category"], "Sports")
        self.assertEqual(merged["privacy"], "private")
        self.assertEqual(merged["language"], "pt-BR")
        self.assertIs(merged["made_for_kids"], False)

    def test_due_selects_arrived_slots_and_skips_the_rest(self):
        now = datetime(2026, 12, 20, 21, 0, tzinfo=timezone.utc)  # 18:00 em Brasília
        data = {
            "defaults": {"timezone": "America/Sao_Paulo"},
            "items": [
                {"id": "chegou", "approved": True, "publish_at": "2026-12-20T18:00:00"},
                {"id": "futuro", "approved": True, "publish_at": "2026-12-21T18:00:00"},
                {"id": "sem-hora", "approved": True},
                {"id": "nao", "approved": False, "publish_at": "2026-12-20T18:00:00"},
                {"id": "exemplo", "example": True, "approved": True, "publish_at": "2026-12-20T18:00:00"},
                {
                    "id": "ja-foi",
                    "approved": True,
                    "publish_at": "2026-12-20T18:00:00",
                    "youtube": {"video_id": "abc123"},
                },
            ],
        }
        chosen = [item["id"] for item in select_due(data, now)]
        self.assertEqual(chosen, ["chegou", "sem-hora"])

    def test_duplicate_ids_are_rejected(self):
        from motosempre_publisher.errors import PublisherError

        folder = Path(__file__).resolve().parent / "_tmp_queue"
        folder.mkdir(exist_ok=True)
        path = folder / "dup.yaml"
        path.write_text(
            "items:\n  - id: a\n    title: Um\n  - id: a\n    title: Dois\n",
            encoding="utf-8",
        )
        with self.assertRaises(PublisherError):
            load_queue(path)
        path.unlink()


if __name__ == "__main__":
    unittest.main()
