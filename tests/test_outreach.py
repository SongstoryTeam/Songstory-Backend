from datetime import timedelta
from unittest.mock import patch

from django.core import mail
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from core.models import AuthorInvitation, AuthorVerification, Playlist, PlaylistItem, QrCampaign, Recommendation
from core.services import authorship, invitations, qr
from core.services.remote_image import RemoteImageError, Failure
from staffpanel.access import Permission
from tests.conftest_helpers import make_book, make_staff, make_track, make_user

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32


class StoryTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = make_user()
        self.book = make_book(self.user)
        self.playlist = Playlist.objects.create(book=self.book, user=self.user, title="Вечір")
        for index in range(7):
            track = make_track(external_id=f"video{index:06d}", title=f"Трек {index}")
            PlaylistItem.objects.create(playlist=self.playlist, track=track, position=index)
            Recommendation.objects.create(user=self.user, book=self.book, track=track)

    def test_playlist_payload_is_limited_and_counts_the_rest(self):
        data = self.client.get(reverse("core:playlist_story", args=[self.playlist.pk])).json()
        self.assertEqual(len(data["tracks"]), 5)
        self.assertEqual(data["more"], "і ще 2 треки")
        self.assertEqual(data["cover"], "")

    def test_book_payload_prefers_the_verified_author(self):
        author = make_user("writer")
        Recommendation.objects.create(user=author, book=self.book, track=make_track(external_id="authorpick0"))
        authorship.grant_authorship(author, self.book)
        data = self.client.get(reverse("core:book_story", args=[self.book.slug])).json()
        self.assertEqual(data["eyebrow"], "Саундтрек від автора")
        self.assertEqual(len(data["tracks"]), 1)

    def test_unapproved_book_has_no_story(self):
        self.book.is_approved = False
        self.book.save()
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("core:book_story", args=[self.book.slug])).status_code, 404)

    def test_cover_is_proxied_and_cached(self):
        self.book.cover_url = "https://covers.example.com/1.png"
        self.book.save()
        url = reverse("core:story_cover", args=[self.book.slug])
        with patch("core.services.story.fetch_image", return_value=("image/png", PNG)) as fetch:
            self.assertEqual(self.client.get(url).content, PNG)
            self.client.get(url)
        fetch.assert_called_once()

    def test_unreachable_cover_returns_not_found(self):
        self.book.cover_url = "https://covers.example.com/2.png"
        self.book.save()
        with patch("core.services.story.fetch_image", side_effect=RemoteImageError(Failure.UNREACHABLE)):
            response = self.client.get(reverse("core:story_cover", args=[self.book.slug]))
        self.assertEqual(response.status_code, 404)


class ProofMethodTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = make_user("writer")
        self.book = make_book()
        self.url = reverse("core:apply_author", args=[self.book.slug])
        self.client.force_login(self.user)

    def test_publisher_email_sends_confirmation_that_requires_post(self):
        self.client.post(self.url, {"method": "publisher_email", "publisher_email": "Editor@Press.ua"})
        verification = AuthorVerification.objects.get()
        self.assertEqual(verification.publisher_email, "editor@press.ua")
        self.assertEqual(mail.outbox[0].to, ["editor@press.ua"])
        link = reverse("core:publisher_confirm", args=[authorship.publisher_token(verification)])
        self.client.get(link)
        verification.refresh_from_db()
        self.assertIsNone(verification.publisher_confirmed_at)
        self.client.post(link)
        verification.refresh_from_db()
        self.assertIsNotNone(verification.publisher_confirmed_at)
        self.assertEqual(verification.status, AuthorVerification.Status.PENDING)

    def test_free_mailbox_is_rejected(self):
        response = self.client.post(self.url, {"method": "publisher_email", "publisher_email": "me@gmail.com"})
        self.assertIn("publisher_email", response.context["form"].errors)
        self.assertFalse(AuthorVerification.objects.exists())

    def test_official_page_stores_code_and_ignores_documents(self):
        upload = SimpleUploadedFile("id.pdf", b"%PDF")
        self.client.post(
            self.url,
            {"method": "official_page", "official_page_url": "https://example.com/post", "proof_document": upload},
        )
        verification = AuthorVerification.objects.get()
        self.assertEqual(verification.verification_code, authorship.proof_code(self.user, self.book))
        self.assertFalse(verification.proof_document)

    def test_document_method_still_requires_both_files(self):
        response = self.client.post(self.url, {"method": "document"})
        self.assertIn("proof_document", response.context["form"].errors)
        self.assertIn("proof_authorship", response.context["form"].errors)

    def test_tampered_publisher_link_is_rejected(self):
        response = self.client.get(reverse("core:publisher_confirm", args=["forged"]))
        self.assertEqual(response.status_code, 404)


class InvitationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.moderator = make_staff(
            "moderator",
            Permission.INVITATIONS_VIEW,
            Permission.INVITATIONS_ADD,
            Permission.VERIFICATIONS_REVIEW,
        )
        self.book = make_book()
        self.writer = make_user("writer")

    def invite(self):
        return invitations.create_invitation(self.book.author, self.moderator, "writer@press.ua")

    def test_staff_creates_a_link_and_only_its_hash_is_stored(self):
        self.client.force_login(self.moderator)
        response = self.client.post(
            reverse("staff:invitations"), {"author": self.book.author.name, "contact": "writer@press.ua"}
        )
        link = response.context["created"]["link"]
        self.assertIn("/invite/", link)
        self.assertNotIn(link.rstrip("/").rsplit("/", 1)[-1], AuthorInvitation.objects.get().token_hash)

    def test_accepting_verifies_authorship_once(self):
        _, token = self.invite()
        url = reverse("core:invitation", args=[token])
        self.client.force_login(self.writer)
        self.client.post(url)
        self.book.refresh_from_db()
        self.assertEqual(self.book.verified_author, self.writer)
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_expired_and_revoked_links_are_closed(self):
        invitation, token = self.invite()
        AuthorInvitation.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertIsNone(invitations.find_open(token))
        invitation, token = self.invite()
        invitations.revoke(invitation, self.moderator)
        self.assertIsNone(invitations.find_open(token))

    def test_signup_returns_to_the_invitation(self):
        _, token = self.invite()
        url = reverse("core:invitation", args=[token])
        response = self.client.get(reverse("signup"), {"next": url})
        self.assertContains(response, f'value="{url}"')

    def test_creating_requires_review_permission(self):
        limited = make_staff("limited", Permission.INVITATIONS_VIEW, Permission.INVITATIONS_ADD)
        self.client.force_login(limited)
        response = self.client.post(reverse("staff:invitations"), {"author": "x", "contact": "y"})
        self.assertEqual(response.status_code, 404)


@override_settings(SITE_URL="https://songs.example")
class QrTests(TestCase):
    def setUp(self):
        cache.clear()
        self.moderator = make_staff("moderator", Permission.QR_VIEW, Permission.QR_ADD)
        self.book = make_book()

    def test_scan_is_counted_and_redirects_to_the_book(self):
        campaign = qr.create_campaign(self.book, "Книгарня", self.moderator)
        response = self.client.get(campaign.get_absolute_url())
        self.assertRedirects(response, self.book.get_absolute_url(), fetch_redirect_response=False)
        self.assertEqual(QrCampaign.objects.get().scans, 1)

    def test_bookmark_and_downloads_for_staff(self):
        campaign = qr.create_campaign(self.book, "Видавництво", self.moderator)
        self.client.force_login(self.moderator)
        page = self.client.get(reverse("core:bookmark", args=[self.book.slug]), {"campaign": campaign.code})
        self.assertContains(page, f"https://songs.example/q/{campaign.code}/")
        self.assertContains(page, "viewBox")
        for kind, content_type in qr.FORMATS.items():
            response = self.client.get(reverse("core:qr_download", args=[self.book.slug, kind]))
            self.assertEqual(response["Content-Type"], content_type)

    def test_reader_cannot_open_bookmark_but_verified_author_can(self):
        reader = make_user()
        self.client.force_login(reader)
        url = reverse("core:bookmark", args=[self.book.slug])
        self.assertEqual(self.client.get(url).status_code, 404)
        authorship.grant_authorship(reader, self.book)
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_panel_creates_a_campaign_from_a_book_link(self):
        self.client.force_login(self.moderator)
        self.client.post(
            reverse("staff:campaigns"),
            {"book": f"https://songs.example{self.book.get_absolute_url()}", "partner": "Книгарня"},
        )
        self.assertContains(self.client.get(reverse("staff:campaigns")), "Книгарня")
