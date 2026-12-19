from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.utils.translation import get_language, gettext_lazy as _

# Django'ning inglizcha xabarlari -> o'zbekcha
UZ_MESSAGES = {
    "A user with that username already exists.":
        "Bu nom band. Boshqa nom tanlang yoki Kirish sahifasidan kiring.",
    "The two password fields didn’t match.":
        "Ikkala parol bir xil emas.",
    "This password is too common.":
        "Bu parol juda oddiy (masalan, 12345678 yoki qwerty). Murakkabroq parol tanlang.",
    "This password is entirely numeric.":
        "Parol faqat raqamlardan iborat bo'lmasligi kerak. Harf qo'shing.",
    "This field is required.":
        "Bu maydonni to'ldiring.",
}


def to_uzbek(message):
    """Django'ning inglizcha xato xabarini o'zbekchaga o'giradi (UZ_MESSAGES lug'ati bo'yicha)."""
    if message in UZ_MESSAGES:
        return UZ_MESSAGES[message]
    if message.startswith("This password is too short"):
        return "Parol juda qisqa: kamida 8 ta belgi bo'lishi kerak."
    if message.startswith("The password is too similar"):
        return "Parol foydalanuvchi nomiga juda o'xshash."
    if message.startswith("Enter a valid username"):
        return "Nomda faqat harf, raqam va @ . + - _ belgilari bo'lishi mumkin."
    return message


class RegisterForm(UserCreationForm):
    """Ro'yxatdan o'tish formasi: yozuvlar va xatolar o'zbekcha."""

    def __init__(self, *args, **kwargs):
        """Maydon nomlari va yordamchi matnlarni tanlangan tilga o'rnatadi."""
        super().__init__(*args, **kwargs)
        self.fields["username"].label = _("Foydalanuvchi nomi")
        self.fields["username"].help_text = _("Harf va raqamlar, 150 belgigacha. Masalan: ali_2006")
        self.fields["password1"].label = _("Parol")
        self.fields["password1"].help_text = _(
            "Kamida 8 ta belgi, faqat raqamdan iborat bo'lmasin, "
            "juda oddiy bo'lmasin va nomingizga o'xshamasin."
        )
        self.fields["password2"].label = _("Parolni takrorlang")
        self.fields["password2"].help_text = _("Xuddi shu parolni yana bir marta yozing.")

    def full_clean(self):
        """Formani tekshiradi; sayt o'zbek tilida bo'lsa xato xabarlarini o'zbekchaga o'giradi."""
        super().full_clean()
        if not (get_language() or "uz").startswith("uz"):
            return  # rus va ingliz tilida Django'ning o'z tarjimalari ishlatiladi
        for field, errors in self.errors.items():
            errors[:] = [to_uzbek(e) for e in errors]


class LoginForm(AuthenticationForm):
    """Kirish formasi: yozuvlar va xato xabari tanlangan tilda."""
    error_messages = {
        "invalid_login": _("Foydalanuvchi nomi yoki parol noto'g'ri. Katta-kichik harflarga e'tibor bering."),
        "inactive": _("Bu akkaunt faol emas."),
    }

    def __init__(self, *args, **kwargs):
        """Login va parol maydonlarining nomlarini tanlangan tilga o'rnatadi."""
        super().__init__(*args, **kwargs)
        self.fields["username"].label = _("Foydalanuvchi nomi")
        self.fields["password"].label = _("Parol")
