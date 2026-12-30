from django.contrib.auth.models import User
from django.db import models
from django.urls import reverse
from django.utils import timezone

from core import limits

from .book import Author, Book


class AuthorInvitation(models.Model):
    class State(models.TextChoices):
        OPEN = "open", "Очікує"
        ACCEPTED = "accepted", "Прийнято"
        REVOKED = "revoked", "Відкликано"
        EXPIRED = "expired", "Прострочено"

    author = models.ForeignKey(Author, on_delete=models.CASCADE, related_name="invitations", verbose_name="Письменник")
    token_hash = models.CharField(max_length=limits.TOKEN_HASH_LENGTH, unique=True, editable=False)
    contact = models.CharField("Куди надсилаємо", max_length=limits.TEXT_MAX_LENGTH)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    accepted_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="accepted_invitations"
    )
    accepted_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        verbose_name = "Запрошення письменника"
        verbose_name_plural = "Запрошення письменників"

    def __str__(self) -> str:
        return f"{self.author} ({self.get_state_display()})"

    @property
    def state(self) -> str:
        if self.accepted_at:
            return self.State.ACCEPTED
        if self.revoked_at:
            return self.State.REVOKED
        if self.expires_at <= timezone.now():
            return self.State.EXPIRED
        return self.State.OPEN

    def get_state_display(self) -> str:
        return self.State(self.state).label


class QrCampaign(models.Model):
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name="qr_campaigns", verbose_name="Книга")
    partner = models.CharField("Партнер або носій", max_length=limits.TEXT_MAX_LENGTH)
    code = models.CharField(max_length=limits.QR_CODE_LENGTH, unique=True, editable=False)
    scans = models.PositiveIntegerField("Сканувань", default=0)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]
        verbose_name = "QR-кампанія"
        verbose_name_plural = "QR-кампанії"

    def __str__(self) -> str:
        return f"{self.partner}: {self.book}"

    def get_absolute_url(self) -> str:
        return reverse("core:qr_scan", kwargs={"code": self.code})
