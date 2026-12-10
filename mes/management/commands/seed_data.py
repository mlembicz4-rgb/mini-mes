from datetime import timedelta
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from mes.models import (
    Magazyn,
    Produkt,
    Uzytkownik,
    ZdarzenieProdukcyjne,
    ZlecenieProdukcyjne,
)


class Command(BaseCommand):
    help = "Zasila bazę Mini MES przykładowymi danymi dla tłoczni."

    @transaction.atomic
    def handle(self, *args, **options):
        users_spec = [
            ("admin", "admin123", Uzytkownik.Rola.ADMINISTRATOR),
            ("planista1", "planista123", Uzytkownik.Rola.PLANISTA),
            ("operator1", "operator123", Uzytkownik.Rola.OPERATOR),
            ("magazynier1", "magazyn123", Uzytkownik.Rola.MAGAZYNIER),
            ("kierownik1", "kierownik123", Uzytkownik.Rola.KIEROWNIK),
        ]
        users = {}
        for login, raw_pw, rola in users_spec:
            user, created = Uzytkownik.objects.get_or_create(
                login=login, defaults={"rola": rola}
            )
            if created:
                user.set_password(raw_pw)
                user.save()
            users[login] = user

        produkty_spec = [
            ("DET-1001", "Wspornik zawieszenia lewy", 45, 100),
            ("DET-1002", "Wspornik zawieszenia prawy", 320, 100),
            ("DET-2040", "Osłona termiczna wydechu", 15, 80),
            ("DET-3015", "Płyta montażowa prasy 400T", 210, 50),
            ("DET-4088", "Krąg blachy stalowej DC04 1.5mm", 5, 20),
        ]
        produkty = {}
        for kod, nazwa, stan, minimum in produkty_spec:
            produkt, _ = Produkt.objects.get_or_create(
                kod_detalu=kod, defaults={"nazwa_produktu": nazwa}
            )
            Magazyn.objects.update_or_create(
                produkt=produkt,
                defaults={"aktualny_stan": stan, "minimalny_stan": minimum},
            )
            produkty[kod] = produkt

        now = timezone.now()
        if not ZlecenieProdukcyjne.objects.exists():
            z1 = ZlecenieProdukcyjne.objects.create(
                produkt=produkty["DET-1001"],
                planowana_ilosc=500,
                wyprodukowana_ilosc=320,
                status=ZlecenieProdukcyjne.Status.W_REALIZACJI,
                planowany_termin=now + timedelta(days=3),
            )
            z2 = ZlecenieProdukcyjne.objects.create(
                produkt=produkty["DET-1002"],
                planowana_ilosc=400,
                wyprodukowana_ilosc=400,
                status=ZlecenieProdukcyjne.Status.ZAKONCZONE,
                planowany_termin=now + timedelta(days=1),
            )
            z3 = ZlecenieProdukcyjne.objects.create(
                produkt=produkty["DET-2040"],
                planowana_ilosc=250,
                wyprodukowana_ilosc=60,
                status=ZlecenieProdukcyjne.Status.WSTRZYMANE,
                planowany_termin=now + timedelta(days=5),
            )

            operator = users["operator1"]
            ZdarzenieProdukcyjne.objects.bulk_create(
                [
                    ZdarzenieProdukcyjne(
                        zlecenie=z1,
                        uzytkownik=operator,
                        typ_zdarzenia="produkcja",
                        ilosc_sztuk=320,
                        czas_rozpoczecia=now - timedelta(hours=5),
                        czas_zakonczenia=now - timedelta(hours=2),
                    ),
                    ZdarzenieProdukcyjne(
                        zlecenie=z1,
                        uzytkownik=operator,
                        typ_zdarzenia="brak",
                        ilosc_sztuk=12,
                        czas_rozpoczecia=now - timedelta(hours=2),
                        czas_zakonczenia=now - timedelta(hours=1, minutes=50),
                    ),
                    ZdarzenieProdukcyjne(
                        zlecenie=z1,
                        uzytkownik=operator,
                        typ_zdarzenia="przestoj",
                        ilosc_sztuk=0,
                        przyczyna_przestoju="przezbrojenie",
                        czas_rozpoczecia=now - timedelta(hours=4),
                        czas_zakonczenia=now - timedelta(hours=3, minutes=25),
                    ),
                    ZdarzenieProdukcyjne(
                        zlecenie=z2,
                        uzytkownik=operator,
                        typ_zdarzenia="produkcja",
                        ilosc_sztuk=400,
                        czas_rozpoczecia=now - timedelta(days=1),
                        czas_zakonczenia=now - timedelta(hours=18),
                    ),
                    ZdarzenieProdukcyjne(
                        zlecenie=z2,
                        uzytkownik=operator,
                        typ_zdarzenia="brak",
                        ilosc_sztuk=5,
                        czas_rozpoczecia=now - timedelta(hours=18),
                        czas_zakonczenia=now - timedelta(hours=17, minutes=55),
                    ),
                    ZdarzenieProdukcyjne(
                        zlecenie=z3,
                        uzytkownik=operator,
                        typ_zdarzenia="przestoj",
                        ilosc_sztuk=0,
                        przyczyna_przestoju="awaria_maszyny",
                        czas_rozpoczecia=now - timedelta(hours=1, minutes=15),
                        czas_zakonczenia=None,
                    ),
                ]
            )

        self.stdout.write(self.style.SUCCESS("Baza Mini MES została zasilona danymi testowymi."))
