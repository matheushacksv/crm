"""Domain errors raised by the services layer.

Services never know about HTTP; the API maps these to responses in one place
(see `api/api.py`).
"""


class ServiceError(Exception):
    status_code = 400

    def __init__(self, detail: str | list[str]):
        self.detail = detail
        super().__init__(detail if isinstance(detail, str) else "; ".join(detail))


class InvalidData(ServiceError):
    status_code = 422


class NotAllowed(ServiceError):
    status_code = 403


class NotFound(ServiceError):
    status_code = 404


class Conflict(ServiceError):
    status_code = 409
