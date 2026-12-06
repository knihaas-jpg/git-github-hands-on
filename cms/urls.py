from django.urls import path

from . import views

urlpatterns = [
    path("", views.index, name="index"),
    path("assets/<str:asset_name>", views.frontend_asset, name="frontend-asset"),
    path("auth/register", views.register, name="register"),
    path("auth/login", views.sign_in, name="login"),
    path("auth/logout", views.sign_out, name="logout"),
    path("auth/me", views.current_user, name="current-user"),
    path("dashboard", views.dashboard, name="dashboard"),
    path("pages/", views.pages, name="pages"),
    path("pages/<int:page_id>/", views.page_detail, name="page-detail"),
    path("pages/<int:page_id>/publish", views.publish_page, name="publish-page"),
    path("pages/<int:page_id>/public", views.public_page, name="public-page"),
    path("pages/<int:page_id>/audits", views.audit_history, name="audit-history"),
    path("audit", views.run_audit, name="run-audit"),
    path("audit/preview", views.audit_preview, name="audit-preview"),
    path("audits/<int:audit_id>", views.audit_detail, name="audit-detail"),
    path("audits/<int:audit_id>/export.csv", views.export_audit_csv, name="export-audit"),
    path("findings/<int:finding_id>", views.update_finding, name="update-finding"),
    path("findings/<int:finding_id>/apply-fix", views.apply_finding_fix, name="apply-finding-fix"),
    path("settings", views.user_settings, name="settings"),
    path("contrast", views.contrast_check, name="contrast-check"),
]
