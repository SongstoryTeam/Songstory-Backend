from django.db import transaction

from core.models import Follow, PlaylistLike, TrackLike


@transaction.atomic
def toggle(model, **lookup) -> bool:
    obj, created = model.objects.get_or_create(**lookup)
    if not created:
        obj.delete()
    return created


def toggle_track_like(user, book, track) -> tuple[bool, int]:
    active = toggle(TrackLike, user=user, book=book, track=track)
    return active, TrackLike.objects.filter(book=book, track=track).count()


def toggle_playlist_like(user, playlist) -> tuple[bool, int]:
    active = toggle(PlaylistLike, user=user, playlist=playlist)
    return active, playlist.likes.count()


def toggle_follow(user, **target) -> tuple[bool, int]:
    active = toggle(Follow, follower=user, **target)
    return active, Follow.objects.filter(**target).count()


def follow_state(user, **target) -> dict:
    followers = Follow.objects.filter(**target)
    return {
        "active": user.is_authenticated and followers.filter(follower=user).exists(),
        "count": followers.count(),
    }
