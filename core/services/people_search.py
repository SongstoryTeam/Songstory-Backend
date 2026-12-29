from django.contrib.auth.models import User
from django.db.models import Case, IntegerField, Value, When

from core.models import Author, Book
from core.models.profile import UNSEARCHABLE_VISIBILITIES
from core.text import search_terms

USERNAME_PREFIX = "@"


def search_authors(viewer, query: str, limit: int) -> list[Author]:
    terms = search_terms(query)
    if not terms:
        return []
    authors = Author.objects.filter(pk__in=Book.objects.listed_for(viewer).values("author_id"))
    for term in terms:
        authors = authors.filter(name_key__contains=term)
    return list(authors.order_by("name", "pk")[:limit])


def search_readers(query: str, limit: int) -> list[User]:
    name = query.strip().lstrip(USERNAME_PREFIX)
    if not search_terms(name):
        return []
    return list(
        User.objects.filter(is_active=True, username__icontains=name)
        .exclude(profile__visibility__in=UNSEARCHABLE_VISIBILITIES)
        .select_related("profile")
        .annotate(
            match_rank=Case(
                When(username__iexact=name, then=Value(0)),
                When(username__istartswith=name, then=Value(1)),
                default=Value(2),
                output_field=IntegerField(),
            )
        )
        .order_by("match_rank", "username")[:limit]
    )
