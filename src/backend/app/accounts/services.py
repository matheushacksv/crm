from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.utils import timezone
from ninja_jwt.token_blacklist.models import BlacklistedToken, OutstandingToken

from app.accounts.models import User
from app.common.exceptions import Conflict, InvalidData
from app.companies.models import Membership, Role


def _normalize_email(email: str) -> str:
    email = (email or "").strip().lower()
    try:
        validate_email(email)
    except ValidationError as exc:
        raise InvalidData("Enter a valid e-mail address.") from exc
    return email


def _normalize_name(name: str | None) -> str | None:
    name = (name or "").strip()
    return name or None


def _validate_password(password: str, user: User) -> None:
    try:
        validate_password(password, user=user)
    except ValidationError as exc:
        raise InvalidData(list(exc.messages)) from exc


def register_user(*, email: str, password: str, name: str | None = None) -> User:
    email = _normalize_email(email)
    name = _normalize_name(name)
    _validate_password(password, User(email=email, name=name))
    if User.objects.filter(email=email).exists():
        raise Conflict("A user with this e-mail already exists.")
    try:
        with transaction.atomic():
            return User.objects.create_user(email=email, password=password, name=name)
    except IntegrityError as exc:  # concurrent sign-up with the same e-mail
        raise Conflict("A user with this e-mail already exists.") from exc


def update_profile(user: User, *, name: str | None) -> User:
    user.name = _normalize_name(name)
    user.save(update_fields=["name"])
    return user


def revoke_refresh_tokens(user: User) -> None:
    """Blacklist every outstanding refresh token of ``user``.

    Call it inside the same transaction as the change that motivates it. Access
    tokens are stateless and are not revoked: they expire on their own (15 min
    by default).
    """
    with transaction.atomic():
        tokens = OutstandingToken.objects.filter(user=user).exclude(blacklistedtoken__isnull=False)
        BlacklistedToken.objects.bulk_create(
            [BlacklistedToken(token=token) for token in tokens], ignore_conflicts=True
        )


@transaction.atomic
def change_password(user: User, *, current_password: str, new_password: str) -> None:
    if not user.check_password(current_password):
        raise InvalidData("Current password is incorrect.")
    if current_password == new_password:
        raise InvalidData("New password must be different from the current one.")
    _validate_password(new_password, user)
    user.set_password(new_password)
    user.save(update_fields=["password"])
    revoke_refresh_tokens(user)


def ensure_can_deactivate(user: User) -> None:
    """Owners must hand over their companies first, so no tenant is ever left
    without an account owner."""
    owns_active_company = Membership.objects.filter(
        user=user, role=Role.OWNER, company__is_active=True
    ).exists()
    if owns_active_company:
        raise Conflict("You own at least one company. Transfer ownership or delete it first.")


@transaction.atomic
def deactivate_user(user: User) -> None:
    """Soft delete: keeps the account and its history, blocks login."""
    ensure_can_deactivate(user)
    user.is_active = False
    user.deactivated_at = timezone.now()
    user.save(update_fields=["is_active", "deactivated_at"])
    revoke_refresh_tokens(user)


def reactivate_user(user: User) -> None:
    user.is_active = True
    user.deactivated_at = None
    user.save(update_fields=["is_active", "deactivated_at"])
