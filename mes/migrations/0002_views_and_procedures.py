from django.db import migrations


CREATE_SQL = """
CREATE OR REPLACE VIEW v_niskie_stany_magazynowe AS
SELECT
    p.id_produktu,
    p.kod_detalu,
    p.nazwa_produktu,
    m.aktualny_stan,
    m.minimalny_stan,
    (m.minimalny_stan - m.aktualny_stan) AS brakujaca_ilosc,
    m.data_ostatniej_aktualizacji
FROM magazyn m
JOIN produkty p ON m.id_produktu = p.id_produktu
WHERE m.is_active = TRUE
  AND p.is_active = TRUE
  AND m.aktualny_stan <= m.minimalny_stan
ORDER BY brakujaca_ilosc DESC;

CREATE OR REPLACE VIEW v_analiza_zlecen_i_brakow AS
WITH zdarzenia_per_zlecenie AS (
    SELECT
        id_zlecenia,
        COALESCE(
            SUM(CASE WHEN typ_zdarzenia = 'brak' THEN ilosc_sztuk ELSE 0 END),
            0
        ) AS suma_brakow,
        COUNT(id_zdarzenia) AS liczba_zdarzen
    FROM zdarzenia_produkcyjne
    WHERE is_active = TRUE
    GROUP BY id_zlecenia
)
SELECT
    p.id_produktu,
    p.kod_detalu,
    p.nazwa_produktu,
    COUNT(zp.id_zlecenia) AS liczba_zlecen,
    COALESCE(SUM(zp.planowana_ilosc), 0) AS suma_planowana,
    COALESCE(SUM(zp.wyprodukowana_ilosc), 0) AS suma_wyprodukowana,
    COALESCE(SUM(zpz.suma_brakow), 0) AS suma_raportowanych_brakow,
    COALESCE(SUM(zpz.liczba_zdarzen), 0) AS liczba_zdarzen,
    ROUND(
        CASE
            WHEN COALESCE(SUM(zp.wyprodukowana_ilosc), 0)
               + COALESCE(SUM(zpz.suma_brakow), 0) = 0
            THEN 100.0
            ELSE (
                SUM(zp.wyprodukowana_ilosc)::NUMERIC /
                (
                    SUM(zp.wyprodukowana_ilosc) +
                    COALESCE(SUM(zpz.suma_brakow), 0)
                )
            ) * 100.0
        END,
        2
    ) AS wskaznik_jakosci_proc
FROM produkty p
JOIN zlecenia_produkcyjne zp ON p.id_produktu = zp.id_produktu AND zp.is_active = TRUE
LEFT JOIN zdarzenia_per_zlecenie zpz ON zp.id_zlecenia = zpz.id_zlecenia
WHERE p.is_active = TRUE
GROUP BY p.id_produktu, p.kod_detalu, p.nazwa_produktu
HAVING COALESCE(SUM(zp.wyprodukowana_ilosc), 0) > 0;

CREATE OR REPLACE VIEW v_raport_przestojow AS
SELECT
    COALESCE(zd.przyczyna_przestoju, 'nieokreslona') AS przyczyna_przestoju,
    COUNT(zd.id_zdarzenia) AS liczba_przestojow,
    COUNT(DISTINCT zd.id_zlecenia) AS liczba_dotknietych_zlecen,
    ROUND(
        COALESCE(
            SUM(
                EXTRACT(EPOCH FROM (COALESCE(zd.czas_zakonczenia, CURRENT_TIMESTAMP) - zd.czas_rozpoczecia)) / 60.0
            ),
            0
        )::NUMERIC,
        2
    ) AS laczny_czas_minut,
    ROUND(
        COALESCE(
            AVG(
                EXTRACT(EPOCH FROM (COALESCE(zd.czas_zakonczenia, CURRENT_TIMESTAMP) - zd.czas_rozpoczecia)) / 60.0
            ),
            0
        )::NUMERIC,
        2
    ) AS sredni_czas_minut
FROM zdarzenia_produkcyjne zd
JOIN zlecenia_produkcyjne zp ON zd.id_zlecenia = zp.id_zlecenia
WHERE zd.typ_zdarzenia = 'przestoj'
  AND zd.is_active = TRUE
  AND zp.is_active = TRUE
GROUP BY COALESCE(zd.przyczyna_przestoju, 'nieokreslona')
HAVING COUNT(zd.id_zdarzenia) >= 1
ORDER BY laczny_czas_minut DESC;

CREATE OR REPLACE FUNCTION fn_aktualizuj_stan_magazynowy(
    p_id_produktu INT,
    p_zmiana INT
)
RETURNS TABLE (
    id_magazynu INT,
    id_produktu INT,
    aktualny_stan INT,
    minimalny_stan INT,
    ponizej_minimum BOOLEAN
)
LANGUAGE plpgsql
AS $$
DECLARE
    v_rekord magazyn%ROWTYPE;
    v_nowy_stan INT;
BEGIN
    SELECT * INTO v_rekord
    FROM magazyn m
    WHERE m.id_produktu = p_id_produktu AND m.is_active = TRUE
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Nie znaleziono pozycji magazynowej dla produktu o ID %', p_id_produktu;
    END IF;

    v_nowy_stan := v_rekord.aktualny_stan + p_zmiana;

    IF v_nowy_stan < 0 THEN
        RAISE EXCEPTION 'Niewystarczający stan magazynowy. Dostępne: %, próba zmiany o: %',
            v_rekord.aktualny_stan, p_zmiana;
    END IF;

    UPDATE magazyn m
    SET aktualny_stan = v_nowy_stan,
        data_ostatniej_aktualizacji = CURRENT_TIMESTAMP,
        updated_at = CURRENT_TIMESTAMP
    WHERE m.id_magazynu = v_rekord.id_magazynu;

    RETURN QUERY
    SELECT
        v_rekord.id_magazynu,
        v_rekord.id_produktu,
        v_nowy_stan,
        v_rekord.minimalny_stan,
        (v_nowy_stan <= v_rekord.minimalny_stan);
END;
$$;

CREATE OR REPLACE FUNCTION fn_raportuj_zdarzenie_produkcyjne(
    p_id_zlecenia INT,
    p_id_uzytkownika INT,
    p_typ_zdarzenia VARCHAR,
    p_ilosc_sztuk INT,
    p_przyczyna_przestoju VARCHAR,
    p_czas_rozpoczecia TIMESTAMPTZ,
    p_czas_zakonczenia TIMESTAMPTZ
)
RETURNS INT
LANGUAGE plpgsql
AS $$
DECLARE
    v_zlecenie zlecenia_produkcyjne%ROWTYPE;
    v_nowe_zdarzenie_id INT;
    v_nowa_ilosc INT;
BEGIN
    SELECT * INTO v_zlecenie
    FROM zlecenia_produkcyjne
    WHERE id_zlecenia = p_id_zlecenia AND is_active = TRUE
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Zlecenie o ID % nie istnieje', p_id_zlecenia;
    END IF;

    IF v_zlecenie.status IN ('zakonczone', 'anulowane') THEN
        RAISE EXCEPTION 'Nie można raportować zdarzeń dla zlecenia o statusie "%"', v_zlecenie.status;
    END IF;

    INSERT INTO zdarzenia_produkcyjne (
        id_zlecenia,
        id_uzytkownika,
        typ_zdarzenia,
        ilosc_sztuk,
        przyczyna_przestoju,
        czas_rozpoczecia,
        czas_zakonczenia,
        created_at,
        updated_at,
        is_active
    )
    VALUES (
        p_id_zlecenia,
        p_id_uzytkownika,
        p_typ_zdarzenia,
        COALESCE(p_ilosc_sztuk, 0),
        p_przyczyna_przestoju,
        COALESCE(p_czas_rozpoczecia, CURRENT_TIMESTAMP),
        p_czas_zakonczenia,
        CURRENT_TIMESTAMP,
        CURRENT_TIMESTAMP,
        TRUE
    )
    RETURNING id_zdarzenia INTO v_nowe_zdarzenie_id;

    IF p_typ_zdarzenia = 'produkcja' THEN
        v_nowa_ilosc := v_zlecenie.wyprodukowana_ilosc + COALESCE(p_ilosc_sztuk, 0);
        UPDATE zlecenia_produkcyjne
        SET wyprodukowana_ilosc = v_nowa_ilosc,
            status = CASE
                WHEN v_nowa_ilosc >= planowana_ilosc THEN 'zakonczone'
                ELSE 'w_realizacji'
            END,
            updated_at = CURRENT_TIMESTAMP
        WHERE id_zlecenia = p_id_zlecenia;

    ELSIF p_typ_zdarzenia = 'przestoj' AND p_czas_zakonczenia IS NULL THEN
        UPDATE zlecenia_produkcyjne
        SET status = 'wstrzymane',
            updated_at = CURRENT_TIMESTAMP
        WHERE id_zlecenia = p_id_zlecenia;
    END IF;

    RETURN v_nowe_zdarzenie_id;
END;
$$;
"""

DROP_SQL = """
DROP FUNCTION IF EXISTS fn_raportuj_zdarzenie_produkcyjne(INT, INT, VARCHAR, INT, VARCHAR, TIMESTAMPTZ, TIMESTAMPTZ);
DROP FUNCTION IF EXISTS fn_aktualizuj_stan_magazynowy(INT, INT);
DROP VIEW IF EXISTS v_raport_przestojow;
DROP VIEW IF EXISTS v_analiza_zlecen_i_brakow;
DROP VIEW IF EXISTS v_niskie_stany_magazynowe;
"""


class Migration(migrations.Migration):
    dependencies = [
        ("mes", "0001_initial"),
    ]

    operations = [
        migrations.RunSQL(sql=CREATE_SQL, reverse_sql=DROP_SQL),
    ]