from datetime import timedelta

from django.contrib.auth.models import Group, User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Cinema, Hall, Movie, Session, Ticket
from .views import HOLD_MINUTES, MAX_SEATS


class KinoTestBase(TestCase):
    """Har bir test uchun toza baza: kinoteatr, zal, film, seans va mijoz."""

    def setUp(self):
        cinema = Cinema.objects.create(name="Test kinoteatr")
        self.hall = Hall.objects.create(cinema=cinema, name="1-zal", rows=5, seats_per_row=8)
        self.movie = Movie.objects.create(title="Test film", genre="Drama", duration=100)
        self.session = Session.objects.create(
            movie=self.movie, hall=self.hall,
            start_time=timezone.now() + timedelta(hours=1), price=40000,
        )
        self.user = User.objects.create_user("mijoz", password="Kino2026!x")
        self.client.force_login(self.user)

    def buy(self, *seats):
        return self.client.post(reverse("session_seats", args=[self.session.pk]),
                                {"seats": list(seats)})


class SeatTests(KinoTestBase):
    def test_bir_orin_ikki_marta_sotilmaydi(self):
        self.buy("2-3")
        other = User.objects.create_user("boshqa", password="Kino2026!x")
        self.client.force_login(other)
        self.buy("2-3")
        self.assertEqual(Ticket.objects.filter(session=self.session, row=2, seat=3).count(), 1)

    def test_zalda_yoq_orin_rad_etiladi(self):
        self.buy("99-1", "abc", "0-5")
        self.assertEqual(Ticket.objects.count(), 0)

    def test_chiptaga_narx_yoziladi(self):
        self.buy("1-1")
        self.assertEqual(Ticket.objects.get().price, 40000)

    def test_otgan_seansga_chipta_sotilmaydi(self):
        self.session.start_time = timezone.now() - timedelta(hours=1)
        self.session.save()
        self.buy("1-1")
        self.assertEqual(Ticket.objects.count(), 0)


class PaymentTests(KinoTestBase):
    def test_tolovdan_keyin_chipta_tolangan(self):
        self.buy("1-1")
        self.client.post(reverse("payment"))
        self.assertTrue(Ticket.objects.get().is_paid)

    def test_vaqti_tugagan_band_bekor_qilinadi(self):
        self.buy("1-1")
        Ticket.objects.update(created_at=timezone.now() - timedelta(minutes=HOLD_MINUTES + 1))
        self.client.get(reverse("payment"))
        self.assertEqual(Ticket.objects.count(), 0)


class VerifyTests(KinoTestBase):
    def setUp(self):
        super().setUp()
        self.buy("1-1")
        self.client.post(reverse("payment"))
        self.ticket = Ticket.objects.get()
        self.url = reverse("verify_ticket", args=[self.ticket.code])

    def login_controller(self):
        controller = User.objects.create_user("kontrolyor", password="Kino2026!x")
        controller.groups.add(Group.objects.create(name="Kontrolyor"))
        self.client.force_login(controller)

    def test_mijoz_tekshirish_sahifasini_ocholmaydi(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)

    def test_kontrolyor_chiptani_ishlatadi(self):
        self.login_controller()
        self.client.post(self.url)
        self.ticket.refresh_from_db()
        self.assertTrue(self.ticket.is_used)

    def test_ishlatilgan_chipta_qayta_otmaydi(self):
        self.login_controller()
        self.client.post(self.url)
        first_time = Ticket.objects.get().used_at
        self.client.post(self.url)
        self.assertEqual(Ticket.objects.get().used_at, first_time)

    def test_yarim_tundan_keyingi_seansga_kechqurun_kiradi(self):
        # 23:50 da kelgan tomoshabin 00:20 dagi seansga kira olishi kerak
        self.session.start_time = timezone.now() + timedelta(minutes=30)
        self.session.save()
        self.login_controller()
        self.client.post(self.url)
        self.ticket.refresh_from_db()
        self.assertTrue(self.ticket.is_used)

    def test_juda_erta_kelgan_chipta_otmaydi(self):
        self.session.start_time = timezone.now() + timedelta(days=2)
        self.session.save()
        self.login_controller()
        self.client.post(self.url)
        self.ticket.refresh_from_db()
        self.assertFalse(self.ticket.is_used)


    def test_tugagan_seans_chiptasi_otmaydi(self):
        self.login_controller()
        self.session.start_time = timezone.now() - timedelta(hours=3)
        self.session.save()
        self.client.post(self.url)
        self.ticket.refresh_from_db()
        self.assertFalse(self.ticket.is_used)


class RegisterTests(TestCase):
    def test_oddiy_parol_ozbekcha_xato_beradi(self):
        response = self.client.post(reverse("register"), {
            "username": "yangi", "password1": "12345678", "password2": "12345678",
        })
        self.assertContains(response, "juda oddiy")
        self.assertFalse(User.objects.filter(username="yangi").exists())

    def test_royxatdan_otgach_avtomatik_kiradi(self):
        response = self.client.post(reverse("register"), {
            "username": "yangi", "password1": "Kino2026!x", "password2": "Kino2026!x",
        }, follow=True)
        self.assertTrue(response.context["user"].is_authenticated)


class AfishaTests(KinoTestBase):
    def test_kartochkada_eng_arzon_narx(self):
        Session.objects.create(movie=self.movie, hall=self.hall,
                               start_time=timezone.now() + timedelta(days=1), price=30000)
        response = self.client.get(reverse("movie_list"))
        self.assertContains(response, "30 000 so'm dan")

    def test_sana_boyicha_filtr(self):
        other = Movie.objects.create(title="Boshqa kun filmi", genre="Drama", duration=90)
        Session.objects.create(movie=other, hall=self.hall,
                               start_time=timezone.now() + timedelta(days=5), price=20000)
        sana = timezone.localdate(timezone.now() + timedelta(days=5)).isoformat()
        response = self.client.get(reverse("movie_list"), {"sana": sana})
        self.assertContains(response, "Boshqa kun filmi")
        self.assertNotContains(response, "Test film")

    def test_notogri_sana_xato_bermaydi(self):
        response = self.client.get(reverse("movie_list"), {"sana": "xato"})
        self.assertEqual(response.status_code, 200)

    def test_toliq_sotilgan_seans_belgisi(self):
        for row in range(1, self.hall.rows + 1):
            for seat in range(1, self.hall.seats_per_row + 1):
                Ticket.objects.create(user=self.user, session=self.session, row=row, seat=seat,
                                      price=40000, is_paid=True)
        response = self.client.get(reverse("movie_list"))
        self.assertContains(response, "Chiptalar tugagan")


class EventPageTests(KinoTestBase):
    def test_narx_oraligi_va_seanslar_soni(self):
        Session.objects.create(movie=self.movie, hall=self.hall,
                               start_time=timezone.now() + timedelta(days=1), price=60000)
        response = self.client.get(reverse("movie_detail", args=[self.movie.pk]))
        self.assertContains(response, "2 ta seans")
        self.assertContains(response, "40 000 – 60 000 so'm")

    def test_joy_bloki_va_xarita(self):
        cinema = self.hall.cinema
        cinema.address = "Toshkent, Chilonzor"
        cinema.latitude, cinema.longitude = 41.28, 69.20
        cinema.save()
        response = self.client.get(reverse("movie_detail", args=[self.movie.pk]))
        self.assertContains(response, "Toshkent, Chilonzor")
        self.assertContains(response, "google.com/maps/search/?api=1&amp;query=41.28,69.2")

    def test_oxshash_tadbirlar(self):
        other = Movie.objects.create(title="Ikkinchi drama", genre="Drama", duration=90)
        Session.objects.create(movie=other, hall=self.hall,
                               start_time=timezone.now() + timedelta(days=2), price=30000)
        response = self.client.get(reverse("movie_detail", args=[self.movie.pk]))
        self.assertContains(response, "O'xshash tadbirlar")
        self.assertContains(response, "Ikkinchi drama")


class InfoPagesTests(TestCase):
    def test_savollar_va_qaytarish_sahifalari(self):
        for name in ("faq", "refund"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200)

    def test_footer_hamma_sahifada(self):
        response = self.client.get(reverse("movie_list"))
        self.assertContains(response, "Chiptani qaytarish qoidalari")
        self.assertContains(response, "o'quv loyihasi")


class HomeSectionsTests(KinoTestBase):
    """Bosh sahifa bo'limlari: Bugun, Dam olish kunlari, Bolalar uchun."""

    def section(self, response, title):
        for s in response.context["sections"]:
            if s["title"] == title:
                return [m.title for m in s["movies"]]
        return None

    def test_dam_olish_kunlari_sanasi(self):
        from datetime import date
        from .views import weekend_dates
        self.assertEqual(weekend_dates(date(2026, 12, 9)), (date(2026, 12, 12), date(2026, 12, 13)))  # chorshanba
        self.assertEqual(weekend_dates(date(2026, 12, 12)), (date(2026, 12, 12), date(2026, 12, 13)))  # shanba
        self.assertEqual(weekend_dates(date(2026, 12, 13)), (date(2026, 12, 12), date(2026, 12, 13)))  # yakshanba

    def test_bugun_bolimi(self):
        film = Movie.objects.create(title="Bugungi film", genre="Drama", duration=90)
        Session.objects.create(movie=film, hall=self.hall,
                               start_time=timezone.now() + timedelta(minutes=2), price=25000)
        response = self.client.get(reverse("movie_list"))
        self.assertIn("Bugungi film", self.section(response, "Bugun"))

    def test_bolalar_uchun_bolimi(self):
        mult = Movie.objects.create(title="Ayiqcha", genre="Multfilm", duration=80)
        Session.objects.create(movie=mult, hall=self.hall,
                               start_time=timezone.now() + timedelta(days=2), price=20000)
        response = self.client.get(reverse("movie_list"))
        bolalar = self.section(response, "Bolalar uchun")
        self.assertIn("Ayiqcha", bolalar)
        self.assertNotIn("Test film", bolalar)  # Drama, yosh chegarasi 0

    def test_filtr_tanlansa_bolimlar_yoq(self):
        response = self.client.get(reverse("movie_list"), {"q": "Test"})
        self.assertEqual(response.context["sections"], [])
        self.assertNotContains(response, "Barcha tadbirlar</h4>")


class LanguageTests(KinoTestBase):
    """Til almashtirish: UZ / RU / EN."""

    def switch(self, lang):
        return self.client.post(reverse("set_language"), {"language": lang, "next": "/"})

    def test_standart_til_ozbekcha(self):
        response = self.client.get(reverse("movie_list"))
        self.assertContains(response, "Bugun qayerga boramiz?")
        self.assertContains(response, 'lang="uz"')

    def test_ruschaga_otish(self):
        self.switch("ru")
        response = self.client.get(reverse("movie_list"))
        self.assertContains(response, "Куда пойдём сегодня?")
        self.assertContains(response, "от 40")  # narx: "от 40 000 сум"
        self.assertContains(response, 'lang="ru"')

    def test_inglizchaga_otish(self):
        self.switch("en")
        response = self.client.get(reverse("movie_detail", args=[self.movie.pk]))
        self.assertContains(response, "Buy tickets")
        self.assertContains(response, "Showtimes")

    def test_xabarlar_ham_tarjima_qilinadi(self):
        self.switch("en")
        self.buy("1-1")
        response = self.client.get(reverse("payment"))
        self.assertContains(response, "seat(s) held for")


class LoginLanguageTests(TestCase):
    """Kirish xatosi va standart til."""

    def test_brauzer_tili_hisobga_olinmaydi(self):
        response = self.client.get(reverse("movie_list"), HTTP_ACCEPT_LANGUAGE="en-US,en;q=0.9")
        self.assertContains(response, 'lang="uz"')

    def test_kirish_xatosi_ozbekcha(self):
        response = self.client.post(reverse("login"), {"username": "yoq", "password": "xato"},
                                    HTTP_ACCEPT_LANGUAGE="en-US,en;q=0.9")
        self.assertContains(response, "Foydalanuvchi nomi yoki parol noto")

    def test_kirish_xatosi_ruscha(self):
        self.client.post(reverse("set_language"), {"language": "ru", "next": "/"})
        response = self.client.post(reverse("login"), {"username": "yoq", "password": "xato"})
        self.assertContains(response, "Неверное имя пользователя или пароль")

    def test_togri_parol_bilan_kirish(self):
        User.objects.create_user("ali", password="Kino2026!x")
        response = self.client.post(reverse("login"), {"username": "ali", "password": "Kino2026!x"})
        self.assertRedirects(response, reverse("movie_list"))


class SeanslarBuyrugiTests(KinoTestBase):
    """`python manage.py seanslar` buyrug'i seanslarni to'g'ri va takrorlamasdan yaratadi."""

    def run_cmd(self, days=3):
        from django.core.management import call_command
        call_command("seanslar", "--kun", str(days), "--posterlarsiz", verbosity=0)

    def test_seanslar_yaratiladi_va_filmlar_qoshiladi(self):
        before = Session.objects.count()
        self.run_cmd()
        self.assertGreater(Session.objects.count(), before + 5)
        self.assertTrue(Movie.objects.filter(title="Amir Temur").exists())

    def test_qayta_ishga_tushirsa_dublikat_bolmaydi(self):
        self.run_cmd()
        first = Session.objects.count()
        self.run_cmd()
        self.assertEqual(Session.objects.count(), first)

    def test_bitta_zalda_seanslar_ustma_ust_tushmaydi(self):
        self.run_cmd(5)
        items = list(Session.objects.filter(hall=self.hall).select_related("movie").order_by("start_time"))
        for a, b in zip(items, items[1:]):
            self.assertLessEqual(a.start_time + timedelta(minutes=a.movie.duration), b.start_time)

    def test_otib_ketgan_vaqtga_seans_qoyilmaydi(self):
        self.run_cmd()
        new = Session.objects.exclude(pk=self.session.pk)
        self.assertFalse(new.filter(start_time__lt=timezone.now()).exists())

    def test_prokatga_chiqmagan_film_oldin_qoyilmaydi(self):
        from datetime import date
        self.run_cmd(30)
        early = Session.objects.filter(movie__title="Dune: Part Three")
        for s in early:
            self.assertGreaterEqual(timezone.localtime(s.start_time).date(), date(2026, 12, 18))


class YordamchiTests(KinoTestBase):
    """Yordamchi chati: javoblar bazadagi ma'lumotga mos bo'lishi kerak."""

    def ask(self, text):
        import json
        resp = self.client.post(reverse("assistant"), data=json.dumps({"q": text}),
                                content_type="application/json")
        self.assertEqual(resp.status_code, 200)
        return resp.json()

    def test_film_nomi_boyicha_seanslar(self):
        data = self.ask(f"{self.movie.title} qachon?")
        self.assertIn(self.movie.title, data["text"])
        self.assertTrue(any(f"/seans/{self.session.pk}/" in l["url"] for l in data["links"]))

    def test_tushunarsiz_savolga_taklif_beradi(self):
        data = self.ask("qwertyuiop")
        self.assertIn("tushunmadim", data["text"])

    def test_chipta_olish_yoriqnomasi(self):
        self.assertIn("10 daqiqa", self.ask("Chiptani qanday sotib olaman?")["text"])

    def test_bosh_yoki_notogri_savol_xato_bermaydi(self):
        self.assertEqual(self.ask("")["links"], [])
        resp = self.client.post(reverse("assistant"), data="bu json emas", content_type="application/json")
        self.assertEqual(resp.status_code, 200)

    def test_faqat_post_qabul_qilinadi(self):
        self.assertEqual(self.client.get(reverse("assistant")).status_code, 405)

    def test_sahifada_chat_tugmasi_bor(self):
        self.assertContains(self.client.get(reverse("movie_list")), "as-fab")


class YordamchiImloTests(YordamchiTests):
    def test_sayt_haqida(self):
        self.assertIn("my.ticket", self.ask("Sayt haqida ma'lumot beraolasanmi")["text"])

    def test_imlo_xatosi_bilan_ham_tushunadi(self):
        self.assertIn("afisha", self.ask("Qaanday savollarga javob beraolasan")["text"])
        self.assertIn(self.movie.title, self.ask(self.movie.title.lower()[:-1] + " qachon").get("text", ""))

    def test_umumiy_gap_va_muallif(self):
        self.assertIn("Sunnatillo", self.ask("kim yaratgan")["text"])
        self.assertNotIn("tavsiya", self.ask("ob-havo qanday")["text"])


class OrinLimitiTests(KinoTestBase):
    @staticmethod
    def places(count, start=0):
        every = [f"{r}-{n}" for r in range(1, 6) for n in range(1, 9)]
        return every[start:start + count]

    def book(self, seats):
        return self.client.post(reverse("session_seats", args=[self.session.pk]), {"seats": seats})

    def test_limitdan_oshmasa_band_qilinadi(self):
        self.book(self.places(MAX_SEATS))
        self.assertEqual(Ticket.objects.count(), MAX_SEATS)

    def test_limitdan_oshsa_hech_narsa_band_qilinmaydi(self):
        self.book(self.places(MAX_SEATS + 1))
        self.assertEqual(Ticket.objects.count(), 0)

    def test_oldingi_band_ham_hisobga_olinadi(self):
        self.book(self.places(MAX_SEATS - 1))
        self.book(self.places(2, start=MAX_SEATS))
        self.assertEqual(Ticket.objects.count(), MAX_SEATS - 1)


class Ceil5Tests(TestCase):
    """ceil5(): vaqt doim oldinga yaxlitlanadi (seanslar buyrug'i qotib qolmasligi uchun)."""

    def test_soniyali_vaqt_oldinga_yaxlitlanadi(self):
        from datetime import datetime
        from kino.management.commands.seanslar import ceil5
        self.assertEqual(ceil5(datetime(2026, 12, 19, 16, 45, 30)), datetime(2026, 12, 19, 16, 50))
        self.assertEqual(ceil5(datetime(2026, 12, 19, 16, 43)), datetime(2026, 12, 19, 16, 45))
        self.assertEqual(ceil5(datetime(2026, 12, 19, 16, 45)), datetime(2026, 12, 19, 16, 45))


class ApiTests(KinoTestBase):
    """Ochiq API: /api/filmlar/ va /api/seanslar/ JSON qaytaradi."""

    def test_filmlar_json(self):
        response = self.client.get(reverse("api_movies"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Access-Control-Allow-Origin"], "*")
        data = response.json()
        titles = [f["nomi"] for f in data["filmlar"]]
        self.assertIn(self.movie.title, titles)

    def test_seanslar_va_bosh_orinlar(self):
        Ticket.objects.create(user=self.user, session=self.session, row=1, seat=1, price=1, is_paid=True)
        data = self.client.get(reverse("api_sessions"), {"film": self.movie.pk}).json()
        item = next(s for s in data["seanslar"] if s["id"] == self.session.pk)
        self.assertEqual(item["bosh_orin"], item["jami_orin"] - 1)

    def test_notogri_parametr_400(self):
        self.assertEqual(self.client.get(reverse("api_sessions"), {"sana": "kecha"}).status_code, 400)
        self.assertEqual(self.client.get(reverse("api_sessions"), {"film": "abc"}).status_code, 400)
