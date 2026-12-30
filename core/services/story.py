import hashlib

from django.conf import settings
from django.core.cache import cache

from core.models import Book, Playlist
from core.seo import absolute_url
from core.templatetags.core_extras import uk_plural

from .recommendations import book_scope, ranked_tracks
from .remote_image import FetchPolicy, RemoteImageError, fetch_image

COVER_CACHE_PREFIX = "story-cover:"
TRACK_FORMS = "трек,треки,треків"


def cover_policy() -> FetchPolicy:
    return FetchPolicy(
        allowed_types=frozenset(settings.AVATAR_CONTENT_TYPES),
        max_bytes=settings.STORY_COVER_MAX_BYTES,
        timeout=settings.AVATAR_FETCH_TIMEOUT,
        deadline=settings.AVATAR_FETCH_DEADLINE,
        user_agent=settings.EXTERNAL_HTTP_USER_AGENT,
        max_redirects=settings.STORY_COVER_MAX_REDIRECTS,
    )


def cover_image(book: Book) -> tuple[str, bytes] | None:
    if not book.cover_url:
        return None
    key = COVER_CACHE_PREFIX + hashlib.sha256(book.cover_url.encode()).hexdigest()
    cached = cache.get(key)
    if cached is not None:
        return cached or None
    try:
        image = fetch_image(book.cover_url, cover_policy())
    except RemoteImageError:
        cache.set(key, (), settings.STORY_COVER_FAILURE_CACHE_TTL)
        return None
    cache.set(key, image, settings.STORY_COVER_CACHE_TTL)
    return image


def more_label(total: int, shown: int) -> str:
    rest = total - shown
    return f"і ще {rest} {uk_plural(rest, TRACK_FORMS)}" if rest > 0 else ""


def story_payload(*, book: Book, heading: str, eyebrow: str, tracks, total: int, path: str, cover_path: str) -> dict:
    url = absolute_url(path)
    return {
        "siteName": settings.SITE_NAME,
        "eyebrow": eyebrow,
        "heading": heading,
        "book": book.title,
        "author": book.author.name if book.author else "",
        "tracks": [{"title": track.title, "artist": track.artist} for track in tracks],
        "more": more_label(total, len(tracks)),
        "url": url,
        "displayUrl": url.split("://", 1)[-1].rstrip("/"),
        "cover": cover_path if book.cover_url else "",
        "filename": f"{book.slug}-story.png",
    }


def playlist_story(playlist: Playlist, cover_path: str) -> dict:
    tracks = [item.track for item in playlist.items.select_related("track")]
    return story_payload(
        book=playlist.book,
        heading=playlist.title,
        eyebrow="Плейлист до книги",
        tracks=tracks[: settings.STORY_TRACK_LIMIT],
        total=len(tracks),
        path=playlist.get_absolute_url(),
        cover_path=cover_path,
    )


def book_story(book: Book, cover_path: str) -> dict:
    scope, _ = book_scope(book)
    eyebrow = "Музика до книги"
    if book.verified_author_id:
        authored = book.recommendations.filter(user_id=book.verified_author_id)
        if authored.exists():
            scope, eyebrow = authored, "Саундтрек від автора"
    ranking = ranked_tracks(scope, book)
    ids = [row["track_id"] for row in ranking[: settings.STORY_TRACK_LIMIT]]
    found = {item.track_id: item.track for item in scope.filter(track_id__in=ids).select_related("track")}
    return story_payload(
        book=book,
        heading=book.title,
        eyebrow=eyebrow,
        tracks=[found[track_id] for track_id in ids],
        total=ranking.count(),
        path=book.get_absolute_url(),
        cover_path=cover_path,
    )
