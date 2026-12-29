from django.conf import settings
from django.core.cache import cache
from django.db.models import Q
from django.utils import timezone

from core.models import Book, Follow, Notification
from core.services.privacy import is_page_private


UNREAD_CACHE_KEY = "notifications:unread:{}"


def forget_unread(user_ids) -> None:
    cache.delete_many([UNREAD_CACHE_KEY.format(pk) for pk in user_ids])


def recipients_for(book: Book, actor) -> set[int]:
    condition = Q(book=book)
    if not is_page_private(actor):
        condition |= Q(reader=actor)
    if book.author_id:
        condition |= Q(author_id=book.author_id)
    recipients = set(Follow.objects.filter(condition).values_list("follower_id", flat=True))
    if book.verified_author_id:
        recipients.add(book.verified_author_id)
    recipients.discard(actor.pk)
    return recipients


def publish(kind: str, actor, book: Book, **details) -> None:
    if not book.is_approved:
        return
    recipients = recipients_for(book, actor)
    if not recipients:
        return
    event = {"kind": kind, "book": book, "chapter": None, "track": None, "playlist": None, **details}
    lookup = {f"{name}__isnull" if value is None else name: True if value is None else value for name, value in event.items()}
    already = set(
        Notification.objects.filter(recipient_id__in=recipients, read_at__isnull=True, **lookup).values_list(
            "recipient_id", flat=True
        )
    )
    Notification.objects.bulk_create(
        [Notification(recipient_id=pk, actor=actor, **event) for pk in sorted(recipients - already)]
    )
    forget_unread(recipients - already)


def track_recommended(recommendation) -> None:
    publish(
        Notification.Kind.TRACK,
        recommendation.user,
        recommendation.book,
        chapter=recommendation.chapter,
        track=recommendation.track,
    )


def playlist_created(playlist) -> None:
    publish(Notification.Kind.PLAYLIST, playlist.user, playlist.book, playlist=playlist)


def visible_to(user):
    return Notification.objects.filter(recipient=user, book__in=Book.objects.visible_to(user))


def unread_count(user) -> int:
    return cache.get_or_set(
        UNREAD_CACHE_KEY.format(user.pk),
        lambda: visible_to(user).filter(read_at__isnull=True).count(),
        settings.NOTIFICATION_BADGE_CACHE_TTL,
    )


def inbox(user):
    return visible_to(user).select_related("actor__profile", "book", "chapter__book", "track", "playlist")


def mark_read(user, notifications) -> None:
    unread = [item.pk for item in notifications if item.read_at is None]
    if unread:
        visible_to(user).filter(pk__in=unread).update(read_at=timezone.now())
        forget_unread([user.pk])
