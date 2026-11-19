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
    path("utilisation/export.csv", views.utilisation_csv, name="utilisation_csv"),
    path("utilisation/export.xlsx", views.utilisation_xlsx, name="utilisation_xlsx"),
]
