import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="Produkt",
            fields=[
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("is_active", models.BooleanField(default=True)),
                ("id_produktu", models.AutoField(primary_key=True, serialize=False)),
                ("kod_detalu", models.CharField(max_length=50, unique=True)),
                ("nazwa_produktu", models.CharField(max_length=100)),
            ],
            options={
                "db_table": "produkty",
            },
        ),
        migrations.CreateModel(
            name="Uzytkownik",
            fields=[
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("is_active", models.BooleanField(default=True)),
                ("id_uzytkownika", models.AutoField(primary_key=True, serialize=False)),
                ("login", models.CharField(max_length=50, unique=True)),
                ("haslo", models.CharField(max_length=255)),
                (
                    "rola",
                    models.CharField(
                        choices=[
                            ("administrator", "Administrator"),
                            ("planista", "Planista Produkcji"),
                            ("operator", "Operator Maszyn"),
                            ("magazynier", "Magazynier"),
                            ("kierownik", "Kierownik Produkcji"),
                        ],
                        max_length=30,
                    ),
                ),
            ],
            options={
                "db_table": "uzytkownicy",
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(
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
                ],
            },
        ),
        migrations.CreateModel(
            name="Magazyn",
            fields=[
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("is_active", models.BooleanField(default=True)),
                ("id_magazynu", models.AutoField(primary_key=True, serialize=False)),
                ("aktualny_stan", models.IntegerField(default=0)),
                ("minimalny_stan", models.IntegerField(default=0)),
                ("data_ostatniej_aktualizacji", models.DateTimeField(auto_now=True)),
                (
                    "produkt",
                    models.OneToOneField(
                        db_column="id_produktu",
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="stan_magazynowy",
                        to="mes.produkt",
                    ),
                ),
            ],
            options={
                "db_table": "magazyn",
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(aktualny_stan__gte=0),
                        name="chk_magazyn_aktualny_stan_nieujemny",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(minimalny_stan__gte=0),
                        name="chk_magazyn_minimalny_stan_nieujemny",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="ZlecenieProdukcyjne",
            fields=[
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("is_active", models.BooleanField(default=True)),
                ("id_zlecenia", models.AutoField(primary_key=True, serialize=False)),
                ("planowana_ilosc", models.IntegerField()),
                ("wyprodukowana_ilosc", models.IntegerField(default=0)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("nowe", "Nowe"),
                            ("w_realizacji", "W realizacji"),
                            ("wstrzymane", "Wstrzymane"),
                            ("zakonczone", "Zakończone"),
                            ("anulowane", "Anulowane"),
                        ],
                        default="nowe",
                        max_length=30,
                    ),
                ),
                ("planowany_termin", models.DateTimeField()),
                ("data_utworzenia", models.DateTimeField(auto_now_add=True)),
                (
                    "produkt",
                    models.ForeignKey(
                        db_column="id_produktu",
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="zlecenia",
                        to="mes.produkt",
                    ),
                ),
            ],
            options={
                "db_table": "zlecenia_produkcyjne",
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(planowana_ilosc__gt=0),
                        name="chk_zlecenie_planowana_dodatnia",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(wyprodukowana_ilosc__gte=0),
                        name="chk_zlecenie_wyprodukowana_nieujemna",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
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
                ],
            },
        ),
        migrations.CreateModel(
            name="ZdarzenieProdukcyjne",
            fields=[
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("is_active", models.BooleanField(default=True)),
                ("id_zdarzenia", models.AutoField(primary_key=True, serialize=False)),
                (
                    "typ_zdarzenia",
                    models.CharField(
                        choices=[
                            ("produkcja", "Produkcja"),
                            ("brak", "Brak / Odpad"),
                            ("przestoj", "Przestój"),
                        ],
                        max_length=50,
                    ),
                ),
                ("ilosc_sztuk", models.IntegerField(blank=True, default=0, null=True)),
                ("przyczyna_przestoju", models.CharField(blank=True, max_length=100, null=True)),
                ("czas_rozpoczecia", models.DateTimeField()),
                ("czas_zakonczenia", models.DateTimeField(blank=True, null=True)),
                (
                    "uzytkownik",
                    models.ForeignKey(
                        db_column="id_uzytkownika",
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="zdarzenia",
                        to="mes.uzytkownik",
                    ),
                ),
                (
                    "zlecenie",
                    models.ForeignKey(
                        db_column="id_zlecenia",
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="zdarzenia",
                        to="mes.zlecenieprodukcyjne",
                    ),
                ),
            ],
            options={
                "db_table": "zdarzenia_produkcyjne",
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(
                            ("ilosc_sztuk__isnull", True),
                            ("ilosc_sztuk__gte", 0),
                            _connector="OR",
                        ),
                        name="chk_zdarzenie_ilosc_nieujemna",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("czas_zakonczenia__isnull", True),
                            ("czas_zakonczenia__gte", models.F("czas_rozpoczecia")),
                            _connector="OR",
                        ),
                        name="chk_zdarzenie_czas_poprawny",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(typ_zdarzenia__in=["produkcja", "brak", "przestoj"]),
                        name="chk_zdarzenie_typ",
                    ),
                ],
            },
        ),
    ]
