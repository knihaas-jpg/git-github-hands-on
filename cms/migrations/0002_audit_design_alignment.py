import django.core.validators
import django.db.models.deletion
from django.db import migrations, models


def map_legacy_findings(apps, schema_editor):
    Finding = apps.get_model("cms", "Finding")
    severity_mapping = {"critical": "error", "info": "review"}
    rule_by_category = {
        "images": "img-alt-missing",
        "headings": "heading-structure",
        "links": "link-purpose",
        "contrast": "color-contrast-low",
        "keyboard": "keyboard-manual-review",
    }
    for finding in Finding.objects.all().iterator():
        finding.severity = severity_mapping.get(finding.severity, finding.severity)
        finding.rule_id = rule_by_category.get(finding.category, "legacy-finding")
        finding.save(update_fields=["severity", "rule_id"])


class Migration(migrations.Migration):
    dependencies = [
        ("cms", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="cmspage",
            name="url",
            field=models.URLField(blank=True),
        ),
        migrations.AddField(
            model_name="auditrun",
            name="source_type",
            field=models.CharField(
                choices=[("url", "URL"), ("html", "Pasted HTML")],
                default="html",
                max_length=4,
            ),
        ),
        migrations.AddField(
            model_name="auditrun",
            name="html_snapshot",
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name="auditrun",
            name="duration_ms",
            field=models.PositiveIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="auditrun",
            name="total_issues",
            field=models.PositiveIntegerField(default=0),
        ),
        migrations.RenameField(
            model_name="finding",
            old_name="title",
            new_name="message",
        ),
        migrations.RenameField(
            model_name="finding",
            old_name="element",
            new_name="element_snippet",
        ),
        migrations.RenameField(
            model_name="finding",
            old_name="recommendation",
            new_name="suggestion",
        ),
        migrations.RenameField(
            model_name="finding",
            old_name="wcag_reference",
            new_name="wcag_ref",
        ),
        migrations.AddField(
            model_name="finding",
            name="rule_id",
            field=models.CharField(default="", max_length=50),
            preserve_default=False,
        ),
        migrations.RunPython(map_legacy_findings, migrations.RunPython.noop),
        migrations.RemoveField(
            model_name="finding",
            name="detail",
        ),
        migrations.AlterField(
            model_name="auditrun",
            name="score",
            field=models.PositiveSmallIntegerField(validators=[django.core.validators.MaxValueValidator(100)]),
        ),
        migrations.AlterField(
            model_name="finding",
            name="severity",
            field=models.CharField(
                choices=[("error", "Error"), ("warning", "Warning"), ("review", "Needs manual review")],
                max_length=12,
            ),
        ),
        migrations.AlterField(
            model_name="finding",
            name="message",
            field=models.CharField(max_length=255),
        ),
        migrations.AlterField(
            model_name="finding",
            name="wcag_ref",
            field=models.CharField(max_length=60),
        ),
        migrations.CreateModel(
            name="ContrastResult",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("foreground", models.CharField(max_length=20)),
                ("background", models.CharField(max_length=20)),
                ("ratio", models.DecimalField(decimal_places=2, max_digits=5)),
                ("passes_normal", models.BooleanField()),
                ("passes_large", models.BooleanField()),
                (
                    "audit",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="contrast_results",
                        to="cms.auditrun",
                    ),
                ),
            ],
        ),
        migrations.CreateModel(
            name="ChecklistResponse",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("item_key", models.CharField(max_length=50)),
                ("completed", models.BooleanField(default=False)),
                (
                    "audit",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="checklist_responses",
                        to="cms.auditrun",
                    ),
                ),
            ],
        ),
        migrations.AddConstraint(
            model_name="checklistresponse",
            constraint=models.UniqueConstraint(fields=("audit", "item_key"), name="unique_checklist_response_per_audit"),
        ),
    ]
