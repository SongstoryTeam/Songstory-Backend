from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_GET

from core.models import Playlist, Recommendation
from core.services import queue as queue_service
from core.services.recommendations import book_scope, chapter_scope
from core.views.books import get_visible_book
from core.views.music import resolve_chapter

READER_PARAM = "by"


@require_GET
def book_queue(request, slug: str):
    book = get_visible_book(request, slug)
    chapter = resolve_chapter(request, book)
    if chapter:
        scope, title = chapter_scope(book, chapter), f"{book.title}: {chapter.display_title}"
    else:
        scope, title = book_scope(book)[0], book.title
    username = request.GET.get(READER_PARAM)
    if username:
        scope = Recommendation.objects.filter(book=book, user__username=username)
        title = f"{book.title} · {username}"
    return JsonResponse({"title": title, "tracks": queue_service.scope_queue(scope, book)})


@require_GET
def playlist_queue(request, pk: int):
    playlist = get_object_or_404(Playlist.objects.select_related("book"), pk=pk)
    if not playlist.book.is_visible_to(request.user):
        raise Http404
    return JsonResponse({"title": playlist.title, "tracks": queue_service.playlist_queue(playlist)})
