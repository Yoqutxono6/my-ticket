import uuid
from django.db import models
from django.utils.translation import gettext_lazy as _
from django.contrib.auth.models import User
from django.utils import timezone


class Cinema(models.Model):
    """Kinoteatr (yoki tadbir o'tadigan joy): nomi, manzili, telefoni va xaritadagi joyi."""
    name = models.CharField("Kinoteatr/Obyekt nomi", max_length=150)
    address = models.CharField("Manzil", max_length=250, blank=True)
    phone = models.CharField("Telefon", max_length=50, blank=True)
    history = models.TextField("Tarixi", blank=True)
    latitude = models.FloatField("Kenglik (masalan: 41.3111)", null=True, blank=True)
    longitude = models.FloatField("Uzunlik (masalan: 69.2797)", null=True, blank=True)
    map_url = models.URLField("Xarita havolasi (Google/Yandex)", blank=True)

    def __str__(self):
        """Admin panel va ro'yxatlarda kinoteatr nomi ko'rinadi."""
        return self.name


class Movie(models.Model):
    """Film yoki tadbir (kino, konsert, sport, madaniy tadbir): nomi, janri, davomiyligi, yosh chegarasi, posteri."""
    CATEGORY_CHOICES = (
        ('kino', _('Kino')),
        ('konsert', _('Konsert')),
        ('sport', _('Sport')),
        ('madaniyat', _('Madaniy tadbir')),
    )
    category = models.CharField("Tadbir turi", max_length=20, choices=CATEGORY_CHOICES, default='kino')
    title = models.CharField("Nomi", max_length=200)
    description = models.TextField("Tavsif", blank=True)
    genre = models.CharField("Janr/Yo'nalish", max_length=100)
    duration = models.PositiveIntegerField("Davomiyligi (daqiqa)")
    age_limit = models.PositiveIntegerField("Yosh chegarasi", default=0)
    poster = models.ImageField("Poster (rasm)", upload_to="posters/", blank=True)
    trailer_url = models.URLField("Treyler havolasi (YouTube)", blank=True)
    soundtrack_title = models.CharField("Saundtrek nomi", max_length=200, blank=True)
    soundtrack_url = models.URLField("Saundtrek havolasi", blank=True)
    is_archived = models.BooleanField("Arxivlangan", default=False)

    def __str__(self):
        """Masalan: "Avatar (Kino)"."""
        return f"{self.title} ({self.get_category_display()})"


class Hall(models.Model):
    """Kinoteatrdagi zal: qatorlar soni va har bir qatordagi o'rinlar soni."""
    cinema = models.ForeignKey(Cinema, on_delete=models.PROTECT, null=True, blank=True)
    name = models.CharField("Zal nomi", max_length=100)
    rows = models.PositiveIntegerField("Qatorlar soni")
    seats_per_row = models.PositiveIntegerField("Qatordagi o'rinlar")

    def __str__(self):
        """Masalan: "Magic cinema – 1-zal"."""
        return f"{self.cinema} – {self.name}" if self.cinema else self.name


class Session(models.Model):
    """Seans: qaysi film qaysi zalda, qachon boshlanadi va chipta narxi."""
    movie = models.ForeignKey(Movie, on_delete=models.PROTECT)
    hall = models.ForeignKey(Hall, on_delete=models.PROTECT)
    start_time = models.DateTimeField("Boshlanish vaqti")
    price = models.PositiveIntegerField("Narxi (so'm)")

    def __str__(self):
        """Masalan: "Avatar (Kino) - 19.12.2026 19:30" (Toshkent vaqti bilan)."""
        return f"{self.movie} - {timezone.localtime(self.start_time):%d.%m.%Y %H:%M}"


class Ticket(models.Model):
    """Chipta: kimga tegishli, qaysi seans, qator va o'rin, to'langanmi, ishlatilganmi.
    code (UUID) QR-kod uchun noyob raqam."""
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    session = models.ForeignKey(Session, on_delete=models.PROTECT)
    row = models.PositiveIntegerField("Qator")
    seat = models.PositiveIntegerField("O'rin")
    price = models.PositiveIntegerField("To'langan narx (so'm)", default=0)
    is_paid = models.BooleanField("To'langan", default=False)
    code = models.UUIDField(default=uuid.uuid4, editable=False, db_index=True)
    is_used = models.BooleanField("Ishlatilgan", default=False)
    used_at = models.DateTimeField("Ishlatilgan vaqti", null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    # Bir seansda bitta o'rin faqat bir marta sotiladi: bu qoida bazaning o'zida turadi.
    class Meta:
        unique_together = ("session", "row", "seat")

    def __str__(self):
        """Masalan: "Avatar ... | 5-qator, 7-o'rin"."""
        return f"{self.session} | {self.row}-qator, {self.seat}-o'rin"


# Do'konlar va mahsulotlar
class Shop(models.Model):
    name = models.CharField("Do'kon nomi", max_length=150)
    description = models.TextField("Tavsif", blank=True)

    def __str__(self):
        """Do'kon nomi."""
        return self.name


class Product(models.Model):
    """Do'kon (bufet) mahsuloti: nomi va narxi."""
    shop = models.ForeignKey(Shop, on_delete=models.CASCADE)
    name = models.CharField("Mahsulot nomi", max_length=150)
    price = models.PositiveIntegerField("Narxi (so'm)")

    def __str__(self):
        """Masalan: "Popkorn (Bufet)"."""
        return f"{self.name} ({self.shop.name})"