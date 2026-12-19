# my.ticket — kino va tadbirlarga onlayn chipta sotish tizimi

20-mavzu: "Kino chiptalarini onlayn sotish tizimi" loyiha ishi.

- **Sayt (internetda):** https://myticketuz.pythonanywhere.com
- **Kod (GitHub):** https://github.com/Yoqutxono6/my-ticket

## Imkoniyatlar

- **Afisha:** 14 kunlik sana tasmasi, qidiruv, kinoteatr va turkum (Kino, Konsert, Sport, Madaniy tadbir) bo'yicha filtr; "Bugun", "Dam olish kunlari", "Bolalar uchun" bo'limlari
- **Film sahifasi:** seanslar kunlar bo'yicha, narx oralig'i, kinoteatr manzili va xaritasi, o'xshash tadbirlar
- **Zal:** oddiy sxema va 3D ko'rinish, "shu joydan ko'rish"; o'rin 10 daqiqaga band qilinadi, bir o'rin ikki marta sotilmaydi, bir foydalanuvchi bir vaqtda ko'pi bilan 20 ta o'rin band qiladi
- **To'lov** (test rejimi) va **QR-kodli chipta**
- **Kontrolyor:** QR orqali chiptani tekshirish va bir martalik "Kirishga ruxsat"
- **Ro'yxatdan o'tish va kirish** (parollar shifrlangan holda saqlanadi)
- **Yordamchi chat:** seans, narx, film va chipta olish haqidagi savollarga saytdagi ma'lumotdan javob beradi, imlo xatolarini tuzatadi
- **Uch til:** o'zbek, rus, ingliz (chap menyudagi UZ | RU | EN)
- **Kunduzgi va tungi rejim**, telefonga moslashuvchan dizayn
- **Admin panel:** Excel orqali ommaviy import va eksport; `seanslar` buyrug'i 14 kunlik jadvalni avtomatik tuzadi
- **Ochiq API (JSON):** boshqa dasturlar afisha va seanslarni oladi (pastga qarang)
- **62 ta avtomatik test**

## Texnologiyalar

Python 3.13, Django 6.1, SQLite, Bootstrap 5.3, Three.js (3D zal), qrcode, Pillow, django-import-export.

## Loyiha tuzilmasi

| Papka yoki fayl | Vazifasi |
|---|---|
| `config/` | Loyiha sozlamalari: til, vaqt mintaqasi, baza, URL manzillar |
| `kino/models.py` | Ma'lumotlar jadvallari: kinoteatr, zal, film, seans, chipta, do'kon, mahsulot |
| `kino/views.py` | Sahifalar mantig'i: afisha, band qilish, to'lov, QR, tekshiruv, API |
| `kino/urls.py` | Saytdagi manzillar ro'yxati |
| `kino/assistant.py` | Yordamchi chat: savolni tushunib, bazadan javob yig'adi |
| `kino/forms.py` | Ro'yxatdan o'tish va kirish formalari |
| `kino/admin.py` | Admin panel va Excel import/eksport sozlamalari |
| `kino/middleware.py` | Sayt standart holda o'zbekcha ochilishi |
| `kino/templates/` | HTML shablonlar |
| `kino/management/commands/` | Buyruqlar: `seanslar`, `posterlar` |
| `kino/fixtures/boshlangich.json` | Boshlang'ich ma'lumotlar (kinoteatr, zal, film, seans) |
| `kino/tests.py` | Avtomatik testlar |
| `locale/` | Rus va ingliz tarjimalari |
| `media/posters/` | Film posterlari |

Har bir funksiya va klassda nima qilishi haqida o'zbekcha izoh bor.

## Ishga tushirish (Windows)

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py loaddata boshlangich
python manage.py seanslar
python manage.py createsuperuser
python manage.py runserver
```

Sayt: http://127.0.0.1:8000/ · Admin panel: http://127.0.0.1:8000/admin/

`python manage.py seanslar` keyingi 14 kun uchun seanslar yaratadi. Uni istalgancha qayta ishga tushirish mumkin: mavjud seanslar takrorlanmaydi.

## Ochiq API

Faqat o'qish uchun, kirish talab qilinmaydi. Javob JSON ko'rinishida.

| Manzil | Nima qaytaradi |
|---|---|
| `GET /api/filmlar/` | Afishadagi filmlar: nomi, turkum, janr, davomiylik, yosh chegarasi, eng arzon narx, seanslar soni |
| `GET /api/seanslar/` | Kelgusi seanslar: film, kinoteatr, zal, vaqt, narx, jami va bo'sh o'rinlar |
| `GET /api/seanslar/?film=3&sana=2026-12-20` | Filtr: film ID si va/yoki sana (ikkalasi ham ixtiyoriy) |

Boshqa dasturdan chaqirish (Python):

```python
import requests

data = requests.get("https://myticketuz.pythonanywhere.com/api/seanslar/", params={"sana": "2026-12-20"}).json()
for s in data["seanslar"]:
    print(s["film"], s["boshlanish"], s["narx"], "so'm, bo'sh o'rin:", s["bosh_orin"])
```

Brauzerdagi JavaScript (boshqa saytdan ham ishlaydi):

```js
fetch("https://myticketuz.pythonanywhere.com/api/filmlar/")
  .then(r => r.json())
  .then(d => console.log(d.filmlar));
```

Yordamchi chat ham API orqali ishlaydi: `POST /yordamchi/` ga `{"q": "bugun qanday filmlar bor?"}` yuboriladi, javobda `{"text": ..., "links": [...]}` keladi.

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
| DJANGO_ALLOWED_HOSTS | sayt domeni, masalan myticketuz.pythonanywhere.com |

Statik fayllar: `python manage.py collectstatic`
