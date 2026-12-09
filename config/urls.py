
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth.views import LoginView
from django.urls import path, include

from kino.forms import LoginForm

urlpatterns = [
    path("admin/", admin.site.urls),
    # Kirish sahifasi: o'zimizning forma (xatolar tanlangan tilda)
    path("accounts/login/", LoginView.as_view(authentication_form=LoginForm), name="login"),
    path("accounts/", include("django.contrib.auth.urls")),
    path("", include("kino.urls")),
    path("i18n/", include("django.conf.urls.i18n")),
]

# Yuklangan rasmlar (posterlar) ishlab chiqish rejimida ko'rinishi uchun
urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
