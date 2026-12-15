from uuid import UUID

from django.db import transaction
from django.db.models import Q, QuerySet

from app.accounts.models import User
from app.activities.services import create_default_activity_types
from app.common.exceptions import Conflict, NotAllowed, NotFound
from app.companies.models import Company, Membership, Role
from app.deals.services import create_default_lost_reasons
from app.pipelines.services import create_default_pipeline

# ---------- Queries (tenant resolution) ----------


def list_memberships(user: User) -> QuerySet[Membership]:
    """The user's active companies, each with the user's role in it."""
    return (
        Membership.objects.active()
        .filter(user=user)
        .select_related("company")
        .order_by("company__name")
    )


def get_membership(user: User, company_id: UUID) -> Membership:
    """Resolve the tenant for a request. Non-members get NotFound, never
    NotAllowed, so the API doesn't leak that a company exists."""
    membership = list_memberships(user).filter(company_id=company_id).first()
    if membership is None:
        raise NotFound("Company not found.")
    return membership


def list_members(actor: Membership, *, filters: Q | None = None) -> QuerySet[Membership]:
    return (
        Membership.objects.active()
        .filter(company_id=actor.company_id)
        .filter(filters or Q())
        .select_related("user")
        .order_by("user__email")
    )


def get_member(actor: Membership, user_id: int) -> Membership:
    member = list_members(actor).filter(user_id=user_id).first()
    if member is None:
        raise NotFound("Member not found.")
    return member


# ---------- Membership limits ----------
# A user owns at most one active company and is a non-owner member of at most
# one other active company. Not a DB constraint: it depends on company activity.


def ensure_can_own_company(
    user_id: int,
    *,
    exclude_company_id: UUID | None = None,
    message: str = "This user already owns another company.",
) -> None:
    owned = Membership.objects.active().filter(user_id=user_id, role=Role.OWNER)
    if owned.exclude(Q(company_id=exclude_company_id)).exists():
        raise Conflict(message)


def ensure_can_join_company(
    user_id: int,
    company_id: UUID | None,
    *,
    message: str = "This user already belongs to another company.",
) -> None:
    joined = Membership.objects.active().filter(user_id=user_id).exclude(role=Role.OWNER)
    if joined.exclude(Q(company_id=company_id)).exists():
        raise Conflict(message)


def ensure_membership_allowed(user_id: int, company_id: UUID | None, role: str) -> None:
    """Both limits for one (user, company, role); the admin calls this."""
    if role == Role.OWNER:
        ensure_can_own_company(user_id, exclude_company_id=company_id)
    else:
        ensure_can_join_company(user_id, company_id)


# ---------- Company ----------


@transaction.atomic
def create_company(*, owner: User, name: str) -> Membership:
    ensure_can_own_company(owner.pk, message="You already own a company.")
    company = Company.objects.create(name=name)
    membership = Membership.objects.create(user=owner, company=company, role=Role.OWNER)
    create_default_pipeline(company)
    create_default_activity_types(company)
    create_default_lost_reasons(company)
    return membership


def update_company(*, actor: Membership, **fields) -> Company:
    if not actor.can_manage:
        raise NotAllowed("Only owners and admins can update the company.")
    company = actor.company
    if fields:
        for field, value in fields.items():
            setattr(company, field, value)
        company.save(update_fields=[*fields, "updated_at"])
    return company


def deactivate_company(*, actor: Membership) -> None:
    """Soft delete: keeps the tenant's CRM data, hides it from every member."""
    if not actor.is_owner:
        raise NotAllowed("Only the account owner can delete the company.")
    set_company_active(actor.company, active=False)


def set_company_active(company: Company, *, active: bool) -> Company:
    """Staff-level toggle (no actor): used by the API soft delete and the admin."""
    company.is_active = active
    company.save(update_fields=["is_active", "updated_at"])
    return company


# ---------- Members ----------


def add_member(*, actor: Membership, email: str, role: Role) -> Membership:
    if not actor.can_manage:
        raise NotAllowed("Only owners and admins can add members.")
    if not actor.can_assign(role):
        raise NotAllowed(f"You cannot add members with role '{role}'.")
    user = User.objects.filter(email=email.strip().lower(), is_active=True).first()
    if user is None:
        raise NotFound("User not found.")
    if Membership.objects.filter(company_id=actor.company_id, user=user).exists():
        raise Conflict("User is already a member of this company.")
    ensure_can_join_company(user.pk, actor.company_id)
    return Membership.objects.create(company_id=actor.company_id, user=user, role=role)


def change_role(*, actor: Membership, target: Membership, role: Role) -> Membership:
    if target.pk == actor.pk:
        raise NotAllowed("You cannot change your own role.")
    if target.is_owner:
        raise NotAllowed("The account owner's role cannot be changed. Transfer ownership instead.")
    if not actor.outranks(target) or not actor.can_assign(role):
        raise NotAllowed("You cannot change this member's role.")
    target.role = role
    target.save(update_fields=["role"])
    return target


def remove_member(*, actor: Membership, target: Membership) -> None:
    if target.is_owner:
        raise NotAllowed("The account owner cannot be removed. Transfer ownership first.")
    is_leaving = target.pk == actor.pk
    if not is_leaving and not actor.outranks(target):
        raise NotAllowed("You cannot remove this member.")
    target.delete()


@transaction.atomic
def transfer_ownership(*, actor: Membership, target: Membership) -> Membership:
    if not actor.is_owner:
        raise NotAllowed("Only the account owner can transfer ownership.")
    if target.pk == actor.pk:
        raise Conflict("You already own this company.")
    ensure_can_own_company(target.user_id, exclude_company_id=actor.company_id)
    # The old owner stays on as admin: a second non-owner membership.
    ensure_can_join_company(
        actor.user_id,
        actor.company_id,
        message="You already belong to another company. Leave it before transferring ownership.",
    )
    # Demote first: the DB allows a single owner per company.
    actor.role = Role.ADMIN
    actor.save(update_fields=["role"])
    target.role = Role.OWNER
    target.save(update_fields=["role"])
    return target
