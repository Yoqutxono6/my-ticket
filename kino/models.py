import uuid
from django.db import models
from django.contrib.auth.models import User

class Cinema(models.Model):
    name = models.CharField("Kinoteatr/Obyekt nomi", max_length=150)
    address = models.CharField("Manzil", max_length=250, blank=True)
    phone = models.CharField("Telefon", max_length=50, blank=True)

    def __str__(self):
        return self.name

class Movie(models.Model):
    CATEGORY_CHOICES = (
        ('kino', 'Kino'),
        ('konsert', 'Konsert'),
        ('sport', 'Sport'),
        ('madaniyat', 'Madaniy tadbir'),
    )
    category = models.CharField("Tadbir turi", max_length=20, choices=CATEGORY_CHOICES, default='kino')
    title = models.CharField("Nomi", max_length=200)
    description = models.TextField("Tavsif", blank=True)
    genre = models.CharField("Janr/Yo'nalish", max_length=100)
    duration = models.PositiveIntegerField("Davomiyligi (daqiqa)")
    age_limit = models.PositiveIntegerField("Yosh chegarasi", default=0)
    is_archived = models.BooleanField("Arxivlangan", default=0)
    def __str__(self):
        return f"{self.title} ({self.get_category_display()})"

class Hall(models.Model):
    cinema = models.ForeignKey(Cinema, on_delete=models.CASCADE, null=True, blank=True)
    name = models.CharField("Zal nomi", max_length=100)
    rows = models.PositiveIntegerField("Qatorlar soni")
    seats_per_row = models.PositiveIntegerField("Qatordagi o'rinlar")

    def __str__(self):
        return f"{self.cinema} – {self.name}" if self.cinema else self.name

class Session(models.Model):
    movie = models.ForeignKey(Movie, on_delete=models.CASCADE)
    hall = models.ForeignKey(Hall, on_delete=models.CASCADE)
    start_time = models.DateTimeField("Boshlanish vaqti")
    price = models.PositiveIntegerField("Narxi (so'm)")

    def __str__(self):
        return f"{self.movie} - {self.start_time:%d.%m.%Y %H:%M}"

class Ticket(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    session = models.ForeignKey(Session, on_delete=models.CASCADE)
    row = models.PositiveIntegerField("Qator")
    seat = models.PositiveIntegerField("O'rin")
    is_paid = models.BooleanField("To'langan", default=False)
    code = models.UUIDField(default=uuid.uuid4, editable=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("session", "row", "seat")

    def __str__(self):
        return f"{self.session} | {self.row}-qator, {self.seat}-o'rin"

# Yangi: Do'konlar va Mahsulotlar modeli
class Shop(models.Model):
    name = models.CharField("Do'kon nomi", max_length=150)
    description = models.TextField("Tavsif", blank=True)

    def __str__(self):
        return self.name

class Product(models.Model):
    shop = models.ForeignKey(Shop, on_delete=models.CASCADE)
    name = models.CharField("Mahsulot nomi", max_length=150)
    price = models.PositiveIntegerField("Narxi (so'm)")

    def __str__(self):
        return f"{self.name} ({self.shop.name})"