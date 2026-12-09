from django.urls import path

from . import views

urlpatterns = [
    # Pages
    path("", views.landing, name="landing"),
    path("studio/", views.studio, name="studio"),
    path("studio", views.studio),
    path("render/<str:job_id>/", views.render_page, name="render"),
    path("healthz/", views.healthz, name="healthz"),

    # Studio API
    path("api/studio/config/", views.api_config, name="api_config"),
    path("api/images/", views.api_upload, name="api_upload"),
    path("api/export/", views.api_export_start, name="api_export_start"),
    path("api/export/<str:job_id>/", views.api_export_status, name="api_export_status"),

    # Admin dashboard
    path("studio/admin/", views.studio_admin_dashboard, name="studio_admin_dashboard"),
    path("admin-dashboard/", views.studio_admin_dashboard, name="admin_dash"),
    path("api/admin/templates/", views.api_admin_templates),
    path("api/admin/templates/<str:template_id>/", views.api_admin_template_detail),
    path("api/admin/templates/<str:template_id>/thumbnail/", views.api_admin_template_thumbnail),
    path("api/admin/placeholders/", views.api_admin_placeholders),
    path("api/admin/placeholders/<int:slot_number>/", views.api_admin_placeholder_upload),
    path("api/admin/placeholders/<int:slot_number>/reset/", views.api_admin_placeholder_reset),
]
