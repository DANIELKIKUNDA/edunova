"""Copies rows into the immutable read models that contexts publish."""
from dataclasses import fields


def view(model, row):
    return model(**{field.name: getattr(row, field.name) for field in fields(model)}) if row is not None else None


def views(model, rows):
    return tuple(view(model, row) for row in rows)


def chunks(values, size=500):
    """Keeps `IN (...)` lists below the database's bound-parameter limit."""
    values = list(values)
    for start in range(0, len(values), size):
        yield values[start:start + size]
