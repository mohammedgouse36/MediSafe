"""
Application configuration for the MediSafe core app.
Initializes MongoDB indexes automatically when Django starts up.
"""

import logging
import os
import sys

from django.apps import AppConfig

logger = logging.getLogger(__name__)


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "core"

    def ready(self) -> None:
        """
        Ensure MongoDB indexes are created on server startup.
        Skips execution during Django's outer autoreloader process and test runs
        (where test suites manage database lifecycle explicitly).
        """
        if "test" in sys.argv:
            return

        # When running `python manage.py runserver`, Django spawns a watcher process
        # and a child worker process (RUN_MAIN="true"). Run index setup once in the worker.
        if "runserver" in sys.argv and os.environ.get("RUN_MAIN") != "true":
            return

        try:
            from core.db.indexes import ensure_indexes

            ensure_indexes()
            logger.info("MediSafe MongoDB indexes verified successfully.")
        except Exception as exc:
            logger.warning(
                "Could not verify MongoDB indexes during startup: %s", exc
            )