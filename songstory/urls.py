from django.conf import settings
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.contrib.sitemaps.views import sitemap
from django.contrib.staticfiles.storage import staticfiles_storage
from django.urls import include, path
from django.views.generic.base import RedirectView

from core.sitemaps import AuthorSitemap, BookSitemap, ChapterSitemap, GenreSitemap, PlaylistSitemap, StaticViewSitemap
from core.views import accounts, pages

handler404 = "core.views.pages.page_not_found"
handler500 = "core.views.pages.server_error"

sitemaps = {
    "static": StaticViewSitemap,
    "genres": GenreSitemap,
    "authors": AuthorSitemap,
    "books": BookSitemap,
    "chapters": ChapterSitemap,
    "playlists": PlaylistSitemap,
}

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("allauth.urls")),
    path("login/", auth_views.LoginView.as_view(template_name="registration/login.html"), name="login"),
    path("logout/", auth_views.LogoutView.as_view(next_page="core:home"), name="logout"),
    path("signup/", accounts.signup, name="signup"),
    path("signup/check/", accounts.check_signup_field, name="signup_check"),
    path("robots.txt", pages.robots_txt, name="robots_txt"),
    path("sitemap.xml", sitemap, {"sitemaps": sitemaps}, name="sitemap"),
    path("sw.js", pages.service_worker, name="service_worker"),
    path("manifest.webmanifest", pages.manifest, name="manifest"),
    path("offline/", pages.offline, name="offline"),
    path(f"{settings.STAFF_PANEL_PREFIX}/", include("staffpanel.urls")),
    path("", include("core.urls")),
]

if settings.GOOGLE_SITE_VERIFICATION_FILE:
    urlpatterns.append(
        path(
            settings.GOOGLE_SITE_VERIFICATION_FILE,
            RedirectView.as_view(url=staticfiles_storage.url(settings.GOOGLE_SITE_VERIFICATION_FILE)),
        )
    )