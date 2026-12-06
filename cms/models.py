from django.conf import settings
from django.core.validators import MaxValueValidator
from django.db import models
from django.utils.text import slugify


class CmsPage(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="cms_pages")
    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220)
    url = models.URLField(blank=True)
    body_html = models.TextField(blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        constraints = [
            models.UniqueConstraint(fields=["owner", "slug"], name="unique_page_slug_per_owner"),
        ]

    def save(self, *args, **kwargs):
        if not self.slug:
            base_slug = slugify(self.title)[:200] or "page"
            self.slug = base_slug
            suffix = 2
            while CmsPage.objects.filter(owner=self.owner, slug=self.slug).exclude(pk=self.pk).exists():
                self.slug = f"{base_slug}-{suffix}"
                suffix += 1
        super().save(*args, **kwargs)

    def __str__(self):
        return self.title


class AuditRun(models.Model):
    class SourceType(models.TextChoices):
        URL = "url", "URL"
        HTML = "html", "Pasted HTML"

    page = models.ForeignKey(CmsPage, on_delete=models.CASCADE, related_name="audits")
    source_type = models.CharField(max_length=4, choices=SourceType.choices, default=SourceType.HTML)
    html_snapshot = models.TextField(blank=True)
    score = models.PositiveSmallIntegerField(validators=[MaxValueValidator(100)])
    summary = models.JSONField(default=dict)
    checklist = models.JSONField(default=dict)
    contrast = models.JSONField(default=dict)
    duration_ms = models.PositiveIntegerField(default=0)
    total_issues = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class Finding(models.Model):
    class Category(models.TextChoices):
        IMAGES = "images", "Images"
        HEADINGS = "headings", "Headings"
        LINKS = "links", "Links"
        CONTRAST = "contrast", "Contrast"
        KEYBOARD = "keyboard", "Keyboard / focus"

    class Severity(models.TextChoices):
        ERROR = "error", "Error"
        WARNING = "warning", "Warning"
        REVIEW = "review", "Needs manual review"

    audit = models.ForeignKey(AuditRun, on_delete=models.CASCADE, related_name="findings")
    rule_id = models.CharField(max_length=50)
    category = models.CharField(max_length=16, choices=Category.choices)
    severity = models.CharField(max_length=12, choices=Severity.choices)
    wcag_ref = models.CharField(max_length=60)
    message = models.CharField(max_length=255)
    element_snippet = models.TextField(blank=True)
    suggestion = models.TextField()
    fixed = models.BooleanField(default=False)


class ContrastResult(models.Model):
    audit = models.ForeignKey(AuditRun, on_delete=models.CASCADE, related_name="contrast_results")
    foreground = models.CharField(max_length=20)
    background = models.CharField(max_length=20)
    ratio = models.DecimalField(max_digits=5, decimal_places=2)
    passes_normal = models.BooleanField()
    passes_large = models.BooleanField()


class ChecklistResponse(models.Model):
    audit = models.ForeignKey(AuditRun, on_delete=models.CASCADE, related_name="checklist_responses")
    item_key = models.CharField(max_length=50)
    completed = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["audit", "item_key"], name="unique_checklist_response_per_audit"),
        ]


class AuditSettings(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="audit_settings")
    minimum_score = models.PositiveSmallIntegerField(default=80)
    enabled_checks = models.JSONField(default=dict)
    block_critical = models.BooleanField(default=True)
    block_low_contrast = models.BooleanField(default=False)

    def save(self, *args, **kwargs):
        if not self.enabled_checks:
            self.enabled_checks = {
                "images": True,
                "headings": True,
                "links": True,
                "contrast": True,
                "keyboard": True,
            }
        super().save(*args, **kwargs)
