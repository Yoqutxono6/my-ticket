"""Mashhur filmlarni qo'shadi va barcha zallar uchun keyingi kunlarga seanslar yaratadi.

Ishlatish:
    python manage.py seanslar              # bugundan boshlab 14 kunlik seanslar
    python manage.py seanslar --kun 21     # 21 kunlik
    python manage.py seanslar --posterlarsiz   # posterlarni avtomatik chizmasdan

Buyruqni har kuni ishga tushirib turish mumkin: u faqat yetishmayotgan seanslarni
qo'shadi, mavjudlarini takrorlamaydi va o'chirmaydi (chiptali seanslarga tegmaydi).

Film ma'lumotlari manbalari: afisha.uz (2026-yil prokat hisoboti, kinorepertuar),
filmlarning davomiyligi — AMC/IMAX/Box Office Mojo kabi ochiq ro'yxatlar.
Yosh chegarasi "taxminiy" deb belgilangan filmlarni admin panelda tekshirib qo'ying.
"""
from datetime import date, datetime, time, timedelta

from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.utils import timezone

from kino.models import Hall, Movie, Session

# (nomi, janr, davomiylik daq., yosh, tavsif, shu sanadan boshlab, yosh chegarasi aniqmi)
FILMS = [
    ("Amir Temur", "Tarixiy, sarguzasht", 120, 16,
     "Amir Temurning hokimiyat tepasiga ko'tarilishi haqidagi tarixiy sarguzasht film "
     "(O'zbekiston, Qozog'iston, AQSh). Temur rolida Kristian Mortensen, rafiqasi O'ljoy "
     "Turkon rolida Yulduz Rajabova. 2026-yilda O'zbekistonda eng ko'p daromad olgan o'zbek filmi.",
     None, True),
    ("O'rgimchak odam: Yangi kun", "Fantastika, jangari", 145, 12,
     "Piter Parker haqidagi hikoya \"Uyga yo'l yo'q\" voqealaridan keyin davom etadi: dunyo uning "
     "O'rgimchak odam ekanini unutgan. Bosh rolda Tom Xolland. 2026-yilda O'zbekistonda "
     "eng ko'p kassa yig'gan film.",
     None, True),
    ("Avatar: Fire and Ash", "Fantastika, sarguzasht", 197, 12,
     "Jeyms Kemeronning Pandora olamidagi uchinchi filmi. Jeyk Salli oilasi \"kul xalqi\" deb "
     "ataluvchi yangi na'vi qabilasi bilan to'qnashadi.",
     None, False),
    ("The Odyssey", "Epik sarguzasht", 172, 12,
     "Kristofer Nolanning Gomerning \"Odisseya\" dostoni asosidagi keng ko'lamli filmi. "
     "Odissey rolida Mett Deymon.",
     None, False),
    ("Toy Story 5", "Multfilm, oilaviy", 102, 6,
     "Pixar multfilmining beshinchi qismi: o'yinchoqlar endi zamonaviy elektronika bilan "
     "to'qnash keladi.",
     None, False),
    ("Zootopia 2", "Multfilm, komediya", 107, 6,
     "Zootopiya politsiyachilari — quyon Judi va tulki Nik — yangi sirli ish ustida. Oilaviy multfilm.",
     None, True),
    ("Samarqand amiri (Yalangtush Bahodir)", "Tarixiy, drama", 143, 12,
     "XVII asr Samarqand sarkardasi va hukmdori Yalangtush Bahodirning hikoyasi. Uning rahbarligida "
     "Samarqand qiyofasi o'zgargan va mashhur Registon maydoni qurilishi boshlangan.",
     None, False),
    ("Dune: Part Three", "Fantastika, drama", 150, 12,
     "Deni Vilnyovning \"Dyuna\" trilogiyasining yakuniy qismi. Jahon kinoteatrlarida 18-dekabrdan.",
     date(2026, 12, 18), False),
]

OPEN_AT = time(10, 0)        # birinchi seans
LAST_START = time(22, 30)    # eng oxirgi boshlanish
BREAK = timedelta(minutes=25)  # seanslar orasidagi tanaffus (tozalash, reklama)


def ceil5(dt):
    """Vaqtni keyingi 5 daqiqaga yuqoriga yaxlitlaydi (19:43 -> 19:45, 19:45:30 -> 19:50).

    Soniyalar ham hisobga olinadi: aks holda 19:45:30 -> 19:45:00 bo'lib, vaqt orqaga
    ketardi va fill_day() siklining cheksiz aylanishiga olib kelardi.
    """
    rounded = dt.replace(second=0, microsecond=0)
    if rounded < dt:                      # soniyasi bor bo'lsa, keyingi daqiqaga o'tamiz
        rounded += timedelta(minutes=1)
    return rounded + timedelta(minutes=(-rounded.minute) % 5)


def price_for(start):
    """Seans narxi: ertalab arzonroq, kechqurun qimmatroq; dam olish kunlari +10 000 so'm."""
    local = timezone.localtime(start)
    if local.hour < 12:
        base = 35000
    elif local.hour < 17:
        base = 45000
    else:
        base = 60000
    if local.weekday() >= 5:      # shanba va yakshanba
        base += 10000
    return base


class Command(BaseCommand):
    """`python manage.py seanslar` buyrug'i."""
    help = "Mashhur filmlarni qo'shadi va barcha zallar uchun seanslar yaratadi"

    def add_arguments(self, parser):
        """Buyruq parametrlari: --kun (necha kunlik) va --posterlarsiz."""
        parser.add_argument("--kun", type=int, default=14, help="Necha kunlik seans (standart: 14)")
        parser.add_argument("--posterlarsiz", action="store_true",
                            help="Posteri yo'q filmlarga avtomatik poster chizmaslik")

    def handle(self, *args, **opts):
        """Buyruqning asosiy qismi: filmlarni qo'shadi va har bir zal uchun har kunga seanslar yaratadi."""
        days = max(1, opts["kun"])
        movies = self.ensure_movies()
        halls = list(Hall.objects.select_related("cinema").order_by("pk"))
        if not halls:
            self.stdout.write(self.style.WARNING("Zal topilmadi: avval admin panelda kinoteatr va zal qo'shing."))
            return

        tz = timezone.get_current_timezone()
        now = timezone.now()
        today = timezone.localdate()
        created = 0
        for hall in halls:
            for d in range(days):
                created += self.fill_day(hall, today + timedelta(days=d), movies, tz, now)

        if not opts["posterlarsiz"]:
            call_command("posterlar", verbosity=0)
        self.stdout.write(self.style.SUCCESS(
            f"Tayyor: {created} ta yangi seans qo'shildi ({len(halls)} ta zal, {days} kun)."))

    # ---- filmlar ----
    def ensure_movies(self):
        result = []
        for title, genre, duration, age, desc, release, _sure in FILMS:
            movie, _ = Movie.objects.get_or_create(
                title=title,
                defaults=dict(category="kino", genre=genre, duration=duration,
                              age_limit=age, description=desc),
            )
            result.append((movie, release))
        return result

    # ---- bitta zal, bitta kun ----
    def fill_day(self, hall, day, movies, tz, now):
        available = [m for m, release in movies if release is None or release <= day]
        if not available:
            return 0

        existing = list(Session.objects.filter(
            hall=hall, start_time__gte=timezone.make_aware(datetime.combine(day - timedelta(days=1), time(0, 0)), tz),
            start_time__lt=timezone.make_aware(datetime.combine(day + timedelta(days=1), time(0, 0)), tz),
        ).select_related("movie"))
        busy = [(s.start_time, s.start_time + timedelta(minutes=s.movie.duration)) for s in existing]

        offset = (hall.pk * 3 + day.toordinal()) % len(available)
        cursor = timezone.make_aware(datetime.combine(day, OPEN_AT), tz)
        last = timezone.make_aware(datetime.combine(day, LAST_START), tz)
        created = 0
        k = 0
        while cursor <= last and k < 500:       # k < 500: har ehtimolga qarshi himoya
            movie = available[(offset + k) % len(available)]
            k += 1
            start, end = cursor, cursor + timedelta(minutes=movie.duration)
            clash = next(((b0, b1) for b0, b1 in busy if start < b1 + BREAK and b0 < end + BREAK), None)
            if clash:                                  # band vaqt: undan keyin boshlaymiz
                cursor = ceil5(max(cursor, clash[1] + BREAK)) if clash[1] + BREAK > cursor else cursor + BREAK
                continue
            if start > now + timedelta(minutes=30):    # o'tib ketgan vaqtga seans qo'ymaymiz
                Session.objects.create(movie=movie, hall=hall, start_time=start, price=price_for(start))
                busy.append((start, end))
                created += 1
            cursor = ceil5(end + BREAK)
        return created
