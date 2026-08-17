"""Background job worker. Claims extract/chunk/index jobs from the jobs table.

Run:  python -m app.worker
The API also drains this queue on a background thread so local uploads work
without a second process.
"""

from __future__ import annotations

import logging
import threading
import time

from app.modules.retrieval.services.worker import process_one

log = logging.getLogger("medcore.knowledge.worker")
_stop = threading.Event()
_thread: threading.Thread | None = None


def run(poll_seconds: float = 1.5) -> None:
    log.info("MedCore Knowledge worker started")
    while not _stop.is_set():
        try:
            if not process_one():
                _stop.wait(poll_seconds)
        except Exception:
            log.exception("Worker loop error")
            _stop.wait(min(poll_seconds * 4, 10))


def start_background() -> None:
    global _thread
    if _thread and _thread.is_alive():
        return
    _stop.clear()
    _thread = threading.Thread(target=run, name="knowledge-jobs", daemon=True)
    _thread.start()


def stop_background() -> None:
    _stop.set()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    try:
        run()
    except KeyboardInterrupt:
        stop_background()
