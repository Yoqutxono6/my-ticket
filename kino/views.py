import io
from datetime import timedelta

import qrcode
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required, user_passes_test
from django.db import IntegrityError, transaction
from django.http import HttpResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.utils import timezone

from .forms import RegisterForm
from .models import Cinema, Movie, Session, Ticket

HOLD_MINUTES = 10  # to'lanmagan o'rin necha daqiqa band turadi
ENTRY_BEFORE = timedelta(hours=2)  # seansdan qancha oldin kirishga ruxsat


def release_expired():
    """Vaqti tugagan, to'lanmagan chiptalarni o'chiradi (o'rin bo'shaydi)."""
    limit = timezone.now() - timedelta(minutes=HOLD_MINUTES)
    Ticket.objects.filter(is_paid=False, created_at__lt=limit).delete()


def is_controller(user):
    """Chiptani tekshirish huquqi: admin yoki "Kontrolyor" guruhi a'zosi."""
    return user.is_authenticated and (
        user.is_staff or user.groups.filter(name="Kontrolyor").exists()
    )


def movie_list(request):
    movies = Movie.objects.filter(is_archived=False)

    q = request.GET.get("q", "").strip()
    cinema_id = request.GET.get("cinema", "").strip()
    cat = request.GET.get("cat", "").strip()

    if q:
        movies = movies.filter(title__icontains=q)
    if cinema_id.isdigit():
        movies = movies.filter(
            session__hall__cinema_id=int(cinema_id),
            session__start_time__gte=timezone.now(),
        ).distinct()
    if cat in dict(Movie.CATEGORY_CHOICES):
        movies = movies.filter(category=cat)

    context = {
        "movies": movies,
        "cinemas": Cinema.objects.all(),
        "categories": Movie.CATEGORY_CHOICES,
        "q": q,
        "selected_cinema": int(cinema_id) if cinema_id.isdigit() else None,
        "selected_cat": cat,
    }
    return render(request, "kino/movie_list.html", context)


def cinema_list(request):
    cinemas = Cinema.objects.prefetch_related("hall_set")
    return render(request, "kino/cinema_list.html", {"cinemas": cinemas})


def movie_detail(request, pk):
    movie = get_object_or_404(Movie, pk=pk)
    now = timezone.now()
    sessions = (movie.session_set
                .filter(start_time__gte=now)
                .select_related("hall__cinema")
                .order_by("start_time"))
    past_sessions = (movie.session_set
                     .filter(start_time__lt=now)
                     .select_related("hall__cinema")
                     .order_by("-start_time")[:10])
    return render(request, "kino/movie_detail.html", {
        "movie": movie,
        "sessions": sessions,
        "past_sessions": past_sessions,
    })


def register(request):
    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            return redirect("movie_list")
    else:
        form = RegisterForm()
    return render(request, "registration/register.html", {"form": form})


def parse_seat(item, hall):
    """'3-5' ko'rinishidagi qiymatni (qator, o'rin) ga aylantiradi.
    Noto'g'ri yoki zalda yo'q o'rin bo'lsa None qaytaradi."""
    parts = item.split("-")
    if len(parts) != 2 or not parts[0].isdigit() or not parts[1].isdigit():
        return None
    row, seat = int(parts[0]), int(parts[1])
    if 1 <= row <= hall.rows and 1 <= seat <= hall.seats_per_row:
        return row, seat
    return None


@login_required
def session_seats(request, pk):
    release_expired()
    session = get_object_or_404(Session.objects.select_related("movie", "hall__cinema"), pk=pk)

    if session.start_time < timezone.now():
        messages.error(request, "Bu seans allaqachon boshlangan yoki o'tib ketgan.")
        return redirect("movie_detail", pk=session.movie.pk)

    if request.method == "POST":
        bought = 0
        for item in request.POST.getlist("seats"):
            place = parse_seat(item, session.hall)
            if place is None:
                messages.error(request, "Noto'g'ri o'rin tanlandi.")
                continue
            row, seat = place
            try:
                with transaction.atomic():
                    Ticket.objects.create(
                        user=request.user, session=session,
                        row=row, seat=seat, price=session.price,
                    )
                bought += 1
            except IntegrityError:
                messages.error(request, f"{row}-qator, {seat}-o'rin allaqachon band qilingan.")
        if bought:
            messages.success(
                request,
                f"{bought} ta o'rin {HOLD_MINUTES} daqiqaga band qilindi. Shu vaqt ichida to'lovni amalga oshiring.",
            )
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
    release_expired()
    tickets = (Ticket.objects.filter(user=request.user, is_paid=False)
               .select_related("session__movie", "session__hall__cinema")
               .order_by("created_at"))

    if request.method == "POST":
        if tickets:
            tickets.update(is_paid=True)
            messages.success(request, "To'lov muvaffaqiyatli amalga oshirildi (test rejimi).")
            return redirect("my_tickets")
        messages.error(request, "Band qilish vaqti tugadi. O'rinlarni qaytadan tanlang.")
        return redirect("movie_list")

    total = sum(t.price for t in tickets)
    seconds_left = 0
    if tickets:
        deadline = tickets[0].created_at + timedelta(minutes=HOLD_MINUTES)
        seconds_left = max(0, int((deadline - timezone.now()).total_seconds()))
    return render(request, "kino/payment.html",
                  {"tickets": tickets, "total": total, "seconds_left": seconds_left})


@login_required
def my_tickets(request):
    release_expired()
    tickets = (Ticket.objects.filter(user=request.user)
               .select_related("session__movie", "session__hall__cinema")
               .order_by("-created_at"))
    return render(request, "kino/my_tickets.html", {"tickets": tickets})


@login_required
def ticket_qr(request, code):
    ticket = get_object_or_404(Ticket, code=code, user=request.user)
    url = request.build_absolute_uri(reverse("verify_ticket", args=[ticket.code]))
    img = qrcode.make(url)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return HttpResponse(buf.getvalue(), content_type="image/png")


def entry_status(ticket):
    """Kirish vaqti: 'early' (hali erta), 'ok' yoki 'late' (seans tugagan)."""
    now = timezone.now()
    start = ticket.session.start_time
    end = start + timedelta(minutes=ticket.session.movie.duration)
    if now < start - ENTRY_BEFORE:
        return "early"
    if now > end:
        return "late"
    return "ok"


@user_passes_test(is_controller)
def verify_ticket(request, code):
    ticket = get_object_or_404(
        Ticket.objects.select_related("session__movie", "session__hall__cinema", "user"),
        code=code,
    )
    entry = entry_status(ticket)

    if request.method == "POST":
        if not ticket.is_paid:
            messages.error(request, "Chipta to'lanmagan. Kirishga ruxsat berilmaydi.")
        elif ticket.is_used:
            messages.error(request, "Bu chipta allaqachon ishlatilgan.")
        elif entry == "early":
            messages.error(request, "Hali erta: kirish seansdan 2 soat oldin ochiladi.")
        elif entry == "late":
            messages.error(request, "Seans tugagan. Kirishga ruxsat berilmaydi.")
        else:
            ticket.is_used = True
            ticket.used_at = timezone.now()
            ticket.save(update_fields=["is_used", "used_at"])
            messages.success(request, "Kirishga ruxsat berildi. Chipta ishlatilgan deb belgilandi.")
        return redirect("verify_ticket", code=ticket.code)

    return render(request, "kino/verify.html", {"ticket": ticket, "entry": entry})
