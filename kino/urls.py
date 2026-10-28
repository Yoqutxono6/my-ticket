from django.urls import path
from . import views

urlpatterns = [
    path("", views.movie_list, name="movie_list"),
    path("film/<int:pk>/", views.movie_detail, name="movie_detail"),
    path("seans/<int:pk>/", views.session_seats, name="session_seats"),
    path("mening-chiptalarim/", views.my_tickets, name="my_tickets"),
    path("royxatdan-otish/", views.register, name="register"),
]