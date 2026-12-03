from django.urls import path, re_path

from . import views

app_name = "api"

urlpatterns = [
    path("", views.index, name="index"),
    path("racks/", views.racks, name="racks"),
    path("racks/<int:pk>/", views.rack, name="rack"),
    path("panels/", views.panels, name="panels"),
    path("panels/<int:pk>/", views.panel, name="panel"),
    path("positions/", views.positions, name="positions"),
    path("positions/<int:pk>/", views.position, name="position"),
    path("ports/", views.ports, name="ports"),
    path("ports/<int:pk>/", views.port, name="port"),
    path("links/", views.links, name="links"),
    path("links/<str:link_id>/", views.link, name="link"),
    re_path(r"^(?P<rest>.*)$", views.not_found, name="not_found"),
]
