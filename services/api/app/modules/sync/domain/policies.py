"""Rules about a whole push batch or a client cursor."""


def ensure_valid_cursor(cursor: int) -> None:
    if cursor < 0:
        raise ValueError("invalid_sync_cursor")


def ensure_batch_size(count: int, maximum: int) -> None:
    if count > maximum:
        raise ValueError("sync_batch_too_large")


def ensure_unique_in_batch(mutation_id: str, seen: set[str]) -> None:
    """Remembers the id; a batch cannot carry the same mutation twice."""
    if mutation_id in seen:
        raise ValueError("duplicate_mutation_id_in_batch")
    seen.add(mutation_id)
