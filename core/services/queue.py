from core import limits
from core.models import Book, Playlist, Track
from core.services.music_links import media_id
from core.services.recommendations import ranked_tracks


def serialize(track: Track) -> dict:
    return {
        "id": track.pk,
        "title": track.title,
        "artist": track.artist,
        "platform": track.platform,
        "media": media_id(track.platform, track.external_id),
        "embed": track.embed_url,
        "url": track.url,
    }


def scope_queue(scope, book: Book) -> list[dict]:
    ids = [row["track_id"] for row in ranked_tracks(scope, book)[: limits.QUEUE_MAX_TRACKS]]
    tracks = Track.objects.in_bulk(ids)
    return [serialize(tracks[pk]) for pk in ids]


def playlist_queue(playlist: Playlist) -> list[dict]:
    items = playlist.items.select_related("track")[: limits.QUEUE_MAX_TRACKS]
    return [serialize(item.track) for item in items]
