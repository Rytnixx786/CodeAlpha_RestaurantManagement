from rest_framework.routers import DefaultRouter

from .views import ReservationViewSet, TableViewSet

router = DefaultRouter()
router.register("tables", TableViewSet, basename="table")
router.register("reservations", ReservationViewSet, basename="reservation")

urlpatterns = router.urls
