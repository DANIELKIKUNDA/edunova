from __future__ import annotations

import uuid

from ..domain.headings import heading_level, is_heading
from ..domain.model import DocumentSection, ExtractedPage
from ..domain.text_metrics import dominant_font_size

def build_sections(pages: tuple[ExtractedPage, ...]) -> tuple[DocumentSection, ...]:
    baseline = dominant_font_size(pages)
    candidates: list[tuple[str, int, int, float]] = []
    seen: set[tuple[str, int]] = set()
    for page in pages:
        for span in page.spans:
            title = " ".join(span.text.split()).strip(" .:-")
            if not is_heading(span, title, baseline):
                continue
            key = (title.casefold(), page.number)
            if key in seen:
                continue
            seen.add(key)
            level = heading_level(title, span.font_size, baseline)
            candidates.append((title, page.number, level, span.y0))
    candidates.sort(key=lambda item: (item[1], item[3]))

    if not candidates:
        # Deterministic fallback: one section per page range keeps navigation useful.
        return tuple(
            DocumentSection(
                id=f"sec-{page.number}",
                title=f"Page {page.number}",
                level=1,
                start_page=page.number,
                end_page=page.number,
            )
            for page in pages
            if page.text.strip()
        )

    sections: list[DocumentSection] = []
    parent_stack: list[tuple[int, str]] = []
    for index, (title, start_page, level, _) in enumerate(candidates):
        next_page = candidates[index + 1][1] if index + 1 < len(candidates) else pages[-1].number
        end_page = max(start_page, next_page - (1 if next_page > start_page else 0))
        while parent_stack and parent_stack[-1][0] >= level:
            parent_stack.pop()
        parent_id = parent_stack[-1][1] if parent_stack else None
        section_id = f"sec-{uuid.uuid5(uuid.NAMESPACE_URL, f'{start_page}:{level}:{title}').hex[:14]}"
        sections.append(DocumentSection(section_id, title, level, start_page, end_page, parent_id))
        parent_stack.append((level, section_id))
    return tuple(sections)
