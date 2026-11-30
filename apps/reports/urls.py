from django.urls import path

from .views import (
    DailySalesReportView,
    LowStockReportView,
    SalesRangeReportView,
    TopItemsReportView,
)

urlpatterns = [
    path("daily-sales/", DailySalesReportView.as_view(), name="report-daily-sales"),
    path("sales-range/", SalesRangeReportView.as_view(), name="report-sales-range"),
    path("low-stock/", LowStockReportView.as_view(), name="report-low-stock"),
    path("top-items/", TopItemsReportView.as_view(), name="report-top-items"),
]
