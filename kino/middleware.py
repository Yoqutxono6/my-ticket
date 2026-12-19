class UzbekDefaultMiddleware:
    """Sayt har doim o'zbekcha ochiladi: brauzer tili hisobga olinmaydi.
    Boshqa til faqat foydalanuvchi UZ | RU | EN tugmasini bosganda tanlanadi (cookie'da saqlanadi).
    LocaleMiddleware'dan OLDIN turishi kerak."""

    def __init__(self, get_response):
        """Django middleware'ning standart boshlanishi."""
        self.get_response = get_response

    def __call__(self, request):
        """Brauzer tilini (Accept-Language) olib tashlaydi, shunda sayt standart holda o'zbekcha ochiladi."""
        request.META.pop("HTTP_ACCEPT_LANGUAGE", None)
        return self.get_response(request)
