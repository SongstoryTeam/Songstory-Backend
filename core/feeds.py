from django.conf import settings
from django.contrib.syndication.views import Feed
from django.db.models import Count, Max
from django.urls import reverse

from core.models import Book
from core.seo import shorten
from core.templatetags.core_extras import uk_plural

DESCRIPTION_LIMIT = 240


class LatestMusicFeed(Feed):
    """Книги, до яких читачі нещодавно радили музику. Самі лише схвалені книги з музикою, як і в sitemap."""

    def title(self) -> str:
        return f"{settings.SITE_NAME} — нова музика до книг"

    def link(self) -> str:
        return reverse("core:book_list")

    def description(self) -> str:
        return settings.SITE_DESCRIPTION

    def items(self):
        return (
            Book.objects.filter(is_approved=True, recommendations__isnull=False)
            .select_related("author")
            .annotate(
                updated=Max("recommendations__created_at"),
                tracks_total=Count("recommendations__track", distinct=True),
            )
            .order_by("-updated", "-pk")[: settings.FEED_SIZE]
        )

    def item_title(self, item: Book) -> str:
        return f"{item.title} — {item.author.name}" if item.author else item.title

    def item_description(self, item: Book) -> str:
        summary = f"Читачі радять {item.tracks_total} {uk_plural(item.tracks_total, 'трек,треки,треків')} до цієї книги."
        if item.description:
            return f"{shorten(item.description, DESCRIPTION_LIMIT)} {summary}"
        return summary

    def item_pubdate(self, item: Book):
        return item.updated

    def item_updateddate(self, item: Book):
        return item.updated
