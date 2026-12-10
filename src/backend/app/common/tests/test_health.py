from unittest.mock import patch

import pytest
from django.db import OperationalError

from app.common.health import check_database


@pytest.mark.django_db
def test_check_database_true_on_real_db():
    assert check_database() is True


def test_check_database_false_when_cursor_fails(caplog):
    with patch("app.common.health.connection.cursor", side_effect=OperationalError("down")):
        assert check_database() is False
    assert "Database health check failed" in caplog.text
