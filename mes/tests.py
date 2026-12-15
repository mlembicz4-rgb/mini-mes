from datetime import timedelta
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from .auth import generate_jwt
from .models import Magazyn, Produkt, Uzytkownik, ZlecenieProdukcyjne


class MiniMesApiTests(APITestCase):
    def setUp(self):
        self.admin = self._create_user("admin_t", "haslo123", Uzytkownik.Rola.ADMINISTRATOR)
        self.planista = self._create_user("planista_t", "haslo123", Uzytkownik.Rola.PLANISTA)
        self.magazynier = self._create_user("magazynier_t", "haslo123", Uzytkownik.Rola.MAGAZYNIER)
        self.operator = self._create_user("operator_t", "haslo123", Uzytkownik.Rola.OPERATOR)
        self.kierownik = self._create_user("kierownik_t", "haslo123", Uzytkownik.Rola.KIEROWNIK)

        self.produkt = Produkt.objects.create(
            kod_detalu="DET-001",
            nazwa_produktu="Wspornik stalowy",
        )
        self.magazyn = Magazyn.objects.create(
            produkt=self.produkt,
            aktualny_stan=50,
            minimalny_stan=20,
        )

    def _create_user(self, login: str, haslo: str, rola: str) -> Uzytkownik:
        user = Uzytkownik(login=login, rola=rola)
        user.set_password(haslo)
        user.save()
        return user

    def _auth(self, user: Uzytkownik):
        token = generate_jwt(user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

    def test_logowanie_i_rbac(self):
        resp = self.client.post(
            "/api/auth/login/",
            {"login": "operator_t", "haslo": "haslo123"},
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertIn("access_token", resp.data)

        # Operator nie może zarządzać użytkownikami ani tworzyć zleceń
        self._auth(self.operator)
        resp_users = self.client.get("/api/uzytkownicy/")
        self.assertEqual(resp_users.status_code, status.HTTP_403_FORBIDDEN)

        resp_order = self.client.post(
            "/api/zlecenia/",
            {
                "produkt": self.produkt.id_produktu,
                "planowana_ilosc": 10,
                "planowany_termin": (timezone.now() + timedelta(days=2)).isoformat(),
            },
            format="json",
        )
        self.assertEqual(resp_order.status_code, status.HTTP_403_FORBIDDEN)

    def test_t01_utworzenie_zlecenia_z_ostrzezeniem_magazynowym(self):
        self._auth(self.planista)
        termin = (timezone.now() + timedelta(days=3)).isoformat()

        # Planowana ilość większa niż stan magazynowy (50) -> ostrzeżenie
        resp = self.client.post(
            "/api/zlecenia/",
            {
                "produkt": self.produkt.id_produktu,
                "planowana_ilosc": 100,
                "planowany_termin": termin,
            },
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(resp.data["zlecenie"]["status"], "nowe")
        self.assertIsNotNone(resp.data["ostrzezenie_magazynowe"])

    def test_t02_aktualizacja_magazynu_i_blokada_ujemnego_stanu(self):
        self._auth(self.magazynier)
        url = f"/api/magazyn/aktualizuj/{self.produkt.id_produktu}/"

        # Wydanie 35 szt. z 50 -> zostaje 15 (poniżej minimum 20)
        resp = self.client.post(url, {"zmiana": -35}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data["stan_magazynowy"]["aktualny_stan"], 15)
        self.assertTrue(resp.data["stan_magazynowy"]["ponizej_minimum"])
        self.assertIn("ostrzezenie", resp.data)

        # Próba wydania więcej niż zostało (15 - 20 < 0) -> błąd 400 z funkcji PL/pgSQL
        resp_err = self.client.post(url, {"zmiana": -20}, format="json")
        self.assertEqual(resp_err.status_code, status.HTTP_400_BAD_REQUEST)

    def test_t03_raportowanie_produkcji_przestoju_i_raporty_sql(self):
        zlecenie = ZlecenieProdukcyjne.objects.create(
            produkt=self.produkt,
            planowana_ilosc=100,
            planowany_termin=timezone.now() + timedelta(days=5),
        )
        self._auth(self.operator)

        # 1. Raport produkcji: 40 szt. -> status w_realizacji
        r1 = self.client.post(
            "/api/zdarzenia/",
            {
                "zlecenie": zlecenie.id_zlecenia,
                "typ_zdarzenia": "produkcja",
                "ilosc_sztuk": 40,
            },
            format="json",
        )
        self.assertEqual(r1.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r1.data["aktualny_status_zlecenia"], "w_realizacji")
        self.assertEqual(r1.data["wyprodukowana_ilosc_zlecenia"], 40)

        # 2. Raport braku: 5 szt.
        r2 = self.client.post(
            "/api/zdarzenia/",
            {
                "zlecenie": zlecenie.id_zlecenia,
                "typ_zdarzenia": "brak",
                "ilosc_sztuk": 5,
            },
            format="json",
        )
        self.assertEqual(r2.status_code, status.HTTP_201_CREATED)

        # 3. Przestój bez przyczyny -> błąd walidacji (UC.01 ścieżka 3a)
        r_bad = self.client.post(
            "/api/zdarzenia/",
            {
                "zlecenie": zlecenie.id_zlecenia,
                "typ_zdarzenia": "przestoj",
                "ilosc_sztuk": 0,
            },
            format="json",
        )
        self.assertEqual(r_bad.status_code, status.HTTP_400_BAD_REQUEST)

        # 4. Poprawny przestój -> wstrzymuje zlecenie
        r3 = self.client.post(
            "/api/zdarzenia/",
            {
                "zlecenie": zlecenie.id_zlecenia,
                "typ_zdarzenia": "przestoj",
                "ilosc_sztuk": 0,
                "przyczyna_przestoju": "awaria_maszyny",
            },
            format="json",
        )
        self.assertEqual(r3.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r3.data["aktualny_status_zlecenia"], "wstrzymane")
        id_przestoju = r3.data["zdarzenie"]["id_zdarzenia"]

        # 5. Zakończenie przestoju -> wznawia zlecenie
        r_end = self.client.post(f"/api/zdarzenia/{id_przestoju}/zakoncz-przestoj/")
        self.assertEqual(r_end.status_code, status.HTTP_200_OK)
        zlecenie.refresh_from_db()
        self.assertEqual(zlecenie.status, "w_realizacji")

        # 6. Filtrowanie zdarzeń po zleceniu i typie
        r_filt = self.client.get(
            f"/api/zdarzenia/?zlecenie={zlecenie.id_zlecenia}&typ_zdarzenia=przestoj"
        )
        self.assertEqual(r_filt.status_code, status.HTTP_200_OK)
        self.assertEqual(len(r_filt.data), 1)
        self.assertEqual(r_filt.data[0]["przyczyna_przestoju"], "awaria_maszyny")

        # 7. Sprawdzenie raportu realizacji i braków (czy brak fan-outu!)
        self._auth(self.kierownik)
        raport = self.client.get("/api/raporty/realizacja-i-braki/")
        self.assertEqual(raport.status_code, status.HTTP_200_OK)
        wiersz = raport.data["wyniki"][0]
        self.assertEqual(wiersz["suma_planowana"], 100)
        self.assertEqual(wiersz["suma_wyprodukowana"], 40)
        self.assertEqual(wiersz["suma_raportowanych_brakow"], 5)
        self.assertEqual(wiersz["liczba_zdarzen"], 3)

        # 8. Sprawdzenie raportu OEE dla Kierownika
        raport_oee = self.client.get("/api/raporty/oee/")
        self.assertEqual(raport_oee.status_code, status.HTTP_200_OK)
        wiersz_oee = raport_oee.data["wyniki"][0]
        self.assertEqual(wiersz_oee["id_zlecenia"], zlecenie.id_zlecenia)
        self.assertIn("dostepnosc_proc", wiersz_oee)
        self.assertIn("wydajnosc_proc", wiersz_oee)
        self.assertIn("jakosc_proc", wiersz_oee)
        self.assertIn("oee_proc", wiersz_oee)