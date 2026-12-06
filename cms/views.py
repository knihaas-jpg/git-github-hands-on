import csv
import json
import re
from functools import wraps
from pathlib import Path

from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.http import FileResponse, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.utils.text import slugify
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_http_methods, require_POST, require_safe
from django.contrib.auth.models import User

from a11y_core.contrast import evaluate

from .audit import analyze_html
from .models import AuditRun, AuditSettings, CmsPage, Finding
from .security import sanitize_html
from .services import apply_finding as execute_finding_fix
from .services import run_audit as execute_audit


MAX_REQUEST_BYTES = 3 * 1024 * 1024


def _error(message, status=400):
    return JsonResponse({"error": str(message)}, status=status)


def _validation_message(exc):
    return "; ".join(exc.messages)


def _read_json(request):
    if len(request.body) > MAX_REQUEST_BYTES:
        raise ValidationError("Request body exceeds the 3 MB limit.")
    try:
        data = json.loads(request.body or b"{}")
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValidationError("Request body must be valid JSON.") from exc
    if not isinstance(data, dict):
        raise ValidationError("Request body must be a JSON object.")
    return data


def _api_auth_required(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return _error("Please sign in to continue.", 401)
        return view(request, *args, **kwargs)
    return wrapped


def _settings_for(user):
    settings_record, _ = AuditSettings.objects.get_or_create(user=user)
    return settings_record


def _serialize_finding(finding):
    severity_for_ui = {"error": "critical", "warning": "warning", "review": "info"}
    return {
        "id": finding.id,
        "rule_id": finding.rule_id,
        "category": finding.category,
        "severity": severity_for_ui[finding.severity],
        "title": finding.message,
        "detail": finding.message,
        "element": finding.element_snippet,
        "recommendation": finding.suggestion,
        "wcag_reference": finding.wcag_ref,
        "fixed": finding.fixed,
    }


def _serialize_audit(audit):
    return {
        "id": audit.id,
        "page_id": audit.page_id,
        "score": audit.score,
        "source_type": audit.source_type,
        "total_issues": audit.total_issues,
        "duration_ms": audit.duration_ms,
        "summary": audit.summary,
        "checklist": audit.checklist,
        "contrast": audit.contrast,
        "created_at": audit.created_at.isoformat(),
        "findings": [_serialize_finding(finding) for finding in audit.findings.all()],
    }


def _latest_audit(page):
    return page.audits.order_by("-created_at").first()


def _serialize_page(page, include_body=False):
    audit = _latest_audit(page)
    result = {
        "id": page.id,
        "title": page.title,
        "slug": page.slug,
        "url": page.url,
        "status": page.status,
        "updated_at": page.updated_at.isoformat(),
        "last_audited_at": audit.created_at.isoformat() if audit else None,
        "score": audit.score if audit else None,
        "issues_count": audit.findings.filter(fixed=False).count() if audit else 0,
    }
    if include_body:
        result["body_html"] = page.body_html
    return result


def _create_sample_pages(user):
    examples = [
        (
            "Admissions",
            "draft",
            '<h1>Admissions</h1><p>Learn how to apply to the campus.</p>'
            '<h3>Application dates</h3><p><a href="/apply">Click here</a> for dates.</p>'
            '<img src="campus-hero.jpg">',
        ),
        (
            "About Us",
            "published",
            '<h1>About our campus</h1><p>Welcome to our accessible demo CMS.</p>'
            '<h2>Our mission</h2><p>Learn more about our work.</p>',
        ),
    ]
    for title, status, body_html in examples:
        CmsPage.objects.get_or_create(
            owner=user,
            slug=slugify(title),
            defaults={"title": title, "status": status, "body_html": body_html},
        )


@require_GET
@ensure_csrf_cookie
def index(request):
    return render(request, "index.html")


@require_safe
def frontend_asset(request, asset_name):
    allowed_assets = {"app.js": "text/javascript", "styles.css": "text/css"}
    content_type = allowed_assets.get(asset_name)
    if content_type is None:
        return _error("Asset not found.", 404)
    response = FileResponse(
        open(Path(settings.BASE_DIR) / asset_name, "rb"),
        content_type=f"{content_type}; charset=utf-8",
    )
    response["X-Content-Type-Options"] = "nosniff"
    return response


@require_POST
def register(request):
    try:
        data = _read_json(request)
        email = str(data.get("email", "")).strip().lower()
        password = data.get("password", "")
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            raise ValidationError("Enter a valid email address.")
        if not isinstance(password, str):
            raise ValidationError("Password must be text.")
        if User.objects.filter(username=email).exists():
            raise ValidationError("An account with this email already exists.")
        validate_password(password)
        user = User.objects.create_user(username=email, email=email, password=password)
        _settings_for(user)
        _create_sample_pages(user)
        login(request, user)
        return JsonResponse({"user": {"email": user.email}}, status=201)
    except ValidationError as exc:
        return _error(_validation_message(exc))
    except IntegrityError:
        return _error("Could not create this account. Try another email address.")


@require_POST
def sign_in(request):
    try:
        data = _read_json(request)
    except ValidationError as exc:
        return _error(_validation_message(exc))
    email = str(data.get("email", "")).strip().lower()
    password = data.get("password", "")
    if not isinstance(password, str):
        return _error("Enter a valid email and password.", 401)
    user = authenticate(request, username=email, password=password)
    if user is None:
        return _error("Email or password is incorrect.", 401)
    login(request, user)
    return JsonResponse({"user": {"email": user.email}})


@require_POST
@_api_auth_required
def sign_out(request):
    logout(request)
    return JsonResponse({"ok": True})


@require_GET
def current_user(request):
    if not request.user.is_authenticated:
        return JsonResponse({"authenticated": False})
    return JsonResponse({"authenticated": True, "user": {"email": request.user.email}})


@require_http_methods(["GET", "POST"])
@_api_auth_required
def pages(request):
    if request.method == "GET":
        queryset = CmsPage.objects.filter(owner=request.user)
        query = request.GET.get("q", "").strip()
        if query:
            queryset = queryset.filter(title__icontains=query)
        return JsonResponse({"pages": [_serialize_page(page) for page in queryset]})
    try:
        data = _read_json(request)
        title = str(data.get("title", "")).strip()
        if not title or len(title) > 200:
            raise ValidationError("Page title is required and must be 200 characters or fewer.")
        body_html = data.get("body_html", "")
        if not isinstance(body_html, str):
            raise ValidationError("Page body must be HTML text.")
        page = CmsPage.objects.create(
            owner=request.user,
            title=title,
            body_html=sanitize_html(body_html),
        )
        return JsonResponse({"page": _serialize_page(page, include_body=True)}, status=201)
    except ValidationError as exc:
        return _error(_validation_message(exc))


@require_GET
@_api_auth_required
def dashboard(request):
    user_pages = list(CmsPage.objects.filter(owner=request.user))
    latest_audits = [_latest_audit(page) for page in user_pages]
    latest_audits = [audit for audit in latest_audits if audit is not None]
    scores = [audit.score for audit in latest_audits]
    open_issues = sum(audit.findings.filter(fixed=False).count() for audit in latest_audits)
    critical_count = sum(audit.findings.filter(fixed=False, severity=Finding.Severity.ERROR).count() for audit in latest_audits)
    needs_attention = sorted(
        (page for page in user_pages if (audit := _latest_audit(page)) is not None and audit.score < 80),
        key=lambda page: _latest_audit(page).score,
    )
    return JsonResponse({
        "total_pages": len(user_pages),
        "average_score": round(sum(scores) / len(scores)) if scores else None,
        "open_issues": open_issues,
        "critical_issues": critical_count,
        "recent_pages": [_serialize_page(page) for page in user_pages[:5]],
        "needs_attention": [_serialize_page(page) for page in needs_attention[:5]],
    })


@require_http_methods(["GET", "PATCH", "DELETE"])
@_api_auth_required
def page_detail(request, page_id):
    page = get_object_or_404(CmsPage, id=page_id, owner=request.user)
    if request.method == "GET":
        return JsonResponse({"page": _serialize_page(page, include_body=True)})
    if request.method == "DELETE":
        page.delete()
        return JsonResponse({"ok": True})
    try:
        data = _read_json(request)
        if "title" in data:
            title = str(data["title"]).strip()
            if not title or len(title) > 200:
                raise ValidationError("Page title is required and must be 200 characters or fewer.")
            page.title = title
        if "body_html" in data:
            if not isinstance(data["body_html"], str):
                raise ValidationError("Page body must be HTML text.")
            page.body_html = sanitize_html(data["body_html"])
        page.save()
        return JsonResponse({"page": _serialize_page(page, include_body=True)})
    except ValidationError as exc:
        return _error(_validation_message(exc))


@require_POST
@_api_auth_required
def run_audit(request):
    try:
        data = _read_json(request)
        page = None
        source_url = data.get("url")
        if data.get("page_id") is not None:
            page = get_object_or_404(CmsPage, id=data["page_id"], owner=request.user)
            html = None
            title = page.title
        elif source_url:
            if not isinstance(source_url, str) or len(source_url) > 2048:
                raise ValidationError("Enter a valid URL of 2048 characters or fewer.")
            html = None
            title = str(data.get("title") or "")[:200]
        else:
            html = data.get("rawHtml", data.get("html"))
            title = str(data.get("title") or "HTML audit").strip()[:200]
            if not isinstance(html, str) or not html.strip():
                raise ValidationError("Provide a page ID, public URL, or non-empty HTML.")
        config = _settings_for(request.user)
        audit, page = execute_audit(
            owner=request.user,
            page=page,
            title=title,
            html=html,
            url=source_url,
            enabled_checks=config.enabled_checks,
            foreground=data.get("foreground"),
            background=data.get("background"),
            large_text=data.get("large_text", False),
            checklist=data.get("checklist"),
        )
        return JsonResponse({"audit": _serialize_audit(audit), "page": _serialize_page(page)}, status=201)
    except ValidationError as exc:
        return _error(_validation_message(exc))
    except ValueError as exc:
        return _error(str(exc))
    except TypeError:
        return _error("Audit input contains an invalid value.")


@require_POST
@_api_auth_required
def audit_preview(request):
    try:
        data = _read_json(request)
        html = data.get("html")
        if not isinstance(html, str) or not html.strip():
            raise ValidationError("Enter page HTML to preview its audit.")
        if len(html.encode("utf-8")) > 2 * 1024 * 1024:
            raise ValidationError("HTML content exceeds the 2 MB audit limit.")
        config = _settings_for(request.user)
        result = analyze_html(html, enabled_checks=config.enabled_checks)
        return JsonResponse({
            "score": result["score"],
            "summary": result["summary"],
            "findings": result["findings"],
        })
    except ValidationError as exc:
        return _error(_validation_message(exc))
    except ValueError as exc:
        return _error(str(exc))
    except TypeError:
        return _error("Audit input contains an invalid value.")


@require_GET
@_api_auth_required
def audit_detail(request, audit_id):
    audit = get_object_or_404(AuditRun, id=audit_id, page__owner=request.user)
    return JsonResponse({"audit": _serialize_audit(audit)})


@require_GET
@_api_auth_required
def audit_history(request, page_id):
    page = get_object_or_404(CmsPage, id=page_id, owner=request.user)
    return JsonResponse({
        "page": _serialize_page(page),
        "audits": [
            {"id": audit.id, "score": audit.score, "created_at": audit.created_at.isoformat()}
            for audit in page.audits.all()
        ],
    })


@require_POST
@_api_auth_required
def publish_page(request, page_id):
    page = get_object_or_404(CmsPage, id=page_id, owner=request.user)
    audit = _latest_audit(page)
    config = _settings_for(request.user)
    if audit is None:
        return _error("Run an accessibility audit before publishing.", 409)
    if audit.html_snapshot != page.body_html:
        return _error("Page content changed after the latest audit. Run a fresh audit before publishing.", 409)
    critical_count = audit.findings.filter(fixed=False, severity=Finding.Severity.ERROR).count()
    contrast_count = audit.findings.filter(fixed=False, category=Finding.Category.CONTRAST).count()
    reasons = []
    if audit.score < config.minimum_score:
        reasons.append(f"Score {audit.score} is below the required {config.minimum_score}.")
    if config.block_critical and critical_count:
        reasons.append(f"{critical_count} critical issue(s) remain.")
    if config.block_low_contrast and contrast_count:
        reasons.append(f"{contrast_count} contrast issue(s) remain.")
    if reasons:
        return JsonResponse({"error": "Publishing is blocked.", "reasons": reasons}, status=409)
    page.status = CmsPage.Status.PUBLISHED
    page.save(update_fields=["status", "updated_at"])
    return JsonResponse({"page": _serialize_page(page)})


@require_GET
def public_page(request, page_id):
    page = get_object_or_404(CmsPage, id=page_id, status=CmsPage.Status.PUBLISHED)
    return JsonResponse({"page": _serialize_page(page, include_body=True)})


@require_GET
def public_page_view(request, page_id):
    page = get_object_or_404(CmsPage, id=page_id, status=CmsPage.Status.PUBLISHED)
    return render(request, "public_page.html", {"page": page})


@require_http_methods(["GET", "POST"])
@_api_auth_required
def user_settings(request):
    record = _settings_for(request.user)
    if request.method == "GET":
        return JsonResponse({
            "minimum_score": record.minimum_score,
            "enabled_checks": record.enabled_checks,
            "block_critical": record.block_critical,
            "block_low_contrast": record.block_low_contrast,
        })
    try:
        data = _read_json(request)
        if "minimum_score" in data:
            minimum = data["minimum_score"]
            if isinstance(minimum, bool) or not isinstance(minimum, int) or not 0 <= minimum <= 100:
                raise ValidationError("Minimum score must be a whole number from 0 to 100.")
            record.minimum_score = minimum
        for field in ("block_critical", "block_low_contrast"):
            if field in data:
                if not isinstance(data[field], bool):
                    raise ValidationError(f"{field} must be true or false.")
                setattr(record, field, data[field])
        if "enabled_checks" in data:
            checks = data["enabled_checks"]
            allowed = {"images", "headings", "links", "contrast", "keyboard"}
            if not isinstance(checks, dict) or set(checks) - allowed or any(not isinstance(value, bool) for value in checks.values()):
                raise ValidationError("Check settings must be an object of boolean values.")
            record.enabled_checks = {key: checks.get(key, False) for key in allowed}
        record.save()
        return JsonResponse({
            "minimum_score": record.minimum_score,
            "enabled_checks": record.enabled_checks,
            "block_critical": record.block_critical,
            "block_low_contrast": record.block_low_contrast,
        })
    except ValidationError as exc:
        return _error(_validation_message(exc))


@require_POST
@_api_auth_required
def contrast_check(request):
    try:
        data = _read_json(request)
        contrast = evaluate(data.get("foreground"), data.get("background"))
        large_text = data.get("large_text", False)
        if not isinstance(large_text, bool):
            raise ValidationError("large_text must be true or false.")
        threshold = 3 if large_text else 4.5
        return JsonResponse({
            "foreground": data["foreground"],
            "background": data["background"],
            "ratio": contrast["ratio"],
            "threshold": threshold,
            "passes": contrast["passes_large"] if large_text else contrast["passes_normal"],
            "passes_normal": contrast["passes_normal"],
            "passes_large": contrast["passes_large"],
        })
    except (ValidationError, KeyError, ValueError) as exc:
        message = _validation_message(exc) if isinstance(exc, ValidationError) else str(exc)
        if isinstance(exc, KeyError):
            message = "Provide foreground and background colors."
        return _error(message)


@require_GET
@_api_auth_required
def export_audit_csv(request, audit_id):
    audit = get_object_or_404(AuditRun, id=audit_id, page__owner=request.user)
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="accessibility-audit-{audit.id}.csv"'
    writer = csv.writer(response)
    writer.writerow(["Rule ID", "Category", "Severity", "WCAG reference", "Message", "Element", "Suggestion", "Fixed"])
    for finding in audit.findings.all():
        writer.writerow([
            finding.rule_id, finding.category, finding.severity, finding.wcag_ref,
            finding.message, finding.element_snippet, finding.suggestion, finding.fixed,
        ])
    return response


@require_POST
@_api_auth_required
def update_finding(request, finding_id):
    finding = get_object_or_404(Finding, id=finding_id, audit__page__owner=request.user)
    try:
        data = _read_json(request)
        if not isinstance(data.get("fixed"), bool):
            raise ValidationError("fixed must be true or false.")
        finding.fixed = data["fixed"]
        finding.save(update_fields=["fixed"])
        return JsonResponse({"finding": _serialize_finding(finding)})
    except ValidationError as exc:
        return _error(_validation_message(exc))


@require_POST
@_api_auth_required
def apply_finding_fix(request, finding_id):
    finding = get_object_or_404(Finding, id=finding_id, audit__page__owner=request.user)
    if finding.fixed:
        return _error("This finding is already marked fixed.", 409)
    try:
        data = _read_json(request)
        replacement_text = data.get("replacement_text", "")
        if not isinstance(replacement_text, str):
            raise ValidationError("Replacement text must be plain text.")
        page, finding = execute_finding_fix(finding=finding, replacement_text=replacement_text)
        return JsonResponse({
            "finding": _serialize_finding(finding),
            "page": _serialize_page(page, include_body=True),
        })
    except ValidationError as exc:
        return _error(_validation_message(exc))
    except ValueError as exc:
        return _error(str(exc), 409)
