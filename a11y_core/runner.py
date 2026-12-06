from dataclasses import dataclass

from .checklist import CHECKLIST_REFERENCES, KEYBOARD_CHECKLIST
from .contrast import ContrastInputError, evaluate
from .findings import Finding
from .parser import parse_html
from .rules import HeadingRule, ImageAltRule, LinkTextRule


RULES = {
    "images": ImageAltRule(),
    "headings": HeadingRule(),
    "links": LinkTextRule(),
}
SEVERITY_WEIGHTS = {"error": 12, "warning": 5, "review": 1}


@dataclass(frozen=True)
class AuditResult:
    score: int
    summary: dict
    findings: list[Finding]
    contrast: dict
    checklist: dict


def audit_html(html, enabled_checks=None, foreground=None, background=None, large_text=False, checklist=None):
    enabled_checks = enabled_checks or {
        "images": True,
        "headings": True,
        "links": True,
        "contrast": True,
        "keyboard": True,
    }
    if not isinstance(large_text, bool):
        raise ValueError("large_text must be true or false.")
    soup = parse_html(html)
    findings = [
        finding
        for category, rule in RULES.items()
        if enabled_checks.get(category, True)
        for finding in rule.run(soup)
    ]

    contrast = {}
    if foreground is not None or background is not None:
        if foreground is None or background is None:
            raise ContrastInputError("Provide both foreground and background colors.")
        if enabled_checks.get("contrast", True):
            contrast = evaluate(foreground, background)
            threshold = 3 if large_text else 4.5
            passes = contrast["passes_large"] if large_text else contrast["passes_normal"]
            contrast.update({"threshold": threshold, "passes": passes, "large_text": large_text})
            if not passes:
                findings.append(Finding(
                    "color-contrast-low", "contrast", "warning", "1.4.3 Contrast (Minimum) (AA)",
                    f"Color contrast ratio is {contrast['ratio']}:1; the target is at least {threshold}:1.",
                    f"foreground {foreground}; background {background}",
                    "Choose a darker foreground or lighter background and recheck the ratio.",
                ))

    checklist_result = {}
    if checklist is not None:
        if not isinstance(checklist, dict):
            raise ValueError("Keyboard checklist must be an object of boolean responses.")
        if set(checklist) - set(KEYBOARD_CHECKLIST) or any(type(value) is not bool for value in checklist.values()):
            raise ValueError("Keyboard checklist contains unknown items or non-boolean answers.")
        checklist_result = {key: checklist.get(key, False) for key in KEYBOARD_CHECKLIST}
        if enabled_checks.get("keyboard", True):
            for key, completed in checklist_result.items():
                if not completed:
                    findings.append(Finding(
                        f"keyboard-{key}", "keyboard", "review", CHECKLIST_REFERENCES[key],
                        f"Manual keyboard review needed: {KEYBOARD_CHECKLIST[key]}.",
                        "",
                        "Test this item with a keyboard and assistive technology where appropriate.",
                    ))

    failed_categories = {finding.category for finding in findings}
    checked_categories = {
        category
        for category in ("images", "headings", "links")
        if enabled_checks.get(category, True)
    }
    if contrast:
        checked_categories.add("contrast")
    if checklist is not None and enabled_checks.get("keyboard", True):
        checked_categories.add("keyboard")
    counts = {severity: sum(finding.severity == severity for finding in findings) for severity in SEVERITY_WEIGHTS}
    summary = {
        "violationsCount": len(findings),
        "criticalCount": counts["error"],
        "warningCount": counts["warning"],
        "infoCount": counts["review"],
        "passesCount": len(checked_categories - failed_categories),
    }
    score = max(0, 100 - sum(SEVERITY_WEIGHTS[finding.severity] for finding in findings))
    return AuditResult(score, summary, findings, contrast, checklist_result)
