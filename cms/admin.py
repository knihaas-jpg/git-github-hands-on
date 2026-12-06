from django.contrib import admin

from .models import AuditRun, AuditSettings, CmsPage, Finding


class FindingInline(admin.TabularInline):
    model = Finding
    extra = 0


@admin.register(CmsPage)
class CmsPageAdmin(admin.ModelAdmin):
    list_display = ("title", "owner", "status", "updated_at")
    search_fields = ("title", "slug", "owner__username")
    list_filter = ("status",)


@admin.register(AuditRun)
class AuditRunAdmin(admin.ModelAdmin):
    list_display = ("page", "score", "created_at")
    inlines = [FindingInline]


admin.site.register(AuditSettings)
