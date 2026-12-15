from django.db import DatabaseError, connection, transaction
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .auth import generate_jwt
from .models import (
    Magazyn,
    Produkt,
    Uzytkownik,
    ZdarzenieProdukcyjne,
    ZlecenieProdukcyjne,
)
from .permissions import require_roles
from .serializers import (
    AktualizacjaStanuSerializer,
    LoginSerializer,
    MagazynSerializer,
    ProduktSerializer,
    UzytkownikSerializer,
    ZdarzenieProdukcyjneSerializer,
    ZlecenieProdukcyjneSerializer,
)


def dictfetchall(cursor) -> list[dict]:
    columns = [col[0] for col in cursor.description]
    return [dict(zip(columns, row)) for row in cursor.fetchall()]


class LoginView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        request=LoginSerializer,
        responses={200: dict},
        tags=["Autoryzacja"],
        summary="Logowanie użytkownika i uzyskanie tokenu JWT",
    )
    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        login = serializer.validated_data["login"]
        haslo = serializer.validated_data["haslo"]

        try:
            user = Uzytkownik.objects.get(login=login, is_active=True)
        except Uzytkownik.DoesNotExist:
            return Response(
                {"detail": "Nieprawidłowy login lub hasło."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        if not user.verify_password(haslo):
            return Response(
                {"detail": "Nieprawidłowy login lub hasło."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        return Response(
            {
                "access_token": generate_jwt(user),
                "uzytkownik": {
                    "id_uzytkownika": user.id_uzytkownika,
                    "login": user.login,
                    "rola": user.rola,
                },
            }
        )


@extend_schema(tags=["Użytkownicy (Administrator)"])
class UzytkownikViewSet(viewsets.ModelViewSet):
    queryset = Uzytkownik.objects.filter(is_active=True).order_by("id_uzytkownika")
    serializer_class = UzytkownikSerializer
    permission_classes = [require_roles("administrator")]

    def perform_destroy(self, instance):
        instance.is_active = False
        instance.save(update_fields=["is_active", "updated_at"])


@extend_schema(tags=["Produkty"])
class ProduktViewSet(viewsets.ModelViewSet):
    queryset = (
        Produkt.objects.filter(is_active=True)
        .select_related("stan_magazynowy")
        .order_by("id_produktu")
    )
    serializer_class = ProduktSerializer

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [IsAuthenticated()]
        return [require_roles("administrator", "planista", "magazynier")()]

    @transaction.atomic
    def perform_create(self, serializer):
        produkt = serializer.save()
        Magazyn.objects.get_or_create(
            produkt=produkt, defaults={"aktualny_stan": 0, "minimalny_stan": 10}
        )

    def perform_destroy(self, instance):
        instance.is_active = False
        instance.save(update_fields=["is_active", "updated_at"])


@extend_schema(tags=["Magazyn (T.02)"])
class MagazynViewSet(viewsets.ModelViewSet):
    queryset = (
        Magazyn.objects.filter(is_active=True)
        .select_related("produkt")
        .order_by("id_magazynu")
    )
    serializer_class = MagazynSerializer

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [IsAuthenticated()]
        return [require_roles("administrator", "magazynier")()]

    def perform_destroy(self, instance):
        instance.is_active = False
        instance.save(update_fields=["is_active", "updated_at"])

    @extend_schema(
        request=AktualizacjaStanuSerializer,
        summary="T.02: Atomowa aktualizacja stanu magazynowego (funkcja SQL PostgreSQL)",
    )
    @action(detail=False, methods=["post"], url_path="aktualizuj/(?P<id_produktu>[0-9]+)")
    def aktualizuj_stan(self, request, id_produktu=None):
        serializer = AktualizacjaStanuSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        zmiana = serializer.validated_data["zmiana"]

        try:
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute(
                        "SELECT * FROM fn_aktualizuj_stan_magazynowy(%s, %s);",
                        [int(id_produktu), zmiana],
                    )
                    wynik = dictfetchall(cursor)[0]
        except DatabaseError as exc:
            return Response(
                {"detail": str(exc).splitlines()[0]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        odpowiedz = {"stan_magazynowy": wynik}
        if wynik["ponizej_minimum"]:
            odpowiedz["ostrzezenie"] = (
                "UWAGA: Stan magazynowy osiągnął lub spadł poniżej poziomu minimalnego!"
            )
        return Response(odpowiedz, status=status.HTTP_200_OK)


@extend_schema(tags=["Zlecenia Produkcyjne (T.01)"])
class ZlecenieProdukcyjneViewSet(viewsets.ModelViewSet):
    queryset = (
        ZlecenieProdukcyjne.objects.filter(is_active=True)
        .select_related("produkt")
        .order_by("-data_utworzenia")
    )
    serializer_class = ZlecenieProdukcyjneSerializer

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [IsAuthenticated()]
        return [require_roles("administrator", "planista", "kierownik")()]

    def perform_destroy(self, instance):
        instance.is_active = False
        instance.save(update_fields=["is_active", "updated_at"])

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name="status",
                description="Filtrowanie po statusie (nowe, w_realizacji, wstrzymane, zakonczone, anulowane)",
                required=False,
                type=str,
            )
        ]
    )
    def list(self, request, *args, **kwargs):
        qs = self.get_queryset()
        status_param = request.query_params.get("status")
        if status_param:
            qs = qs.filter(status=status_param)
        serializer = self.get_serializer(qs, many=True)
        return Response(serializer.data)

    @extend_schema(
        summary="T.01: Utworzenie zlecenia z weryfikacją dostępności w magazynie (WF.01-WF.03, WNF.02)"
    )
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        produkt = serializer.validated_data["produkt"]
        planowana_ilosc = serializer.validated_data["planowana_ilosc"]
        zlecenie = serializer.save(status=ZlecenieProdukcyjne.Status.NOWE)

        data = self.get_serializer(zlecenie).data
        ostrzezenie = None

        stan = Magazyn.objects.filter(produkt=produkt, is_active=True).first()
        if not stan or stan.aktualny_stan < planowana_ilosc:
            dostepne = stan.aktualny_stan if stan else 0
            ostrzezenie = (
                f"Niewystarczający stan magazynowy dla {produkt.kod_detalu}: "
                f"dostępne {dostepne} szt., zaplanowano {planowana_ilosc} szt."
            )

        return Response(
            {"zlecenie": data, "ostrzezenie_magazynowe": ostrzezenie},
            status=status.HTTP_201_CREATED,
        )


@extend_schema(tags=["Zdarzenia Produkcyjne (T.03 / Panel Operatora)"])
class ZdarzenieProdukcyjneViewSet(viewsets.ModelViewSet):
    queryset = (
        ZdarzenieProdukcyjne.objects.filter(is_active=True)
        .select_related("zlecenie", "uzytkownik")
        .order_by("-czas_rozpoczecia")
    )
    serializer_class = ZdarzenieProdukcyjneSerializer

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [IsAuthenticated()]
        return [require_roles("administrator", "operator", "kierownik")()]

    def perform_destroy(self, instance):
        instance.is_active = False
        instance.save(update_fields=["is_active", "updated_at"])

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name="zlecenie",
                description="Filtrowanie po ID zlecenia produkcyjnego",
                required=False,
                type=int,
            ),
            OpenApiParameter(
                name="typ_zdarzenia",
                description="Filtrowanie po typie zdarzenia (produkcja, brak, przestoj)",
                required=False,
                type=str,
            ),
        ]
    )
    def list(self, request, *args, **kwargs):
        qs = self.get_queryset()
        zlecenie_id = request.query_params.get("zlecenie")
        typ_zdarzenia = request.query_params.get("typ_zdarzenia")
        if zlecenie_id:
            qs = qs.filter(zlecenie_id=zlecenie_id)
        if typ_zdarzenia:
            qs = qs.filter(typ_zdarzenia=typ_zdarzenia)
        serializer = self.get_serializer(qs, many=True)
        return Response(serializer.data)

    @extend_schema(
        summary="T.03: Raportowanie produkcji, braków lub przestoju (funkcja SQL PostgreSQL)"
    )
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        v = serializer.validated_data

        try:
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute(
                        """
                        SELECT fn_raportuj_zdarzenie_produkcyjne(
                            %s, %s, %s, %s, %s, %s, %s
                        );
                        """,
                        [
                            v["zlecenie"].id_zlecenia,
                            request.user.id_uzytkownika,
                            v["typ_zdarzenia"],
                            v.get("ilosc_sztuk") or 0,
                            v.get("przyczyna_przestoju"),
                            v["czas_rozpoczecia"],
                            v.get("czas_zakonczenia"),
                        ],
                    )
                    nowe_id = cursor.fetchone()[0]
        except DatabaseError as exc:
            return Response(
                {"detail": str(exc).splitlines()[0]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        zdarzenie = ZdarzenieProdukcyjne.objects.select_related("zlecenie", "uzytkownik").get(
            id_zdarzenia=nowe_id
        )
        return Response(
            {
                "zdarzenie": self.get_serializer(zdarzenie).data,
                "aktualny_status_zlecenia": zdarzenie.zlecenie.status,
                "wyprodukowana_ilosc_zlecenia": zdarzenie.zlecenie.wyprodukowana_ilosc,
            },
            status=status.HTTP_201_CREATED,
        )

    @extend_schema(summary="Zakończenie trwającego przestoju i wznowienie zlecenia")
    @action(detail=True, methods=["post"], url_path="zakoncz-przestoj")
    def zakoncz_przestoj(self, request, pk=None):
        zdarzenie = self.get_object()
        if zdarzenie.typ_zdarzenia != ZdarzenieProdukcyjne.TypZdarzenia.PRZESTOJ:
            return Response(
                {"detail": "To zdarzenie nie jest przestojem."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if zdarzenie.czas_zakonczenia is not None:
            return Response(
                {"detail": "Ten przestój został już zakończony."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            zdarzenie.czas_zakonczenia = timezone.now()
            zdarzenie.save(update_fields=["czas_zakonczenia", "updated_at"])
            if zdarzenie.zlecenie.status == ZlecenieProdukcyjne.Status.WSTRZYMANE:
                zdarzenie.zlecenie.status = ZlecenieProdukcyjne.Status.W_REALIZACJI
                zdarzenie.zlecenie.save(update_fields=["status", "updated_at"])

        return Response(self.get_serializer(zdarzenie).data)


class RaportNiskieStanyView(APIView):
    permission_classes = [require_roles("administrator", "magazynier", "planista", "kierownik")]

    @extend_schema(
        tags=["Raporty SQL (Zaawansowane zapytania)"],
        summary="Zapytanie 1: Produkty ze stanem poniżej poziomu minimalnego",
    )
    def get(self, request):
        with connection.cursor() as cursor:
            cursor.execute("SELECT * FROM v_niskie_stany_magazynowe;")
            dane = dictfetchall(cursor)
        return Response({"liczba_alertow": len(dane), "wyniki": dane})


class RaportRealizacjaIBrakiView(APIView):
    permission_classes = [require_roles("administrator", "planista", "kierownik")]

    @extend_schema(
        tags=["Raporty SQL (Zaawansowane zapytania)"],
        summary="Zapytanie 2: Analiza stopnia realizacji zleceń, braków i jakości (JOIN, GROUP BY, HAVING)",
    )
    def get(self, request):
        with connection.cursor() as cursor:
            cursor.execute("SELECT * FROM v_analiza_zlecen_i_brakow;")
            dane = dictfetchall(cursor)
        return Response({"wyniki": dane})


class RaportPrzestojeView(APIView):
    permission_classes = [require_roles("administrator", "kierownik", "planista")]

    @extend_schema(
        tags=["Raporty SQL (Zaawansowane zapytania)"],
        summary="Zapytanie 3: Analiza przestojów (liczba, łączny i średni czas w minutach)",
    )
    def get(self, request):
        with connection.cursor() as cursor:
            cursor.execute("SELECT * FROM v_raport_przestojow;")
            dane = dictfetchall(cursor)
        return Response({"wyniki": dane})


class RaportOeeView(APIView):
    permission_classes = [require_roles("administrator", "kierownik", "planista")]

    @extend_schema(
        tags=["Raporty SQL (Zaawansowane zapytania)"],
        summary="Zapytanie 4: Monitorowanie wskaźników OEE (Dostępność, Wydajność, Jakość)",
    )
    def get(self, request):
        with connection.cursor() as cursor:
            cursor.execute("SELECT * FROM v_raport_oee;")
            dane = dictfetchall(cursor)
        return Response({"wyniki": dane})