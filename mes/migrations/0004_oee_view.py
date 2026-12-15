from django.db import migrations


CREATE_OEE_SQL = """
CREATE OR REPLACE VIEW v_raport_oee AS
WITH zdarzenia_agg AS (
    SELECT
        id_zlecenia,
        COALESCE(
            SUM(CASE WHEN typ_zdarzenia = 'brak' THEN ilosc_sztuk ELSE 0 END),
            0
        ) AS suma_brakow,
        COALESCE(
            SUM(
                CASE
                    WHEN typ_zdarzenia = 'przestoj' THEN
                        EXTRACT(EPOCH FROM (COALESCE(czas_zakonczenia, CURRENT_TIMESTAMP) - czas_rozpoczecia)) / 60.0
                    ELSE 0
                END
            ),
            0
        ) AS czas_przestojow_minut
    FROM zdarzenia_produkcyjne
    WHERE is_active = TRUE
    GROUP BY id_zlecenia
),
bazowe AS (
    SELECT
        zp.id_zlecenia,
        p.kod_detalu,
        p.nazwa_produktu,
        zp.status,
        zp.planowana_ilosc,
        zp.wyprodukowana_ilosc,
        COALESCE(za.suma_brakow, 0) AS suma_brakow,
        ROUND(COALESCE(za.czas_przestojow_minut, 0)::NUMERIC, 2) AS czas_przestojow_minut,
        ROUND(
            GREATEST(
                0.0,
                (1.0 - LEAST(1.0, COALESCE(za.czas_przestojow_minut, 0) / 480.0)) * 100.0
            )::NUMERIC,
            2
        ) AS dostepnosc_proc,
        ROUND(
            LEAST(
                100.0,
                (zp.wyprodukowana_ilosc::NUMERIC / NULLIF(zp.planowana_ilosc, 0)) * 100.0
            )::NUMERIC,
            2
        ) AS wydajnosc_proc,
        ROUND(
            CASE
                WHEN (zp.wyprodukowana_ilosc + COALESCE(za.suma_brakow, 0)) = 0 THEN 100.0
                ELSE (
                    zp.wyprodukowana_ilosc::NUMERIC /
                    (zp.wyprodukowana_ilosc + COALESCE(za.suma_brakow, 0))
                ) * 100.0
            END::NUMERIC,
            2
        ) AS jakosc_proc
    FROM zlecenia_produkcyjne zp
    JOIN produkty p ON zp.id_produktu = p.id_produktu AND p.is_active = TRUE
    LEFT JOIN zdarzenia_agg za ON zp.id_zlecenia = za.id_zlecenia
    WHERE zp.is_active = TRUE
)
SELECT
    id_zlecenia,
    kod_detalu,
    nazwa_produktu,
    status,
    planowana_ilosc,
    wyprodukowana_ilosc,
    suma_brakow,
    czas_przestojow_minut,
    dostepnosc_proc,
    wydajnosc_proc,
    jakosc_proc,
    ROUND(((dostepnosc_proc * wydajnosc_proc * jakosc_proc) / 10000.0)::NUMERIC, 2) AS oee_proc
FROM bazowe
ORDER BY id_zlecenia DESC;
"""

DROP_OEE_SQL = """
DROP VIEW IF EXISTS v_raport_oee;
"""


class Migration(migrations.Migration):
    dependencies = [
        ("mes", "0003_zdarzenieprodukcyjne_idx_zdarzenie_typ_czas_and_more"),
    ]

    operations = [
        migrations.RunSQL(sql=CREATE_OEE_SQL, reverse_sql=DROP_OEE_SQL),
    ]