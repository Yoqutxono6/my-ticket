from django.contrib import admin
from .models import Cinema, Movie, Hall, Session, Ticket

admin.site.register(Cinema)
admin.site.register(Movie)
admin.site.register(Hall)
admin.site.register(Session)
admin.site.register(Ticket)