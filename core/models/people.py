from django.contrib.auth.models import User
from django.db import models
from django.db.models import Q

from core import limits

from .book import Author, Book, Chapter
from .music import Playlist, Track

FOLLOW_TARGETS = ("book", "author", "reader")


def exactly_one(fields: tuple[str, ...]) -> Q:
    condition = Q()
    for chosen in fields:
        condition |= Q(**{f"{name}__isnull": name != chosen for name in fields})
    return condition


class AuthorLink(models.Model):
    author = models.ForeignKey(Author, on_delete=models.CASCADE, related_name="links")
    kind = models.CharField("Тип", max_length=limits.CODE_MAX_LENGTH)
    url = models.URLField("Посилання", max_length=limits.URL_MAX_LENGTH)

    class Meta:
        ordering = ["pk"]
        constraints = [models.UniqueConstraint(fields=["author", "kind"], name="unique_link_kind_per_author")]
        verbose_name = "Посилання автора"
        verbose_name_plural = "Посилання авторів"

    def __str__(self) -> str:
        return f"{self.author}: {self.kind}"


class TrackLike(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="track_likes")
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="track_likes")
    track = models.ForeignKey(Track, on_delete=models.CASCADE, related_name="likes")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "book", "track"], name="unique_track_like")]
        indexes = [models.Index(fields=["book", "track"], name="track_like_book_idx")]
        verbose_name = "Лайк треку"
        verbose_name_plural = "Лайки треків"


class PlaylistLike(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="playlist_likes")
    playlist = models.ForeignKey(Playlist, on_delete=models.CASCADE, related_name="likes")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "playlist"], name="unique_playlist_like")]
        verbose_name = "Лайк плейлиста"
        verbose_name_plural = "Лайки плейлистів"


class Follow(models.Model):
    follower = models.ForeignKey(User, on_delete=models.CASCADE, related_name="follows")
    book = models.ForeignKey(Book, on_delete=models.CASCADE, null=True, blank=True, related_name="follows")
    author = models.ForeignKey(Author, on_delete=models.CASCADE, null=True, blank=True, related_name="follows")
    reader = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True, related_name="followed_by")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=exactly_one(FOLLOW_TARGETS), name="follow_has_exactly_one_target"),
            *[
                models.UniqueConstraint(
                    fields=["follower", target],
                    condition=Q(**{f"{target}__isnull": False}),
                    name=f"unique_follow_{target}",
                )
                for target in FOLLOW_TARGETS
            ],
        ]
        verbose_name = "Підписка"
        verbose_name_plural = "Підписки"


class Notification(models.Model):
    class Kind(models.TextChoices):
        TRACK = "track", "Нова пісня"
        PLAYLIST = "playlist", "Новий плейлист"

    recipient = models.ForeignKey(User, on_delete=models.CASCADE, related_name="notifications")
    actor = models.ForeignKey(User, on_delete=models.CASCADE, related_name="+")
    kind = models.CharField(max_length=limits.CODE_MAX_LENGTH, choices=Kind.choices)
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="+")
    chapter = models.ForeignKey(Chapter, on_delete=models.CASCADE, null=True, blank=True, related_name="+")
    track = models.ForeignKey(Track, on_delete=models.CASCADE, null=True, blank=True, related_name="+")
    playlist = models.ForeignKey(Playlist, on_delete=models.CASCADE, null=True, blank=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        indexes = [models.Index(fields=["recipient", "read_at"], name="notification_unread_idx")]
        verbose_name = "Сповіщення"
        verbose_name_plural = "Сповіщення"

    @property
    def target_url(self) -> str:
        target = self.playlist or self.chapter or self.book
        return target.get_absolute_url()
