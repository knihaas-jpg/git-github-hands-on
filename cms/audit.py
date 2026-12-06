from a11y_core.fetcher import fetch_html
from a11y_core.runner import audit_html


SEVERITY_FOR_UI = {"error": "critical", "warning": "warning", "review": "info"}


def analyze_html(html, enabled_checks=None, foreground=None, background=None, large_text=False, checklist=None):
    result = audit_html(
        html,
        enabled_checks=enabled_checks,
        foreground=foreground,
        background=background,
        large_text=large_text,
        checklist=checklist,
    )
    findings = [
        {
            "rule_id": finding.rule_id,
            "category": finding.category,
            "severity": SEVERITY_FOR_UI[finding.severity],
            "title": finding.message,
            "detail": finding.message,
            "element": finding.element_snippet,
            "recommendation": finding.suggestion,
            "wcag_reference": finding.wcag_ref,
        }
        for finding in result.findings
    ]
    return {
        "score": result.score,
        "summary": result.summary,
        "findings": findings,
        "contrast": result.contrast,
        "checklist": result.checklist,
    }


def fetch_public_html(url):
    return fetch_html(url)
