# Mini MES – Backend (Etap 3)
System Zarządzania Produkcją i Logistyką Wewnętrzną dla tłoczni.
**Autorzy:** Krzysztof Kwaśnik, Marcin Lembicz

## Technologie
- **Backend:** Python 3.12, Django 5.2, Django REST Framework
- **Baza danych:** PostgreSQL 16 (3NF, więzy CHECK/UNIQUE, widoki, funkcje PL/pgSQL)
- **Dokumentacja API:** OpenAPI 3 / Swagger UI (`drf-spectacular`)

## Uruchomienie w GitHub Codespaces (1 kliknięcie, bez instalacji lokalnej)
1. Kliknij zielony przycisk **Code** → zakładka **Codespaces** → **Create codespace on main**.
2. Środowisko automatycznie uruchomi PostgreSQL, zainstaluje zależności, wykona migracje i zasieje dane testowe.
3. W terminalu wpisz:
   ```bash
   python manage.py runserver 0.0.0.0:8000
   ```
4. Otwórz przekierowany port `8000` (automatycznie przekieruje na `/api/docs/`).

## Uruchomienie lokalne (z Dockerem)
```bash
docker compose up -d
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_data
python manage.py runserver
```

## Dokumentacja API
- Swagger UI: `/api/docs/`
- ReDoc: `/api/redoc/`

## Konta testowe (RBAC)
| Login | Hasło | Rola |
|---|---|---|
| `admin` | `admin123` | `administrator` |
| `planista1` | `planista123` | `planista` |
| `operator1` | `operator123` | `operator` |
| `magazynier1` | `magazyn123` | `magazynier` |
| `kierownik1` | `kierownik123` | `kierownik` |

## Kluczowe endpointy
- `POST /api/auth/login/` – logowanie (zwraca `access_token` do przycisku **Authorize** w Swaggerze)
- `POST /api/zlecenia/` – **T.01** utworzenie zlecenia + weryfikacja dostępności w magazynie
- `POST /api/magazyn/aktualizuj/{id_produktu}/` – **T.02** atomowa zmiana stanu magazynowego (PL/pgSQL)
- `POST /api/zdarzenia/` – **T.03** raportowanie produkcji/braków/przestojów (PL/pgSQL)
- `GET /api/raporty/niskie-stany/` – **Widok 1** (`v_niskie_stany_magazynowe`)
- `GET /api/raporty/realizacja-i-braki/` – **Widok 2** (`v_analiza_zlecen_i_brakow`)
- `GET /api/raporty/przestoje/` – **Widok 3** (`v_raport_przestojow`)
