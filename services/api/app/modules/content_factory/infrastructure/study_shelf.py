"""Puts reviewed factory assets on the shelf of the course published from the same source."""
from __future__ import annotations

import json

from app.modules.library.application.contracts import build_study_pack, course_id_for, shelf_course_id


class LibraryStudyShelf:
    def __init__(self, library_repository):
        self.library = library_repository

    def publish(self, *, editorial_item_id, assets, published_by, published_at) -> dict:
        course_id = shelf_course_id(self.library.get_course(course_id_for(editorial_item_id)))
        pack = build_study_pack((a.id, a.kind.value, a.title, json.loads(a.payload_json)) for a in assets)
        self.library.save_study_pack(course_id=course_id, pack=pack, published_by=published_by, published_at=published_at)
        return {"course_id": course_id, **{name: len(items) for name, items in pack.items()}}
