"""One process with threads: sign-in limits are counted in memory."""

import logging
import threading

bind = "0.0.0.0:8000"
threads = 8
timeout = 60
accesslog = "-"
access_log_format = "%(t)s %(m)s %(U)s %(s)s"  # no addresses of visitors, no search words


def on_starting(server):
    """The health check asks every few seconds. That would hide the first link in the log."""
    log = logging.getLogger("gunicorn.access")
    log.addFilter(lambda record: "/api/health" not in record.getMessage())


def post_worker_init(worker):
    from moneylamp.backup import keep_saving

    threading.Thread(target=keep_saving, daemon=True).start()
