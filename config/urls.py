from django.contrib import admin
from django.urls import include, path

from cms import views as cms_views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", cms_views.index, name="index"),
    path("p/<int:page_id>/", cms_views.public_page_view, name="public-page-view"),
    path("api/", include("cms.urls")),
]
