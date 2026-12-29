from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db.models import Max, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render

from core import seo
from core.forms import AuthorProfileForm
from core.models import Author, Book, Playlist, Recommendation
from core.ratelimits import rate_limited
from core.services import authors as author_service
from core.services import privacy, reactions
from core.services.recommendations import build_groups, with_relations
from core.utils.pagination import paginate


def get_reader(viewer, username: str) -> User:
    reader = get_object_or_404(User.objects.select_related("profile"), username=username, is_active=True)
    if not privacy.can_view_page(viewer, reader):
        raise Http404
    return reader


def sections(books, scope, viewer) -> list[dict]:
    by_book: dict[int, list] = {}
    for item in with_relations(scope):
        by_book.setdefault(item.book_id, []).append(item)
    return [
        {"book": book, "groups": build_groups(by_book[book.pk], book, viewer)} for book in books if book.pk in by_book
    ]


def author_detail(request, slug: str):
    author = get_object_or_404(Author, slug=slug)
    books = list(
        Book.objects.listed_for(request.user)
        .filter(author=author)
        .select_related("author", "verified_author")
        .with_recommendation_count()
        .order_by("-created_at", "-pk")
    )
    can_edit = author.can_edit(request.user)
    if not books and not can_edit:
        raise Http404
    links = author_service.profile_links(author)
    return render(
        request,
        "core/author_detail.html",
        {
            "author": author,
            "books": books,
            "links": links,
            "soundtrack": sections(books, author_service.soundtrack_scope(books), request.user),
            "can_edit": can_edit,
            "follow": reactions.follow_state(request.user, author=author),
            "indexable": any(book.is_approved and book.tracks_total for book in books),
            "meta_description": seo.author_description(author, books),
            "structured_data": seo.author_json_ld(author, [url for _, url in links]),
        },
    )


@login_required
@rate_limited("author_edit")
def author_edit(request, slug: str):
    author = get_object_or_404(Author, slug=slug)
    if not author.can_edit(request.user):
        raise Http404
    form = AuthorProfileForm(request.POST or None, author=author)
    if request.method == "POST" and form.is_valid():
        author_service.update_profile(
            author, photo_url=form.cleaned_data["photo_url"], bio=form.cleaned_data["bio"], links=form.links()
        )
        messages.success(request, "Сторінку письменника оновлено.")
        return redirect(author)
    return render(request, "core/author_edit.html", {"author": author, "form": form})


def reader_detail(request, username: str):
    reader = get_reader(request.user, username)
    books = (
        Book.objects.listed_for(request.user)
        .filter(recommendations__user=reader)
        .annotate(latest=Max("recommendations__created_at", filter=Q(recommendations__user=reader)))
        .select_related("author", "verified_author")
        .order_by("-latest", "-pk")
    )
    pagination = paginate(books, request.GET.get("page"), settings.READER_BOOKS_PAGE_SIZE)
    page_books = list(pagination.page.object_list)
    playlists = (
        Playlist.objects.filter(user=reader, book__in=Book.objects.listed_for(request.user))
        .select_related("book")
        .ranked()
    )
    return render(
        request,
        "core/reader_detail.html",
        {
            "reader": reader,
            "playlists": playlists,
            "sections": sections(
                page_books, Recommendation.objects.filter(user=reader, book__in=page_books), request.user
            ),
            "page": pagination.page,
            "page_range": pagination.page_range,
            "authored_books": author_service.authored_by(reader, request.user),
            "follow": reactions.follow_state(request.user, reader=reader),
            "is_self": request.user.pk == reader.pk,
            "is_private": privacy.is_page_private(reader),
        },
    )
