"""URL configuration for First Principal Fund."""
from django.contrib import admin
from django.conf import settings
from django.urls import include, path
from django.views.generic import RedirectView


admin_url_path = getattr(settings, "ADMIN_URL_PATH", "admin/").strip("/") + "/"

urlpatterns = [
    path("", RedirectView.as_view(pattern_name="dashboard", permanent=False), name="home"),
    path(admin_url_path, admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("security/", include("accounts.security_urls")),
    path("", include("fund.urls")),
]
