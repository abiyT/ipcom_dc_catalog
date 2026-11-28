from django.urls import path

from . import editing, export_views, history_views, views

app_name = "catalog"

urlpatterns = [
    path("sites/<str:code>/", views.site, name="site"),
    path("rooms/<int:pk>/", views.room, name="room"),
    path("racks/", views.racks, name="racks"),
    path("racks/<int:pk>/", views.rack, name="rack"),
    path("panels/<int:pk>/", views.panel, name="panel"),
    path("links/new/", editing.link_add, name="link_add"),
    path("links/<str:link_id>/", views.link, name="link"),
    path("links/<str:link_id>/repatch/", editing.link_repatch, name="link_repatch"),
    path("links/<str:link_id>/decommission/", editing.link_decommission, name="link_decommission"),
    path("links/<str:link_id>/details/", editing.link_details, name="link_details"),
    path("links/<str:link_id>/override/", editing.link_override, name="link_override"),
    path(
        "links/<str:link_id>/overrides/<int:pk>/end/",
        editing.override_end,
        name="override_end",
    ),
    path("ports/<str:label>/status/", editing.port_status, name="port_status"),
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
    path("exports/", export_views.exports_page, name="exports"),
    path("exports/choose/", export_views.choose, name="export_choose"),
    path("exports/links.csv", export_views.links_csv, name="export_links_csv"),
    path("exports/links.xlsx", export_views.links_xlsx, name="export_links_xlsx"),
    path("exports/grid.xlsx", export_views.site_grid, name="export_site_grid"),
    path("exports/racks/<int:pk>/grid.xlsx", export_views.rack_grid, name="export_rack_grid"),
    path("exports/racks/<int:pk>/elevation.pdf", export_views.rack_pdf, name="export_rack_pdf"),
    path("exports/rooms/<int:pk>/elevation.pdf", export_views.room_pdf, name="export_room_pdf"),
    path("history/", history_views.history, name="history"),
    path("history/export.csv", history_views.history_csv, name="history_csv"),
    path("history/<int:pk>/revert/", history_views.history_revert, name="history_revert"),
    path("utilisation/export.xlsx", views.utilisation_xlsx, name="utilisation_xlsx"),
]
