import io

import qrcode
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib.auth.forms import UserCreationForm
from django.db import IntegrityError, transaction
from django.http import HttpResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse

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
            messages.success(request, f"{bought} ta o'rin band qilindi. Endi to'lovni amalga oshiring.")
            return redirect("payment")
        return redirect("session_seats", pk=pk)

    taken = set(session.ticket_set.values_list("row", "seat"))
    rows = []
    for r in range(1, session.hall.rows + 1):
        seats = [{"num": s, "taken": (r, s) in taken}
                 for s in range(1, session.hall.seats_per_row + 1)]
        rows.append({"number": r, "seats": seats})
    return render(request, "kino/session_seats.html", {"session": session, "rows": rows})


@login_required
def payment(request):
    tickets = Ticket.objects.filter(user=request.user, is_paid=False).select_related("session__movie", "session__hall")
    total = sum(t.session.price for t in tickets)
    if request.method == "POST" and tickets:
        tickets.update(is_paid=True)
        messages.success(request, "To'lov muvaffaqiyatli amalga oshirildi (test rejimi).")
        return redirect("my_tickets")
    return render(request, "kino/payment.html", {"tickets": tickets, "total": total})


@login_required
def my_tickets(request):
    tickets = Ticket.objects.filter(user=request.user).select_related("session__movie", "session__hall")
    return render(request, "kino/my_tickets.html", {"tickets": tickets})


@login_required
def ticket_qr(request, code):
    ticket = get_object_or_404(Ticket, code=code, user=request.user)
    url = request.build_absolute_uri(reverse("verify_ticket", args=[ticket.code]))
    img = qrcode.make(url)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return HttpResponse(buf.getvalue(), content_type="image/png")


@user_passes_test(lambda u: u.is_staff)
def verify_ticket(request, code):
    ticket = get_object_or_404(Ticket, code=code)
    return render(request, "kino/verify.html", {"ticket": ticket})