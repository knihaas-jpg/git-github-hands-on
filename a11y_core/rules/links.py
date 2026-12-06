import re
from collections import defaultdict

from ..findings import Finding
from .base import BaseRule


class LinkTextRule(BaseRule):
    rule_id = "link-purpose"
    category = "links"
    _generic_labels = {
        "click here", "here", "read more", "more", "learn more", "link", "details", "click",
        "more info", "more information", "this link", "this page",
    }
    _generic_prefixes = ("click here ", "read more ", "learn more ", "more info ", "more information ")
    _raw_url = re.compile(
        r"^(?:(?:https?|ftp)://(?:\[[0-9a-f:]+\]|[a-z0-9.-]+)(?::\d+)?(?:[/?#][^\s]*)?"
        r"|(?:www\.)?[a-z0-9](?:[a-z0-9.-]*[a-z0-9])\.[a-z]{2,}(?:[/?#][^\s]*)?"
        r"|(?:mailto:|tel:)[^\s]+)$",
        re.I,
    )

    def run(self, soup):
        findings = []
        links_by_label = defaultdict(list)
        for link in soup.find_all("a"):
            label = " ".join(link.stripped_strings).strip()
            label = label or (link.get("aria-label") or link.get("title") or "").strip()
            if not label and link.find("img"):
                label = (link.find("img").get("alt") or "").strip()
            snippet = str(link)[:2000]
            href = link.get("href", "").strip()
            if not link.get("href"):
                findings.append(Finding(
                    "link-no-destination", self.category, "warning", "2.4.4 Link Purpose (In Context) (A)",
                    "Anchor has no destination.",
                    snippet,
                    "Add a valid href or use a button for an action.",
                ))
            elif not label:
                findings.append(Finding(
                    "link-empty", self.category, "error", "2.4.4 Link Purpose (In Context) (A)",
                    "Link has no accessible name.",
                    snippet,
                    "Add descriptive visible text, an image alt text, or an accessible name.",
                ))
            elif label.casefold() in self._generic_labels or label.casefold().startswith(self._generic_prefixes):
                findings.append(Finding(
                    "link-generic", self.category, "review", "2.4.4 Link Purpose (In Context) (A)",
                    f'Link text "{label}" may not explain its destination.',
                    snippet,
                    "Review the label in context and make the destination clear.",
                ))
            elif self._raw_url.fullmatch(label):
                findings.append(Finding(
                    "link-raw-url", self.category, "review", "2.4.4 Link Purpose (In Context) (A)",
                    "Link text is a raw URL rather than a descriptive label.",
                    snippet,
                    "Replace the URL text with a concise name describing the destination.",
                ))
            if label and href:
                links_by_label[label.casefold()].append((link, href, snippet))

        for label, entries in links_by_label.items():
            if len({href for _, href, _ in entries}) < 2:
                continue
            for link, _, snippet in entries:
                findings.append(Finding(
                    "link-duplicate-label", self.category, "review",
                    "2.4.4 Link Purpose (In Context) (A)",
                    f'The link label "{label}" is used for different destinations.',
                    snippet,
                    "Make each link label distinguishable by describing its destination.",
                ))
        return findings
