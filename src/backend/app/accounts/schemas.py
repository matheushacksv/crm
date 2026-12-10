from datetime import datetime
from typing import Annotated

from ninja import Schema
from pydantic import StringConstraints

UserName = Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)]


class UserRegisterIn(Schema):
    email: str
    password: str
    name: UserName | None = None


class UserPatch(Schema):
    name: UserName | None = None


class ChangePasswordIn(Schema):
    current_password: str
    new_password: str


class UserOut(Schema):
    id: int
    email: str
    name: str | None
    joined_at: datetime
