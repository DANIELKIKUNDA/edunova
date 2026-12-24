"""Rules on the source material of a factory run."""


def ensure_document_processed(result, document):
    if not result or not document:
        raise ValueError('processed_ingestion_document_required')


def usable_pages(pages):
    """Pages with text, whitespace collapsed; a source without any cannot feed the factory."""
    normalized = [{'number': int(p.get('number', i + 1)), 'text': ' '.join(str(p.get('text', '')).split())}
                  for i, p in enumerate(pages) if str(p.get('text', '')).strip()]
    if not normalized:
        raise ValueError('factory_source_has_no_usable_text')
    return normalized
