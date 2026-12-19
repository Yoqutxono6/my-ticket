"""my.ticket yordamchisi: foydalanuvchi savoliga ma'lumotlar bazasi asosida javob beradi.

Bu tashqi sun'iy intellekt xizmati emas: savoldagi kalit so'zlar (film nomi, janr, sana,
narx, yosh va h.k.) aniqlanadi va javob bazadagi haqiqiy seanslardan yig'iladi.
Shuning uchun internetsiz, kalitsiz va bepul ishlaydi, javoblari esa doim saytdagi
ma'lumotga mos bo'ladi.
"""
import re
from datetime import datetime, timedelta

from django.db.models import Count, Min, Prefetch
from django.urls import reverse
from django.utils import timezone

from .models import Cinema, Movie, Session

WEEKDAYS = {"dushanba": 0, "seshanba": 1, "chorshanba": 2, "payshanba": 3,
            "juma": 4, "shanba": 5, "yakshanba": 6}
MONTHS = ["yanvar", "fevral", "mart", "aprel", "may", "iyun",
          "iyul", "avgust", "sentabr", "oktabr", "noyabr", "dekabr"]
GENRES = {
    "jangari": "jangari", "komediya": "komediya", "kulgili": "komediya",
    "fantastika": "fantastika", "fantastik": "fantastika", "drama": "drama",
    "tarixiy": "tarixiy", "tarix": "tarixiy", "sarguzasht": "sarguzasht",
    "multfilm": "multfilm", "epik": "epik",
}
CATEGORIES = {"konsert": "konsert", "sport": "sport", "madaniy": "madaniy"}
UZBEK_HINTS = ("amir temur", "samarqand amiri", "yalangtush")
TITLE_STOP = {"yangi", "part", "three", "fire", "kino", "film", "the"}
HOUR_FMT = "%H:%M"

SUGGESTIONS = [
    "Bugun qanday filmlar bor?",
    "Bolalar uchun film bormi?",
    "Eng arzon seans qaysi?",
    "Nima ko'rishni tavsiya qilasiz?",
    "Chiptani qanday sotib olaman?",
]


def norm(text):
    """Kichik harf, apostrof va tinish belgilarsiz, bo'sh joylar bittadan."""
    text = (text or "").lower()
    text = re.sub(r"[ʻʼ’‘`´']", "", text)
    text = re.sub(r"[^\w+\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def has(q, *words):
    """Savolda berilgan so'zlardan birortasi bormi."""
    return any(w in q for w in words)


def som(n):
    """Narxni chiroyli yozadi: 45000 -> "45 000 so'm"."""
    return f"{n:,}".replace(",", " ") + " so'm"


def day_label(d):
    """Sanani so'z bilan yozadi: "bugun", "ertaga" yoki "19 dekabr"."""
    today = timezone.localdate()
    if d == today:
        return "bugun"
    if d == today + timedelta(days=1):
        return "ertaga"
    return f"{d.day} {MONTHS[d.month - 1]}"


def day_adj(d):
    """«Bugungi», «Ertangi», «19 dekabrdagi»."""
    today = timezone.localdate()
    if d == today:
        return "Bugungi"
    if d == today + timedelta(days=1):
        return "Ertangi"
    return f"{d.day} {MONTHS[d.month - 1]}dagi"


def upcoming():
    """Hali boshlanmagan seanslar (arxivdagi filmlarsiz), vaqt bo'yicha tartiblangan."""
    return (Session.objects.filter(start_time__gte=timezone.now(), movie__is_archived=False)
            .select_related("movie", "hall__cinema")
            .annotate(sold=Count("ticket")))


def movie_link(movie):
    """Javob ostidagi film sahifasi havolasi."""
    return {"label": movie.title, "url": reverse("movie_detail", args=[movie.pk])}


def session_link(s):
    """Javob ostidagi seans (zal sxemasi) havolasi."""
    t = timezone.localtime(s.start_time)
    return {"label": f"{s.movie.title}, {day_label(t.date())} {t.strftime(HOUR_FMT)}",
            "url": reverse("session_seats", args=[s.pk])}


def reply(text, links=None):
    """Yordamchi javobi: matn va havolalar ro'yxati (JSON sifatida brauzerga yuboriladi)."""
    return {"text": text, "links": links or []}


# ---------- aniqlash ----------
def find_movie(q):
    best, best_score = None, 0
    for movie in Movie.objects.filter(is_archived=False):
        title = norm(movie.title)
        score = 0
        if title in q:
            score = 100
        else:
            tokens = [w for w in re.findall(r"\w+", title) if len(w) >= 4 and w not in TITLE_STOP]
            score = sum(1 for w in tokens if w in q.split() or w in q)
        if score > best_score:
            best, best_score = movie, score
    return best


def find_date(q):
    """Savoldan sanani aniqlaydi: "bugun", "ertaga", "indinga" yoki hafta kuni nomi."""
    today = timezone.localdate()
    if "indinga" in q or "birisi kun" in q:
        return today + timedelta(days=2)
    if "ertaga" in q:
        return today + timedelta(days=1)
    if "bugun" in q or "hozir" in q:
        return today
    for name, wd in WEEKDAYS.items():
        if name in q:
            return today + timedelta(days=(wd - today.weekday()) % 7)
    return None


def kids_movies(sessions):
    """Seanslar ichidan bolalar uchun mos filmlarni (har bir filmdan bittadan) ajratadi."""
    from .views import is_for_kids
    seen, result = set(), []
    for s in sessions:
        if s.movie_id not in seen and is_for_kids(s.movie):
            seen.add(s.movie_id)
            result.append(s)
    return result


def first_session_per_movie(sessions, limit=4):
    """Har bir filmning eng yaqin seansini oladi (ko'pi bilan limit ta film)."""
    seen, result = set(), []
    for s in sessions:
        if s.movie_id not in seen:
            seen.add(s.movie_id)
            result.append(s)
        if len(result) >= limit:
            break
    return result


def movie_line(s, all_sessions):
    """Javobdagi bitta qator: film nomi, janri, davomiyligi, yoshi va eng yaqin seans vaqti."""
    mine = [x for x in all_sessions if x.movie_id == s.movie_id]
    t = timezone.localtime(s.start_time)
    return (f"• {s.movie.title} ({s.movie.genre}, {s.movie.duration} daq., {s.movie.age_limit}+) — "
            f"eng yaqin: {day_label(t.date())} {t.strftime(HOUR_FMT)}, {som(min(x.price for x in mine))} dan")


# ---------- javoblar ----------
def about_movie(movie):
    sessions = list(upcoming().filter(movie=movie).order_by("start_time")[:40])
    head = f"{movie.title} — {movie.genre}, {movie.duration} daqiqa, yosh chegarasi {movie.age_limit}+."
    desc = (movie.description or "").strip()
    if desc:
        head += "\n" + (desc if len(desc) < 260 else desc[:257].rsplit(" ", 1)[0] + "...")
    if not sessions:
        return reply(head + "\nHozircha bu film uchun seans yo'q.", [movie_link(movie)])
    lines = []
    for s in sessions[:4]:
        t = timezone.localtime(s.start_time)
        lines.append(f"• {day_label(t.date())}, {t.strftime(HOUR_FMT)} — {s.hall.cinema.name if s.hall.cinema else ''}, "
                     f"{s.hall.name}, {som(s.price)}")
    text = head + "\n\nEng yaqin seanslar:\n" + "\n".join(lines)
    return reply(text, [session_link(s) for s in sessions[:3]] + [movie_link(movie)])


def sessions_on(d, extra_filter=None, title=None):
    """Berilgan kundagi seanslar ro'yxati. Bugun seans qolmagan bo'lsa, ertangisini taklif qiladi."""
    start = timezone.make_aware(datetime(d.year, d.month, d.day), timezone.get_current_timezone())
    qs = upcoming().filter(start_time__gte=start, start_time__lt=start + timedelta(days=1)).order_by("start_time")
    sessions = list(qs)
    if extra_filter:
        sessions = [s for s in sessions if extra_filter(s)]
    if not sessions:
        if d == timezone.localdate() and not extra_filter:
            nxt = sessions_on(d + timedelta(days=1))
            nxt["text"] = "Bugun uchun seanslar tugadi. Ertangi seanslar:\n" + nxt["text"].split("\n", 1)[-1]
            return nxt
        return reply(f"{day_label(d).capitalize()} uchun mos seans topilmadi. Boshqa kunni so'rab ko'ring: masalan, «ertaga» yoki «shanba».")
    by_movie = {}
    for s in sessions:
        by_movie.setdefault(s.movie, []).append(s)
    lines = []
    for movie, items in list(by_movie.items())[:6]:
        times = ", ".join(timezone.localtime(x.start_time).strftime(HOUR_FMT) for x in items[:6])
        lines.append(f"• {movie.title} ({movie.age_limit}+): {times}")
    text = (title or f"{day_adj(d)} seanslar:") + "\n" + "\n".join(lines)
    return reply(text, [movie_link(m) for m in list(by_movie)[:4]])


def cheapest():
    """Eng arzon seanslarni ko'rsatadi."""
    sessions = list(upcoming().order_by("price", "start_time")[:30])
    sessions = [s for s in sessions if s.sold < s.hall.rows * s.hall.seats_per_row][:3]
    if not sessions:
        return reply("Hozircha seans topilmadi.")
    lines = []
    for s in sessions:
        t = timezone.localtime(s.start_time)
        lines.append(f"• {s.movie.title} — {day_label(t.date())} {t.strftime(HOUR_FMT)}, {som(s.price)}")
    return reply("Eng arzon seanslar (odatda ertalabki va kunduzgi):\n" + "\n".join(lines),
                 [session_link(s) for s in sessions])


def recommend(sessions=None):
    """Tavsiya: yaqin kunlardagi filmlardan bir nechtasini taklif qiladi."""
    movies = (Movie.objects.filter(is_archived=False, session__start_time__gte=timezone.now())
              .annotate(sold=Count("session__ticket")).distinct().order_by("-sold", "title")[:3])
    movies = list(movies)
    if not movies:
        return reply("Hozircha afisha bo'sh.")
    hot = any(m.sold for m in movies)
    head = "Hozir eng ko'p chipta olinayotgan filmlar:" if hot else "Afishadan men tavsiya qiladigan filmlar:"
    lines = [f"• {m.title} — {m.genre}, {m.duration} daq., {m.age_limit}+" for m in movies]
    return reply(head + "\n" + "\n".join(lines) + "\n\nJanrni ayting (masalan, «komediya» yoki «jangari»), aniqroq tanlab beraman.",
                 [movie_link(m) for m in movies])


def by_genre(word, label):
    """Berilgan janrdagi filmlar (masalan, komediya, jangari)."""
    sessions = list(upcoming().order_by("start_time"))
    hits = [s for s in sessions if word in norm(s.movie.genre)]
    picks = first_session_per_movie(hits)
    if not picks:
        return reply(f"«{label}» janrida hozircha film yo'q. «Nima ko'rishni tavsiya qilasiz?» deb so'rab ko'ring.")
    return reply(f"«{label}» janridagi filmlar:\n" + "\n".join(movie_line(s, sessions) for s in picks),
                 [movie_link(s.movie) for s in picks])


def for_kids():
    """Bolalar uchun filmlar (multfilm yoki yosh chegarasi 6 gacha)."""
    sessions = list(upcoming().order_by("start_time"))
    picks = first_session_per_movie(kids_movies(sessions))
    if not picks:
        return reply("Hozircha bolalar uchun film yo'q.")
    return reply("Bolalar uchun filmlar:\n" + "\n".join(movie_line(s, sessions) for s in picks),
                 [movie_link(s.movie) for s in picks])


def for_age(age):
    """Berilgan yoshga mos filmlar (yosh chegarasi shu yoshdan oshmaydigan)."""
    sessions = list(upcoming().order_by("start_time"))
    picks = first_session_per_movie([s for s in sessions if s.movie.age_limit <= age], limit=5)
    if not picks:
        return reply(f"{age} yoshga mos film topilmadi.")
    return reply(f"{age} yoshli tomoshabin uchun mos filmlar (yosh chegarasi {age}+ gacha):\n"
                 + "\n".join(movie_line(s, sessions) for s in picks),
                 [movie_link(s.movie) for s in picks])


def by_duration(short):
    """Eng qisqa yoki eng uzun filmlar ro'yxati."""
    movies = list(Movie.objects.filter(is_archived=False, session__start_time__gte=timezone.now())
                  .distinct().order_by("duration" if short else "-duration")[:3])
    if not movies:
        return reply("Hozircha afisha bo'sh.")
    head = "Eng qisqa filmlar:" if short else "Eng uzun filmlar:"
    return reply(head + "\n" + "\n".join(f"• {m.title} — {m.duration} daqiqa" for m in movies),
                 [movie_link(m) for m in movies])


def uzbek():
    """O'zbek filmlari seanslari."""
    sessions = list(upcoming().order_by("start_time"))
    hits = [s for s in sessions
            if any(h in norm(s.movie.title) for h in UZBEK_HINTS)
            or re.search(r"\bozbek\b", norm(s.movie.description))]
    picks = first_session_per_movie(hits)
    if not picks:
        return reply("Hozircha o'zbek filmlari seansi topilmadi.")
    return reply("O'zbek filmlari:\n" + "\n".join(movie_line(s, sessions) for s in picks),
                 [movie_link(s.movie) for s in picks])


def price_info():
    """Chipta narxlari oralig'i (eng arzon va eng qimmat seans)."""
    agg = Session.objects.filter(start_time__gte=timezone.now()).aggregate(lo=Min("price"))
    sessions = Session.objects.filter(start_time__gte=timezone.now())
    if not agg["lo"]:
        return reply("Hozircha narx ma'lumoti yo'q.")
    hi = max(sessions.values_list("price", flat=True))
    return reply(f"Chipta narxi seansga qarab {som(agg['lo'])} dan {som(hi)} gacha. "
                 "Ertalabki seanslar arzonroq, kechki va dam olish kunlari qimmatroq. "
                 "Aniq narx seans kartochkasida ko'rsatilgan. «Eng arzon seans qaysi?» deb so'rasangiz, ro'yxatini beraman.")


def cinemas():
    """Kinoteatrlar ro'yxati: nomi va manzili."""
    items = list(Cinema.objects.all()[:6])
    if not items:
        return reply("Hozircha kinoteatrlar ro'yxati bo'sh.")
    lines = [f"• {c.name}" + (f" — {c.address}" if c.address else "") for c in items]
    return reply("Kinoteatrlar:\n" + "\n".join(lines), [{"label": "Kinoteatrlar sahifasi", "url": reverse("cinema_list")}])


HELP = {
    "buy": ("Chipta olish 5 qadam:\n1) Afishadan film va seansni tanlang.\n2) Zal sxemasida (3D yoki oddiy ko'rinishda) o'rinni belgilang.\n"
            "3) «Band qilish» ni bosing: o'rin 10 daqiqaga sizniki bo'ladi.\n4) To'lovni amalga oshiring (hozir test rejimida).\n"
            "5) «Mening chiptalarim» sahifasida QR-kodli chiptangizni oching."),
    "pay": "To'lov hozircha test rejimida: haqiqiy pul yechilmaydi. O'rinni band qilgach, 10 daqiqa ichida to'lash kerak, aks holda o'rin bo'shab ketadi.",
    "hold": "Tanlangan o'rin 10 daqiqaga band qilinadi. Shu vaqt ichida to'lamasangiz, band avtomatik bekor bo'ladi va o'rinni boshqa odam olishi mumkin.",
    "qr": ("Chipta QR-kodi «Mening chiptalarim» sahifasida. Kirishda kontrolyor QR-kodni skanerlaydi va «Kirishga ruxsat» tugmasini bosadi. "
           "Kirish seansdan 2 soat oldin ochiladi, chipta bir marta ishlaydi."),
    "hall": ("Zal sxemasida o'rinlar yarim oy shaklida joylashgan, o'rtada yo'lak bor. «3D zal» tabida zalni aylantirib ko'rish mumkin, "
             "o'rinni bossangiz tanlanadi. «Shu joydan ko'rish» tugmasi ekran o'sha o'rindan qanday ko'rinishini ko'rsatadi."),
    "about": ("my.ticket — kino, konsert, sport va madaniy tadbirlar chiptalarini onlayn sotadigan sayt. Afishadan seans tanlaysiz, "
              "zal sxemasidan o'zingiz xohlagan o'rinni belgilaysiz (3D ko'rinishda ham), 10 daqiqa ichida to'laysiz va QR-kodli "
              "elektron chiptani olasiz. Kirishda kontrolyor QR-kodni tekshiradi. Sayt o'zbek, rus va ingliz tilida ishlaydi, tungi rejimi ham bor."),
    "lang": "Saytning yuqori qismidagi til tugmalari orqali o'zbek, rus yoki ingliz tilini tanlash mumkin. Yordamchi hozircha faqat o'zbek tilida javob beradi.",
    "theme": "Yuqori o'ng burchakdagi 🌙 / ☀️ tugmasi kunduzgi va tungi rejimni almashtiradi.",
    "contact": "Aloqa: +998 71 000 00 00 (namunaviy raqam), har kuni 09:00 – 22:00.",
    "what": ("Men afisha bo'yicha yordam beraman: bugun, ertaga yoki biror kunga seanslar, film haqida ma'lumot, janr va yosh bo'yicha tanlash, "
             "eng arzon seans, bolalar va o'zbek filmlari, kinoteatrlar, chipta olish va qaytarish qoidalari."),
}


def answer(question):
    """Yordamchining asosiy funksiyasi: savolni tozalaydi va javob qidiradi.
    Topilmasa, imlo xatolarini tuzatib qayta urinadi, so'ng umumiy so'zlar bo'yicha javob beradi."""
    q = norm(question)[:300]
    if not q:
        return reply("Savolingizni yozing, masalan: «Bugun qanday filmlar bor?»")
    result = _answer(q)
    if result is None:
        fixed = correct(q)           # «qaanday» -> «qanday», «bugn» -> «bugun»
        if fixed != q:
            result = _answer(fixed)
    if result is None:
        result = _answer(q, loose=True)   # umumiy so'zlar: «film», «seans», «afisha»
    return result or reply(
        "Savolingizni to'liq tushunmadim. Men afisha, seans, narx va chipta olish bo'yicha javob beraman. Masalan:\n"
        "• «Bugun qanday filmlar bor?»\n• «Amir Temur qachon?»\n• «Bolalar uchun film»\n"
        "• «Eng arzon seans»\n• «Chiptani qanday olaman?»\n• «Sayt haqida ma'lumot bering»")


def _answer(q, loose=False):
    """Savoldagi kalit so'zlarga qarab mos javob funksiyasini tanlaydi (salomlashish, yo'riqnoma,
    sana, film, janr, narx, kinoteatr...). Mos javob bo'lmasa None qaytaradi."""
    if has(q, "rahmat", "raxmat", "sagol"):
        return reply("Marhamat! Yana savol bo'lsa, yozing.")
    if q in ("salom", "assalomu alaykum", "hello", "hi", "salom yordamchi") or q.startswith(("salom ", "assalomu")):
        return reply("Salom! Men my.ticket yordamchisiman. Film, seans, narx yoki chipta olish haqida so'rang.")

    # qoidalar va yo'riqnomalar
    if has(q, "sayt haqida", "loyiha haqida", "my ticket", "myticket", "sayt nima", "nima bu", "bu nima", "sayt tushuntir", "sayt haqid"):
        return reply(HELP["about"])
    if has(q, "kim yaratgan", "kim yasagan", "kim qilgan", "muallif", "kim tomonidan", "kim ishlab"):
        return reply("Loyihani Muhiddinov Sunnatillo (Dasturiy injiniring, 3-kurs) kurs ishi sifatida yaratgan: 20-mavzu, "
                     "kino chiptalarini onlayn sotish tizimi. Sayt Python va Django'da yozilgan.")
    if has(q, "royxatdan", "akkaunt", "account", "login", "parol", "tizimga kir", "ro'yxat"):
        return reply("Chipta olish uchun saytda ro'yxatdan o'tib, tizimga kirish kerak. Bu bir daqiqa oladi.",
                     [{"label": "Ro'yxatdan o'tish", "url": reverse("register")}, {"label": "Kirish", "url": reverse("login")}])
    if has(q, "tilni", "ruscha", "inglizcha", "til almash", "tillar", "qaysi tilda", "english", "russian"):
        return reply(HELP["lang"])
    if has(q, "tungi rejim", "qorongi", "dark", "kunduzgi rejim", "mavzu"):
        return reply(HELP["theme"])
    if has(q, "qaytar", "qaytarish", "bekor qil", "pulni qaytar", "refund"):
        return reply("Chiptani qaytarish qoidalari alohida sahifada yozilgan.", [{"label": "Chiptani qaytarish", "url": reverse("refund")}])
    if has(q, "qr", "kontrolyor", "kirishga", "kirishda", "kirish vaqti", "skaner", "chipta tekshir"):
        return reply(HELP["qr"], [{"label": "Mening chiptalarim", "url": reverse("my_tickets")}])
    if has(q, "10 daqiqa", "band qil", "band bol", "band turadi"):
        return reply(HELP["hold"])
    if has(q, "tolov", "to'lov", "karta", "click", "payme", "pul"):
        return reply(HELP["pay"])
    if has(q, "qanday sotib", "qanday ol", "chipta ol", "xarid", "buyurtma", "sotib ol", "chiptani qanday"):
        return reply(HELP["buy"])
    if has(q, "3d", "zal sxema", "joy tanla", "orin tanla", "ekran", "korinish", "qaysi orin"):
        return reply(HELP["hall"])
    if has(q, "aloqa", "telefon", "raqam", "ish vaqti", "soat nechada"):
        return reply(HELP["contact"])
    if has(q, "nima qila olasan", "nima qilasan", "kimsan", "yordam", "imkoniyat", "nimalar qila",
               "savol", "javob ber", "bera olas", "nimaga javob", "nima haqida", "nimalarni bilasan"):
        return reply(HELP["what"])
    if has(q, "kinoteatr", "manzil", "qayerda", "joylashgan", "filial"):
        return reply_cinemas()

    # film nomi
    movie = find_movie(q)
    if movie:
        return about_movie(movie)

    # tavsiya
    if has(q, "tavsiya", "maslahat", "nima koray", "qaysi film", "eng yaxshi", "mashhur", "eng kop", "ommabop", "nimani koray"):
        return recommend()

    # qisqa/uzun
    if has(q, "eng qisqa", "qisqa film", "qisqa"):
        return by_duration(True)
    if has(q, "eng uzun", "uzun film", "uzun"):
        return by_duration(False)

    # narx
    if has(q, "arzon", "tejamkor"):
        return cheapest()
    if has(q, "narx", "qancha", "necha pul", "necha som", "qimmat"):
        return price_info()

    # toifa
    if has(q, "bola", "multfilm", "oila", "farzand", "kichkina"):
        m = re.search(r"(\d{1,2})\s*(yosh|\+)", q)
        if m:
            return for_age(int(m.group(1)))
        return for_kids()
    m = re.search(r"(\d{1,2})\s*(yosh|\+)", q)
    if m:
        return for_age(int(m.group(1)))
    if has(q, "ozbek", "uzbek"):
        return uzbek()

    # janr
    for word, genre in GENRES.items():
        if word in q:
            d = find_date(q)
            if d:
                return sessions_on(d, lambda s, g=genre: g in norm(s.movie.genre), f"{day_adj(d)} «{genre}» seanslari:")
            return by_genre(genre, genre)
    for word, cat in CATEGORIES.items():
        if word in q:
            sessions = list(upcoming().filter(movie__category=cat).order_by("start_time"))
            picks = first_session_per_movie(sessions, 5)
            if not picks:
                return reply(f"Hozircha «{cat}» turida tadbir yo'q.")
            return reply(f"«{cat}» tadbirlari:\n" + "\n".join(movie_line(s, sessions) for s in picks),
                         [movie_link(s.movie) for s in picks])

    # sana
    d = find_date(q)
    if d or has(q, "hafta oxiri", "dam olish"):
        if d:
            return sessions_on(d)
        today = timezone.localdate()
        sat = today + timedelta(days=(5 - today.weekday()) % 7) if today.weekday() != 6 else today - timedelta(days=1)
        return sessions_on(max(sat, today), title="Dam olish kunidagi seanslar:")
    if loose and has(q, "afisha", "film", "kino", "seans", "nima bor"):
        return sessions_on(timezone.localdate()) if upcoming().filter(
            start_time__date=timezone.localdate()).exists() else recommend()

    return None


def reply_cinemas():
    """Kinoteatrlar haqidagi savol uchun javob."""
    return cinemas()


def vocabulary():
    """Imlo tuzatish uchun lug'at: yordamchi tushunadigan so'zlar va afishadagi film nomlari."""
    words = set(re.findall(r"[a-z]{4,}", " ".join([
        "bugun ertaga indinga qanday filmlar seans seanslar chipta sotib narx arzon qimmat bolalar multfilm "
        "tavsiya maslahat kinoteatr manzil qaytarish tolov ozbek jangari komediya fantastika drama tarixiy "
        "sarguzasht konsert sport hafta shanba yakshanba dushanba seshanba chorshanba payshanba juma haqida "
        "salom rahmat sayt loyiha savol javob afisha qisqa uzun yosh orin zal korinish aloqa telefon"])))
    for m in Movie.objects.filter(is_archived=False):
        words.update(w for w in re.findall(r"\w{4,}", norm(m.title)) if w not in TITLE_STOP)
    return words


def correct(q):
    """Imlo xatolarini tuzatadi: qaanday -> qanday, bugn -> bugun, amri temr -> amir temur."""
    import difflib
    vocab = vocabulary()
    out = []
    for w in q.split():
        if len(w) < 4 or w in vocab:
            out.append(w)
            continue
        dedup = re.sub(r"(.)\1+", r"\1", w)          # qaanday -> qanday
        match = difflib.get_close_matches(dedup, vocab, n=1, cutoff=0.8)
        out.append(match[0] if match else w)
    return " ".join(out)
