from django.contrib.auth.hashers import check_password, make_password
from django.db import models
from django.db.models import F, Q


class AuditModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        abstract = True


class Uzytkownik(AuditModel):
    class Rola(models.TextChoices):
        ADMINISTRATOR = "administrator", "Administrator"
        PLANISTA = "planista", "Planista Produkcji"
        OPERATOR = "operator", "Operator Maszyn"
        MAGAZYNIER = "magazynier", "Magazynier"
        KIEROWNIK = "kierownik", "Kierownik Produkcji"

    id_uzytkownika = models.AutoField(primary_key=True)
    login = models.CharField(max_length=50, unique=True)
    haslo = models.CharField(max_length=255)
    rola = models.CharField(max_length=30, choices=Rola.choices)

    class Meta:
        db_table = "uzytkownicy"
        constraints = [
            models.CheckConstraint(
                condition=Q(
                    rola__in=[
                        "administrator",
                        "planista",
                        "operator",
                        "magazynier",
                        "kierownik",
                    ]
                ),
                name="chk_uzytkownicy_rola",
            )
        ]

    @property
    def is_authenticated(self) -> bool:
        return True

    def set_password(self, raw_password: str) -> None:
        self.haslo = make_password(raw_password)

    def verify_password(self, raw_password: str) -> bool:
        return check_password(raw_password, self.haslo)

    def __str__(self) -> str:
        return f"{self.login} ({self.rola})"


class Produkt(AuditModel):
    id_produktu = models.AutoField(primary_key=True)
    kod_detalu = models.CharField(max_length=50, unique=True)
    nazwa_produktu = models.CharField(max_length=100)

    class Meta:
        db_table = "produkty"

    def __str__(self) -> str:
        return f"{self.kod_detalu} - {self.nazwa_produktu}"


class Magazyn(AuditModel):
    id_magazynu = models.AutoField(primary_key=True)
    produkt = models.OneToOneField(
        Produkt,
        on_delete=models.CASCADE,
        db_column="id_produktu",
        related_name="stan_magazynowy",
    )
    aktualny_stan = models.IntegerField(default=0)
    minimalny_stan = models.IntegerField(default=0)
    data_ostatniej_aktualizacji = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "magazyn"
        constraints = [
            models.CheckConstraint(
                condition=Q(aktualny_stan__gte=0),
                name="chk_magazyn_aktualny_stan_nieujemny",
            ),
            models.CheckConstraint(
                condition=Q(minimalny_stan__gte=0),
                name="chk_magazyn_minimalny_stan_nieujemny",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.produkt.kod_detalu}: {self.aktualny_stan} szt."


class ZlecenieProdukcyjne(AuditModel):
    class Status(models.TextChoices):
        NOWE = "nowe", "Nowe"
        W_REALIZACJI = "w_realizacji", "W realizacji"
        WSTRZYMANE = "wstrzymane", "Wstrzymane"
        ZAKONCZONE = "zakonczone", "Zakończone"
        ANULOWANE = "anulowane", "Anulowane"

    id_zlecenia = models.AutoField(primary_key=True)
    produkt = models.ForeignKey(
        Produkt,
        on_delete=models.PROTECT,
        db_column="id_produktu",
        related_name="zlecenia",
    )
    planowana_ilosc = models.IntegerField()
    wyprodukowana_ilosc = models.IntegerField(default=0)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.NOWE)
    planowany_termin = models.DateTimeField()
    data_utworzenia = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "zlecenia_produkcyjne"
        indexes = [
            models.Index(fields=["status"], name="idx_zlecenie_status"),
            models.Index(fields=["planowany_termin"], name="idx_zlecenie_termin"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(planowana_ilosc__gt=0),
                name="chk_zlecenie_planowana_dodatnia",
            ),
            models.CheckConstraint(
                condition=Q(wyprodukowana_ilosc__gte=0),
                name="chk_zlecenie_wyprodukowana_nieujemna",
            ),
            models.CheckConstraint(
                condition=Q(
                    status__in=[
                        "nowe",
                        "w_realizacji",
                        "wstrzymane",
                        "zakonczone",
                        "anulowane",
                    ]
                ),
                name="chk_zlecenie_status",
            ),
        ]

    def __str__(self) -> str:
        return f"Zlecenie #{self.id_zlecenia} ({self.produkt.kod_detalu}) - {self.status}"


class ZdarzenieProdukcyjne(AuditModel):
    class TypZdarzenia(models.TextChoices):
        PRODUKCJA = "produkcja", "Produkcja"
        BRAK = "brak", "Brak / Odpad"
        PRZESTOJ = "przestoj", "Przestój"

    class PrzyczynaPrzestoju(models.TextChoices):
        AWARIA_MASZYNY = "awaria_maszyny", "Awaria maszyny"
        BRAK_MATERIALU = "brak_materialu", "Brak materiału"
        PRZEZBROJENIE = "przezbrojenie", "Przezbrojenie maszyny"
        INNE = "inne", "Inne"

    id_zdarzenia = models.AutoField(primary_key=True)
    zlecenie = models.ForeignKey(
        ZlecenieProdukcyjne,
        on_delete=models.CASCADE,
        db_column="id_zlecenia",
        related_name="zdarzenia",
    )
    uzytkownik = models.ForeignKey(
        Uzytkownik,
        on_delete=models.PROTECT,
        db_column="id_uzytkownika",
        related_name="zdarzenia",
    )
    typ_zdarzenia = models.CharField(max_length=50, choices=TypZdarzenia.choices)
    ilosc_sztuk = models.IntegerField(null=True, blank=True, default=0)
    przyczyna_przestoju = models.CharField(max_length=100, null=True, blank=True)
    czas_rozpoczecia = models.DateTimeField()
    czas_zakonczenia = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "zdarzenia_produkcyjne"
        indexes = [
            models.Index(
                fields=["typ_zdarzenia", "czas_rozpoczecia"],
                name="idx_zdarzenie_typ_czas",
            ),
            models.Index(
                fields=["zlecenie", "typ_zdarzenia"],
                name="idx_zdarzenie_zlecenie_typ",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(ilosc_sztuk__isnull=True) | Q(ilosc_sztuk__gte=0),
                name="chk_zdarzenie_ilosc_nieujemna",
            ),
            models.CheckConstraint(
                condition=Q(czas_zakonczenia__isnull=True)
                | Q(czas_zakonczenia__gte=F("czas_rozpoczecia")),
                name="chk_zdarzenie_czas_poprawny",
            ),
            models.CheckConstraint(
                condition=Q(typ_zdarzenia__in=["produkcja", "brak", "przestoj"]),
                name="chk_zdarzenie_typ",
            ),
        ]