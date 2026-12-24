"""Send due push notifications (new TP, new course document, results, reminders).

Run exactly one copy of this worker: intents are marked delivered after sending,
without a lease, so two copies could send the same notification twice.
Without FCM credentials the push sender is disabled and each pass is a no-op.
"""
from __future__ import annotations

import logging
import os
import signal
import threading

from app.runtime import runtime

log = logging.getLogger("edunova.push_dispatcher")


def run() -> None:
    interval = max(15.0, float(os.getenv("PUSH_DISPATCH_INTERVAL_SECONDS", "60")))
    stop = threading.Event()

    def _stop(*_):
        stop.set()

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    while not stop.is_set():
        try:
            result = runtime.engagement_commands.dispatch_due_push(limit=200)
            if result.get("sent") or result.get("invalid_tokens"):
                log.info("push dispatch %s", result)
        except Exception:
            log.exception("push dispatch failed")
        stop.wait(interval)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run()
