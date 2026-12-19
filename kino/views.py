import io
import json
from datetime import date, timedelta

import qrcode
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required, user_passes_test
from django.db import IntegrityError, transaction
from django.db.models import Count, Prefetch
from django.http import HttpResponse, JsonResponse
from django.views.decorators.http import require_POST
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _, pgettext_lazy

from . import assistant
from .forms import RegisterForm
from .models import Cinema, Movie, Session, Ticket

MAX_SEATS = 20  # bitta foydalanuvchi bir vaqtda ko'pi bilan nechta o'rinni band qila oladi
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


UZ_WEEKDAYS = [pgettext_lazy("hafta kuni", "Du"), pgettext_lazy("hafta kuni", "Se"),
               pgettext_lazy("hafta kuni", "Ch"), pgettext_lazy("hafta kuni", "Pa"),
               pgettext_lazy("hafta kuni", "Ju"), pgettext_lazy("hafta kuni", "Sh"),
               pgettext_lazy("hafta kuni", "Ya")]
UZ_MONTHS = [pgettext_lazy("oy", "yanvar"), pgettext_lazy("oy", "fevral"), pgettext_lazy("oy", "mart"),
             pgettext_lazy("oy", "aprel"), pgettext_lazy("oy", "may"), pgettext_lazy("oy", "iyun"),
             pgettext_lazy("oy", "iyul"), pgettext_lazy("oy", "avgust"), pgettext_lazy("oy", "sentabr"),
             pgettext_lazy("oy", "oktabr"), pgettext_lazy("oy", "noyabr"), pgettext_lazy("oy", "dekabr")]


def date_strip(selected, days=14):
    """Afisha tepasidagi 14 kunlik sana tasmasi."""
    today = timezone.localdate()
    strip = []
    for i in range(days):
        d = today + timedelta(days=i)
        strip.append({
            "date": d,
            "iso": d.isoformat(),
            "day": d.day,
            "weekday": _("Bugun") if i == 0 else str(UZ_WEEKDAYS[d.weekday()]),
            "month": str(UZ_MONTHS[d.month - 1]),
            "weekend": d.weekday() >= 5,
            "active": d == selected,
        })
    return strip


def upcoming_sessions():
    """Kelgusi seanslar: har biri uchun sotilgan chiptalar soni (sold) bilan."""
    return (Session.objects.filter(start_time__gte=timezone.now())
            .select_related("hall__cinema")
            .annotate(sold=Count("ticket"))
            .order_by("start_time"))


def is_full(session):
    """Seans to'lganmi: sotilgan chiptalar soni zaldagi o'rinlar soniga yetganmi."""
    return session.sold >= session.hall.rows * session.hall.seats_per_row


def date_label(dt, with_time=True):
    """Sanani o'zbekcha yozadi: "10 dekabr, 19:30" (with_time=False bo'lsa faqat "10 dekabr")."""
    t = timezone.localtime(dt)
    text = f"{t.day} {UZ_MONTHS[t.month - 1]}"
    return f"{text}, {t:%H:%M}" if with_time else text


def movie_cards(movies):
    """Afisha kartochkasi uchun: eng yaqin seans, eng arzon narx, joylar soni, sotilganmi.
    movies ro'yxatidagi har bir filmda .upcoming (kelgusi seanslar) bo'lishi kerak."""
    cards = []
    for movie in movies:
        sessions = movie.upcoming
        movie.next_session = sessions[0] if sessions else None
        if movie.next_session:
            movie.next_label = date_label(movie.next_session.start_time)
        movie.min_price = min((s.price for s in sessions), default=None)
        movie.cinema_count = len({s.hall.cinema_id for s in sessions})
        movie.sold_out = bool(sessions) and all(is_full(s) for s in sessions)
        cards.append(movie)
    # Seansi bor filmlar oldinda, eng yaqin seans bo'yicha
    cards.sort(key=lambda m: (m.next_session is None,
                              m.next_session.start_time if m.next_session else timezone.now()))
    return cards


KIDS_GENRES = ("multfilm", "bolalar", "ertak")


def section_cards(sessions):
    """Berilgan seanslar bo'yicha film kartochkalari (bosh sahifa bo'limlari uchun)."""
    movies = (Movie.objects.filter(is_archived=False, session__in=sessions).distinct()
              .prefetch_related(Prefetch("session_set", queryset=sessions, to_attr="upcoming")))
    return movie_cards(movies)


def weekend_dates(today):
    """Eng yaqin dam olish kunlari (shanba va yakshanba)."""
    if today.weekday() == 6:  # bugun yakshanba
        return today - timedelta(days=1), today
    saturday = today + timedelta(days=(5 - today.weekday()) % 7)
    return saturday, saturday + timedelta(days=1)


def is_for_kids(movie):
    """Bolalar uchun: janri multfilm/bolalar/ertak yoki yosh chegarasi 1–6."""
    genre = (movie.genre or "").lower()
    return any(word in genre for word in KIDS_GENRES) or 1 <= movie.age_limit <= 6


def home_sections():
    """Bosh sahifa bo'limlari: Bugun, Dam olish kunlari, Bolalar uchun (bo'shlari ko'rsatilmaydi)."""
    today = timezone.localdate()
    saturday, sunday = weekend_dates(today)
    sections = [
        {"title": _("Bugun"), "subtitle": date_label_day(today),
         "link": f"?sana={today.isoformat()}",
         "movies": section_cards(upcoming_sessions().filter(start_time__date=today))},
        {"title": _("Dam olish kunlari"),
         "subtitle": f"{saturday.day}–{sunday.day} {UZ_MONTHS[sunday.month - 1]}"
                     if saturday.month == sunday.month else
                     f"{date_label_day(saturday)} – {date_label_day(sunday)}",
         "link": f"?sana={max(saturday, today).isoformat()}",
         "movies": section_cards(upcoming_sessions().filter(start_time__date__in=[saturday, sunday]))},
        {"title": _("Bolalar uchun"), "subtitle": _("Multfilmlar va oilaviy tadbirlar"),
         "link": "",
         "movies": [m for m in section_cards(upcoming_sessions()) if is_for_kids(m)]},
    ]
    return [s for s in sections if s["movies"]]


def date_label_day(d):
    """Kunni o'zbekcha yozadi: "19 dekabr"."""
    return f"{d.day} {UZ_MONTHS[d.month - 1]}"


def movie_list(request):
    """Bosh sahifa (afisha): qidiruv, kinoteatr, turkum va sana bo'yicha filtr,
    14 kunlik sana tasmasi va "Bugun", "Dam olish kunlari", "Bolalar uchun" bo'limlari."""
    q = request.GET.get("q", "").strip()
    cinema_id = request.GET.get("cinema", "").strip()
    cat = request.GET.get("cat", "").strip()
    sana = request.GET.get("sana", "").strip()

    # Tanlangan sana (noto'g'ri bo'lsa e'tiborsiz qoldiriladi)
    selected_date = None
    try:
        selected_date = date.fromisoformat(sana) if sana else None
    except ValueError:
        selected_date = None

    # Kelgusi seanslar: har bir film kartochkasi uchun narx, sana va joy shulardan olinadi
    upcoming = upcoming_sessions()
    if cinema_id.isdigit():
        upcoming = upcoming.filter(hall__cinema_id=int(cinema_id))
    if selected_date:
        upcoming = upcoming.filter(start_time__date=selected_date)

    movies = Movie.objects.filter(is_archived=False)
    if q:
        movies = movies.filter(title__icontains=q)
    if cat in dict(Movie.CATEGORY_CHOICES):
        movies = movies.filter(category=cat)
    if cinema_id.isdigit() or selected_date:
        movies = movies.filter(session__in=upcoming).distinct()
    movies = movies.prefetch_related(Prefetch("session_set", queryset=upcoming, to_attr="upcoming"))

    cards = movie_cards(movies)

    # Bo'limlar faqat filtr tanlanmaganda (toza bosh sahifada) ko'rinadi
    no_filters = not (q or cinema_id or cat or selected_date)

    context = {
        "movies": cards,
        "sections": home_sections() if no_filters else [],
        "cinemas": Cinema.objects.all(),
        "categories": Movie.CATEGORY_CHOICES,
        "days": date_strip(selected_date),
        "q": q,
        "selected_cinema": int(cinema_id) if cinema_id.isdigit() else None,
        "selected_cat": cat,
        "selected_date": selected_date,
    }
    return render(request, "kino/movie_list.html", context)


def cinema_list(request):
    """Kinoteatrlar sahifasi: har bir kinoteatr, uning zallari va xarita havolasi."""
    cinemas = Cinema.objects.prefetch_related("hall_set")
    return render(request, "kino/cinema_list.html", {"cinemas": cinemas})


UZ_WEEKDAYS_FULL = [pgettext_lazy("hafta kuni", "Dushanba"), pgettext_lazy("hafta kuni", "Seshanba"),
                    pgettext_lazy("hafta kuni", "Chorshanba"), pgettext_lazy("hafta kuni", "Payshanba"),
                    pgettext_lazy("hafta kuni", "Juma"), pgettext_lazy("hafta kuni", "Shanba"),
                    pgettext_lazy("hafta kuni", "Yakshanba")]


def map_link(cinema):
    """Kinoteatr xaritasi havolasi: admin kiritgan havola yoki koordinatalardan Google Maps havolasi."""
    if cinema.map_url:
        return cinema.map_url
    if cinema.latitude is not None and cinema.longitude is not None:
        return f"https://www.google.com/maps/search/?api=1&query={cinema.latitude},{cinema.longitude}"
    return ""


def movie_detail(request, pk):
    """Film (tadbir) sahifasi: kunlar bo'yicha seanslar, narx oralig'i, joylar,
    o'xshash tadbirlar va bo'lib o'tgan seanslar arxivi."""
    movie = get_object_or_404(Movie, pk=pk)
    sessions = list(upcoming_sessions().filter(movie=movie))
    for s in sessions:
        s.full = is_full(s)

    # Seanslarni kunlar bo'yicha guruhlash
    days = []
    for s in sessions:
        d = timezone.localtime(s.start_time).date()
        if not days or days[-1]["date"] != d:
            days.append({"date": d,
                         "label": f"{d.day} {UZ_MONTHS[d.month - 1]}, {UZ_WEEKDAYS_FULL[d.weekday()]}",
                         "sessions": []})
        days[-1]["sessions"].append(s)

    # Tadbir o'tadigan joylar (manzil, telefon, xarita)
    venues = []
    for s in sessions:
        c = s.hall.cinema
        if c and c not in venues:
            c.map = map_link(c)
            venues.append(c)

    prices = [s.price for s in sessions]
    past_sessions = (movie.session_set.filter(start_time__lt=timezone.now())
                     .select_related("hall__cinema").order_by("-start_time")[:10])

    # O'xshash tadbirlar: shu turkumdagi boshqa tadbirlar
    similar = (Movie.objects.filter(category=movie.category, is_archived=False)
               .exclude(pk=movie.pk)
               .prefetch_related(Prefetch("session_set", queryset=upcoming_sessions(), to_attr="upcoming")))
    similar = [m for m in movie_cards(similar) if m.next_session][:4]

    return render(request, "kino/movie_detail.html", {
        "movie": movie,
        "days": days,
        "session_count": len(sessions),
        "min_price": min(prices) if prices else None,
        "max_price": max(prices) if prices else None,
        "venues": venues,
        "past_sessions": past_sessions,
        "similar": similar,
    })


def faq(request):
    """Ko'p beriladigan savollar sahifasi."""
    return render(request, "kino/faq.html", {"hold_minutes": HOLD_MINUTES})


def refund(request):
    """Chiptani qaytarish qoidalari sahifasi."""
    return render(request, "kino/refund.html")


def register(request):
    """Ro'yxatdan o'tish: forma to'g'ri bo'lsa foydalanuvchi yaratiladi va avtomatik tizimga kiritiladi."""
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
    """Zal sxemasi: bo'sh va band o'rinlarni ko'rsatadi.
    POST so'rovda tanlangan o'rinlarni tekshiradi va HOLD_MINUTES daqiqaga band qiladi
    (bir foydalanuvchi bir vaqtda MAX_SEATS tadan ortiq o'rin band qila olmaydi)."""
    release_expired()
    session = get_object_or_404(Session.objects.select_related("movie", "hall__cinema"), pk=pk)

    if session.start_time < timezone.now():
        messages.error(request, _("Bu seans allaqachon boshlangan yoki o'tib ketgan."))
        return redirect("movie_detail", pk=session.movie.pk)

    if request.method == "POST":
        chosen = set(request.POST.getlist("seats"))
        held = Ticket.objects.filter(user=request.user, is_paid=False).count()
        if held + len(chosen) > MAX_SEATS:
            messages.error(
                request,
                _("Bir vaqtda ko'pi bilan %(max)s ta o'rin band qilish mumkin. Sizda hozir %(held)s ta band o'rin bor.")
                % {"max": MAX_SEATS, "held": held},
            )
            return redirect("session_seats", pk=pk)
        bought = 0
        for item in chosen:
            place = parse_seat(item, session.hall)
            if place is None:
                messages.error(request, _("Noto'g'ri o'rin tanlandi."))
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
                messages.error(request, _("%(row)s-qator, %(seat)s-o'rin allaqachon band qilingan.") % {"row": row, "seat": seat})
        if bought:
            messages.success(
                request,
                _("%(n)s ta o'rin %(m)s daqiqaga band qilindi. Shu vaqt ichida to'lovni amalga oshiring.")
                % {"n": bought, "m": HOLD_MINUTES},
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
    """To'lov sahifasi (test rejimi): band qilingan chiptalarni ko'rsatadi,
    tasdiqlansa ularni "to'langan" deb belgilaydi."""
    release_expired()
    tickets = (Ticket.objects.filter(user=request.user, is_paid=False)
               .select_related("session__movie", "session__hall__cinema")
               .order_by("created_at"))

    if request.method == "POST":
        if tickets:
            tickets.update(is_paid=True)
            messages.success(request, _("To'lov muvaffaqiyatli amalga oshirildi (test rejimi)."))
            return redirect("my_tickets")
        messages.error(request, _("Band qilish vaqti tugadi. O'rinlarni qaytadan tanlang."))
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
    """"Mening chiptalarim": faqat shu foydalanuvchining chiptalari (QR-kod bilan)."""
    release_expired()
    tickets = (Ticket.objects.filter(user=request.user)
               .select_related("session__movie", "session__hall__cinema")
               .order_by("-created_at"))
    return render(request, "kino/my_tickets.html", {"tickets": tickets})


@login_required
def ticket_qr(request, code):
    """Chiptaning QR-kod rasmini (PNG) yasaydi. Faqat chipta egasi ocha oladi.
    QR ichida chiptani tekshirish sahifasining havolasi bo'ladi."""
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
    """Kontrolyor sahifasi: chiptaning holatini ko'rsatadi va "Kirishga ruxsat" bosilganda
    chiptani bir martalik "ishlatilgan" deb belgilaydi. Faqat admin yoki Kontrolyor guruhi uchun."""
    ticket = get_object_or_404(
        Ticket.objects.select_related("session__movie", "session__hall__cinema", "user"),
        code=code,
    )
    entry = entry_status(ticket)

    if request.method == "POST":
        if not ticket.is_paid:
            messages.error(request, _("Chipta to'lanmagan. Kirishga ruxsat berilmaydi."))
        elif ticket.is_used:
            messages.error(request, _("Bu chipta allaqachon ishlatilgan."))
        elif entry == "early":
            messages.error(request, _("Hali erta: kirish seansdan 2 soat oldin ochiladi."))
        elif entry == "late":
            messages.error(request, _("Seans tugagan. Kirishga ruxsat berilmaydi."))
        else:
            ticket.is_used = True
            ticket.used_at = timezone.now()
            ticket.save(update_fields=["is_used", "used_at"])
            messages.success(request, _("Kirishga ruxsat berildi. Chipta ishlatilgan deb belgilandi."))
        return redirect("verify_ticket", code=ticket.code)

    return render(request, "kino/verify.html", {"ticket": ticket, "entry": entry})


@require_POST
def assistant_api(request):
    """Yordamchi chati: {"q": "savol"} -> {"text": ..., "links": [...]}"""
    try:
        question = json.loads(request.body or b"{}").get("q", "")
    except (ValueError, AttributeError):
        question = ""
    if not isinstance(question, str):
        question = ""
    return JsonResponse(assistant.answer(question))


# ---------- Ochiq API (boshqa dasturlar uchun, faqat o'qish) ----------
# Masalan, mobil ilova, Telegram bot yoki boshqa sayt afishani shu manzillardan JSON ko'rinishida oladi.

def api_response(data):
    """JSON javob. Access-Control-Allow-Origin: * — boshqa domendagi sayt ham brauzerdan chaqira oladi."""
    response = JsonResponse(data, json_dumps_params={"ensure_ascii": False})
    response["Access-Control-Allow-Origin"] = "*"
    return response


def api_movies(request):
    """GET /api/filmlar/ — afishadagi filmlar ro'yxati: id, nomi, turkum, janr, davomiylik,
    yosh chegarasi, eng arzon narx, kelgusi seanslar soni va sahifa havolasi."""
    sessions = upcoming_sessions()
    movies = (Movie.objects.filter(is_archived=False)
              .prefetch_related(Prefetch("session_set", queryset=sessions, to_attr="upcoming"))
              .order_by("title"))
    items = []
    for m in movies:
        items.append({
            "id": m.pk,
            "nomi": m.title,
            "turkum": m.category,
            "janr": m.genre,
            "davomiylik_daqiqa": m.duration,
            "yosh_chegarasi": m.age_limit,
            "eng_arzon_narx": min((s.price for s in m.upcoming), default=None),
            "seanslar_soni": len(m.upcoming),
            "poster": request.build_absolute_uri(m.poster.url) if m.poster else None,
            "sahifa": request.build_absolute_uri(reverse("movie_detail", args=[m.pk])),
        })
    return api_response({"soni": len(items), "filmlar": items})


def api_sessions(request):
    """GET /api/seanslar/?film=<id>&sana=YYYY-MM-DD — kelgusi seanslar va bo'sh o'rinlar soni.
    Ikkala parametr ham ixtiyoriy; noto'g'ri qiymat 400 xato bilan qaytadi."""
    sessions = upcoming_sessions().select_related("movie")
    film = request.GET.get("film", "").strip()
    sana = request.GET.get("sana", "").strip()
    if film:
        if not film.isdigit():
            return JsonResponse({"xato": "film raqam bo'lishi kerak"}, status=400)
        sessions = sessions.filter(movie_id=int(film))
    if sana:
        try:
            day = date.fromisoformat(sana)
        except ValueError:
            return JsonResponse({"xato": "sana YYYY-MM-DD ko'rinishida bo'lishi kerak"}, status=400)
        sessions = sessions.filter(start_time__date=day)
    items = []
    for s in sessions[:200]:                      # bitta javobda ko'pi bilan 200 ta seans
        total = s.hall.rows * s.hall.seats_per_row
        items.append({
            "id": s.pk,
            "film_id": s.movie_id,
            "film": s.movie.title,
            "kinoteatr": s.hall.cinema.name if s.hall.cinema else "",
            "zal": s.hall.name,
            "boshlanish": timezone.localtime(s.start_time).isoformat(),
            "narx": s.price,
            "jami_orin": total,
            "bosh_orin": max(total - s.sold, 0),
            "sahifa": request.build_absolute_uri(reverse("session_seats", args=[s.pk])),
        })
    return api_response({"soni": len(items), "seanslar": items})
