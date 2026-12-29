from django.contrib.auth.models import User

from core.models.profile import ProfileVisibility, UserProfile


def is_page_private(user: User) -> bool:
    return UserProfile.objects.filter(user=user, visibility=ProfileVisibility.PRIVATE).exists()


def can_view_page(viewer, owner: User) -> bool:
    return viewer.pk == owner.pk or not is_page_private(owner)
