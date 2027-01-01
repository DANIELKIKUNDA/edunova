"""What a student receives to study a course, built from reviewed factory assets."""
from __future__ import annotations

SUMMARY_KINDS = {"summary_express": "express", "summary_detailed": "complete", "complement": "complement"}
CHOICES = 5
WORDS_PER_MINUTE = 180


def shelf_course_id(course) -> str:
    """Material goes on a course students can already see."""
    if course is None or not course.is_published:
        raise ValueError("study_pack_course_not_published")
    return course.id


def course_id_for(editorial_item_id: str) -> str:
    return f"editorial-{editorial_item_id}"


def _summary_body(payload: dict) -> str:
    if payload.get("notes"):
        return "\n\n".join(f"{note['title']} (page {note['page']})\n{note['text']}" for note in payload["notes"])
    points = payload.get("points")
    if points:
        return "\n".join(f"• {point['text']}" for point in points)
    if payload.get("paragraphs"):
        return "\n\n".join(payload["paragraphs"])
    return str(payload.get("text", "")).strip()


def build_study_pack(assets) -> dict:
    """`assets` yields (id, kind, title, payload).

    Cards and questions are kept only when written from a quoted passage: the automatic
    drafts produced without a writer are not worth a student's time.
    """
    pack: dict[str, list] = {"summaries": [], "flashcards": [], "questions": [], "exercises": []}
    for asset_id, kind, title, payload in assets:
        page = int(payload.get("page", 1))
        written = bool(payload.get("quote"))
        if kind in SUMMARY_KINDS:
            body = _summary_body(payload)
            if body:
                pack["summaries"].append({
                    "id": asset_id, "kind": SUMMARY_KINDS[kind], "title": title, "body": body,
                    "minutes": max(1, round(len(body.split()) / WORDS_PER_MINUTE)),
                })
        elif kind == "flashcard" and written:
            pack["flashcards"].append({"id": asset_id, "front": payload["front"], "back": payload["back"], "page": page})
        elif kind == "quiz" and written and len(payload.get("choices") or ()) == CHOICES:
            pack["questions"].append({
                "id": asset_id, "prompt": payload["question"], "choices": list(payload["choices"]),
                "correct_index": "ABCDE".index(payload["correct"]),
                "explanation": payload.get("explanation", ""), "page": page,
            })
        elif kind == "exercise" and written:
            pack["exercises"].append({
                "id": asset_id, "question": payload["question"], "answer": payload["answer"],
                "points": int(payload["points"]), "page": page,
            })
    if not any(pack.values()):
        raise ValueError("study_pack_empty")
    return pack
