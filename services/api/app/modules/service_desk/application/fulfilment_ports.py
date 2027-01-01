"""Closing a service request from another context, inside the caller's unit of work."""
from typing import Protocol


class RequestFulfilment(Protocol):
    def fulfil(self, transaction, *, request, expected_version: int, output_ref: str, output_sha256: str,
               event) -> bool:
        """False when the request is no longer approved at `expected_version`."""
