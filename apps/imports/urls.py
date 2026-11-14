from django.urls import path

from . import views

app_name = "imports"

urlpatterns = [
    path("import/", views.upload, name="upload"),
    path("import/template.csv", views.template, name="template"),
    path("import/<int:pk>/", views.batch, name="batch"),
    path("import/<int:pk>/commit/", views.commit, name="commit"),
]
