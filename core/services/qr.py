import io
import secrets

import segno
from django.conf import settings
from django.db.models import F

from core import audit, limits
from core.models import Book, QrCampaign
from core.seo import absolute_url

FORMATS = {"svg": "image/svg+xml", "png": "image/png"}


def target_url(book: Book, campaign: QrCampaign | None = None) -> str:
    return absolute_url((campaign or book).get_absolute_url())


def render_qr(url: str, kind: str, *, inline: bool = False) -> bytes:
    options = {"omitsize": True, "xmldecl": False} if inline else {}
    scale = settings.QR_SVG_SCALE if kind == "svg" else settings.QR_PNG_SCALE
    buffer = io.BytesIO()
    segno.make(url, error=settings.QR_ERROR_CORRECTION, micro=False).save(
        buffer, kind=kind, scale=scale, border=settings.QR_BORDER, **options
    )
    return buffer.getvalue()


def create_campaign(book: Book, partner: str, creator) -> QrCampaign:
    campaign = QrCampaign.objects.create(
        book=book, partner=partner, created_by=creator, code=secrets.token_urlsafe(limits.QR_CODE_BYTES)
    )
    audit.record(creator, [campaign], audit.ADDITION, "Створено QR-кампанію")
    return campaign


def register_scan(campaign: QrCampaign) -> None:
    QrCampaign.objects.filter(pk=campaign.pk).update(scans=F("scans") + 1)
