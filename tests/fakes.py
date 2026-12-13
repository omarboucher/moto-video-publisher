"""Clientes falsos da API. Nenhum teste abre rede nem envia vídeo."""

from __future__ import annotations

import json
from types import SimpleNamespace


class ApiError(Exception):
    def __init__(self, status: int, body: dict):
        super().__init__(f"HTTP {status}")
        self.resp = SimpleNamespace(status=status)
        self.content = json.dumps(body).encode("utf-8")


class Call:
    def __init__(self, payload=None, chunks=None):
        self.payload = payload
        self.chunks = list(chunks or [])

    def execute(self):
        if isinstance(self.payload, Exception):
            raise self.payload
        return self.payload

    def next_chunk(self):
        if not self.chunks:
            raise RuntimeError("sem chunk")
        item = self.chunks.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class Progress:
    def progress(self):
        return 0.5

    resumable_progress = 512
    total_size = 1024


class FakeYouTube:
    def __init__(
        self,
        *,
        privacy="public",
        video_id="abc123XYZ09",
        processing="succeeded",
        thumbnail_error=None,
        custom_url="@seucanal",
        channel_title="Canal de exemplo",
    ):
        self.video_id = video_id
        self.privacy = privacy
        self.processing = processing
        self.thumbnail_error = thumbnail_error
        self.custom_url = custom_url
        self.channel_title = channel_title
        self.insert_calls = []
        self.thumb_calls = []
        self.list_calls = []

    def videos(self):
        return self

    def thumbnails(self):
        return self

    def channels(self):
        return self

    def insert(self, **kwargs):
        self.insert_calls.append(kwargs)
        return Call(chunks=[(Progress(), None), (None, {"id": self.video_id})])

    def list(self, **kwargs):
        self.list_calls.append(kwargs)
        if kwargs.get("mine"):
            return Call(
                payload={
                    "items": [
                        {"snippet": {"title": self.channel_title, "customUrl": self.custom_url}}
                    ]
                }
            )
        return Call(
            payload={
                "items": [
                    {
                        "status": {"privacyStatus": self.privacy, "uploadStatus": "uploaded"},
                        "processingDetails": {"processingStatus": self.processing},
                    }
                ]
            }
        )

    def set(self, **kwargs):
        self.thumb_calls.append(kwargs)
        if self.thumbnail_error:
            raise self.thumbnail_error
        return Call(payload={"items": []})


def media_factory(path, *, mimetype, resumable, chunksize=None):
    return {"path": path, "mimetype": mimetype, "resumable": resumable, "chunksize": chunksize}


class BombYouTube:
    def videos(self):
        raise AssertionError("a API não pode ser chamada")

    def thumbnails(self):
        raise AssertionError("a API não pode ser chamada")

    def channels(self):
        raise AssertionError("a API não pode ser chamada")
