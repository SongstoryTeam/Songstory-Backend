from django.conf import settings
from django.core import signing
from django.db.models import Q
from django.utils import timezone
from django.utils.crypto import salted_hmac

from core import limits
from core.models import AuthorVerification, Book, UserProfile

CODE_SALT = "core.authorship.code"
PUBLISHER_SALT = "core.authorship.publisher"


def grant_authorship(user, book: Book) -> None:
    book.verified_author = user
    book.save(update_fields=["verified_author"])
    profile = UserProfile.objects.for_user(user)
    profile.is_verified_author = True
    profile.save(update_fields=["is_verified_author"])


def proof_code(user, book: Book) -> str:
    digest = salted_hmac(CODE_SALT, f"{user.pk}:{book.pk}").hexdigest()
    return digest[: limits.PROOF_CODE_LENGTH].upper()


def is_free_email(address: str) -> bool:
    return address.rsplit("@", 1)[-1].lower() in settings.AUTHOR_PROOF_FREE_EMAIL_DOMAINS


def publisher_token(verification: AuthorVerification) -> str:
    return signing.dumps([verification.pk, verification.publisher_email], salt=PUBLISHER_SALT)


def pending_publisher_request(token: str) -> AuthorVerification | None:
    try:
        pk, email = signing.loads(token, salt=PUBLISHER_SALT, max_age=settings.AUTHOR_PROOF_LINK_TTL)
    except signing.BadSignature:
        return None
    return (
        AuthorVerification.objects.select_related("user", "book__author")
        .filter(
            Q(status=AuthorVerification.Status.PENDING),
            pk=pk,
            publisher_email=email,
            method=AuthorVerification.Method.PUBLISHER_EMAIL,
        )
        .first()
    )


def confirm_by_publisher(verification: AuthorVerification) -> None:
    AuthorVerification.objects.filter(pk=verification.pk, publisher_confirmed_at__isnull=True).update(
        publisher_confirmed_at=timezone.now()
    )
