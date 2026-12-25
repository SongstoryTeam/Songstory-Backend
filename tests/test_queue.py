from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from core import limits
from core.models import Book, Chapter, Platform, Playlist, PlaylistItem, Recommendation, Track


class QueueTests(TestCase):
    def setUp(self):
        self.reader = User.objects.create_user("reader", password="pass-word-123")
        self.other = User.objects.create_user("other", password="pass-word-123")
        self.book = Book.objects.create(title="Кобзар", is_approved=True)
        self.chapter = Chapter.objects.create(book=self.book, number=1)
        self.first = self.track("a" * 11, "Перша")
        self.second = self.track("b" * 22, "Друга", Platform.SPOTIFY)

    def track(self, external_id, title, platform=Platform.YOUTUBE):
        return Track.objects.create(platform=platform, external_id=external_id, title=title)

    def recommend(self, track, user=None, chapter=None):
        Recommendation.objects.create(track=track, book=self.book, chapter=chapter, user=user or self.reader)

    def queue(self, query=""):
        return self.client.get(reverse("core:book_queue", args=[self.book.slug]) + query)

    def ids(self, response):
        return [item["id"] for item in response.json()["tracks"]]

    def test_book_queue_ranks_by_popularity_without_duplicates(self):
        self.recommend(self.first)
        self.recommend(self.second)
        self.recommend(self.second, self.other)
        self.assertEqual(self.ids(self.queue()), [self.second.pk, self.first.pk])

    def test_verified_author_pick_plays_first(self):
        self.book.verified_author = self.other
        self.book.save()
        self.recommend(self.first, self.other)
        self.recommend(self.second)
        self.recommend(self.second, User.objects.create_user("third"))
        self.assertEqual(self.ids(self.queue())[0], self.first.pk)

    def test_media_matches_platform_player(self):
        self.recommend(self.first)
        self.recommend(self.second)
        media = [item["media"] for item in self.queue().json()["tracks"]]
        self.assertEqual(media, ["a" * 11, f"spotify:track:{'b' * 22}"])

    def test_chapter_queue_contains_only_chapter_tracks(self):
        self.recommend(self.first)
        self.recommend(self.second, chapter=self.chapter)
        self.assertEqual(self.ids(self.queue("?chapter=1")), [self.second.pk])
        self.assertEqual(self.queue("?chapter=9").status_code, 404)

    def test_book_without_direct_picks_uses_chapter_tracks(self):
        self.recommend(self.first, chapter=self.chapter)
        self.assertEqual(self.ids(self.queue()), [self.first.pk])

    def test_queue_is_limited(self):
        for number in range(limits.QUEUE_MAX_TRACKS + 1):
            self.recommend(self.track(f"{number:011d}", str(number)))
        self.assertEqual(len(self.ids(self.queue())), limits.QUEUE_MAX_TRACKS)

    def test_playlist_queue_keeps_playlist_order(self):
        playlist = Playlist.objects.create(book=self.book, user=self.reader, title="Вечір")
        PlaylistItem.objects.create(playlist=playlist, track=self.first, position=1)
        PlaylistItem.objects.create(playlist=playlist, track=self.second, position=0)
        response = self.client.get(reverse("core:playlist_queue", args=[playlist.pk]))
        self.assertEqual(self.ids(response), [self.second.pk, self.first.pk])

    def test_hidden_book_has_no_public_queue(self):
        self.book.is_approved = False
        self.book.save()
        playlist = Playlist.objects.create(book=self.book, user=self.reader, title="Вечір")
        self.assertEqual(self.queue().status_code, 404)
        self.assertEqual(self.client.get(reverse("core:playlist_queue", args=[playlist.pk])).status_code, 404)

    def test_pages_offer_queue_only_when_there_is_music(self):
        url = self.book.get_absolute_url()
        self.assertNotContains(self.client.get(url), "data-queue-url=")
        self.recommend(self.first, chapter=self.chapter)
        self.assertContains(self.client.get(url), f'data-queue-url="{reverse("core:book_queue", args=[self.book.slug])}"')
        self.assertContains(
            self.client.get(self.chapter.get_absolute_url()),
            f'data-queue-url="{reverse("core:book_queue", args=[self.book.slug])}?chapter=1"',
        )

    def test_book_card_counts_tracks_not_recommendations(self):
        self.recommend(self.first)
        self.recommend(self.first, self.other)
        self.recommend(self.first, chapter=self.chapter)
        book = Book.objects.with_recommendation_count().get(pk=self.book.pk)
        self.assertEqual((book.tracks_total, book.recommendations_total), (1, 3))
