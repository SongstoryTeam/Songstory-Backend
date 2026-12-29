from django.contrib.auth.decorators import login_required
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_POST

from core.models import Author, Playlist
from core.ratelimits import rate_limited
from core.services import reactions
from core.services.recommendations import book_tracks
from core.utils.redirects import safe_redirect_target
from core.views.books import get_visible_book
from core.views.people import get_reader

JSON_MIME = "application/json"
HTML_MIME = "text/html"


def respond(request, result: tuple[bool, int], fallback):
    active, count = result
    if request.get_preferred_type([HTML_MIME, JSON_MIME]) == JSON_MIME:
        return JsonResponse({"active": active, "count": count})
    return redirect(safe_redirect_target(request, fallback))


@login_required
@require_POST
@rate_limited("like")
def like_track(request, slug: str, track_id: int):
    book = get_visible_book(request, slug)
    track = get_object_or_404(book_tracks(book), pk=track_id)
    return respond(request, reactions.toggle_track_like(request.user, book, track), book)


@login_required
@require_POST
@rate_limited("like")
def like_playlist(request, pk: int):
    playlist = get_object_or_404(Playlist.objects.select_related("book"), pk=pk)
    if not playlist.book.is_visible_to(request.user) or playlist.user_id == request.user.pk:
        raise Http404
    return respond(request, reactions.toggle_playlist_like(request.user, playlist), playlist)


@login_required
@require_POST
@rate_limited("follow")
def follow_book(request, slug: str):
    book = get_visible_book(request, slug)
    return respond(request, reactions.toggle_follow(request.user, book=book), book)


@login_required
@require_POST
@rate_limited("follow")
def follow_author(request, slug: str):
    author = get_object_or_404(Author, slug=slug)
    return respond(request, reactions.toggle_follow(request.user, author=author), author)


@login_required
@require_POST
@rate_limited("follow")
def follow_reader(request, username: str):
    reader = get_reader(request.user, username)
    if reader.pk == request.user.pk:
        raise Http404
    return respond(request, reactions.toggle_follow(request.user, reader=reader), "core:home")
