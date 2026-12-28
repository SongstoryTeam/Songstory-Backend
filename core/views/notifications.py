from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.views.decorators.http import require_POST

from core.services import notifications as notification_service
from core.utils.pagination import paginate


@login_required
def notification_list(request):
    pagination = paginate(
        notification_service.inbox(request.user), request.GET.get("page"), settings.NOTIFICATIONS_PAGE_SIZE
    )
    items = list(pagination.page.object_list)
    notification_service.mark_read(request.user, items)
    return render(
        request,
        "core/notifications.html",
        {"items": items, "page": pagination.page, "page_range": pagination.page_range},
    )


@login_required
@require_POST
def notification_panel(request):
    items = list(notification_service.inbox(request.user)[: settings.NOTIFICATION_PANEL_SIZE])
    notification_service.mark_read(request.user, items)
    return render(
        request,
        "includes/_notification_panel.html",
        {"items": items, "unread": notification_service.unread_count(request.user)},
    )
