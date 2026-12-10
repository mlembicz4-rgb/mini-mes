from django.contrib import admin
from .models import (
    Magazyn,
    Produkt,
    Uzytkownik,
    ZdarzenieProdukcyjne,
    ZlecenieProdukcyjne,
)

admin.site.register(Uzytkownik)
admin.site.register(Produkt)
admin.site.register(Magazyn)
admin.site.register(ZlecenieProdukcyjne)
admin.site.register(ZdarzenieProdukcyjne)
