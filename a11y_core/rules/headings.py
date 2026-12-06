import re

from ..findings import Finding
from .base import BaseRule


class HeadingRule(BaseRule):
    rule_id = "heading-structure"
    category = "headings"

    def run(self, soup):
        findings = []
        headings = soup.find_all(re.compile(r"^h[1-6]$", re.I))
        previous_level = 0
        h1_count = 0
        for heading in headings:
            level = int(heading.name[1])
            if not " ".join(heading.stripped_strings):
                findings.append(Finding(
                    "heading-empty", self.category, "error", "1.3.1 Info and Relationships (A)",
                    f"H{level} heading is empty.",
                    str(heading)[:2000],
                    "Add a descriptive heading or remove the empty heading element.",
                ))
            if level == 1:
                h1_count += 1
            if previous_level and level > previous_level + 1:
                findings.append(Finding(
                    "heading-level-skipped", self.category, "warning", "1.3.1 Info and Relationships (A)",
                    f"Heading level skipped from H{previous_level} to H{level}.",
                    str(heading)[:2000],
                    f"Use H{previous_level + 1} next, or reorganize the section hierarchy.",
                ))
            previous_level = level
        if h1_count == 0:
            findings.append(Finding(
                "heading-h1-missing", self.category, "review", "1.3.1 Info and Relationships (A)",
                "No H1 heading was found.",
                "",
                "Review whether the page needs a descriptive top-level heading.",
            ))
        elif h1_count > 1:
            findings.append(Finding(
                "heading-h1-multiple", self.category, "review", "1.3.1 Info and Relationships (A)",
                f"The page contains {h1_count} H1 headings.",
                ", ".join(str(item) for item in soup.find_all("h1"))[:2000],
                "Review the page outline and use a clear top-level heading structure.",
            ))
        return findings
