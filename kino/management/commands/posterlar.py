"""Posteri yo'q filmlar uchun avtomatik poster chizadi.

Ishlatish:
    python manage.py posterlar            # faqat posteri yo'q filmlarga
    python manage.py posterlar --hammasi  # hamma filmlarga qaytadan
"""
import io
import textwrap

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from PIL import Image, ImageDraw, ImageFont

from kino.models import Movie

W, H = 600, 900

# Turkum yorliqlari
LABELS = {"kino": "KINO", "konsert": "KONSERT", "sport": "SPORT", "madaniyat": "MADANIY TADBIR"}

# Har bir film o'z rangini oladi: (yuqori rang, pastki rang)
PALETTES = [
    ((200, 16, 46), (43, 29, 58)),     # qizil
    ((24, 98, 140), (14, 22, 48)),     # ko'k
    ((214, 120, 30), (70, 26, 40)),    # to'q sariq
    ((91, 63, 140), (20, 18, 40)),     # binafsha
    ((46, 125, 79), (16, 40, 30)),     # yashil
    ((190, 50, 120), (40, 20, 60)),    # pushti
]


def font(size, bold=True):
    """Poster uchun shrift: Arial yoki DejaVu, topilmasa standart shrift."""
    names = ["arialbd.ttf", "DejaVuSans-Bold.ttf"] if bold else ["arial.ttf", "DejaVuSans.ttf"]
    for name in names:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def draw_poster(movie):
    """Bitta film uchun rangli poster rasmini chizadi (turkum, nomi, janri va davomiyligi bilan)."""
    top, bottom = PALETTES[(movie.pk or 0) % len(PALETTES)]
    label = LABELS.get(movie.category, "KINO")
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)

    # Yuqoridan pastga rang o'tishi
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(top[i] * (1 - t) + bottom[i] * t) for i in range(3)))

    # Bezak: katta yarim shaffof doiralar
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    ld.ellipse([-200, -150, 420, 470], fill=(255, 255, 255, 28))
    ld.ellipse([300, 520, 800, 1020], fill=(255, 255, 255, 18))
    # Katta "play" uchburchagi (kino belgisi)
    cx, cy, r = W // 2, 250, 120
    ld.ellipse([cx - r - 40, cy - r - 40, cx + r + 40, cy + r + 40], outline=(255, 255, 255, 70), width=5)
    ld.polygon([(cx - 45, cy - 70), (cx - 45, cy + 70), (cx + 80, cy)], fill=(255, 255, 255, 70))
    # Plyonka teshiklari (ikki chetda)
    for yy in range(70, H - 70, 64):
        ld.rounded_rectangle([34, yy, 50, yy + 30], radius=4, fill=(255, 255, 255, 40))
        ld.rounded_rectangle([W - 50, yy, W - 34, yy + 30], radius=4, fill=(255, 255, 255, 40))
    img = Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")
    d = ImageDraw.Draw(img)

    # Ramka
    d.rounded_rectangle([24, 24, W - 24, H - 24], radius=18, outline=(255, 255, 255), width=3)

    # Turkum yorlig'i
    f_label = font(26)
    d.text((80, 64), label, font=f_label, fill=(255, 214, 102))

    # Nomi: ramkaga sig'guncha shrift kichrayadi
    lines = textwrap.wrap(movie.title.upper(), width=12)[:4]
    TX = 80  # matn chap chegarasi (teshiklardan ichkarida)
    size = 64
    while size > 28:
        f_title = font(size)
        if max(d.textlength(line, font=f_title) for line in lines) <= W - 2 * TX:
            break
        size -= 4
    step = int(size * 1.2)
    y = 500 - len(lines) * step // 2
    for line in lines:
        d.text((TX, y), line, font=f_title, fill=(255, 255, 255))
        y += step

    # Janr va davomiylik
    f_info = font(30, bold=False)
    y += 20
    for part in (movie.genre, f"{movie.duration} daqiqa"):
        words, line = part.split(), ""
        for w in words:
            if d.textlength((line + " " + w).strip(), font=f_info) > W - 2 * TX and line:
                d.text((TX, y), line, font=f_info, fill=(235, 225, 240))
                y += 38
                line = w
            else:
                line = (line + " " + w).strip()
        d.text((TX, y), line, font=f_info, fill=(235, 225, 240))
        y += 38

    # Yosh chegarasi
    f_age = font(34)
    d.rounded_rectangle([80, H - 150, 180, H - 90], radius=12, fill=(255, 255, 255))
    d.text((130, H - 120), f"{movie.age_limit}+", font=f_age, fill=top, anchor="mm")

    # Logotip
    f_logo = font(30)
    d.text((W - 80, H - 120), "my.ticket", font=f_logo, fill=(255, 255, 255), anchor="rm")

    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=90)
    return buf.getvalue()


class Command(BaseCommand):
    """`python manage.py posterlar` buyrug'i."""
    help = "Posteri yo'q filmlar uchun avtomatik poster chizadi"

    def add_arguments(self, parser):
        """--hammasi: avtomatik chizilgan posterlarni ham qaytadan chizish."""
        parser.add_argument("--hammasi", action="store_true",
                            help="Posteri bor filmlarni ham qaytadan chizish")

    def handle(self, *args, **options):
        """Posteri yo'q filmlarga poster chizadi. Siz yuklagan haqiqiy posterlarga tegmaydi."""
        movies = Movie.objects.all()
        if not options["hammasi"]:
            movies = movies.filter(poster="")
        count = 0
        for movie in movies:
            # Siz yuklagan haqiqiy posterga tegilmaydi; faqat avtomatik chizilganlar qaytadan chiziladi
            if movie.poster and not movie.poster.name.startswith("posters/poster_"):
                continue
            if movie.poster:
                movie.poster.delete(save=False)
            movie.poster.save(f"poster_{movie.pk}.jpg", ContentFile(draw_poster(movie)), save=True)
            count += 1
            self.stdout.write(f"  + {movie.title}")
        self.stdout.write(self.style.SUCCESS(f"{count} ta poster yaratildi."))
