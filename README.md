# my.ticket — kino va tadbirlarga onlayn chipta sotish tizimi

20-mavzu: "Kino chiptalarini onlayn sotish tizimi" loyiha ishi.

## Imkoniyatlar

- Afisha: qidiruv, kinoteatr va turkum (Kino, Konsert, Sport, Madaniy tadbir) bo'yicha filtr
- Film sahifasi: seanslar, o'tgan seanslar arxivi
- Kinoteatrlar sahifasi
- Zal sxemasi: o'rin tanlash, 10 daqiqaga band qilish, bir o'rin ikki marta sotilmaydi
- To'lov (test rejimi) va QR-kodli chipta
- Kontrolyor: QR orqali chiptani tekshirish va bir martalik "Kirishga ruxsat"
- Ro'yxatdan o'tish va kirish (xabarlar o'zbekcha)
- Admin panel: Excel orqali ommaviy import va eksport
- Kunduzgi va tungi rejim
- 14 ta avtomatik test

## Texnologiyalar

Python 3.13, Django 6.1, SQLite, Bootstrap 5, qrcode, django-import-export.

## Ishga tushirish

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py loaddata boshlangich
python manage.py createsuperuser
python manage.py runserver
```

Sayt: http://127.0.0.1:8000/ · Admin panel: http://127.0.0.1:8000/admin/

## Testlar

```
python manage.py test kino
```

## Kontrolyor qo'shish

Admin panel → Groups → "Kontrolyor" nomli guruh yarating → foydalanuvchini shu guruhga qo'shing.
Kontrolyor QR-kod ochgan sahifada "Kirishga ruxsat" tugmasini bosadi. Kirish seansdan 2 soat oldin ochiladi va seans tugaguncha amal qiladi.

## Serverga joylash uchun muhit o'zgaruvchilari

| O'zgaruvchi | Qiymat |
|---|---|
| DJANGO_SECRET_KEY | uzun tasodifiy kalit |
| DJANGO_DEBUG | 0 |
| DJANGO_ALLOWED_HOSTS | sayt domeni, masalan myticket.uz |

Statik fayllar: `python manage.py collectstatic`
