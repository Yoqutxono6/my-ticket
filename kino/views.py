from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.db import IntegrityError, transaction
from django.shortcuts import render, redirect, get_object_or_404

from .models import Movie, Session, Ticket


def movie_list(request):
    movies = Movie.objects.all()
    return render(request, "kino/movie_list.html", {"movies": movies})


def movie_detail(request, pk):
    movie = get_object_or_404(Movie, pk=pk)
    sessions = movie.session_set.order_by("start_time")
    return render(request, "kino/movie_detail.html", {"movie": movie, "sessions": sessions})


def register(request):
    if request.method == "POST":
        form = UserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            return redirect("movie_list")
    else:
        form = UserCreationForm()
    return render(request, "registration/register.html", {"form": form})


@login_required
def session_seats(request, pk):
    session = get_object_or_404(Session, pk=pk)

    if request.method == "POST":
        bought = 0
        for item in request.POST.getlist("seats"):
            row, seat = item.split("-")
            try:
                with transaction.atomic():
                    Ticket.objects.create(
                        user=request.user, session=session,
                        row=int(row), seat=int(seat),
                    )
                bought += 1
            except IntegrityError:
                messages.error(request, f"{row}-qator, {seat}-o'rin allaqachon band qilingan.")
        if bought:
            messages.success(request, f"{bought} ta chipta band qilindi.")
            return redirect("my_tickets")
        return redirect("session_seats", pk=pk)

    taken = set(session.ticket_set.values_list("row", "seat"))
    rows = []
    for r in range(1, session.hall.rows + 1):
        seats = [{"num": s, "taken": (r, s) in taken}
                 for s in range(1, session.hall.seats_per_row + 1)]
        rows.append({"number": r, "seats": seats})
    return render(request, "kino/session_seats.html", {"session": session, "rows": rows})


@login_required
def my_tickets(request):
    tickets = Ticket.objects.filter(user=request.user).select_related("session__movie", "session__hall")
    return render(request, "kino/my_tickets.html", {"tickets": tickets})