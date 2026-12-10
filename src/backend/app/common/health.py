import logging

from django.db import Error, connection

logger = logging.getLogger(__name__)


def check_database() -> bool:
    """Return True if the default database answers ``SELECT 1``."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Error:
        logger.exception("Database health check failed")
        return False
    return True
