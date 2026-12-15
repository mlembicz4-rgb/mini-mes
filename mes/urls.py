from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    LoginView,
    MagazynViewSet,
    ProduktViewSet,
    RaportNiskieStanyView,
    RaportOeeView,
    RaportPrzestojeView,
    RaportRealizacjaIBrakiView,
    UzytkownikViewSet,
    ZdarzenieProdukcyjneViewSet,
    ZlecenieProdukcyjneViewSet,
)

router = DefaultRouter()
router.register(r"uzytkownicy", UzytkownikViewSet, basename="uzytkownicy")
router.register(r"produkty", ProduktViewSet, basename="produkty")
router.register(r"magazyn", MagazynViewSet, basename="magazyn")
router.register(r"zlecenia", ZlecenieProdukcyjneViewSet, basename="zlecenia")
router.register(r"zdarzenia", ZdarzenieProdukcyjneViewSet, basename="zdarzenia")

urlpatterns = [
    path("auth/login/", LoginView.as_view(), name="auth-login"),
    path("raporty/niskie-stany/", RaportNiskieStanyView.as_view(), name="raport-niskie-stany"),
    path("raporty/realizacja-i-braki/", RaportRealizacjaIBrakiView.as_view(), name="raport-realizacja"),
    path("raporty/przestoje/", RaportPrzestojeView.as_view(), name="raport-przestoje"),
    path("raporty/oee/", RaportOeeView.as_view(), name="raport-oee"),
    path("", include(router.urls)),
]