from django.contrib import admin
from import_export import fields, resources
from import_export.admin import ImportExportModelAdmin
from import_export.widgets import DateTimeWidget, ForeignKeyWidget

from .models import Cinema, Movie, Hall, Session, Ticket, Shop, Product


# ---------- Excel import/eksport sozlamalari ----------

class BlankTextMixin:
    """Excel'dagi bo'sh kataklarni bo'sh matnga aylantiradi."""
    text_columns = ()

    def before_import_row(self, row, **kwargs):
        """Har bir qatorni import qilishdan oldin bo'sh matn kataklarini "" ga almashtiradi."""
        for col in self.text_columns:
            if row.get(col) is None:
                row[col] = ""

class CinemaResource(BlankTextMixin, resources.ModelResource):
    """Kinoteatrlarni Excel orqali import/eksport qilish: ustunlar o'zbekcha nomlangan."""
    text_columns = ("Manzil", "Telefon", "Tarixi", "Xarita havolasi")

    name = fields.Field(attribute="name", column_name="Nomi")
    address = fields.Field(attribute="address", column_name="Manzil")
    phone = fields.Field(attribute="phone", column_name="Telefon")
    history = fields.Field(attribute="history", column_name="Tarixi")
    latitude = fields.Field(attribute="latitude", column_name="Kenglik")
    longitude = fields.Field(attribute="longitude", column_name="Uzunlik")
    map_url = fields.Field(attribute="map_url", column_name="Xarita havolasi")

    # Shu nomli kinoteatr bazada bo'lsa, yangisi qo'shilmaydi, mavjudi yangilanadi.
    class Meta:
        model = Cinema
        import_id_fields = ("name",)  # shu nomli kinoteatr bo'lsa, yangilanadi
        fields = ("name", "address", "phone", "history", "latitude", "longitude", "map_url")


class MovieResource(BlankTextMixin, resources.ModelResource):
    """Film va tadbirlarni Excel orqali import/eksport qilish."""
    text_columns = ("Tavsif", "Treyler havolasi")

    title = fields.Field(attribute="title", column_name="Nomi")
    category = fields.Field(attribute="category", column_name="Turkum")
    genre = fields.Field(attribute="genre", column_name="Janr")
    duration = fields.Field(attribute="duration", column_name="Davomiyligi (daqiqa)")
    age_limit = fields.Field(attribute="age_limit", column_name="Yosh chegarasi")
    description = fields.Field(attribute="description", column_name="Tavsif")
    trailer_url = fields.Field(attribute="trailer_url", column_name="Treyler havolasi")
    is_archived = fields.Field(attribute="is_archived", column_name="Arxivda")

    # Shu nomli film bazada bo'lsa, mavjudi yangilanadi.
    class Meta:
        model = Movie
        import_id_fields = ("title",)  # shu nomli film bo'lsa, yangilanadi
        fields = ("title", "category", "genre", "duration", "age_limit",
                  "description", "trailer_url", "is_archived")

    def before_import_row(self, row, **kwargs):
        """Excel'dagi "Kino", "Konsert" kabi turkum nomini bazadagi qiymatga
            (kino, konsert...) aylantiradi; "Arxivda" bo'sh bo'lsa 0 qo'yadi."""
        super().before_import_row(row, **kwargs)
        # "Kino", "Madaniy tadbir" kabi yozuvni bazadagi qiymatga aylantiradi
        names = {label.lower(): key for key, label in Movie.CATEGORY_CHOICES}
        value = str(row.get("Turkum") or "kino").strip().lower()
        row["Turkum"] = names.get(value, value)
        if not row.get("Arxivda"):
            row["Arxivda"] = 0


class HallResource(resources.ModelResource):
    """Zallarni Excel orqali import qilish: kinoteatr nomi bo'yicha bog'lanadi."""
    cinema = fields.Field(attribute="cinema", column_name="Kinoteatr",
                          widget=ForeignKeyWidget(Cinema, "name"))
    name = fields.Field(attribute="name", column_name="Zal nomi")
    rows = fields.Field(attribute="rows", column_name="Qatorlar soni")
    seats_per_row = fields.Field(attribute="seats_per_row", column_name="Qatordagi o'rinlar")

    # Kinoteatr + zal nomi bir xil bo'lsa, zal yangilanadi.
    class Meta:
        model = Hall
        import_id_fields = ("cinema", "name")
        fields = ("cinema", "name", "rows", "seats_per_row")


class SessionResource(resources.ModelResource):
    """Seanslarni Excel orqali import qilish: film nomi, kinoteatr, zal, vaqt va narx."""
    movie = fields.Field(attribute="movie", column_name="Film",
                         widget=ForeignKeyWidget(Movie, "title"))
    cinema_name = fields.Field(column_name="Kinoteatr")
    hall_name = fields.Field(column_name="Zal nomi")
    hall = fields.Field(attribute="hall", column_name="hall_id",
                        widget=ForeignKeyWidget(Hall))
    start_time = fields.Field(attribute="start_time", column_name="Boshlanish vaqti",
                              widget=DateTimeWidget(format="%d.%m.%Y %H:%M"))
    price = fields.Field(attribute="price", column_name="Narxi (so'm)")

    # Film + zal + vaqt bir xil bo'lsa, seans takroran qo'shilmaydi.
    class Meta:
        model = Session
        import_id_fields = ("movie", "hall", "start_time")  # takrorlanmaydi
        fields = ("movie", "cinema_name", "hall_name", "hall", "start_time", "price")

    def before_import(self, dataset, **kwargs):
        # Har bir qator uchun kinoteatr va zal nomidan zalni topadi
        """Import boshlanishidan oldin har bir qator uchun kinoteatr va zal nomidan
            zal ID sini topib, hall_id ustuniga yozadi."""
        ids = []
        for row in dataset.dict:
            hall = Hall.objects.filter(
                cinema__name=str(row.get("Kinoteatr") or "").strip(),
                name=str(row.get("Zal nomi") or "").strip(),
            ).first()
            ids.append(hall.pk if hall else None)
        if "hall_id" in dataset.headers:
            del dataset["hall_id"]
        dataset.append_col(ids, header="hall_id")

    def before_import_row(self, row, **kwargs):
        """Zal topilmagan qatorda tushunarli o'zbekcha xato beradi."""
        if not row.get("hall_id"):
            raise ValueError(
                f"Zal topilmadi: {row.get('Kinoteatr')} – {row.get('Zal nomi')}. "
                "Avval kinoteatr va zalni qo'shing."
            )

    def dehydrate_cinema_name(self, obj):
        """Eksportda "Kinoteatr" ustunini to'ldiradi."""
        return obj.hall.cinema.name if obj.hall.cinema else ""

    def dehydrate_hall_name(self, obj):
        """Eksportda "Zal nomi" ustunini to'ldiradi."""
        return obj.hall.name


# ---------- Admin panel ----------

@admin.register(Cinema)
class CinemaAdmin(ImportExportModelAdmin):
    """Admin panel: kinoteatrlar ro'yxati, qidiruv va Excel import/eksport tugmalari."""
    resource_classes = [CinemaResource]
    list_display = ("name", "address", "phone")
    search_fields = ("name", "address")


@admin.register(Movie)
class MovieAdmin(ImportExportModelAdmin):
    """Admin panel: filmlar ro'yxati, turkum va arxiv bo'yicha filtr, Excel import/eksport."""
    resource_classes = [MovieResource]
    list_display = ("title", "category", "genre", "duration", "age_limit", "is_archived")
    list_filter = ("category", "is_archived")
    search_fields = ("title",)


@admin.register(Hall)
class HallAdmin(ImportExportModelAdmin):
    """Admin panel: zallar ro'yxati, kinoteatr bo'yicha filtr, Excel import/eksport."""
    resource_classes = [HallResource]
    list_display = ("name", "cinema", "rows", "seats_per_row")
    list_filter = ("cinema",)


@admin.register(Session)
class SessionAdmin(ImportExportModelAdmin):
    """Admin panel: seanslar ro'yxati, kinoteatr va film bo'yicha filtr, Excel import/eksport."""
    resource_classes = [SessionResource]
    list_display = ("movie", "hall", "start_time", "price")
    list_filter = ("hall__cinema", "movie")
    date_hierarchy = "start_time"


@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    """Admin panel: sotilgan chiptalar, to'langan/ishlatilgan bo'yicha filtr va xaridor bo'yicha qidiruv."""
    list_display = ("session", "row", "seat", "user", "price", "is_paid", "is_used")
    list_filter = ("is_paid", "is_used")
    search_fields = ("user__username",)


admin.site.register(Shop)
admin.site.register(Product)