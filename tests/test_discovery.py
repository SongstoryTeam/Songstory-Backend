import json
import re
import xml.etree.ElementTree as ET

from django.conf import settings
from django.test import TestCase, override_settings
from django.urls import reverse

from core.models import Genre, Playlist, PlaylistItem, Recommendation
from core.services import catalog
from tests.conftest_helpers import make_book, make_chapter, make_track, make_user

CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
SITE = {"SITE_URL": "https://songstory.test", "SITE_DOMAIN": "songstory.test"}


def recommend(user, book, track, chapter=None):
    return Recommendation.objects.create(user=user, track=track, book=book, chapter=chapter)


def titles(books) -> list[str]:
    return [book.title for book in books]


class RelatedBooksTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.genre = Genre.objects.create(name="Фентезі")
        self.other_genre = Genre.objects.create(name="Детектив")
        self.book = self.make("Основна", "Автор А", self.genre)

    def make(self, title, author, genre=None, approved=True):
        book = make_book(self.user, title=title, author=author, approved=approved)
        book.genre = genre
        book.save()
        return book

    def test_same_genre_and_same_author_are_related_without_the_book_itself(self):
        self.make("Той самий жанр", "Автор Б", self.genre)
        self.make("Той самий автор", "Автор А", self.other_genre)
        self.make("Чужа", "Автор В", self.other_genre)
        related = catalog.related_books(self.user, self.book, limit=10)
        self.assertCountEqual(titles(related), ["Той самий жанр", "Той самий автор"])

    def test_same_author_goes_first_then_more_recommendations(self):
        popular = self.make("Популярна в жанрі", "Автор Б", self.genre)
        self.make("Тихий жанр", "Автор В", self.genre)
        self.make("Книга автора", "Автор А", self.other_genre)
        recommend(self.user, popular, make_track())
        related = catalog.related_books(self.user, self.book, limit=10)
        self.assertEqual(titles(related), ["Книга автора", "Популярна в жанрі", "Тихий жанр"])

    def test_limit_is_respected(self):
        for index in range(4):
            self.make(f"Книга {index}", f"Автор {index}", self.genre)
        self.assertEqual(len(catalog.related_books(self.user, self.book, limit=3)), 3)

    def test_pending_books_of_other_people_are_hidden(self):
        self.make("Чекає схвалення", "Автор Б", self.genre, approved=False)
        self.assertEqual(catalog.related_books(make_user("stranger"), self.book, limit=10), [])

    def test_book_without_genre_and_author_has_no_related(self):
        bare = make_book(self.user, title="Без нічого", author="Х")
        bare.author = None
        bare.save()
        self.assertEqual(catalog.related_books(self.user, bare, limit=10), [])


@override_settings(CACHES=CACHES, **SITE)
class DiscoveryPagesTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.genre = Genre.objects.create(name="Фентезі")
        self.book = make_book(self.user)
        self.book.genre = self.genre
        self.book.save()
        self.chapter = make_chapter(self.book)
        self.track = make_track()

    def test_book_page_lists_related_books(self):
        sibling = make_book(self.user, title="Сусідня книга", author="Інший автор")
        sibling.genre = self.genre
        sibling.save()
        response = self.client.get(self.book.get_absolute_url())
        self.assertContains(response, "Схожі книги")
        self.assertContains(response, sibling.get_absolute_url())

    def test_book_page_hides_related_section_when_empty(self):
        response = self.client.get(self.book.get_absolute_url())
        self.assertNotContains(response, "Схожі книги")

    def test_share_button_on_book_chapter_and_playlist(self):
        playlist = Playlist.objects.create(user=self.user, book=self.book, title="Вечірній")
        PlaylistItem.objects.create(playlist=playlist, track=self.track, position=1)
        for url in (self.book.get_absolute_url(), self.chapter.get_absolute_url(), playlist.get_absolute_url()):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertContains(response, "data-share")
                self.assertContains(response, f'data-share-url="http://songstory.test{url}"')

    def test_pending_book_has_no_share_button(self):
        pending = make_book(self.user, title="Чернетка", author="Автор", approved=False)
        self.client.force_login(self.user)
        response = self.client.get(pending.get_absolute_url())
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "data-share")

    def test_chapter_page_carries_reading_bookmark_data(self):
        response = self.client.get(self.chapter.get_absolute_url())
        self.assertContains(response, "data-reading-mark")
        self.assertContains(response, f'data-book="{self.book.slug}"')
        self.assertContains(response, f'data-url="{self.chapter.get_absolute_url()}"')

    def test_book_and_home_pages_have_continue_links(self):
        book_page = self.client.get(self.book.get_absolute_url())
        self.assertContains(book_page, f'data-continue hidden\n                       data-book="{self.book.slug}"')
        self.assertContains(self.client.get(reverse("core:home")), "data-continue-last")

    def test_privacy_policy_mentions_reading_bookmarks(self):
        self.assertContains(self.client.get(reverse("core:privacy")), "закладки")

    def test_catalog_has_collection_structured_data(self):
        response = self.client.get(reverse("core:book_list"))
        raw = re.search(r'<script type="application/ld\+json">(.*?)</script>', response.content.decode(), re.S).group(1)
        nodes = {node["@type"]: node for node in json.loads(raw)["@graph"]}
        self.assertEqual(set(nodes), {"CollectionPage", "BreadcrumbList"})
        self.assertEqual(nodes["CollectionPage"]["url"], "https://songstory.test/books/")
        self.assertEqual([item["name"] for item in nodes["BreadcrumbList"]["itemListElement"]], ["Головна", "Каталог"])

    def test_feed_is_advertised_in_every_page_head(self):
        response = self.client.get(reverse("core:home"))
        self.assertContains(
            response, f'type="application/rss+xml" title="{settings.SITE_NAME}" href="{reverse("core:feed")}"'
        )


@override_settings(CACHES=CACHES, **SITE)
class FeedTests(TestCase):
    def setUp(self):
        self.user = make_user()

    def entries(self):
        response = self.client.get(reverse("core:feed"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("rss+xml", response["Content-Type"])
        channel = ET.fromstring(response.content).find("channel")
        return channel, channel.findall("item")

    def test_feed_contains_only_approved_books_with_music(self):
        with_music = make_book(self.user, title="З музикою")
        recommend(self.user, with_music, make_track())
        make_book(self.user, title="Без музики", author="Автор Б")
        hidden = make_book(self.user, title="На перевірці", author="Автор В", approved=False)
        recommend(self.user, hidden, make_track("abcdefghijk"))
        _, items = self.entries()
        self.assertEqual([item.find("title").text for item in items], ["З музикою — Тарас Шевченко"])
        self.assertTrue(items[0].find("link").text.endswith(with_music.get_absolute_url()))
        self.assertIn("1 трек", items[0].find("description").text)

    def test_newest_recommendation_comes_first(self):
        old = make_book(self.user, title="Стара", author="Автор А")
        new = make_book(self.user, title="Нова", author="Автор Б")
        recommend(self.user, old, make_track("aaaaaaaaaaa"))
        recommend(self.user, new, make_track("bbbbbbbbbbb"))
        recommend(self.user, old, make_track("ccccccccccc"))
        _, items = self.entries()
        self.assertEqual([item.find("title").text.split(" — ")[0] for item in items], ["Стара", "Нова"])

    @override_settings(FEED_SIZE=1)
    def test_feed_size_is_configurable(self):
        for index in range(3):
            book = make_book(self.user, title=f"Книга {index}", author=f"Автор {index}")
            recommend(self.user, book, make_track(f"{index}" * 11))
        _, items = self.entries()
        self.assertEqual(len(items), 1)

    def test_feed_title_uses_site_name(self):
        channel, _ = self.entries()
        self.assertTrue(channel.find("title").text.startswith(settings.SITE_NAME))


@override_settings(
    CACHES=CACHES,
    DEVELOPER_NAME="Іван Амброзяк",
    DEVELOPER_ROLE="Backend-розробник",
    DEVELOPER_URL="https://dev.test/uk/",
    DEVELOPER_PROFILES=["https://linkedin.test/in/dev", "https://github.test/dev"],
    **SITE,
)
class DeveloperCreditTests(TestCase):
    def graph(self, name):
        response = self.client.get(reverse(name))
        raw = re.search(r'<script type="application/ld\+json">(.*?)</script>', response.content.decode(), re.S).group(1)
        return response, {node["@type"]: node for node in json.loads(raw)["@graph"]}

    def test_footer_has_no_developer_credit(self):
        html = self.client.get(reverse("core:home")).content.decode()
        footer = re.search(r"<footer>(.*?)</footer>", html, re.S).group(1)
        self.assertNotIn("Розробка", footer)
        self.assertNotIn("dev.test", footer)
        self.assertNotIn("Амброзяк", footer)

    def test_about_page_links_to_developer_site_with_author_rel(self):
        response = self.client.get(reverse("core:about"))
        self.assertContains(response, 'href="https://dev.test/uk/" rel="author noopener"')

    def test_about_page_names_developer_but_no_other_person(self):
        response, nodes = self.graph("core:about")
        self.assertContains(response, "Розробка сайту")
        self.assertContains(response, "backend-розробник")
        person = nodes["Person"]
        self.assertEqual(person["name"], "Іван Амброзяк")
        self.assertEqual(person["jobTitle"], "Backend-розробник")
        self.assertEqual(person["url"], "https://dev.test/uk/")
        self.assertEqual(person["sameAs"], ["https://linkedin.test/in/dev", "https://github.test/dev"])
        self.assertEqual({"AboutPage", "BreadcrumbList", "Person"}, set(nodes))

    def test_website_graph_links_creator_to_the_same_person(self):
        _, nodes = self.graph("core:home")
        self.assertEqual(nodes["WebSite"]["creator"], {"@id": "https://songstory.test/about/#developer"})
        self.assertEqual(nodes["Person"]["@id"], "https://songstory.test/about/#developer")

    @override_settings(DEVELOPER_PROFILES=[])
    def test_same_as_is_omitted_without_profiles(self):
        _, nodes = self.graph("core:about")
        self.assertNotIn("sameAs", nodes["Person"])

    @override_settings(DEVELOPER_NAME="")
    def test_credit_disappears_when_name_is_not_configured(self):
        response, nodes = self.graph("core:about")
        self.assertNotContains(response, "Розробка")
        self.assertNotIn("Person", nodes)
        _, home = self.graph("core:home")
        self.assertNotIn("creator", home["WebSite"])
