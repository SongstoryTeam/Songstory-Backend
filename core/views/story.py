from django.conf import settings
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils.cache import patch_cache_control

from core.models import Book, Playlist
from core.ratelimits import rate_limited
from core.services import story as story_service
from core.views.books import get_visible_book


def approved_book(request, slug: str) -> Book:
    book = get_visible_book(request, slug)
    if not book.is_approved:
        raise Http404
    return book


def cover_path(book: Book) -> str:
    return reverse("core:story_cover", kwargs={"slug": book.slug})


@rate_limited("story", methods=("GET",), json=True)
def book_story(request, slug: str):
    book = approved_book(request, slug)
    return JsonResponse(story_service.book_story(book, cover_path(book)))


@rate_limited("story", methods=("GET",), json=True)
def playlist_story(request, pk: int):
    playlist = get_object_or_404(Playlist.objects.select_related("book__author"), pk=pk, book__is_approved=True)
    return JsonResponse(story_service.playlist_story(playlist, cover_path(playlist.book)))


@rate_limited("story", methods=("GET",), json=True)
def story_cover(request, slug: str):
    image = story_service.cover_image(approved_book(request, slug))
    if image is None:
        raise Http404
    content_type, body = image
    response = HttpResponse(body, content_type=content_type)
    response["X-Content-Type-Options"] = "nosniff"
    patch_cache_control(response, public=True, max_age=settings.STORY_COVER_CACHE_TTL)
    return response
