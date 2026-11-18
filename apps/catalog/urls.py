from django.urls import path

from . import views

app_name = "catalog"

urlpatterns = [
    path("racks/", views.racks, name="racks"),
    path("racks/<int:pk>/", views.rack, name="rack"),
    path("panels/<int:pk>/", views.panel, name="panel"),
    path("links/<str:link_id>/", views.link, name="link"),
    path("trace/", views.trace_page, name="trace"),
]
