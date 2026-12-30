from django.contrib import messages
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.conf import settings
from django.urls import reverse

from core.models import AuthorInvitation, QrCampaign
from core.seo import absolute_url
from core.services import invitations as invitation_service
from core.services import qr as qr_service
from staffpanel.access import Permission, has_access, staff_action, staff_view
from staffpanel.forms import InvitationForm, QrCampaignForm
from staffpanel.pagination import paginate

INVITE_PERMISSIONS = (Permission.INVITATIONS_ADD, Permission.VERIFICATIONS_REVIEW)


def invitation_message(invitation: AuthorInvitation, link: str) -> str:
    return render_to_string(
        "emails/author_invitation.txt",
        {"invitation": invitation, "link": link, "site_name": settings.SITE_NAME},
    ).strip()


@staff_view(Permission.INVITATIONS_VIEW)
def invitation_list(request):
    can_invite = has_access(request.user, *INVITE_PERMISSIONS)
    form = InvitationForm(request.POST or None) if can_invite else None
    created = None
    if request.method == "POST":
        if not can_invite:
            raise Http404
        if form.is_valid():
            try:
                invitation, token = invitation_service.create_invitation(
                    form.cleaned_data["author"], request.user, form.cleaned_data["contact"]
                )
            except invitation_service.InvitationError as error:
                form.add_error("author", str(error))
            else:
                link = absolute_url(reverse("core:invitation", kwargs={"token": token}))
                created = {"link": link, "message": invitation_message(invitation, link)}
                form = InvitationForm()
    page, page_range = paginate(request, AuthorInvitation.objects.select_related("author", "accepted_by"))
    return render(
        request,
        "staffpanel/invitations/list.html",
        {
            "form": form,
            "created": created,
            "page": page,
            "page_range": page_range,
            "can_revoke": has_access(request.user, Permission.INVITATIONS_CHANGE),
            "open_state": AuthorInvitation.State.OPEN,
        },
    )


@staff_action(Permission.INVITATIONS_CHANGE)
def invitation_revoke(request, pk: int):
    invitation = get_object_or_404(AuthorInvitation, pk=pk)
    if invitation_service.revoke(invitation, request.user):
        messages.success(request, "Запрошення відкликано.")
    else:
        messages.info(request, invitation_service.NOT_OPEN)
    return redirect("staff:invitations")


@staff_view(Permission.QR_VIEW)
def campaign_list(request):
    can_add = has_access(request.user, Permission.QR_ADD)
    form = QrCampaignForm(request.POST or None) if can_add else None
    if request.method == "POST":
        if not can_add:
            raise Http404
        if form.is_valid():
            qr_service.create_campaign(form.cleaned_data["book"], form.cleaned_data["partner"], request.user)
            messages.success(request, "QR-кампанію створено.")
            return redirect("staff:campaigns")
    page, page_range = paginate(request, QrCampaign.objects.select_related("book"))
    return render(
        request, "staffpanel/campaigns/list.html", {"form": form, "page": page, "page_range": page_range}
    )
