
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("django.contrib.auth.urls")),
    path("", include("kino.urls")),
    path("i18n/", include("django.conf.urls.i18n")),
]

# Yuklangan rasmlar (posterlar) ishlab chiqish rejimida ko'rinishi uchun
urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
