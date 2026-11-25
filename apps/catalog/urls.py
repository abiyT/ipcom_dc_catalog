from django.urls import path

from . import views

app_name = "catalog"

urlpatterns = [
    path("sites/<str:code>/", views.site, name="site"),
    path("rooms/<int:pk>/", views.room, name="room"),
    path("racks/", views.racks, name="racks"),
    path("racks/<int:pk>/", views.rack, name="rack"),
    path("panels/<int:pk>/", views.panel, name="panel"),
    path("links/<str:link_id>/", views.link, name="link"),
    path("trace/", views.trace_page, name="trace"),
    path("search/", views.search_page, name="search"),
    path("search/suggest/", views.search_suggest, name="search_suggest"),
    path("utilisation/", views.utilisation, name="utilisation"),
    path("r/<int:pk>/", views.phone_rack, name="phone_rack"),
    path("r/<int:pk>/<str:position>/", views.phone_position, name="phone_position"),
    path("qr/labels/", views.qr_labels, name="qr_labels"),
    path("qr/labels.pdf", views.qr_labels_pdf, name="qr_labels_pdf"),
    path("qr/address/", views.qr_address, name="qr_address"),
    path("utilisation/export.csv", views.utilisation_csv, name="utilisation_csv"),
    path("utilisation/export.xlsx", views.utilisation_xlsx, name="utilisation_xlsx"),
]
