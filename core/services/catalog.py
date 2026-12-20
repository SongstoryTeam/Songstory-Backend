from dataclasses import dataclass

from django.conf import settings
from django.core.paginator import Page
from django.db.models import Case, Count, IntegerField, Q, Value, When

from core.models import Book, Genre, listing_condition
from core.utils.pagination import paginate

from .books import find_duplicate
from .external import ExternalBook


SORT_OPTIONS = {
    "new": ("Нові", ("-created_at", "-pk")),
    "popular": ("За рекомендаціями", ("-recommendations_total", "-created_at")),
    "title": ("За назвою", ("title",)),
}
DEFAULT_SORT = "new"


def visible_books(user):
    return Book.objects.listed_for(user).select_related("author", "genre")


def home_shelves(user) -> list[dict]:
    size = settings.HOME_SHELF_SIZE
    base = visible_books(user).with_recommendation_count()
    return [
        {"key": "new", "title": "Нові в каталозі", "books": list(base.order_by("-created_at", "-pk")[:size])},
        {
            "key": "popular",
            "title": "Найбільше рекомендацій",
            "books": list(base.filter(recommendations_total__gt=0).order_by("-recommendations_total", "-created_at")[:size]),
        },
        {
            "key": "empty",
            "title": "Ще без музики — додайте першу",
            "books": list(base.filter(recommendations_total=0).order_by("-created_at", "-pk")[:size]),
        },
    ]


@dataclass(frozen=True)
class CatalogResult:
    page: Page
    sort: str
    genre: str
    with_music: bool
    page_range: list

    @property
    def total(self) -> int:
        return self.page.paginator.count

    @property
    def is_filtered(self) -> bool:
        return bool(self.genre) or self.with_music


def catalog_page(user, *, genre_slug: str, sort: str, with_music: bool, page_number: str | int) -> CatalogResult:
    sort_key = sort if sort in SORT_OPTIONS else DEFAULT_SORT
    queryset = visible_books(user).with_recommendation_count()
    if genre_slug:
        queryset = queryset.filter(genre__slug=genre_slug)
    if with_music:
        queryset = queryset.filter(recommendations_total__gt=0)
    queryset = queryset.order_by(*SORT_OPTIONS[sort_key][1])
    pagination = paginate(queryset, page_number, settings.CATALOG_PAGE_SIZE)
    return CatalogResult(
        page=pagination.page,
        sort=sort_key,
        genre=genre_slug,
        with_music=with_music,
        page_range=pagination.page_range,
    )


def genres_in_use(user):
    return Genre.objects.annotate(books_total=Count("books", filter=listing_condition(user, "books__"))).filter(
        books_total__gt=0
    )


def listed_total(user) -> int:
    return Book.objects.listed_for(user).count()


def search_local(user, query: str, limit: int):
    return list(visible_books(user).search(query)[:limit])


def exclude_known(items: list[ExternalBook]) -> list[ExternalBook]:
    if not items:
        return []
    known_ids = set(
        Book.objects.filter(google_books_id__in=[item.external_id for item in items]).values_list(
            "google_books_id", flat=True
        )
    )
    return [
        item
        for item in items
        if item.external_id not in known_ids and find_duplicate(item.title, item.author, item.isbn) is None
    ]


def genre_music_total(genre: Genre) -> int:
    """Скільки опублікованих книг жанру вже мають музику (це те, що можна віддати пошуковику)."""
    return Book.objects.filter(is_approved=True, genre=genre, recommendations__isnull=False).distinct().count()


def popular_with_music(user, limit: int) -> list[Book]:
    return list(
        visible_books(user)
        .with_recommendation_count()
        .filter(recommendations_total__gt=0)
        .order_by("-recommendations_total", "-created_at")[:limit]
    )


def related_books(user, book: Book, limit: int) -> list[Book]:
    """Книги того ж жанру чи автора: спершу того самого автора, далі за кількістю рекомендацій."""
    related = Q()
    if book.genre_id:
        related |= Q(genre_id=book.genre_id)
    if book.author_id:
        related |= Q(author_id=book.author_id)
    if not related:
        return []
    queryset = visible_books(user).with_recommendation_count().filter(related).exclude(pk=book.pk)
    ordering = ["-recommendations_total", "-created_at", "-pk"]
    if book.author_id:
        same_author = Case(When(author_id=book.author_id, then=Value(0)), default=Value(1), output_field=IntegerField())
        queryset = queryset.annotate(author_rank=same_author)
        ordering.insert(0, "author_rank")
    return list(queryset.order_by(*ordering)[:limit])
