from django.utils import timezone
from rest_framework import serializers

from .models import (
    Magazyn,
    Produkt,
    Uzytkownik,
    ZdarzenieProdukcyjne,
    ZlecenieProdukcyjne,
)


class LoginSerializer(serializers.Serializer):
    login = serializers.CharField(max_length=50)
    haslo = serializers.CharField(write_only=True)


class UzytkownikSerializer(serializers.ModelSerializer):
    haslo = serializers.CharField(write_only=True, min_length=6)

    class Meta:
        model = Uzytkownik
        fields = [
            "id_uzytkownika",
            "login",
            "haslo",
            "rola",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id_uzytkownika", "created_at", "updated_at"]

    def create(self, validated_data):
        raw_password = validated_data.pop("haslo")
        user = Uzytkownik(**validated_data)
        user.set_password(raw_password)
        user.save()
        return user

    def update(self, instance, validated_data):
        raw_password = validated_data.pop("haslo", None)
        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        if raw_password:
            instance.set_password(raw_password)
        instance.save()
        return instance


class ProduktSerializer(serializers.ModelSerializer):
    aktualny_stan = serializers.IntegerField(
        source="stan_magazynowy.aktualny_stan", read_only=True
    )
    minimalny_stan = serializers.IntegerField(
        source="stan_magazynowy.minimalny_stan", read_only=True
    )

    class Meta:
        model = Produkt
        fields = [
            "id_produktu",
            "kod_detalu",
            "nazwa_produktu",
            "aktualny_stan",
            "minimalny_stan",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id_produktu", "created_at", "updated_at"]

    def validate_kod_detalu(self, value: str) -> str:
        value = value.strip().upper()
        if len(value) < 3:
            raise serializers.ValidationError("Kod detalu musi mieć co najmniej 3 znaki.")
        return value


class MagazynSerializer(serializers.ModelSerializer):
    kod_detalu = serializers.CharField(source="produkt.kod_detalu", read_only=True)
    nazwa_produktu = serializers.CharField(source="produkt.nazwa_produktu", read_only=True)

    class Meta:
        model = Magazyn
        fields = [
            "id_magazynu",
            "produkt",
            "kod_detalu",
            "nazwa_produktu",
            "aktualny_stan",
            "minimalny_stan",
            "data_ostatniej_aktualizacji",
        ]
        read_only_fields = ["id_magazynu", "data_ostatniej_aktualizacji"]

    def validate(self, attrs):
        if attrs.get("aktualny_stan", 0) < 0:
            raise serializers.ValidationError({"aktualny_stan": "Stan nie może być ujemny."})
        if attrs.get("minimalny_stan", 0) < 0:
            raise serializers.ValidationError(
                {"minimalny_stan": "Minimalny stan nie może być ujemny."}
            )
        return attrs


class AktualizacjaStanuSerializer(serializers.Serializer):
    zmiana = serializers.IntegerField(
        help_text="Wartość dodatnia = przyjęcie na magazyn, ujemna = wydanie na produkcję."
    )

    def validate_zmiana(self, value: int) -> int:
        if value == 0:
            raise serializers.ValidationError("Zmiana stanu musi być różna od zera.")
        return value


class ZlecenieProdukcyjneSerializer(serializers.ModelSerializer):
    kod_detalu = serializers.CharField(source="produkt.kod_detalu", read_only=True)
    nazwa_produktu = serializers.CharField(source="produkt.nazwa_produktu", read_only=True)

    class Meta:
        model = ZlecenieProdukcyjne
        fields = [
            "id_zlecenia",
            "produkt",
            "kod_detalu",
            "nazwa_produktu",
            "planowana_ilosc",
            "wyprodukowana_ilosc",
            "status",
            "planowany_termin",
            "data_utworzenia",
        ]
        read_only_fields = [
            "id_zlecenia",
            "wyprodukowana_ilosc",
            "data_utworzenia",
        ]

    def validate_planowana_ilosc(self, value: int) -> int:
        if value <= 0:
            raise serializers.ValidationError("Planowana ilość musi być większa od zera.")
        return value

    def validate_planowany_termin(self, value):
        if self.instance is None and value <= timezone.now():
            raise serializers.ValidationError(
                "Planowany termin realizacji musi być datą z przyszłości."
            )
        return value


class ZdarzenieProdukcyjneSerializer(serializers.ModelSerializer):
    login_operatora = serializers.CharField(source="uzytkownik.login", read_only=True)
    czas_rozpoczecia = serializers.DateTimeField(required=False)

    class Meta:
        model = ZdarzenieProdukcyjne
        fields = [
            "id_zdarzenia",
            "zlecenie",
            "uzytkownik",
            "login_operatora",
            "typ_zdarzenia",
            "ilosc_sztuk",
            "przyczyna_przestoju",
            "czas_rozpoczecia",
            "czas_zakonczenia",
        ]
        read_only_fields = ["id_zdarzenia", "uzytkownik"]

    def validate(self, attrs):
        typ = attrs.get(
            "typ_zdarzenia",
            self.instance.typ_zdarzenia if self.instance else None,
        )
        ilosc = (
            attrs.get(
                "ilosc_sztuk",
                self.instance.ilosc_sztuk if self.instance else 0,
            )
            or 0
        )
        przyczyna = (
            attrs.get(
                "przyczyna_przestoju",
                self.instance.przyczyna_przestoju if self.instance else "",
            )
            or ""
        ).strip()
        start = attrs.get("czas_rozpoczecia") or (
            self.instance.czas_rozpoczecia if self.instance else timezone.now()
        )
        end = attrs.get(
            "czas_zakonczenia",
            self.instance.czas_zakonczenia if self.instance else None,
        )

        if end and end < start:
            raise serializers.ValidationError(
                {"czas_zakonczenia": "Czas zakończenia nie może być wcześniejszy niż rozpoczęcia."}
            )

        if typ == ZdarzenieProdukcyjne.TypZdarzenia.PRZESTOJ:
            if not przyczyna:
                raise serializers.ValidationError(
                    {
                        "przyczyna_przestoju": (
                            "Dla zdarzenia typu 'przestoj' wymagane jest wskazanie kategorii/przyczyny "
                            "(np. awaria_maszyny, brak_materialu, przezbrojenie)."
                        )
                    }
                )
            if ilosc != 0:
                raise serializers.ValidationError(
                    {"ilosc_sztuk": "Dla przestoju ilość sztuk powinna wynosić 0."}
                )

        if typ in (
            ZdarzenieProdukcyjne.TypZdarzenia.PRODUKCJA,
            ZdarzenieProdukcyjne.TypZdarzenia.BRAK,
        ) and ilosc <= 0:
            raise serializers.ValidationError(
                {"ilosc_sztuk": f"Dla zdarzenia '{typ}' liczba sztuk musi być większa od zera."}
            )

        attrs["czas_rozpoczecia"] = start
        attrs["przyczyna_przestoju"] = przyczyna or None
        return attrs