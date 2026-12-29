from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse

from core.models import Author, AuthorLink, Follow, Notification, Playlist, PlaylistItem, PlaylistLike, TrackLike
from core.services import recommendations
from core.services.maintenance import normalize_catalog
from tests.conftest_helpers import make_book, make_chapter, make_track, make_user


class AuthorPageTests(TestCase):
    def setUp(self):
        self.writer = make_user("writer")
        self.reader = make_user("reader")
        self.book = make_book()
        self.book.verified_author = self.writer
        self.book.save()
        self.author = self.book.author
        recommendations.recommend(self.writer, make_track(title="Авторська"), self.book)
        recommendations.recommend(self.reader, make_track("aaaaaaaaaaa", title="Читацька"), self.book)

    def test_soundtrack_contains_only_author_picks(self):
        response = self.client.get(self.author.get_absolute_url())
        titles = [group.track.title for section in response.context["soundtrack"] for group in section["groups"]]
        self.assertEqual(titles, ["Авторська"])

    def test_author_queue_is_limited_to_the_author(self):
        url = reverse("core:book_queue", args=[self.book.slug])
        tracks = self.client.get(url, {"by": "writer"}).json()["tracks"]
        self.assertEqual([track["title"] for track in tracks], ["Авторська"])

    def test_only_verified_author_can_edit(self):
        url = reverse("core:author_edit", args=[self.author.slug])
        self.client.force_login(self.reader)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.writer)
        with patch("core.forms.validate_avatar_url", side_effect=lambda value: value):
            response = self.client.post(
                url,
                {"photo_url": "https://img.example.com/a.jpg", "bio": "Поет", "link_instagram": "https://instagram.com/poet"},
            )
        self.assertRedirects(response, self.author.get_absolute_url())
        self.assertEqual(self.author.links.get().kind, "instagram")

    def test_link_must_match_the_network(self):
        self.client.force_login(self.writer)
        url = reverse("core:author_edit", args=[self.author.slug])
        response = self.client.post(url, {"link_instagram": "https://evil.example.com/poet"})
        self.assertIn("link_instagram", response.context["form"].errors)
        self.assertFalse(AuthorLink.objects.exists())

    def test_author_of_hidden_books_is_not_exposed(self):
        hidden = make_book(title="Таємна", author="Прихований Автор", approved=False)
        self.assertEqual(self.client.get(hidden.author.get_absolute_url()).status_code, 404)

    def test_merging_duplicates_keeps_profile_and_followers(self):
        duplicate = Author.objects.create(name="Чужий")
        Author.objects.filter(pk=duplicate.pk).update(name="  Тарас   Шевченко ", bio="Біографія")
        duplicate.refresh_from_db()
        Follow.objects.create(follower=self.reader, author=duplicate)
        AuthorLink.objects.create(author=duplicate, kind="website", url="https://example.com/")
        normalize_catalog()
        self.author.refresh_from_db()
        self.assertEqual(self.author.bio, "Біографія")
        self.assertEqual(self.author.links.count(), 1)
        self.assertTrue(Follow.objects.filter(follower=self.reader, author=self.author).exists())


class ReaderPageTests(TestCase):
    def test_shows_public_content_only(self):
        reader = make_user("olena.k+1@x")
        track = make_track()
        public, hidden = make_book(), make_book(reader, title="Чернетка", approved=False)
        for book in (public, hidden):
            recommendations.recommend(reader, track, book)
            Playlist.objects.create(book=book, user=reader, title=f"Список {book.title}")
        response = self.client.get(reverse("core:reader_detail", args=[reader.username]))
        self.assertEqual([section["book"] for section in response.context["sections"]], [public])
        self.assertEqual([playlist.book for playlist in response.context["playlists"]], [public])
        self.assertNotContains(response, reader.email)


class LikeTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.book = make_book()
        self.first = make_track(title="Перша")
        self.second = make_track("aaaaaaaaaaa", title="Друга")
        for track in (self.first, self.second):
            recommendations.recommend(self.user, track, self.book)

    def like(self, user, track, **headers):
        self.client.force_login(user)
        return self.client.post(reverse("core:like_track", args=[self.book.slug, track.pk]), headers=headers)

    def titles(self):
        url = reverse("core:book_queue", args=[self.book.slug])
        return [track["title"] for track in self.client.get(url).json()["tracks"]]

    def test_liked_track_rises_and_toggle_reverts(self):
        response = self.like(self.user, self.second, accept="application/json")
        self.assertEqual(response.json(), {"active": True, "count": 1})
        self.assertEqual(self.titles(), ["Друга", "Перша"])
        self.like(self.user, self.second)
        self.assertEqual(self.titles(), ["Перша", "Друга"])
        self.assertFalse(TrackLike.objects.exists())

    def test_like_does_not_leak_to_another_book(self):
        other = make_book(title="Інша")
        recommendations.recommend(self.user, self.second, other)
        self.like(self.user, self.second)
        groups = recommendations.grouped_recommendations(other, None, self.user)
        self.assertEqual(groups[0].likes, 0)

    def test_requires_login_and_post(self):
        url = reverse("core:like_track", args=[self.book.slug, self.first.pk])
        self.assertEqual(self.client.post(url).status_code, 302)
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(url).status_code, 405)

    def test_foreign_track_cannot_be_liked(self):
        self.assertEqual(self.like(self.user, make_track("bbbbbbbbbbb")).status_code, 404)

    def test_playlists_are_ranked_and_own_like_is_rejected(self):
        older = Playlist.objects.create(book=self.book, user=self.user, title="Старий")
        Playlist.objects.create(book=self.book, user=self.user, title="Новий")
        self.client.force_login(self.user)
        self.assertEqual(self.client.post(reverse("core:like_playlist", args=[older.pk])).status_code, 404)
        self.client.force_login(make_user("fan"))
        self.client.post(reverse("core:like_playlist", args=[older.pk]))
        response = self.client.get(self.book.get_absolute_url())
        self.assertEqual(response.context["playlists"][0], older)
        self.assertEqual(PlaylistLike.objects.count(), 1)

    def test_playlist_page_renders_likes(self):
        playlist = Playlist.objects.create(book=self.book, user=self.user, title="Мій")
        PlaylistItem.objects.create(playlist=playlist, track=self.first)
        self.like(make_user("fan"), self.first)
        response = self.client.get(playlist.get_absolute_url())
        self.assertEqual((response.context["items"][0].likes, response.context["items"][0].liked), (1, True))


class NotificationTests(TestCase):
    def setUp(self):
        self.writer = make_user("writer")
        self.follower = make_user("follower")
        self.actor = make_user("actor")
        self.book = make_book()
        self.book.verified_author = self.writer
        self.book.save()

    def test_author_and_followers_are_notified_once(self):
        Follow.objects.create(follower=self.follower, book=self.book)
        Follow.objects.create(follower=self.follower, reader=self.actor)
        Follow.objects.create(follower=self.actor, book=self.book)
        track = make_track()
        recommendations.recommend(self.actor, track, self.book)
        recommendations.recommend(self.actor, track, self.book)
        self.assertEqual(
            sorted(Notification.objects.values_list("recipient__username", flat=True)), ["follower", "writer"]
        )

    def test_chapter_notification_links_to_chapter(self):
        chapter = make_chapter(self.book)
        recommendations.recommend(self.actor, make_track(), self.book, chapter)
        self.assertEqual(Notification.objects.get().target_url, chapter.get_absolute_url())

    def test_pending_book_is_silent(self):
        self.book.is_approved = False
        self.book.save()
        recommendations.recommend(self.actor, make_track(), self.book)
        self.assertFalse(Notification.objects.exists())

    def test_opening_inbox_marks_as_read(self):
        recommendations.recommend(self.actor, make_track(), self.book)
        self.client.force_login(self.writer)
        self.assertEqual(self.client.get(reverse("core:home")).context["unread_notifications"], 1)
        self.assertContains(self.client.get(reverse("core:notifications")), "додає пісню")
        self.assertIsNotNone(Notification.objects.get().read_at)

    def test_playlist_notifies_followers(self):
        track = make_track()
        recommendations.recommend(self.actor, track, self.book)
        Notification.objects.all().delete()
        self.client.force_login(self.actor)
        self.client.post(reverse("core:playlist_create", args=[self.book.slug]), {"title": "Нічний", "tracks": [track.pk]})
        self.assertEqual(Notification.objects.get().kind, Notification.Kind.PLAYLIST)

    def test_follow_toggles(self):
        self.client.force_login(self.follower)
        urls = [
            reverse("core:follow_book", args=[self.book.slug]),
            reverse("core:follow_author", args=[self.book.author.slug]),
            reverse("core:follow_reader", args=[self.actor.username]),
        ]
        for url in urls:
            response = self.client.post(url, headers={"accept": "application/json"})
            self.assertEqual(response.json(), {"active": True, "count": 1})
        self.client.post(urls[0])
        self.assertEqual(Follow.objects.count(), 2)

    def test_cannot_follow_self(self):
        self.client.force_login(self.actor)
        self.assertEqual(self.client.post(reverse("core:follow_reader", args=["actor"])).status_code, 404)


class PeopleSearchTests(TestCase):
    def setUp(self):
        self.book = make_book()
        make_book(title="Чернетка", author="Прихований Шевчук", approved=False)
        make_user("taras_fan")
        make_user("blocked_taras", is_active=False)

    def test_suggest_finds_writers_and_readers(self):
        url = reverse("core:search_suggest")
        writers = self.client.get(url, {"q": "шевч"}).json()["people"]
        self.assertEqual([person["name"] for person in writers], ["Тарас Шевченко"])
        readers = self.client.get(url, {"q": "@taras"}).json()["people"]
        self.assertEqual([person["name"] for person in readers], ["taras_fan"])

    def test_results_page_lists_people_without_private_data(self):
        response = self.client.get(reverse("core:search"), {"q": "taras"})
        self.assertContains(response, reverse("core:reader_detail", args=["taras_fan"]))
        self.assertNotContains(response, "taras_fan@example.com")


class NotificationPanelTests(TestCase):
    def test_panel_returns_items_and_marks_them_read(self):
        writer, actor = make_user("writer"), make_user("actor")
        book = make_book()
        book.verified_author = writer
        book.save()
        recommendations.recommend(actor, make_track(), book)
        url = reverse("core:notification_panel")
        self.client.force_login(writer)
        self.assertEqual(self.client.get(url).status_code, 405)
        response = self.client.post(url)
        self.assertContains(response, "додає пісню")
        self.assertContains(response, 'data-unread="0"')
        self.assertIsNotNone(Notification.objects.get().read_at)


class ProfilePrivacyTests(TestCase):
    def setUp(self):
        self.owner = make_user("hidden_reader")
        self.viewer = make_user("viewer")
        self.book = make_book()
        recommendations.recommend(self.owner, make_track(), self.book, comment="Пасує")
        self.page = reverse("core:reader_detail", args=[self.owner.username])
        self.queue = reverse("core:book_queue", args=[self.book.slug])

    def choose(self, visibility):
        self.client.force_login(self.owner)
        response = self.client.post(reverse("core:privacy_update"), {"visibility": visibility})
        self.assertEqual(response.status_code, 302)
        self.client.force_login(self.viewer)

    def found(self):
        return self.client.get(reverse("core:search_suggest"), {"q": "hidden"}).json()["people"]

    def test_unlisted_is_reachable_but_not_searchable(self):
        self.choose("unlisted")
        self.assertEqual(self.found(), [])
        self.assertEqual(self.client.get(self.page).status_code, 200)

    def test_private_page_is_closed_to_everyone_else(self):
        self.choose("private")
        self.assertEqual(self.found(), [])
        self.assertEqual(self.client.get(self.page).status_code, 404)
        self.assertEqual(self.client.get(self.queue, {"by": self.owner.username}).status_code, 404)
        follow = reverse("core:follow_reader", args=[self.owner.username])
        self.assertEqual(self.client.post(follow).status_code, 404)
        book_page = self.client.get(self.book.get_absolute_url())
        self.assertContains(book_page, "hidden_reader")
        self.assertNotContains(book_page, self.page)
        self.client.force_login(self.owner)
        self.assertContains(self.client.get(self.page), "бачите лише ви")

    def test_private_reader_followers_are_not_notified(self):
        Follow.objects.create(follower=self.viewer, reader=self.owner)
        self.choose("private")
        recommendations.recommend(self.owner, make_track("aaaaaaaaaaa"), self.book)
        self.assertFalse(Notification.objects.exists())

    def test_unknown_value_is_rejected(self):
        self.client.force_login(self.owner)
        self.client.post(reverse("core:privacy_update"), {"visibility": "secret"})
        self.assertEqual(self.client.get(self.page).status_code, 200)
