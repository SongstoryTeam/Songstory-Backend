from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache

from core.models import QrCampaign
from core.ratelimits import IP, rate_limited
from core.services import authorship, invitations
from core.services import qr as qr_service
from core.views.books import get_visible_book
from staffpanel.access import Permission, has_access

PRIVATE_LINK_CONTEXT = {"PLAUSIBLE_DOMAIN": ""}
REFERRER_HEADER = "Referrer-Policy"
NO_REFERRER = "no-referrer"


def private_page(request, template: str, context: dict, status: int = 200) -> HttpResponse:
    response = render(request, template, {**context, **PRIVATE_LINK_CONTEXT}, status=status)
    response[REFERRER_HEADER] = NO_REFERRER
    return response


@never_cache
@rate_limited("invitation", key=IP, methods=("GET", "POST"))
def invitation(request, token: str):
    found = invitations.find_open(token)
    if found is None:
        return private_page(request, "core/invitation.html", {"invitation": None}, status=404)
    if request.method == "POST":
        if not request.user.is_authenticated:
            raise Http404
        try:
            invitations.accept(found.pk, request.user)
        except invitations.InvitationError as error:
            messages.error(request, str(error))
        else:
            messages.success(request, "Вітаємо! Ваше авторство підтверджено.")
            return redirect(found.author)
    books = invitations.claimable_books(found.author, request.user if request.user.is_authenticated else None)
    return private_page(request, "core/invitation.html", {"invitation": found, "books": books})


@never_cache
@rate_limited("publisher_confirm", key=IP, methods=("GET", "POST"))
def publisher_confirm(request, token: str):
    verification = authorship.pending_publisher_request(token)
    if verification is None:
        return private_page(request, "core/publisher_confirm.html", {"verification": None}, status=404)
    confirmed = verification.publisher_confirmed_at is not None
    if request.method == "POST":
        authorship.confirm_by_publisher(verification)
        confirmed = True
    return private_page(
        request, "core/publisher_confirm.html", {"verification": verification, "confirmed": confirmed}
    )


@never_cache
def qr_scan(request, code: str):
    campaign = get_object_or_404(QrCampaign.objects.select_related("book"), code=code, book__is_approved=True)
    if request.method == "GET":
        qr_service.register_scan(campaign)
    return redirect(campaign.book)


def promotable_book(request, slug: str):
    book = get_visible_book(request, slug)
    is_author = book.verified_author_id == request.user.pk
    if not book.is_approved or not (is_author or has_access(request.user, Permission.QR_VIEW)):
        raise Http404
    code = request.GET.get("campaign")
    campaign = None
    if code:
        if not has_access(request.user, Permission.QR_VIEW):
            raise Http404
        campaign = get_object_or_404(QrCampaign, code=code, book=book)
    return book, campaign


@login_required
def bookmark(request, slug: str):
    book, campaign = promotable_book(request, slug)
    url = qr_service.target_url(book, campaign)
    return render(
        request,
        "core/bookmark.html",
        {
            "book": book,
            "campaign": campaign,
            "target_url": url,
            "qr_svg": qr_service.render_qr(url, "svg", inline=True).decode(),
        },
    )


@login_required
def qr_download(request, slug: str, kind: str):
    if kind not in qr_service.FORMATS:
        raise Http404
    book, campaign = promotable_book(request, slug)
    body = qr_service.render_qr(qr_service.target_url(book, campaign), kind)
    response = HttpResponse(body, content_type=qr_service.FORMATS[kind])
    suffix = f"-{campaign.code}" if campaign else ""
    response["Content-Disposition"] = f'attachment; filename="{book.slug}{suffix}-qr.{kind}"'
    return response
