from django.urls import path
from . import views

urlpatterns = [
    path("", views.movie_list, name="movie_list"),
    path("kinoteatrlar/", views.cinema_list, name="cinema_list"),
    path("film/<int:pk>/", views.movie_detail, name="movie_detail"),
    path("seans/<int:pk>/", views.session_seats, name="session_seats"),
    path("tolov/", views.payment, name="payment"),
    path("mening-chiptalarim/", views.my_tickets, name="my_tickets"),
    path("chipta/<uuid:code>/qr.png", views.ticket_qr, name="ticket_qr"),
    path("tekshirish/<uuid:code>/", views.verify_ticket, name="verify_ticket"),
    path("royxatdan-otish/", views.register, name="register"),
    path("savollar/", views.faq, name="faq"),
    path("yordamchi/", views.assistant_api, name="assistant"),
    path("chiptani-qaytarish/", views.refund, name="refund"),
    # Ochiq API (JSON): boshqa dasturlar afisha va seanslarni shu yerdan oladi
    path("api/filmlar/", views.api_movies, name="api_movies"),
    path("api/seanslar/", views.api_sessions, name="api_sessions"),
]