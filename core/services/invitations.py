import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from core import audit, limits
from core.models import Author, AuthorInvitation, Book

from .authorship import grant_authorship

NO_FREE_BOOKS = "У цього письменника немає опублікованих книг без підтвердженого автора."
NOT_OPEN = "Це запрошення вже недійсне."


class InvitationError(Exception):
    pass


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def claimable_books(author: Author, user=None):
    free = Q(verified_author__isnull=True)
    if user is not None:
        free |= Q(verified_author=user)
    return Book.objects.filter(free, author=author, is_approved=True).order_by("title", "pk")


def create_invitation(author: Author, inviter, contact: str) -> tuple[AuthorInvitation, str]:
    if not claimable_books(author).exists():
        raise InvitationError(NO_FREE_BOOKS)
    token = secrets.token_urlsafe(limits.INVITATION_TOKEN_BYTES)
    invitation = AuthorInvitation.objects.create(
        author=author,
        contact=contact,
        created_by=inviter,
        token_hash=token_hash(token),
        expires_at=timezone.now() + timedelta(days=settings.AUTHOR_INVITATION_DAYS),
    )
    audit.record(inviter, [invitation], audit.ADDITION, "Створено запрошення письменника")
    return invitation, token


def find_open(token: str) -> AuthorInvitation | None:
    invitation = AuthorInvitation.objects.select_related("author").filter(token_hash=token_hash(token)).first()
    if invitation is None or invitation.state != AuthorInvitation.State.OPEN:
        return None
    return invitation


@transaction.atomic
def accept(invitation_pk: int, user) -> list[Book]:
    invitation = AuthorInvitation.objects.select_for_update().get(pk=invitation_pk)
    if invitation.state != AuthorInvitation.State.OPEN:
        raise InvitationError(NOT_OPEN)
    books = list(claimable_books(invitation.author, user).select_for_update(of=("self",)))
    if not books:
        raise InvitationError(NO_FREE_BOOKS)
    for book in books:
        grant_authorship(user, book)
    invitation.accepted_by = user
    invitation.accepted_at = timezone.now()
    invitation.save(update_fields=["accepted_by", "accepted_at"])
    return books


def revoke(invitation: AuthorInvitation, actor) -> bool:
    revoked = AuthorInvitation.objects.filter(
        pk=invitation.pk, accepted_at__isnull=True, revoked_at__isnull=True
    ).update(revoked_at=timezone.now())
    if revoked:
        audit.record(actor, [invitation], audit.CHANGE, "Відкликано запрошення письменника")
    return bool(revoked)
