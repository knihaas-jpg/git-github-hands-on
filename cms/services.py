from time import perf_counter
from urllib.parse import urlsplit

from django.core.exceptions import ValidationError
from django.db import transaction

from a11y_core.checklist import KEYBOARD_CHECKLIST
from a11y_core.fetcher import fetch_html
from a11y_core.fixes import apply_finding_fix

from .audit import analyze_html
from .models import AuditRun, ChecklistResponse, CmsPage, ContrastResult, Finding
from .security import sanitize_html


MAX_HTML_BYTES = 2 * 1024 * 1024
SEVERITY_FOR_DATABASE = {"critical": "error", "warning": "warning", "info": "review"}


def _title_from_url(url):
    hostname = urlsplit(url).hostname or "Web page audit"
    return hostname.removeprefix("www.")


def run_audit(
    *,
    owner,
    page=None,
    title="",
    html=None,
    url=None,
    enabled_checks=None,
    foreground=None,
    background=None,
    large_text=False,
    checklist=None,
):
    started_at = perf_counter()
    source_type = AuditRun.SourceType.HTML
    final_url = ""
    if page is not None:
        html = page.body_html
        title = page.title
    elif url:
        html, final_url = fetch_html(url)
        source_type = AuditRun.SourceType.URL
        title = title or _title_from_url(final_url)
    if not isinstance(html, str) or not html.strip():
        raise ValidationError("Provide a page ID, public URL, or non-empty HTML.")
    if len(html.encode("utf-8")) > MAX_HTML_BYTES:
        raise ValidationError("HTML content exceeds the 2 MB audit limit.")

    result = analyze_html(
        html,
        enabled_checks=enabled_checks,
        foreground=foreground,
        background=background,
        large_text=large_text,
        checklist=checklist,
    )
    safe_html = sanitize_html(html)

    with transaction.atomic():
        if page is None:
            page_title = title.strip()[:200] or "HTML audit"
            page = CmsPage.objects.create(
                owner=owner,
                title=page_title,
                url=final_url,
                body_html=safe_html,
            )
        elif final_url:
            page.url = final_url
            page.save(update_fields=["url", "updated_at"])

        audit = AuditRun.objects.create(
            page=page,
            source_type=source_type,
            html_snapshot=safe_html,
            score=result["score"],
            summary=result["summary"],
            checklist=result["checklist"],
            contrast=result["contrast"],
            total_issues=result["summary"]["violationsCount"],
        )
        Finding.objects.bulk_create([
            Finding(
                audit=audit,
                rule_id=item["rule_id"],
                category=item["category"],
                severity=SEVERITY_FOR_DATABASE[item["severity"]],
                wcag_ref=item["wcag_reference"],
                message=item["title"],
                element_snippet=item["element"],
                suggestion=item["recommendation"],
            )
            for item in result["findings"]
        ])
        if result["contrast"]:
            contrast = result["contrast"]
            ContrastResult.objects.create(
                audit=audit,
                foreground=contrast["foreground"],
                background=contrast["background"],
                ratio=contrast["ratio"],
                passes_normal=contrast["passes_normal"],
                passes_large=contrast["passes_large"],
            )
        ChecklistResponse.objects.bulk_create([
            ChecklistResponse(
                audit=audit,
                item_key=item_key,
                completed=result["checklist"].get(item_key, False),
            )
            for item_key in KEYBOARD_CHECKLIST
        ])
        audit.duration_ms = max(0, round((perf_counter() - started_at) * 1000))
        audit.save(update_fields=["duration_ms"])
    return audit, page


def apply_finding(*, finding, replacement_text=""):
    with transaction.atomic():
        finding = Finding.objects.select_for_update().get(pk=finding.pk)
        page = CmsPage.objects.select_for_update().get(pk=finding.audit.page_id)
        occurrence = Finding.objects.filter(
            audit=finding.audit,
            rule_id=finding.rule_id,
            element_snippet=finding.element_snippet,
            fixed=False,
            id__lt=finding.id,
        ).count()
        updated_html = apply_finding_fix(
            page.body_html,
            finding.rule_id,
            finding.element_snippet,
            replacement_text=replacement_text,
            occurrence=occurrence,
        )
        page.body_html = sanitize_html(updated_html)
        page.save(update_fields=["body_html", "updated_at"])
        finding.fixed = True
        finding.save(update_fields=["fixed"])
    return page, finding
