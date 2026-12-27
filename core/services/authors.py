from django.db import transaction
from django.db.models import F

from core.models import Author, AuthorLink, Book, Follow, Recommendation

from .social_links import LINK_KINDS


def profile_links(author: Author) -> list[tuple]:
    urls = dict(author.links.values_list("kind", "url"))
    return [(kind, urls[kind.code]) for kind in LINK_KINDS if kind.code in urls]


@transaction.atomic
def update_profile(author: Author, *, photo_url: str, bio: str, links: dict[str, str]) -> None:
    author.photo_url = photo_url
    author.bio = bio
    author.save(update_fields=["photo_url", "bio"])
    for code, url in links.items():
        if url:
            AuthorLink.objects.update_or_create(author=author, kind=code, defaults={"url": url})
        else:
            author.links.filter(kind=code).delete()


def soundtrack_scope(books):
    return Recommendation.objects.filter(book__in=books, user_id=F("book__verified_author_id"))


def authored_by(user, listed_for):
    return Book.objects.listed_for(listed_for).filter(verified_author=user).select_related("author")


def merge_profile(keeper: Author, duplicate: Author) -> None:
    for name in ("photo_url", "bio"):
        if not getattr(keeper, name):
            setattr(keeper, name, getattr(duplicate, name))
    keeper.save()
    duplicate.links.exclude(kind__in=keeper.links.values("kind")).update(author=keeper)
    Follow.objects.filter(author=duplicate).exclude(
        follower__in=Follow.objects.filter(author=keeper).values("follower")
    ).update(author=keeper)
