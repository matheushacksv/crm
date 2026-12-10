import pytest
from ninja_extra.exceptions import NotAuthenticated

from api.endpoints.base import BaseController


def test_current_user_without_request_context_raises():
    with pytest.raises(NotAuthenticated):
        _ = BaseController().current_user
